from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import pytest
from rca_investigation.contracts import canonical, digest
from rca_investigation.contracts_v3 import IncidentPrivateV3, IncidentPublicV3, ObjectiveV3
from rca_investigation.capture_store import write_raw, read_raw
from rca_investigation.dataset import atomic_json
from rca_investigation.encoding_v3 import fit_encoder, EncoderV3, separation, RawEvidenceBackendV3
from rca_investigation.operations_v3 import OperationToolV3, REQUEST_CODES
from rca_investigation.catalogue import catalogue_hash
from rca_investigation.topology import sockshop_topology


def dataset(root):
    start = datetime(2026, 10, 14, 10, tzinfo=timezone.utc)
    end = start + timedelta(seconds=120)
    ids, hashes = [], {}
    registry = {r: {'container_id': c*64, 'cpu_quota_cores': .25, 'memory_limit_bytes': 1000000}
                for r, c in [('payment', 'a'), ('carts', 'b')]}
    conditions = [('healthy', ()), ('cpu', (('resource/payment', 'cpu_contention'),)),
                  ('memory', (('resource/carts', 'memory_pressure'),)),
                  ('latency', (('edge/orders/payment', 'dependency_latency'),))]
    for session in range(5):
        for condition, mechanisms in conditions:
            identifier = f'opaque-{session}-{condition}'
            private = IncidentPrivateV3(3, identifier, 'sockshop_multicause_v3', tuple(c for c, _ in mechanisms), mechanisms,
                canonical({c: {'cause_id': c, 'mechanism': m, 'resource_id': c.split('/')[1]} for c, m in mechanisms}), '{}', '{}')
            stats = []
            for i in range(0, 120, 2):
                for resource, item in registry.items():
                    stats.append({'resource_id': resource, **item, 'quota_cores': .25, 'availability': 'OK',
                        'sample_time': (start + timedelta(seconds=i)).isoformat(), 'units': 'docker_cpu_percent',
                        'cpu_percent': 25. if condition == 'cpu' and resource == 'payment' else 2.5,
                        'memory_bytes': 830000 if condition == 'memory' and resource == 'carts' else 200000,
                        'memory_source': 'docker_cli_stats_linux_v2'})
            requests = [{'resource_id': 'shipping' if op == 'shipping_health' else 'front-end', 'operation': op,
                         'sample_time': end.isoformat(), 'http_status': 201 if op == 'checkout' else 200,
                         'outcome': 'completed', 'duration_ms': 1000. if condition == 'latency' and op == 'checkout' else 100.}
                        for op in ('auth', 'checkout', 'shipping_health') for _ in range(20)]
            raw = {'stats': stats, 'requests': requests, 'logs': {}, 'registry': registry, 'collected_at': end.isoformat()}
            public = {'schema_version': 3, 'incident_id': identifier, 'task_id': private.task_id,
                      'window_start': start.isoformat(), 'window_end': end.isoformat()}
            receipt = {'status': 'ACCEPTED', 'effect_confirmed': True, 'recovery_confirmed': True,
                       'role': 'train', 'capture_session': f'session-{session}'}
            path = write_raw(root, identifier, public, raw, private, receipt)
            _, hashes[identifier] = read_raw(path, public_only=False)
            ids.append(identifier)
    manifest = {'group': 'capture_session', 'splits': {'train': ids, 'validation': [], 'test': []}, 'bundle_hashes': hashes}
    manifest['hash'] = digest(manifest)
    atomic_json(root / 'splits.json', manifest)
    return ids


def test_training_bands_and_immutable_round_trip(tmp_path):
    ids = dataset(tmp_path / 'raw')
    path = tmp_path / 'encoder.json'
    encoder = fit_encoder(tmp_path / 'raw', path)
    assert set(encoder.values['training_incidents']) == set(ids)
    assert encoder.values['thresholds']['cpu'] == pytest.approx(.55)
    assert encoder.values['thresholds']['memory'] == pytest.approx(.515)
    assert encoder.values['thresholds']['latency'] == 550.
    assert EncoderV3.load(path) == encoder
    with pytest.raises(ValueError): EncoderV3(canonical({**encoder.values, 'task_id': 'sockshop_single_v3'})).save(path)


def test_overlap_and_insufficient_sessions_fail_closed():
    negative = [(f's{i}', .4) for i in range(5)]
    positive = [(f's{i}', .8) for i in range(5)]
    assert separation(negative, positive)['threshold'] == pytest.approx(.6)
    with pytest.raises(ValueError): separation(negative[:4], positive)
    with pytest.raises(ValueError): separation(negative, [(f's{i}', .3) for i in range(5)])


def test_operation_projection_does_not_read_private_label(tmp_path):
    dataset(tmp_path / 'raw')
    encoder = fit_encoder(tmp_path / 'raw', tmp_path / 'encoder.json')
    public_raw, _ = read_raw(tmp_path / 'raw' / 'opaque-0-healthy')
    raw = public_raw['measurements.json']
    spec = OperationToolV3('request_errors/auth/front-end/v3', 'front-end', 'request_errors', 3,
        canonical({'operation': 'auth', 'min_samples': 20, 'window_seconds': 120}), 2,
        ('request_errors/auth',), REQUEST_CODES, encoder.hash)
    topology = sockshop_topology()
    public = IncidentPublicV3('opaque', topology.hash, catalogue_hash((spec,)), 'front-end', 'manual_frontend',
        public_raw['public.json']['window_start'], public_raw['public.json']['window_end'], 10, 5, .05,
        encoding_hash=encoder.hash, objective_hash=digest(ObjectiveV3().to_dict()))
    backend = RawEvidenceBackendV3((spec,), raw, topology, encoder)
    backend.begin(public)
    packet = backend.execute(spec)
    assert packet.response_code == 'NORMAL' and packet.schema_version == 3
    assert json.loads(packet.evidence_json)['operation'] == 'auth'
