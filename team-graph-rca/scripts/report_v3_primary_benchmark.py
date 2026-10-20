"""Report audited sealed primary comparisons; explicitly defer unfinished robustness."""
import argparse
import json
import math
from pathlib import Path
import yaml
from rca_investigation.comparison_v3 import file_hash
from rca_investigation.dataset import atomic_json
from rca_investigation.train import runtime_hash
from rca_investigation.contracts import digest
from rca_investigation.evaluate_decisions import summarize_sets


def build(destination):
    audit_path = Path('runs/adaptive_v3_multi/primary-benchmark-audit.json')
    audit = json.loads(audit_path.read_text())
    if not audit['passed'] or audit['runtime_hash'] != runtime_hash() or audit.get('audit_scope') != 'sealed_primary_benchmark':
        raise ValueError('passing current-source primary benchmark audit required')
    report = {'runtime_hash': runtime_hash(), 'primary_audit_sha256': file_hash(audit_path), 'full_plan_complete': False, 'robustness_complete': False, 'scopes': {}}
    lines = ['# V3 primary baseline and benchmark', '',
        'Primary comparisons audited. Full-plan completion is NOT claimed.',
        'Multi-cause robustness is deferred and its partial results remain preserved.',
        'This report reuses sealed reserved outcomes; it performs no policy tuning or reserved reruns.', '',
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
        settings = yaml.safe_load(Path(f'configs/investigation_v3_{scope}.yaml').read_text())
        objective = settings['objective']
        # Re-score saved decisions without invoking a policy or sampling new test episodes.
        for name, outcomes in test['outcomes'].items():
            for outcome in outcomes:
                decision = outcome['decision']
                correct = decision['decision_type'] == 'DIAGNOSE' and decision['cause_ids'] == outcome['truth']
                if outcome['correct'] != correct or outcome['covered'] != (decision['decision_type'] != 'DEFER'):
                    raise ValueError(f'{scope}/{name}: stored decision score differs from truth')
                reward = objective['defer'] if decision['decision_type'] == 'DEFER' else objective['correct'] if correct else objective['incorrect']
                expected_return = reward - objective['lambda_cost'] * outcome['credits']
                if not math.isclose(outcome['return_value'], expected_return, abs_tol=1e-12):
                    raise ValueError(f'{scope}/{name}: saved return differs from declared cost objective')
                if not 0 <= outcome['credits'] <= settings['episode']['budget'] or not 0 <= outcome['probes'] <= settings['episode']['max_probes']:
                    raise ValueError(f'{scope}/{name}: saved episode exceeds budget')
            recomputed = summarize_sets(outcomes, tuple(outcomes[0]['probabilities']))
            if digest(recomputed) != digest(test['summaries'][name]):
                raise ValueError(f'{scope}/{name}: stored summary differs from saved outcomes')
        result = {'reserved_report_sha256': file_hash(test_path), 'frozen_manifest_sha256': file_hash(frozen_path),
                  'selected': frozen['selected'], 'strongest_nonlearning': frozen['strongest_nonlearning'],
                  'representatives': frozen['representatives'], 'seed_families': test['seed_families'], 'methods': {}}
        result['saved_outcome_summaries_recomputed'] = True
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
                  f'Robustness status: {"complete" if audit["scopes"][scope]["robustness_complete"] else "INCOMPLETE / deferred"}. Saved groups: {audit["scopes"][scope]["robustness_saved_methods"]}. Raw report: `{(root / "challenge.json").as_posix()}`.', '']
        report['scopes'][scope] = result
    lines += ['## Interpretation for the demo', '',
        'DP was selected on validation in both scopes. This remains the selected overall policy.',
        'The validation-selected multi-cause DQN representative is dqn-11; do not choose another seed from test performance.', '']
    multi = report['scopes']['multi']
    dqn_name = multi['representatives']['dqn']
    dqn = multi['methods'][dqn_name]['summary']
    dp = multi['methods'][multi['selected']]['summary']
    family = multi['seed_families']['dqn/dqn']['metrics']
    single_dp = report['scopes']['single']['methods'][report['scopes']['single']['selected']]['summary']
    lines[2:2] = ['DP retains the best cost-adjusted score. The selected DQN matches its multi-scope diagnosis accuracy and has lower compute latency, but spends more evidence credits.', '',
        '| Reserved test result | Exact set | Mean return | Mean credits | Median decision ms |',
        '|---|---:|---:|---:|---:|',
        f"| Single DP, 100 captures | {single_dp['accuracy']:.1%} | {single_dp['mean_return']:.4f} | {single_dp['mean_credits']:.3f} | {single_dp['decision_median_ms']:.3f} |",
        f"| Multi DP, 110 captures | {dp['accuracy']:.1%} | {dp['mean_return']:.4f} | {dp['mean_credits']:.3f} | {dp['decision_median_ms']:.3f} |",
        f"| Multi {dqn_name}, 110 captures | {dqn['accuracy']:.1%} | {dqn['mean_return']:.4f} | {dqn['mean_credits']:.3f} | {dqn['decision_median_ms']:.3f} |", '',
        'Decision latency excludes the 120-second observation window, telemetry collection, network and LLM narration. Full details and five-seed variability follow.', '']
    lines += [
        f"DQN representative: {dqn['accuracy']:.1%} exact-set accuracy, {dqn['pair_accuracy']:.1%} pair accuracy, "
        f"{dqn['mean_credits']:.3f} mean credits, {dqn['mean_return']:.4f} mean return. "
        f"Decision median/p95: {dqn['decision_median_ms']:.3f}/{dqn['decision_p95_ms']:.3f} ms.", '',
        f"DP: {dp['accuracy']:.1%} exact-set accuracy, {dp['mean_credits']:.3f} credits, "
        f"{dp['mean_return']:.4f} return; decision median/p95 "
        f"{dp['decision_median_ms']:.3f}/{dp['decision_p95_ms']:.3f} ms.", '',
        f"Across five DQN seeds, accuracy mean/sample SD is {family['accuracy']['mean']:.1%}/"
        f"{family['accuracy']['sample_std']:.4f}; pair accuracy mean is {family['pair_accuracy']['mean']:.1%}. "
        'The representative result does not describe every seed.', '',
        'The DQN representative did not pass the predeclared promotion rule against DP. '
        'Its accuracy passes the threshold, but its cost-adjusted return is lower.', '',
        f"DQN minus DP paired mean return: {multi['methods'][dqn_name]['paired_difference']['mean_paired_return_difference']:.5f}; "
        f"95% session-bootstrap interval {multi['methods'][dqn_name]['paired_difference']['session_bootstrap_95']}. "
        'The interval uses ten independent test sessions and 10,000 resamples, seed 11.', '',
        'DQN is much faster per decision but buys more evidence than DP; the cost-adjusted objective favors DP. '
        'Compute latency is measured separately and is not a term in this experiment objective. '
        'The companion JSON retains paired return intervals from the original comparison; no new test search was conducted.', '',
        'These results concern 100 single-scope and 110 multi-scope test captures across ten shared test sessions. '
        'The scopes overlap; they are not 210 independent physical experiments. '
        'Only one fault pair and one lab environment were measured. VM deployment, live inference and repair '
        'require a separate rehearsal. Memory pressure is an intervention, not proof of customer degradation.', '',
        '## Reproduction and audit scope', '',
        'On the original Windows experiment host, from the application directory with preserved local datasets and checkpoints:', '',
        '```powershell',
        r'.\experiments\v3\neural\.venv\Scripts\python.exe scripts/audit_v3_primary_benchmark.py',
        r'.\experiments\v3\neural\.venv\Scripts\python.exe scripts/report_v3_primary_benchmark.py --output docs/v3_primary_benchmark_2026-10-20.md',
        '```', '',
        'The audit verifies the raw cohort, training-only fits, encoder/split provenance, frozen checkpoints, primary report coverage and preserved old artifacts. '
        'The report recomputes all saved outcome summaries, checks diagnosis correctness, budget and return arithmetic, and reads the recorded compute measurements. '
        'Neither command retrains a policy or runs a new reserved test investigation.', '',
        'The original full completion audit and report scripts are unchanged. The original phase controller remains paused with multi-cause robustness unfinished. '
        'The teammate should use the recorded results and the separate GCP handoff; the frozen host audit is not a VM deployment command.', '']
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(lines).rstrip()+'\n', encoding='utf-8')
    atomic_json(destination.with_suffix('.json'), report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('runs/adaptive_v3_multi/primary-benchmark.md'))
    args = parser.parse_args()
    try:
        build(args.output)
        print(json.dumps({'passed': True, 'report': str(args.output)}))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        atomic_json(args.output.with_suffix('.failure.json'), {'passed': False, 'error': str(exc)})
        return 1


if __name__ == '__main__': raise SystemExit(main())
