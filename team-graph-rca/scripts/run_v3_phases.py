"""Resumable phase execution with one controller and explicit failure receipts."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone
from rca_investigation.contracts import digest
from rca_investigation.dataset import atomic_json
from rca_investigation.train import runtime_hash
from rca_investigation.provenance import freeze_runtime_source
from rca_investigation.comparison_v3 import file_hash


ORDER = ('pilots', 'capture', 'fit', 'train', 'compare', 'audit')


def stages():
    core = str(Path('.venv/Scripts/python.exe').resolve())
    neural = str(Path('experiments/v3/neural/.venv/Scripts/python.exe').resolve())
    cli = [neural, '-m', 'rca_investigation.cli']
    result = [('pilots', 'pilots', [core, 'scripts/run_v3_pilots.py', '--declare-software-revision']),
              ('freeze-source', 'capture', None),
              ('capture', 'capture', [core, '-m', 'rca_investigation.cli', 'capture-raw', '--config', 'configs/investigation_v3_multi.yaml', '--schedule', 'configs/capture_v3_evaluation.yaml']),
              ('split-raw', 'fit', cli + ['split-raw', '--dataset', 'datasets/raw_v3', '--schedule-state', 'runs/adaptive_v3_multi/capture/schedule.json'])]
    for scope in ('single', 'multi'):
        args = ['--config', f'configs/investigation_v3_{scope}.yaml']
        for name, extra in [('fit-encoder', ['--dataset', 'datasets/raw_v3']), ('encode-dataset', []), ('fit-model', []), ('full-evidence-reference', ['--split', 'validation'])]:
            result.append((f'{scope}-{name}', 'fit', cli + [name] + args + extra))
        for method in ('expected-sarsa', 'two-step-sarsa', *(('dqn',) if scope == 'multi' else ())):
            for seed in (11, 22, 33, 44, 55):
                result.append((f'{scope}-{method}-{seed}', 'train', cli + ['train'] + args + ['--policy', method, '--seeds', str(seed)]))
        result.append((f'{scope}-validation', 'compare', cli + ['compare'] + args + ['--split', 'validation']))
    # Never open either reserved partition until both validation manifests exist.
    result.append(('joint-seal', 'compare', None))
    for scope in ('single', 'multi'):
        args = ['--config', f'configs/investigation_v3_{scope}.yaml']
        result.append((f'{scope}-test', 'compare', cli + ['compare'] + args + ['--split', 'test']))
        result.append((f'{scope}-robustness', 'compare', cli + ['challenge'] + args))
    result.append(('audit', 'audit', [neural, 'scripts/audit_v3_completion.py']))
    result.append(('benchmark-report', 'audit', [neural, 'scripts/report_v3_benchmark.py']))
    # Complete data gates for both scopes before starting any training.
    return sorted(result, key=lambda row: ORDER.index(row[1]))


def already_done(name):
    if name == 'pilots':
        path = Path('runs/adaptive_v3_multi/capture_pilot/schedule.json')
        return path.exists() and json.loads(path.read_text()).get('complete', False)
    if name == 'capture':
        path = Path('runs/adaptive_v3_multi/capture/schedule.json')
        return path.exists() and json.loads(path.read_text()).get('complete', False)
    if name == 'split-raw': return Path('datasets/raw_v3/splits.json').exists()
    if name.startswith(('single-', 'multi-')):
        scope, kind = name.split('-', 1)
        base = Path(f'runs/adaptive_v3_{scope}')
        target = {'fit-encoder': Path(f'experiments/v3/{scope}/encoder.json'),
                  'encode-dataset': Path(f'datasets/adaptive_v3_{scope}/splits.json'),
                  'fit-model': base / 'model.json', 'validation': base / 'final.json',
                  'test': base / 'compare-test.json', 'robustness': base / 'challenge.json'}.get(kind)
        if target is not None and target.exists():
            return kind not in ('test', 'robustness') or json.loads(target.read_text()).get('passed', False)
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--through', choices=ORDER, default='audit')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    commands = [row for row in stages() if ORDER.index(row[1]) <= ORDER.index(args.through)]
    if args.dry_run:
        print(json.dumps({'stages': commands, 'physical_evaluation_incidents': 440, 'reuses_reserved_reports': True}, indent=2))
        return 0
    if subprocess.check_output(['git', '-C', '..', 'branch', '--show-current'], text=True).strip() != 'dqn':
        raise ValueError('run the authorized implementation in Project1/dqn')
    root = Path('runs/adaptive_v3_multi/phase-controller')
    root.mkdir(parents=True, exist_ok=True)
    lock = root / 'owner.json'
    descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    with os.fdopen(descriptor, 'w') as stream: json.dump({'pid': os.getpid()}, stream)
    identity = {'runtime_hash': runtime_hash(), 'controller_sha256': file_hash(__file__),
        'lock_sha256': file_hash('uv.lock'), 'neural_lock_sha256': file_hash('experiments/v3/neural/uv.lock'),
        'configs': {scope: file_hash(f'configs/investigation_v3_{scope}.yaml') for scope in ('single', 'multi')}}
    state_path = root / 'state.json'
    state = {'identity': identity, 'completed': {}, 'failed': None}
    try:
        if state_path.exists():
            state = json.loads(state_path.read_text())
            if state['identity'] != identity: raise ValueError('phase controller source/settings changed')
        for name, phase, command in commands:
            if name in state['completed']: continue
            if runtime_hash() != identity['runtime_hash']: raise ValueError('runtime edited during phase execution')
            print(json.dumps({'stage': name, 'state': 'starting'}), flush=True)
            if name == 'freeze-source':
                proof = json.loads(Path('runs/adaptive_v3_multi/software-validation.json').read_text())
                if not proof['passed'] or proof['runtime_hash'] != runtime_hash():
                    raise ValueError('passing current-source regression proof required before physical evaluation')
                if any(file_hash(p) != expected for p, expected in proof['scripts'].items()):
                    raise ValueError('verified phase/audit/validation scripts changed')
                freeze_runtime_source('experiments/v3/final-runtime-source.json')
            elif name == 'joint-seal':
                from rca_investigation.comparison_v3 import seal_both_comparisons
                seal_both_comparisons('runs/adaptive_v3_single/final.json', 'runs/adaptive_v3_multi/final.json', 'experiments/v3/comparisons-sealed.json')
            elif not already_done(name):
                # An interrupted learner must opt into exact checkpoint continuation.
                if phase == 'train':
                    scope, rest = name.split('-', 1)
                    method, seed = rest.rsplit('-', 1)
                    checkpoint = Path(f'runs/adaptive_v3_{scope}/training/{method}/{seed}') / ('latest.pt' if method == 'dqn' else 'latest.json')
                    if checkpoint.exists(): command = [*command, '--resume']
                with (root / (name + '.log')).open('a', encoding='utf-8') as output:
                    value = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, shell=False)
                if value.returncode: raise RuntimeError(f'{name} failed with exit {value.returncode}; inspect its log')
            if name.endswith('full-evidence-reference'):
                scope = name.split('-', 1)[0]
                gate = json.loads(Path(f'runs/adaptive_v3_{scope}/full-evidence-reference.json').read_text())
                if not gate['training_promotion_passed']: raise ValueError(f'{scope} diagnostic gate failed; no training permitted')
            if name == 'capture' and not already_done(name): raise RuntimeError('primary collection stopped before completing the cohort')
            state['completed'][name] = {'phase': phase, 'timestamp': datetime.now(timezone.utc).isoformat()}
            state['failed'] = None
            atomic_json(state_path, state)
            print(json.dumps({'stage': name, 'state': 'complete'}), flush=True)
        return 0
    except BaseException as exc:
        state['failed'] = {'error': str(exc), 'type': type(exc).__name__}
        atomic_json(state_path, state)
        raise
    finally:
        lock.unlink()


if __name__ == '__main__': raise SystemExit(main())
