"""Recover a recorded v3 transaction under an exclusive lab lease."""
import json
import os
from pathlib import Path
from time import monotonic, sleep
import yaml
from rca_investigation.dataset import atomic_json
from rca_investigation.faults_v3 import LabDriverV3, FaultTransaction
from rca_investigation.topology import sockshop_topology
from rca_investigation.workload_v3 import WorkloadV3, shipping_health_probe, operation_succeeded


def main():
    root = Path.cwd()
    shared = root / 'runs/adaptive_v2/lab'
    path = shared / 'blocked-lab.json'
    state = json.loads(path.read_text())
    if state.get('schema_version') != 3:
        raise ValueError('recovery script handles only explicit v3 ownership')
    target = shared / 'capture.lock'
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    report = {'owner': state['owner'], 'passed': False, 'checks': []}
    with os.fdopen(descriptor, 'w') as stream:
        json.dump({'pid': os.getpid(), 'project': 'rca-lab', 'recovery_owner': state['owner']}, stream)
    registry = yaml.safe_load((root / 'configs/resources_sockshop_v3.yaml').read_text())['resources']
    driver = LabDriverV3(sockshop_topology(), root, registry)
    workload = WorkloadV3(shipping_probe=lambda: shipping_health_probe(driver))
    try:
        driver.resolve()
        transaction = FaultTransaction.restore(driver, path)
        report['components'] = transaction.recover()
        deadline = monotonic() + 90
        def check():
            try:
                workload.prepare()
                rows = [workload.fresh_auth(), workload.checkout(), workload.shipping_health()]
                report['checks'].append(rows)
                return all(operation_succeeded(r) for r in rows)
            except Exception as exc:
                report['checks'].append({'error': str(exc)})
                return False
        while monotonic() < deadline:
            if all(v == 'running' for v in driver.states().values()) and check():
                transaction.confirm_recovery(lambda: True)
                workload.reset()
                report['passed'] = True
                break
            sleep(2)
        if not report['passed']:
            raise RuntimeError('recorded components restored but workload remains unhealthy after 90 seconds')
    finally:
        workload.close()
        atomic_json(root / 'runs/adaptive_v3_multi/recovery' / (state['owner'] + '.json'), report)
        target.unlink()
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
