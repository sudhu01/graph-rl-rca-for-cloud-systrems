from pathlib import Path
import pytest
from rca_investigation.faults_v3 import FaultTransaction
from rca_investigation.capture import RecoveryFailed


class Driver:
    def __init__(self, fail_inject=False, fail_recover=False):
        self.ids = {'catalogue-db': 'db-id', 'payment': 'payment-id'}
        self.helper_leases, self.calls = {}, []
        self.fail_inject, self.fail_recover = fail_inject, fail_recover
    def states(self): return {r: 'running' for r in self.ids}
    def inject_cpu_lease(self, lease):
        self.calls.append(('cpu', lease))
        return {'lease': lease}
    def inject_stop(self, resource):
        self.calls.append(('stop', resource))
        if self.fail_inject: raise RuntimeError('second injection failed')
        return {}
    def recover(self, resource):
        self.calls.append(('recover', resource))
        if self.fail_recover: raise RuntimeError('recovery failed')
        return {}
    def stop_helper(self, resource):
        self.calls.append(('cleanup_cpu', resource))
        return {}


COMPONENTS = (('resource/catalogue-db', 'container_stopped'), ('resource/payment', 'cpu_contention'))


def test_second_injection_failure_cleans_all_and_retains_confirmation_gate(tmp_path):
    driver = Driver(fail_inject=True)
    transaction = FaultTransaction(driver, tmp_path / 'blocked-lab.json')
    with pytest.raises(RuntimeError): transaction.inject(COMPONENTS)
    assert driver.calls[-2:] == [('recover', 'catalogue-db'), ('cleanup_cpu', 'payment')]
    assert transaction.path.exists()
    transaction.confirm_recovery(lambda: True)
    assert not transaction.path.exists()


def test_partial_cleanup_blocks_and_crash_recovery_preserves_lease(tmp_path):
    driver = Driver(fail_recover=True)
    transaction = FaultTransaction(driver, tmp_path / 'blocked-lab.json')
    receipts = transaction.inject(COMPONENTS)
    lease = receipts['resource/payment']['lease']
    with pytest.raises(RecoveryFailed): transaction.recover()
    assert ('cleanup_cpu', 'payment') in driver.calls
    restored = FaultTransaction.restore(driver, transaction.path)
    driver.fail_recover = False
    restored.recover()
    assert restored.state['components'][0]['lease'] == lease
    with pytest.raises(RecoveryFailed): restored.confirm_recovery(lambda: False)
    restored.confirm_recovery(lambda: True)


def test_existing_owner_and_unsupported_pair_rejected(tmp_path):
    transaction = FaultTransaction(Driver(), tmp_path / 'blocked-lab.json')
    with pytest.raises(ValueError):
        transaction.inject(tuple((cause, 'container_stopped') for cause, _ in COMPONENTS))
    assert not transaction.path.exists()
    transaction.inject(COMPONENTS)
    with pytest.raises(RecoveryFailed):
        FaultTransaction(Driver(), transaction.path).inject(COMPONENTS)
