import json
import pytest
from rca_investigation import comparison_v3
from rca_investigation.contracts import digest


def manifest(path, task):
    value = {'schema_version': 3, 'task_id': task, 'runtime_hash': 'source', 'robustness_sha256': 'matrix'}
    value['hash'] = digest(value)
    path.write_text(json.dumps(value))
    return value


def test_joint_seal_requires_both_distinct_untampered_scopes(tmp_path, monkeypatch):
    monkeypatch.setattr(comparison_v3, 'runtime_hash', lambda: 'source')
    monkeypatch.setattr(comparison_v3, 'file_hash', lambda path: 'matrix')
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


def test_family_spread_keeps_hybrid_and_tabular_seeds_separate():
    definitions = {'one': {'method': 'expected-sarsa', 'kind': 'tabular', 'seed': 11},
                   'two': {'method': 'expected-sarsa', 'kind': 'tabular', 'seed': 22},
                   'hybrid': {'method': 'expected-sarsa', 'kind': 'hybrid', 'seed': 11},
                   'baseline': {'kind': 'rule'}}
    summaries = {name: {'accuracy': value, 'pair_accuracy': None} for name, value in [('one', .8), ('two', 1.), ('hybrid', .7)]}
    result = comparison_v3.seed_families(definitions, summaries)
    assert result['expected-sarsa/tabular']['seeds'] == [11, 22]
    assert result['expected-sarsa/tabular']['metrics']['accuracy']['mean'] == pytest.approx(.9)
    assert result['expected-sarsa/tabular']['metrics']['accuracy']['sample_std'] == pytest.approx(2**.5 * .1)
    assert result['expected-sarsa/hybrid']['seed_count'] == 1
    assert 'pair_accuracy' not in result['expected-sarsa/hybrid']['metrics']
