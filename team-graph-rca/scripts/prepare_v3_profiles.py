"""Generate new profiles; never modify the old configurations or fitted artifacts."""
from copy import deepcopy
from pathlib import Path
import yaml
from rca_investigation.contracts import canonical
from rca_investigation.contracts_v2 import VOCABULARIES
from rca_investigation.operations_v3 import OperationToolV3, REQUEST_CODES, OPERATIONS
from rca_investigation.diagnosis_sets import PROFILES


def main():
    root = Path.cwd()
    base = yaml.safe_load((root / 'configs/investigation_v2c_memory_separation_r1.yaml').read_text())
    for suffix, task in [('single', 'sockshop_single_v3'), ('multi', 'sockshop_multicause_v3')]:
        value = deepcopy(base)
        value.update(schema_version=3, task_id=task, diagnoses=[list(v) for v in PROFILES[task]])
        value['resources'] += ['orders-db', 'user', 'shipping']
        value['model']['prior'] = 'balanced_hypotheses'
        template = deepcopy(value['actions'][0])
        for resource in ('orders-db', 'user', 'shipping'):
            action = deepcopy(template)
            action.update(action_id=f'status/{resource}/v2', resource_id=resource)
            value['actions'].append(action)
        for operation, resource in OPERATIONS.items():
            for family in ('request_errors', 'latency'):
                value['actions'].append(OperationToolV3(f'{family}/{operation}/{resource}/v3', resource, family, 3,
                    canonical({'operation': operation, 'window_seconds': 120, 'min_samples': 20}), 2,
                    (f'{family}/{operation}',), REQUEST_CODES if family == 'request_errors' else VOCABULARIES['latency'],
                    value['encoding_hash']).to_dict())
        value['actions'].sort(key=lambda a: a['action_id'])
        value['paths'] = {'dataset': f'datasets/adaptive_v3_{suffix}', 'raw_dataset': 'datasets/raw_v3',
                          'encoder': f'experiments/v3/{suffix}/encoder.json', 'model': f'runs/adaptive_v3_{suffix}/model.json',
                          'runs': f'runs/adaptive_v3_{suffix}', 'resource_registry': 'configs/resources_sockshop_v3.yaml'}
        path = root / f'configs/investigation_v3_{suffix}.yaml'
        if path.exists():
            raise ValueError('profile already exists')
        path.write_text(yaml.safe_dump(value, sort_keys=False), encoding='utf-8')


if __name__ == '__main__':
    main()
