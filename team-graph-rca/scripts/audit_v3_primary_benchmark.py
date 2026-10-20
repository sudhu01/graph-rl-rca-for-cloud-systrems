"""Audit sealed PRIMARY benchmarks with robustness explicitly reported separately.

This separate audit does not satisfy audit_v3_completion.py or mark the original
phase controller complete. It preserves every primary-data/model/checkpoint check.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from rca_investigation.contracts import digest
from rca_investigation.dataset import atomic_json, read_split, load_public_bundle, load_private_label
from rca_investigation.capture_store import read_raw
from rca_investigation.raw_dataset import load_raw_split
from rca_investigation.config import load_config
from rca_investigation.catalogue import build_catalogue
from rca_investigation.topology import sockshop_topology
from rca_investigation.experiment import load_model, label_name
from rca_investigation.belief_v3 import fit_set_model
from rca_investigation.encoding_v3 import EncoderV3
from rca_investigation.comparison_v3 import load_frozen, policy_from_definition, file_hash
from rca_investigation.training_v3 import require_diagnostic_gate
from rca_investigation.train import runtime_hash


def audit_old(root):
    index = json.loads((root / 'experiments/v3/old-artifact-index.json').read_text())
    declaration = json.loads((root / 'experiments/v3/experiment-declaration-final.json').read_text())
    if digest(index) != declaration['provenance']['old_artifact_index_hash']:
        raise ValueError('preserved old artifact index changed')
    failures = []
    for position, (name, expected) in enumerate(index.items(), 1):
        path = root / name
        if not path.is_file() or file_hash(path) != expected: failures.append(name)
        if position % 10000 == 0:
            print(f'Preserved artifact checks: {position}/{len(index)}', flush=True)
    return {'passed': not failures, 'files_checked': len(index), 'changed_or_missing': failures}


def audit_scope(scope, raw_manifest):
    config = load_config(f'configs/investigation_v3_{scope}.yaml', sockshop_topology())
    paths = config.values['paths']
    specs = build_catalogue(config, sockshop_topology())
    model_manifest, training = read_split(paths['dataset'], 'train')
    encoder = EncoderV3.load(paths['encoder'])
    if set(encoder.values['training_incidents']) != {p.name for p in training} or encoder.values['split_hash'] != raw_manifest['hash']:
        raise ValueError('encoder training IDs or raw split changed')
    model = load_model(paths['model'], config, specs, model_manifest['hash'])
    records = []
    for path in training:
        public, _, packets = load_public_bundle(path, specs)
        records.append({'split': 'train', 'incident_id': public.incident_id,
            'label': label_name(load_private_label(path)), 'packets': {p.action_id: p for p in packets}})
    recomputed = fit_set_model(records, tuple(tuple(v) for v in config.values['diagnoses']), specs,
        config.values['model']['smoothing'], config.values['task_id'])
    if recomputed.hash != model.hash: raise ValueError('model differs from training-only recomputation')
    require_diagnostic_gate(config, model, model_manifest['hash'])
    ids = set()
    for role in ('train', 'validation', 'test'):
        manifest, rows = read_split(paths['dataset'], role)
        for path in rows:
            receipt = json.loads((path / 'capture_receipt.json').read_text())
            private = load_private_label(path)
            if path.name in ids or receipt['role'] != role or raw_manifest['assignments'][receipt['capture_session']] != role:
                raise ValueError('derived role/session overlap')
            if receipt['raw_hash'] != raw_manifest['bundle_hashes'][path.name] or not receipt['recovery_confirmed']:
                raise ValueError('derived raw checksum or recovery changed')
            if scope == 'single' and len(private.cause_ids) > 1: raise ValueError('pair leaked into singleton scope')
            ids.add(path.name)
    if len(ids) != (400 if scope == 'single' else 440): raise ValueError('derived cohort count differs')
    frozen = load_frozen(Path(paths['runs']) / 'final.json', paths['dataset'], config, model)
    for definition in frozen['definitions'].values(): policy_from_definition(definition, model, specs, config)
    for method in ('expected-sarsa', 'two-step-sarsa', *(('dqn',) if scope == 'multi' else ())):
        for seed in config.values['training']['seeds']:
            base = Path(paths['runs']) / 'training' / method / str(seed)
            if method == 'dqn':
                import torch
                checkpoint = torch.load(base / 'latest.pt', map_location='cpu', weights_only=False)
                episode, identity = checkpoint['episodes'], checkpoint['identity']
                sampled = checkpoint['incident_counts']
                resources = checkpoint['resources']
            else:
                checkpoint = json.loads((base / 'latest.json').read_text())
                episode, identity = checkpoint['episode'], checkpoint['identity']
                sampled = checkpoint['training_incident_counts']
                resources = checkpoint['resources']
            if episode != 10000 or identity['runtime_hash'] != runtime_hash() or set(sampled) - {p.name for p in training}:
                raise ValueError('incomplete learner or non-training sampler incident')
            if sum(sampled.values()) != episode or resources['active_seconds'] <= 0 or resources['process_peak_resident_bytes'] <= 0:
                raise ValueError('training accounting missing')
    primary = json.loads((Path(paths['runs']) / 'compare-test.json').read_text())
    robustness = json.loads((Path(paths['runs']) / 'challenge.json').read_text())
    if not primary['passed'] or primary['frozen_hash'] != frozen['hash'] or robustness['identity']['frozen_hash'] != frozen['hash']:
        raise ValueError('missing completed frozen reports')
    if set(primary['summaries']) != set(frozen['definitions']): raise ValueError('primary methods omitted')
    expected_test = set(model_manifest['splits']['test'])
    for outcomes in primary['outcomes'].values():
        if len(outcomes) != len(expected_test) or {o['incident_id'] for o in outcomes} != expected_test:
            raise ValueError('reserved report incident coverage changed')
    return {'passed': True, 'incidents': len(ids), 'model_hash': model.hash,
        'encoder_hash': encoder.hash, 'frozen_hash': frozen['hash'], 'methods': len(frozen['definitions']),
        'source_manifest': model_manifest['hash'], 'robustness_complete': robustness['passed'],
        'robustness_sha256': file_hash(Path(paths['runs']) / 'challenge.json'),
        'robustness_saved_methods': {k: len(v) for k, v in robustness['reports'].items()}}


def audit():
    snapshot = json.loads(Path('experiments/v3/final-runtime-source.json').read_text())
    claimed = snapshot.pop('hash')
    if digest(snapshot) != claimed or snapshot['runtime_hash'] != runtime_hash():
        raise ValueError('final package source changed')
    pilots = json.loads(Path('runs/adaptive_v3_multi/capture_pilot/schedule.json').read_text())
    if not pilots['complete'] or len(pilots['accepted']) != 30: raise ValueError('mechanics gate incomplete')
    for identifier in pilots['accepted'].values():
        row = json.loads((Path('runs/adaptive_v3_multi/capture_pilot/accepted') / (identifier + '.json')).read_text())
        if not row['recovery_confirmed'] or not row['effect_confirmed'] or row['hash'] != digest({k:v for k,v in row.items() if k != 'hash'}):
            raise ValueError('pilot receipt changed')
    state = json.loads(Path('runs/adaptive_v3_multi/capture/schedule.json').read_text())
    if not state['complete'] or len(state['accepted']) != 440: raise ValueError('primary capture incomplete')
    raw_manifest = None
    sessions, events, incidents = {}, set(), set()
    for role in ('train', 'validation', 'test'):
        raw_manifest, rows = load_raw_split('datasets/raw_v3', role)
        for identifier, payloads in rows:
            receipt = payloads['capture_receipt.json']
            if receipt['status'] != 'ACCEPTED' or not receipt['recovery_confirmed'] or not receipt['effect_confirmed'] or receipt['physical_episode'] in events:
                raise ValueError('invalid physical recovery or independence')
            if any(not v['passed'] for v in receipt['verification'].values()): raise ValueError('component effect not verified')
            session = receipt['capture_session']
            if sessions.setdefault(session, role) != role: raise ValueError('session crosses splits')
            incidents.add(identifier)
            events.add(receipt['physical_episode'])
    if len(incidents) != 440 or Counter(sessions.values()) != {'train':20,'validation':10,'test':10}:
        raise ValueError('physical cohort counts differ')
    old = audit_old(Path.cwd())
    print('Raw cohort and preserved artifacts checked; verifying both fitted scopes and checkpoints.', flush=True)
    scopes = {scope: audit_scope(scope, raw_manifest) for scope in ('single', 'multi')}
    joint = json.loads(Path('experiments/v3/comparisons-sealed.json').read_text())
    if any(joint[s] != scopes[s]['frozen_hash'] for s in scopes): raise ValueError('joint sealed scopes changed')
    controllers = [str(p) for p in (Path('runs/adaptive_v2/lab/capture.lock'), Path('runs/adaptive_v2/lab/blocked-lab.json')) if p.exists()]
    return {'passed': old['passed'] and not controllers, 'old_artifacts': old, 'scopes': scopes,
        'physical_incidents': len(incidents), 'sessions': len(sessions), 'unresolved_lab_ownership': controllers,
        'runtime_hash': runtime_hash(), 'reserved_reports_recomputed': False,
        'audit_scope': 'sealed_primary_benchmark',
        'full_plan_complete': False,
        'limitations': ['Multi-cause robustness deferred by user for live demo preparation.',
                        'No continuous live-policy or automatic repair validation is claimed.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('runs/adaptive_v3_multi/primary-benchmark-audit.json'))
    parser.add_argument('--old-artifacts-only', action='store_true')
    args = parser.parse_args()
    try: report = audit_old(Path.cwd()) if args.old_artifacts_only else audit()
    except (ValueError, OSError, KeyError, RuntimeError) as exc:
        report = {'passed': False, 'error': str(exc), 'error_type': type(exc).__name__}
    atomic_json(args.output, report)
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
