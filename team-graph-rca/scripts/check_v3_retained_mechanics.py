"""Engineering checks of the retained memory/path ports before immutable collection."""
import argparse
import hashlib
import json
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4
import requests
import yaml
from rca_investigation.capture import capture_lease
from rca_investigation.capture_v3 import collect_window, verify_components
from rca_investigation.raw_schedule_v3 import healthy_window
from rca_investigation.raw_schedule import settle_states
from rca_investigation.dataset import atomic_json
from rca_investigation.contracts import digest
from rca_investigation.faults_v3 import LabDriverV3, FaultTransaction
from rca_investigation.topology import sockshop_topology
from rca_investigation.workload_v3 import WorkloadV3, shipping_health_probe, operation_succeeded
from rca_investigation.backends.container_stats import ContainerStatsCollector
from rca_investigation.train import runtime_hash


SCENARIOS = {'carts_memory': (('resource/carts', 'memory_pressure'),),
             'orders_payment_delay': (('edge/orders/payment', 'dependency_latency'),)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.dry_run:
        print(json.dumps({'engineering_only': True, 'scenarios': SCENARIOS}))
        return 0
    root = Path.cwd()
    controller_source = Path(__file__).read_bytes()
    controller_hash = hashlib.sha256(controller_source).hexdigest()
    audit = root/'runs/adaptive_v3_multi/retained-mechanics'/runtime_hash()/controller_hash[:12]
    audit.mkdir(parents=True, exist_ok=True)
    archived = audit/'controller.py'
    if archived.exists() and archived.read_bytes() != controller_source:
        raise ValueError('retained engineering controller snapshot changed')
    if not archived.exists(): archived.write_bytes(controller_source)
    registry = yaml.safe_load(Path('configs/resources_sockshop_v3.yaml').read_text())['resources']
    driver = LabDriverV3(sockshop_topology(), root, registry)
    driver.resolve()
    stats = ContainerStatsCollector(registry)
    shared = root/'runs/adaptive_v2/lab'
    for name, mechanisms in SCENARIOS.items():
        target = audit/(name+'.json')
        if target.exists():
            saved = json.loads(target.read_text())
            if saved.get('passed') and saved['hash'] == digest({k:v for k,v in saved.items() if k != 'hash'}): continue
        workload = WorkloadV3(shipping_probe=lambda: shipping_health_probe(driver))
        receipt = {'engineering_only': True, 'stratum': name, 'runtime_hash': runtime_hash(),
                   'controller_sha256': controller_hash,
                   'passed': False, 'recovery_confirmed': False, 'owner': str(uuid4())}
        transaction = None
        try:
            with capture_lease(shared):
                if any((root/'runs/integration_v1/captures/sockshop_v1'/n).exists() for n in ('capture.lock', 'blocked-lab.json')):
                    raise RuntimeError('legacy lab ownership remains')
                try:
                    workload.prepare()
                    expected = {r: 'running' for r in driver.topology.resources}
                    print(json.dumps({'scenario': name, 'stage': 'baseline'}), flush=True)
                    window, raw = collect_window(driver, workload, stats, registry, expected, ingestion_seconds=0)
                    receipt.update(baseline_window=window, baseline=raw)
                    if not healthy_window(raw): raise RuntimeError('retained mechanics baseline unhealthy')
                    transaction = FaultTransaction(driver, shared/'blocked-lab.json', owner=receipt['owner'])
                    components = transaction.inject(mechanisms)
                    receipt['components'] = components
                    print(json.dumps({'scenario': name, 'stage': 'settling'}), flush=True)
                    settle_states(driver, expected, 30)
                    window, raw = collect_window(driver, workload, stats, registry, expected)
                    receipt.update(window=window, measurements=raw)
                    receipt['verification'] = verify_components(components, window, raw, registry, driver)
                finally:
                    if transaction is not None:
                        receipt['component_recovery'] = transaction.recover()
                        deadline = monotonic()+90
                        def recovered():
                            while monotonic() < deadline:
                                try:
                                    workload.prepare()
                                    rows = [workload.fresh_auth(), workload.checkout(), workload.shipping_health()]
                                    receipt.setdefault('recovery_checks', []).append(rows)
                                    memory_ok = True
                                    for item in transaction.state['components']:
                                        if item['mechanism'] == 'memory_pressure':
                                            sample = next(r for r in stats.poll() if r['resource_id'] == 'carts')
                                            limit = registry['carts']['memory_limit_bytes']
                                            memory_ok &= sample['availability'] == 'OK' and sample['memory_bytes'] <= item['baseline_memory_bytes']+max(16*1024**2, limit*.05)
                                    if driver.states() == expected and all(operation_succeeded(r) for r in rows) and memory_ok:
                                        workload.reset()
                                        return True
                                except (RuntimeError, requests.RequestException) as exc:
                                    receipt.setdefault('recovery_errors', []).append(str(exc))
                                sleep(2)
                            return False
                        transaction.confirm_recovery(recovered)
                        receipt['recovery_confirmed'] = True
                receipt['passed'] = True
        except BaseException as exc:
            receipt['error'] = f'{type(exc).__name__}: {exc}'
            raise
        finally:
            workload.close()
            receipt['hash'] = digest(receipt)
            atomic_json(audit/'attempts'/(receipt['owner']+'.json'), receipt)
            if receipt['passed']: atomic_json(target, receipt)
        print(json.dumps({'scenario': name, 'stage': 'passed'}), flush=True)
    return 0


if __name__ == '__main__': raise SystemExit(main())
