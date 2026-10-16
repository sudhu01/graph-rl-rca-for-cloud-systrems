"""Engineering-only live stop/restart regression; never emits evaluation captures."""
import hashlib
import json
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4
import requests
import yaml
from rca_investigation.capture import capture_lease
from rca_investigation.contracts import digest
from rca_investigation.dataset import atomic_json
from rca_investigation.faults_v3 import FaultTransaction, LabDriverV3
from rca_investigation.topology import sockshop_topology
from rca_investigation.train import runtime_hash
from rca_investigation.workload_v3 import (
    PreparationFailed, WorkloadV3, operation_succeeded, shipping_health_probe,
)


class RecordingSession(requests.Session):
    def __init__(self, events):
        super().__init__()
        self.events = events

    def get(self, url, **kwargs):
        response = super().get(url, **kwargs)
        if url.endswith('/catalogue'):
            try:
                shape = type(response.json()).__name__
            except ValueError:
                shape = 'invalid_json'
            self.events.append({'status': response.status_code, 'payload_type': shape})
        return response


def main():
    root = Path.cwd()
    source = runtime_hash()
    report = {'engineering_only': True, 'runtime_hash': source, 'passed': False,
              'controller_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'cycles': []}
    target = root/'runs/adaptive_v3_multi/catalogue-recovery'/source/(str(uuid4())+'.json')
    registry = yaml.safe_load((root/'configs/resources_sockshop_v3.yaml').read_text())['resources']
    driver = LabDriverV3(sockshop_topology(), root, registry)
    driver.resolve()
    shared = root/'runs/adaptive_v2/lab'
    try:
        with capture_lease(shared):
            for cycle in range(3):
                receipt = {'cycle': cycle, 'catalogue_responses': [], 'recovery_attempts': []}
                report['cycles'].append(receipt)
                workload = WorkloadV3(session=RecordingSession(receipt['catalogue_responses']),
                                      shipping_probe=lambda: shipping_health_probe(driver))
                transaction = None
                try:
                    workload.prepare()
                    transaction = FaultTransaction(driver, shared/'blocked-lab.json')
                    receipt['components'] = transaction.inject((('resource/catalogue-db', 'container_stopped'),))
                    try:
                        workload.prepare()
                    except PreparationFailed as exc:
                        receipt['fault_preparation_error'] = str(exc)
                finally:
                    try:
                        if transaction is not None:
                            receipt['cleanup'] = transaction.recover()
                            def recovered():
                                deadline = monotonic()+90
                                while monotonic() < deadline:
                                    try:
                                        workload.prepare()
                                        rows = [workload.fresh_auth(), workload.checkout(), workload.shipping_health()]
                                        receipt['recovery_attempts'].append({'operations': rows})
                                        if all(operation_succeeded(row) for row in rows):
                                            workload.reset()
                                            return True
                                    except (PreparationFailed, requests.RequestException) as exc:
                                        receipt['recovery_attempts'].append({'error': str(exc), 'type': type(exc).__name__})
                                    sleep(2)
                                return False
                            transaction.confirm_recovery(recovered)
                            receipt['recovery_confirmed'] = True
                    finally:
                        workload.close()
                if transaction is None: raise RuntimeError('no stop/restart executed')
                print(json.dumps({'cycle': cycle, 'recovery_confirmed': True}), flush=True)
        if runtime_hash() != source: raise ValueError('runtime changed during live verification')
        report['passed'] = True
    finally:
        report['hash'] = digest(report)
        atomic_json(target, report)
        print(json.dumps({'report': str(target), 'passed': report['passed']}), flush=True)
    return 0


if __name__ == '__main__': raise SystemExit(main())
