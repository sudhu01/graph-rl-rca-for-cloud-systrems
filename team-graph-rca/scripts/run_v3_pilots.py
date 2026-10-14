"""Resumable mechanics pilots. No fitting, training or reserved-test access."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4
import yaml
import requests
from rca_investigation.capture import capture_lease, RecoveryFailed
from rca_investigation.capture_v3 import collect_window, verify_components
from rca_investigation.contracts import canonical, digest
from rca_investigation.contracts_v3 import IncidentPrivateV3
from rca_investigation.dataset import atomic_json
from rca_investigation.faults_v3 import LabDriverV3, FaultTransaction
from rca_investigation.raw_schedule import settle_states
from rca_investigation.topology import sockshop_topology
from rca_investigation.workload_v3 import WorkloadV3, shipping_health_probe, operation_succeeded
from rca_investigation.backends.container_stats import ContainerStatsCollector
from rca_investigation.train import runtime_hash

SCENARIOS = {
    'healthy': (),
    'payment_stop': (('resource/payment', 'container_stopped'),),
    'orders_db_stop': (('resource/orders-db', 'container_stopped'),),
    'user_stop': (('resource/user', 'container_stopped'),),
    'shipping_stop': (('resource/shipping', 'container_stopped'),),
    'catalogue_db_payment_cpu': (('resource/catalogue-db', 'container_stopped'), ('resource/payment', 'cpu_contention')),
}


def healthy(raw):
    return all(len(rows := [r for r in raw['requests'] if r['operation'] == op]) >= 20 and
        all(r['outcome'] == 'completed' and r['http_status'] in (200, 201) for r in rows)
        for op in ('auth', 'checkout', 'shipping_health')) and not raw['workload_errors']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stop-after', type=int)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--declare-software-revision', action='store_true')
    args = parser.parse_args()
    root = Path.cwd()
    audit = root / 'runs/adaptive_v3_multi/capture_pilot'
    state_path = audit / 'schedule.json'
    declaration = json.loads((root / 'experiments/v3/experiment-declaration-final.json').read_text())
    registry_payload = yaml.safe_load((root / 'configs/resources_sockshop_v3.yaml').read_text())
    registry = registry_payload['resources']
    slots = [(f'pilot-{repeat+1}', name) for repeat in range(5) for name in SCENARIOS]
    identity = {'slots': slots, 'declaration_hash': declaration['hash'], 'registry_hash': registry_payload['hash'],
                'helper_hash': declaration['provenance']['helper_sha256'], 'runtime_hash': runtime_hash()}
    schedule_hash = digest(identity)
    if args.dry_run:
        print(json.dumps({'schedule_hash': schedule_hash, 'pilots': len(slots), 'physical_engineering_only': True}))
        return 0
    state = {'schedule_hash': schedule_hash, 'identity': identity, 'accepted': {}, 'complete': False}
    if state_path.exists():
        state = json.loads(state_path.read_text())
        if state['schedule_hash'] != schedule_hash:
            old = {k: v for k, v in state['identity'].items() if k != 'runtime_hash'}
            new = {k: v for k, v in identity.items() if k != 'runtime_hash'}
            if not args.declare_software_revision or digest(old) != digest(new):
                raise ValueError('pilot identity changed; declare a software-only pilot revision or a new physical protocol')
            # Engineering pilots may span explicit software revisions. Retain
            # accepted pilot receipts and the entire preceding manifest. This
            # path is never available for the primary evaluation cohort.
            atomic_json(audit / 'source-revisions' / (state['identity']['runtime_hash'] + '.json'), state)
            state['software_revisions'] = state.get('software_revisions', []) + [
                {'previous_runtime': state['identity']['runtime_hash'], 'new_runtime': identity['runtime_hash'],
                 'accepted_slots_retained': dict(state['accepted'])}]
            state.update(schedule_hash=schedule_hash, identity=identity)
            state.pop('failure', None)
            atomic_json(state_path, state)
    from rca_investigation.provenance import freeze_runtime_source
    freeze_runtime_source(audit / 'source-revisions' / (identity['runtime_hash'] + '-source.json'))
    driver = LabDriverV3(sockshop_topology(), root, registry)
    driver.resolve()
    stats = ContainerStatsCollector(registry)
    shared = root / 'runs/adaptive_v2/lab'
    completed = len(state['accepted'])
    for session, scenario in slots:
        key = f'{session}/{scenario}'
        if key in state['accepted']:
            bundle = audit / 'accepted' / (state['accepted'][key] + '.json')
            saved = json.loads(bundle.read_text())
            if saved['hash'] != digest({k: v for k, v in saved.items() if k != 'hash'}):
                raise ValueError('accepted pilot checksum changed')
            continue
        if args.stop_after is not None and completed >= args.stop_after:
            break
        incident = str(uuid4())
        workload = WorkloadV3(shipping_probe=lambda: shipping_health_probe(driver))
        receipt = {'incident_id': incident, 'capture_session': session, 'stratum': scenario,
                   'physical_engineering_only': True, 'status': 'CREATED', 'recovery_confirmed': False,
                   'runtime_hash': identity['runtime_hash']}
        transaction = None
        try:
            with capture_lease(shared):
                legacy = root / 'runs/integration_v1/captures/sockshop_v1'
                if any((legacy / name).exists() for name in ('capture.lock', 'blocked-lab.json')):
                    raise RecoveryFailed('legacy controller or recovery owns the lab')
                expected = {r: 'running' for r in driver.topology.resources}
                if driver.states() != expected:
                    raise RuntimeError('healthy lab baseline required')
                try:
                    receipt['prepared'] = workload.prepare()
                    print(json.dumps({'slot': key, 'stage': 'baseline'}), flush=True)
                    window, raw = collect_window(driver, workload, stats, registry, expected, ingestion_seconds=0)
                    receipt['baseline_window'], receipt['baseline'] = window, raw
                    if not healthy(raw):
                        raise RuntimeError('healthy baseline workload coverage or success failed')
                    transaction = FaultTransaction(driver, shared / 'blocked-lab.json', owner=incident)
                    components = transaction.inject(SCENARIOS[scenario])
                    for row in components.values():
                        if row['mechanism'] == 'container_stopped': expected[row['resource_id']] = 'exited'
                    print(json.dumps({'slot': key, 'stage': 'settling'}), flush=True)
                    settle_states(driver, expected, 30)
                    window, raw = collect_window(driver, workload, stats, registry, expected)
                    receipt.update(window=window, measurements=raw, components=components)
                    receipt['verification'] = verify_components(components, window, raw, registry)
                    if not components and not healthy(raw):
                        raise RuntimeError('healthy control degraded')
                    receipt['effect_confirmed'] = True
                finally:
                    if transaction is not None:
                        receipt['component_recovery'] = transaction.recover()
                    # Accounts and basket are prepared again only after recovery.
                    def recovered_workload():
                        workload.prepare()
                        rows = (workload.fresh_auth(), workload.checkout(), workload.shipping_health())
                        receipt.setdefault('recovery_workload_checks', []).append(rows)
                        passed = all(operation_succeeded(row) for row in rows)
                        if passed: workload.reset()
                        return passed
                    from time import monotonic, sleep
                    deadline = monotonic() + 90
                    def wait_recovery():
                        while monotonic() < deadline:
                            try:
                                if driver.states() == {r: 'running' for r in driver.topology.resources} and recovered_workload():
                                    return True
                            except (RuntimeError, requests.RequestException) as exc:
                                receipt.setdefault('recovery_errors', []).append(str(exc))
                            sleep(2)
                        return False
                    if transaction is not None:
                        transaction.confirm_recovery(wait_recovery)
                    else:
                        if not wait_recovery(): raise RecoveryFailed('baseline workload recovery failed')
                    receipt['recovery_confirmed'] = True
                receipt['status'] = 'ACCEPTED'
                receipt['hash'] = digest(receipt)
                atomic_json(audit / 'accepted' / (incident + '.json'), receipt)
                state['accepted'][key] = incident
                completed += 1
                atomic_json(state_path, state)
                print(json.dumps({'slot': key, 'stage': 'accepted', 'accepted': completed}), flush=True)
        except BaseException as exc:
            receipt.update(status='REJECTED', error=f'{type(exc).__name__}: {exc}')
            atomic_json(audit / 'attempts' / (incident + '.json'), receipt)
            state['failure'] = receipt['error']
            atomic_json(state_path, state)
            raise
        finally:
            workload.close()
    state['complete'] = len(state['accepted']) == len(slots)
    atomic_json(state_path, state)
    print(json.dumps({'complete': state['complete'], 'accepted': len(state['accepted'])}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
