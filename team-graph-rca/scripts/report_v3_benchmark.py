"""Build a readable report from completed sealed comparisons without rerunning them."""
import argparse
import json
from pathlib import Path
from rca_investigation.comparison_v3 import file_hash
from rca_investigation.dataset import atomic_json
from rca_investigation.train import runtime_hash


def build(destination):
    audit_path = Path('runs/adaptive_v3_multi/completion-audit.json')
    audit = json.loads(audit_path.read_text())
    if not audit['passed'] or audit['runtime_hash'] != runtime_hash():
        raise ValueError('passing current-source completion audit required')
    report = {'runtime_hash': runtime_hash(), 'completion_audit_sha256': file_hash(audit_path), 'scopes': {}}
    lines = ['# V3 benchmark', '',
        'One fresh cohort of 440 physical incidents, in 40 independent capture sessions.',
        'Twenty sessions were reserved for training, ten for validation and ten for test.',
        'The single-cause scope excludes the 40 declared pair incidents. The scopes share physical incidents.', '',
        'Shipping measures service availability. It does not establish shipment fulfilment.',
        'The only supported pair is stopped catalogue-db with payment CPU contention.',
        'No unseen fault combination or continuously running live-agent result is claimed.', '']
    for scope in ('single', 'multi'):
        root = Path(f'runs/adaptive_v3_{scope}')
        test_path, frozen_path = root/'compare-test.json', root/'final.json'
        test, frozen = (json.loads(p.read_text()) for p in (test_path, frozen_path))
        if not test['passed'] or test['frozen_hash'] != frozen['hash']:
            raise ValueError('completed sealed comparison required')
        result = {'reserved_report_sha256': file_hash(test_path), 'frozen_manifest_sha256': file_hash(frozen_path),
                  'selected': frozen['selected'], 'strongest_nonlearning': frozen['strongest_nonlearning'],
                  'representatives': frozen['representatives'], 'seed_families': test['seed_families'], 'methods': {}}
        lines += [f'## {scope.capitalize()} scope', '',
            f"Validation selected `{frozen['selected']}`. The strongest nonlearning baseline was `{frozen['strongest_nonlearning']}`.", '',
            '| Method | Exact set | Pair | Healthy | Return | Credits | Probes | Median ms | p95 ms | Promotion |',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|---|']
        fmt = lambda v: '-' if v is None else f'{v:.3f}'
        for name, summary in test['summaries'].items():
            definition = frozen['definitions'][name]
            value = {'definition': definition, 'summary': summary, 'promotion': test['promotion'].get(name),
                     'paired_difference': test['paired_vs_strongest_nonlearning'].get(name)}
            if 'method' in definition:
                train = root/'training'/definition['method']/str(definition['seed'])
                if definition['kind'] == 'dqn':
                    import torch
                    checkpoint = torch.load(train/'latest.pt', map_location='cpu', weights_only=False)
                else: checkpoint = json.loads((train/'latest.json').read_text())
                value['training_resources'] = checkpoint['resources']
            result['methods'][name] = value
            fields = [summary[k] for k in ('accuracy', 'pair_accuracy', 'healthy_specificity', 'mean_return',
                'mean_credits', 'mean_probes', 'decision_median_ms', 'decision_p95_ms')]
            promotion = test['promotion'].get(name, {}).get('passed')
            lines.append('| ' + name + ' | ' + ' | '.join(fmt(v) for v in fields) + ' | ' +
                         ('passed' if promotion else 'not passed' if promotion is False else 'baseline') + ' |')
        lines += ['', 'Training resource figures use active wall time and whole-process peak resident memory, including validation.', '',
            '| Learner | Active seconds | Peak MiB |', '|---|---:|---:|']
        for name, value in result['methods'].items():
            if 'training_resources' in value:
                resources = value['training_resources']
                lines.append(f"| {name} | {resources['active_seconds']:.2f} | {resources['process_peak_resident_bytes']/1024**2:.2f} |")
        lines += ['', '| Family | Seeds | Mean return | Return sample SD | Mean accuracy | Accuracy sample SD |',
                  '|---|---:|---:|---:|---:|---:|']
        for family, value in test['seed_families'].items():
            metrics = value['metrics']
            lines.append(f"| {family} | {value['seed_count']} | {metrics['mean_return']['mean']:.3f} | {metrics['mean_return']['sample_std']:.3f} | {metrics['accuracy']['mean']:.3f} | {metrics['accuracy']['sample_std']:.3f} |")
        lines += ['', f'Complete decision traces, per-root metrics, calibration and paired session intervals are in `{test_path.as_posix()}`.',
                  f'Synthetic outages, changed public prices and fixed-prior mixture results are in `{(root / "challenge.json").as_posix()}`.', '']
        report['scopes'][scope] = result
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    atomic_json(destination.with_suffix('.json'), report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('runs/adaptive_v3_multi/benchmark.md'))
    args = parser.parse_args()
    try:
        build(args.output)
        print(json.dumps({'passed': True, 'report': str(args.output)}))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        atomic_json(args.output.with_suffix('.failure.json'), {'passed': False, 'error': str(exc)})
        return 1


if __name__ == '__main__': raise SystemExit(main())
