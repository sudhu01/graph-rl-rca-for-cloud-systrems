from types import SimpleNamespace
import pytest
import requests
from rca_investigation.workload_v3 import WorkloadV3, PreparationFailed, operation_succeeded
from rca_investigation.operations_v3 import summarize_requests, OperationToolV3, OperationResultV3, REQUEST_CODES
from rca_investigation.contracts import canonical, digest
from rca_investigation.metrics.latency import summarize as latency_summary


class Session:
    def __init__(self, status=200, timeout=False):
        self.cookies = {}
        self.status, self.timeout, self.calls = status, timeout, []
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def request(self, method, url, **kwargs):
        self.calls.append((method, url))
        if self.timeout:
            raise requests.Timeout('bounded timeout')
        if self.status == 200:
            self.cookies['logged_in'] = 'yes'
        return SimpleNamespace(status_code=self.status, json=lambda: {'id': 'order'})
    def close(self): pass


def test_auth_is_fresh_and_refusal_is_not_generator_failure():
    sessions = []
    def factory():
        session = Session(status=401)
        sessions.append(session)
        return session
    workload = WorkloadV3(session=Session(), auth_session_factory=factory)
    rows = [workload.fresh_auth() for _ in range(20)]
    assert len(sessions) == 20 and rows[0]['auth_refused']
    assert summarize_requests(rows, 'auth')[1] == 'AUTH_REFUSED'
    assert not workload.session.calls


def test_checkout_has_no_fault_dependent_preparation():
    session = Session(status=201)
    workload = WorkloadV3(session=session)
    with pytest.raises(PreparationFailed): workload.checkout()
    workload.authenticated = workload.basket_prepared = True
    assert workload.checkout()['outcome'] == 'completed'
    assert session.calls == [('POST', 'http://localhost/orders')]
    assert operation_succeeded({'operation': 'checkout', 'http_status': 201, 'outcome': 'completed'})
    assert not operation_succeeded({'operation': 'checkout', 'http_status': 500, 'outcome': 'completed'})


def test_zero_and_failed_latency_are_unavailable():
    assert summarize_requests([], 'auth')[0] == 'NO_DATA'
    workload = WorkloadV3(session=Session(), auth_session_factory=lambda: Session(timeout=True))
    rows = [workload.fresh_auth() for _ in range(20)]
    assert summarize_requests(rows, 'auth')[1] == 'HIGH_TRANSPORT_FAILURES'
    assert latency_summary(rows, 'front-end', 'auth')[0] == 'NO_DATA'
    with pytest.raises(ValueError): summarize_requests(rows, 'shipping_health')


def test_operation_packet_roundtrip_and_denominators():
    workload = WorkloadV3(session=Session(), auth_session_factory=lambda: Session())
    rows = [workload.fresh_auth() for _ in range(20)]
    _, code, evidence, _ = summarize_requests(rows, 'auth')
    spec = OperationToolV3('request_errors/auth/front-end/v3', 'front-end', 'request_errors', 3,
        canonical({'operation': 'auth', 'min_samples': 20, 'window_seconds': 120}), 2,
        ('request_errors/auth',), REQUEST_CODES, digest('encoder'))
    kwargs = dict(action_id=spec.action_id, resource_id=spec.resource_id, availability='OK', response_code=code,
        window_start='2026-10-14T10:00:00Z', window_end='2026-10-14T10:02:00Z', sample_time='2026-10-14T10:02:00Z',
        source='workload_v3', duration_ms=0, collected_at='2026-10-14T10:02:01Z', encoding_hash=spec.encoding_hash,
        evidence_json=canonical(evidence))
    packet = OperationResultV3(**kwargs)
    assert OperationResultV3.from_json(packet.to_json()) == packet
    for changed in ({'attempts': 21}, {'operation': 'checkout'}, {'private_cause': 'resource/user'}, {'auth_refusals': 30}):
        with pytest.raises(ValueError): OperationResultV3(**{**kwargs, 'evidence_json': canonical({**evidence, **changed})})


class PreparationSession(Session):
    def __init__(self, catalogue, basket=None):
        super().__init__()
        self.catalogue = catalogue
        self.basket = [{'itemId': 'cheap'}] if basket is None else basket
    def get(self, url, **kwargs):
        self.calls.append(('GET', url))
        if url.endswith('/login'):
            self.cookies['logged_in'] = 'yes'
            payload = {}
        else: payload = self.catalogue if url.endswith('/catalogue') else self.basket
        def decode():
            if isinstance(payload, Exception): raise payload
            return payload
        return SimpleNamespace(status_code=200, json=decode, raise_for_status=lambda: None)
    def post(self, url, **kwargs):
        self.calls.append(('POST', url))
        return SimpleNamespace(status_code=201)
    def delete(self, url, **kwargs):
        self.calls.append(('DELETE', url))
        return SimpleNamespace(status_code=202)


@pytest.mark.parametrize('payload', [
    {'error': 'database recovering'}, 'database recovering', None, [],
    ['not a product'], [None], [{'id': 'cheap'}], [{'id': 'cheap', 'price': None}],
    [{'id': 'cheap', 'price': 'unavailable'}], [{'id': 'cheap', 'price': True}],
    [{'id': 'cheap', 'price': 'NaN'}], [{'id': 'cheap', 'price': float('inf')}],
    [{'id': None, 'price': 10}], ValueError('invalid JSON')])
def test_bad_catalogue_is_retryable_preparation_failure_not_type_error(payload):
    workload = WorkloadV3(session=PreparationSession(payload))
    workload.basket_prepared = True
    with pytest.raises(PreparationFailed): workload.prepare()
    assert not workload.basket_prepared and not workload.authenticated
    with pytest.raises(PreparationFailed): workload.checkout()


def test_catalogue_can_recover_on_the_same_workload_without_stale_basket():
    session = PreparationSession({'error': 'database recovering'})
    workload = WorkloadV3(session=session)
    with pytest.raises(PreparationFailed): workload.prepare()
    session.catalogue = [{'id': 'expensive', 'price': 90}, {'id': 'cheap', 'price': '10.5'}, {'id': 'other', 'price': 20}]
    assert workload.prepare()['basket_prepared']
    assert workload.item_id == 'cheap' and workload.authenticated
    session.catalogue = {'error': 'recovering again'}
    with pytest.raises(PreparationFailed): workload.prepare()
    assert not workload.basket_prepared


@pytest.mark.parametrize('basket', [{'error': 'carts recovering'}, ['not a cart item'], [None]])
def test_malformed_basket_is_a_preparation_failure(basket):
    workload = WorkloadV3(session=PreparationSession([{'id': 'cheap', 'price': 10}], basket=basket))
    with pytest.raises(PreparationFailed): workload.prepare()
    assert not workload.basket_prepared and not workload.authenticated
