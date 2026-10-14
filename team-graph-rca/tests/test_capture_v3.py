from datetime import datetime, timedelta, timezone
import pytest
from rca_investigation.capture_v3 import verify_common_overlap, verify_components


def test_common_overlap_excludes_expired_or_late_helper():
    window = {'window_start': '2026-10-14T10:00:30Z', 'window_end': '2026-10-14T10:02:30Z'}
    components = {'resource/payment': {'status': 'ACTIVE', 'mechanism': 'cpu_contention',
                                      'injected_at': '2026-10-14T10:00:00Z', 'expires_at': '2026-10-14T10:03:30Z'}}
    assert verify_common_overlap(components, window)
    for changed in ({'expires_at': window['window_end']}, {'injected_at': window['window_end']}, {'status': 'INTENT'}):
        with pytest.raises(ValueError):
            verify_common_overlap({'resource/payment': {**components['resource/payment'], **changed}}, window)


def test_stop_requires_sustained_state_coverage():
    start = datetime(2026, 10, 14, 10, tzinfo=timezone.utc)
    window = {'window_start': start.isoformat(), 'window_end': (start + timedelta(seconds=120)).isoformat()}
    components = {'resource/catalogue-db': {'status': 'ACTIVE', 'resource_id': 'catalogue-db', 'mechanism': 'container_stopped',
                                           'injected_at': (start - timedelta(seconds=30)).isoformat()}}
    history = [{'sample_time': (start + timedelta(seconds=i)).isoformat(), 'states': {'catalogue-db': 'exited'}} for i in range(0, 120, 2)]
    assert verify_components(components, window, {'status_history': history}, {})['resource/catalogue-db']['passed']
    for faulty in (history[:10], history[:-1] + [{**history[-1], 'states': {'catalogue-db': 'running'}}]):
        with pytest.raises(RuntimeError): verify_components(components, window, {'status_history': faulty}, {})
