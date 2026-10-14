from collections import Counter
from copy import deepcopy
import pytest
from rca_investigation.schedule_v3 import evaluation_schedule, validate_schedule, SCENARIOS
from rca_investigation.capture_store import write_raw, read_raw
from rca_investigation.contracts_v3 import IncidentPrivateV3


def test_primary_schedule_counts_and_fixed_roles():
    schedule = evaluation_schedule()
    assert validate_schedule(schedule)
    assert Counter(s['role'] for s in schedule['sessions']) == {'train': 20, 'validation': 10, 'test': 10}
    assert sum(len(s['scenarios']) for s in schedule['sessions']) == 440
    assert all(set(s['scenarios']) == set(SCENARIOS) for s in schedule['sessions'])
    with pytest.raises(ValueError): validate_schedule(evaluation_schedule(22))
    changed = deepcopy(schedule)
    changed['sessions'][0]['role'] = 'test'
    with pytest.raises(ValueError): validate_schedule(changed)


def test_v3_raw_private_boundary_and_round_trip(tmp_path):
    private = IncidentPrivateV3(3, 'opaque', 'sockshop_multicause_v3', (), (), '{}', '{}', '{}')
    public = {'schema_version': 3, 'incident_id': 'opaque', 'task_id': private.task_id,
              'window_start': '2026-10-14T10:00:00Z', 'window_end': '2026-10-14T10:02:00Z'}
    receipt = {'status': 'ACCEPTED', 'recovery_confirmed': True}
    path = write_raw(tmp_path, 'opaque', public, {'stats': []}, private, receipt)
    payloads, _ = read_raw(path)
    assert set(payloads) == {'public.json', 'measurements.json'}
    for key in ('cause_ids', 'mechanisms', 'fault_count', 'stratum'):
        with pytest.raises(ValueError):
            write_raw(tmp_path / key, 'opaque', public, {'nested': {key: 'private'}}, private, receipt)
