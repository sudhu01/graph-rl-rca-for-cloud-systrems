"""Bounded healthy engineering checks and independent v3 capability registry."""
from pathlib import Path
from datetime import datetime, timezone
import json
import yaml
from rca_investigation import capabilities
from rca_investigation.contracts import digest
from rca_investigation.dataset import atomic_json
from rca_investigation.faults_v2 import AdaptiveLabDriver
from rca_investigation.topology import sockshop_topology
from rca_investigation.workload_v3 import WorkloadV3, shipping_health_probe


def main():
    root = Path.cwd()
    driver = AdaptiveLabDriver(sockshop_topology(), root)
    report = {'passed': False, 'physical_engineering_only': True,
              'timestamp': datetime.now(timezone.utc).isoformat(), 'requests': [],
              'shipping_scope': 'service_availability_only', 'fulfilment_verified': False}
    workload = WorkloadV3(shipping_probe=lambda: shipping_health_probe(driver))
    try:
        driver.resolve()
        report['prepared'] = workload.prepare()
        for _ in range(20):
            report['requests'] += [workload.fresh_auth(), workload.checkout(), workload.shipping_health()]
        report['passed'] = all(row['outcome'] == 'completed' and row['http_status'] in (200, 201) for row in report['requests'])
        capabilities.RESOURCES = tuple(yaml.safe_load((root / 'configs/investigation_v3_multi.yaml').read_text())['resources'])
        inventory = capabilities.inventory(root)
        # Current checks, not an old v2 workload proof, establish v3 operations.
        for operation, resource in [('auth', 'front-end'), ('shipping_health', 'shipping')]:
            rows = [r for r in report['requests'] if r['operation'] == operation]
            if len(rows) == 20 and all(r['outcome'] == 'completed' for r in rows):
                inventory['resources'][resource]['capabilities'] += [f'request_errors/{operation}', f'latency/{operation}']
                inventory['resources'][resource]['workload_operations'].append(operation)
        ids = inventory['resources']
        output, _ = driver.command(['inspect', *(item['container_id'] for item in ids.values())])
        report['container_images'] = {row['Id']: row['Image'] for row in json.loads(output)}
        report['inventory_hash'] = inventory.pop('hash')
        inventory['schema_version'] = 3
        inventory['workload_verification_hash'] = digest(report)
        inventory['shipping_scope'] = report['shipping_scope']
        inventory['passed'] &= report['passed']
        inventory['hash'] = digest(inventory)
        report['passed'] &= inventory['passed']
        atomic_json(root / 'runs/adaptive_v3_multi/capabilities.json', inventory)
        if inventory['passed']:
            path = root / 'configs/resources_sockshop_v3.yaml'
            if path.exists() and yaml.safe_load(path.read_text()) != inventory:
                raise ValueError('v3 registry is immutable; use an explicit revision')
            path.write_text(yaml.safe_dump(inventory, sort_keys=True), encoding='utf-8')
    except Exception as exc:
        report.update(passed=False, error=f'{type(exc).__name__}: {exc}')
    finally:
        try:
            workload.reset()
        except Exception as exc:
            report.update(passed=False, cleanup_error=str(exc))
        workload.close()
    atomic_json(root / 'runs/adaptive_v3_multi/workload-verification.json', report)
    print(json.dumps({k: v for k, v in report.items() if k != 'requests'}, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
