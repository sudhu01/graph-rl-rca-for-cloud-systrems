from copy import deepcopy
import pytest
from rca_investigation.measurements_v3 import unique_stats
from rca_investigation.metrics.common import covered


def sample(**changes):
    return {'resource_id': 'payment', 'container_id': 'pinned-payment',
            'sample_time': '2026-10-16T11:20:16.852060+00:00',
            'availability': 'OK', 'cpu_percent': 0., 'memory_bytes': 7836008,
            **changes}


def test_identical_stream_repeats_are_collapsed_without_mutating_raw():
    row = sample()
    raw = {'stats': [row, deepcopy(row)], 'requests': [], 'other': {'unchanged': True}}
    saved = deepcopy(raw)
    projected = unique_stats(raw)
    assert raw == saved and len(raw['stats']) == 2
    assert projected['stats'] == [row]
    assert projected['requests'] is raw['requests']
    assert projected['other'] is raw['other']
    assert unique_stats(projected) == projected


@pytest.mark.parametrize('changes', [
    {'cpu_percent': 1.}, {'memory_bytes': 10}, {'availability': 'NO_DATA'},
    {'sample_time': '2026-10-16T11:20:16.852060Z'},
])
def test_conflicting_same_source_instant_remains_an_error(changes):
    with pytest.raises(ValueError, match='conflicting'):
        unique_stats({'stats': [sample(), sample(**changes)]})


@pytest.mark.parametrize('changes', [
    {'resource_id': 'carts'}, {'container_id': 'another-container'},
    {'sample_time': '2026-10-16T11:20:17.852060+00:00'},
])
def test_distinct_sources_or_instants_are_preserved(changes):
    rows = [sample(), sample(**changes)]
    assert unique_stats({'stats': rows})['stats'] == rows


def test_projection_does_not_hide_out_of_window_samples_or_inflate_coverage():
    row = sample()
    projected = unique_stats({'stats': [row]*100})['stats']
    assert covered(projected, '2026-10-16T11:20:00Z', '2026-10-16T11:22:00Z') == (2/120, False)
    with pytest.raises(ValueError, match='out-of-window'):
        covered(projected, '2026-10-16T11:21:00Z', '2026-10-16T11:23:00Z')


def test_legacy_coverage_still_rejects_duplicate_input():
    with pytest.raises(ValueError, match='duplicate'):
        covered([sample(), sample()], '2026-10-16T11:20:00Z', '2026-10-16T11:22:00Z')


def test_unused_conflicting_stream_is_preserved_without_gating_other_tools():
    unused = [sample(resource_id='shipping'), sample(resource_id='shipping', cpu_percent=1.)]
    raw = {'stats': [sample(), sample(), *unused]}
    projected = unique_stats(raw, ('payment', 'carts'))
    assert projected['stats'] == [sample(), *unused]
    assert raw['stats'] == [sample(), sample(), *unused]


def test_selected_stream_conflict_is_still_rejected_with_explicit_scope():
    with pytest.raises(ValueError, match='conflicting'):
        unique_stats({'stats': [sample(), sample(cpu_percent=1.)]}, ('payment', 'carts'))
