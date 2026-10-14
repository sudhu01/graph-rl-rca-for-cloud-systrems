import importlib.util
from pathlib import Path


def script(name):
    spec = importlib.util.spec_from_file_location(name, Path('scripts') / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stage_order_never_opens_test_before_both_validation_seals():
    rows = script('run_v3_phases').stages()
    names = [r[0] for r in rows]
    assert len(names) == len(set(names))
    assert names.index('single-full-evidence-reference') < names.index('multi-dqn-11')
    assert names.index('multi-full-evidence-reference') < names.index('single-expected-sarsa-11')
    assert names.index('single-validation') < names.index('joint-seal') < names.index('single-test')
    assert names.index('multi-validation') < names.index('joint-seal') < names.index('multi-test')
    assert names.index('single-test') < names.index('single-robustness')
    assert names.index('multi-test') < names.index('multi-robustness')
    assert len([r for r in rows if r[1] == 'train']) == 25


def test_audit_reports_old_artifact_modification_without_rewriting(tmp_path):
    import json
    from rca_investigation.contracts import digest
    from rca_investigation.comparison_v3 import file_hash
    audit = script('audit_v3_completion')
    root = tmp_path / 'experiments/v3'
    root.mkdir(parents=True)
    artifact = tmp_path / 'old-report.json'
    artifact.write_text('{"accuracy":0.5}')
    index = {'old-report.json': file_hash(artifact)}
    (root / 'old-artifact-index.json').write_text(json.dumps(index))
    (root / 'experiment-declaration-final.json').write_text(json.dumps({'provenance': {'old_artifact_index_hash': digest(index)}}))
    assert audit.audit_old(tmp_path)['passed']
    artifact.write_text('{"accuracy":1.0}')
    assert audit.audit_old(tmp_path)['changed_or_missing'] == ['old-report.json']
    assert artifact.read_text() == '{"accuracy":1.0}'
