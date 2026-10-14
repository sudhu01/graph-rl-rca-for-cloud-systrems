import json
import pytest
from rca_investigation import comparison_v3
from rca_investigation.contracts import digest


def manifest(path, task):
    value = {'schema_version': 3, 'task_id': task, 'runtime_hash': 'source'}
    value['hash'] = digest(value)
    path.write_text(json.dumps(value))
    return value


def test_joint_seal_requires_both_distinct_untampered_scopes(tmp_path, monkeypatch):
    monkeypatch.setattr(comparison_v3, 'runtime_hash', lambda: 'source')
    single, multi, seal = (tmp_path / name for name in ('single.json', 'multi.json', 'seal.json'))
    first = manifest(single, 'sockshop_single_v3')
    second = manifest(multi, 'sockshop_multicause_v3')
    result = comparison_v3.seal_both_comparisons(single, multi, seal)
    assert result['single'] == first['hash'] and result['multi'] == second['hash']
    assert comparison_v3.seal_both_comparisons(single, multi, seal) == result
    with pytest.raises(ValueError, match='distinct'): comparison_v3.seal_both_comparisons(multi, single, seal)
    with pytest.raises(ValueError, match='distinct'): comparison_v3.seal_both_comparisons(single, single, seal)
    second['runtime_hash'] = 'new-source'
    multi.write_text(json.dumps(second))
    with pytest.raises(ValueError, match='valid'): comparison_v3.seal_both_comparisons(single, multi, seal)
