import json
from dataclasses import replace
import pytest
from rca_investigation.contracts import canonical, digest
from rca_investigation.contracts_v2 import decode_record
from rca_investigation.contracts_v3 import DecisionV3, IncidentPrivateV3
from rca_investigation.diagnosis_sets import cause_set, PAIR, terminal_utility, root_metrics
from rca_investigation.multicause_fixtures import pair_environment, validate_multicause_contracts
from rca_investigation.dataset import write_bundle, load_public_bundle, load_private_label


def decision(causes=PAIR, kind='DIAGNOSE'):
    return DecisionV3(3, kind, causes, 0. if kind == 'DEFER' else 1., (), digest('policy'), digest('model'), 'voluntary')


def private():
    mechanisms = tuple((cause, 'cpu_contention' if cause.endswith('/payment') else 'container_stopped') for cause in PAIR)
    receipts = {cause: {'cause_id': cause, 'mechanism': mechanism, 'resource_id': cause.split('/')[1]}
                for cause, mechanism in mechanisms}
    return IncidentPrivateV3(3, 'opaque-fixture', 'sockshop_multicause_v3', PAIR, mechanisms,
                             canonical(receipts), '{}', '{}')


def test_order_and_invalid_sets():
    assert decision(tuple(reversed(PAIR))).to_json() == decision().to_json()
    for values in ((PAIR[0], PAIR[0]), ('unknown',), ('NO_FAULT',), ('resource/orders', 'resource/payment')):
        with pytest.raises(ValueError):
            cause_set(values)
    assert decode_record(json.loads(decision().to_json()), 'decision') == decision()
    from rca_investigation.contracts import Decision
    from rca_investigation.contracts_v3 import ObjectiveV3
    old = Decision('NO_FAULT', 1., (), 'old-policy', 'old-model', 'voluntary')
    assert decode_record(json.loads(old.to_json()), 'decision') == old
    objective = ObjectiveV3()
    assert decode_record(json.loads(objective.to_json()), 'objective') == objective


def test_exact_reward_and_secondary_metrics():
    assert terminal_utility(decision(), PAIR) == 1
    assert terminal_utility(decision((PAIR[0],)), PAIR) == 0
    assert terminal_utility(decision(), (PAIR[0],)) == 0
    assert terminal_utility(decision(()), ()) == 1
    assert terminal_utility(decision((), 'DEFER'), ()) == .25
    metrics = root_metrics(decision((PAIR[0],)), PAIR)
    assert metrics['precision'] == 1 and metrics['recall'] == .5 and metrics['jaccard'] == .5
    assert root_metrics(decision(()), ())['recall'] is None
    assert root_metrics(decision((), 'DEFER'), ())['healthy_specificity'] == 0


def test_receipts_and_mechanisms():
    label = private()
    assert IncidentPrivateV3.from_json(label.to_json()) == label
    with pytest.raises(ValueError):
        replace(label, component_receipts_json='{}')
    with pytest.raises(ValueError):
        replace(label, mechanisms=tuple((c, 'container_stopped') for c in PAIR))
    with pytest.raises(ValueError):
        replace(label, mechanisms=label.mechanisms + (label.mechanisms[0],))


def test_pair_end_to_end_and_round_trip(tmp_path):
    result = validate_multicause_contracts()
    assert result['passed'] and result['return'] == .9
    assert 'resource/catalogue-db, resource/payment' in result['result']['explanation']['summary']
    assert DecisionV3.from_json(canonical(result['result']['decision'])).cause_ids == PAIR
    env, _ = pair_environment()
    try:
        public = env.incident
        assert decode_record(json.loads(public.to_json()), 'public') == public
        assert not {'cause_ids', 'mechanisms', 'stratum', 'component_receipts_json'} & public.to_dict().keys()
        path = write_bundle(tmp_path, public, env.topology, tuple(env.backend._packets.values()), private(),
                            {'status': 'ACCEPTED', 'recovery_confirmed': True})
        assert load_public_bundle(path, env.specs)[0] == public
        assert load_private_label(path).cause_ids == PAIR
        with pytest.raises(ValueError):
            write_bundle(tmp_path / 'wrong', public, env.topology, (), replace(private(), schema_version=2), {})
        packet = next(iter(env.backend._packets.values()))
        with pytest.raises(ValueError):
            packet.validate_context(env.specs[0], replace(public, encoding_hash=digest('wrong')))
    finally:
        env.close()


def test_auto_termination_and_budget():
    env, truth = pair_environment(budget=1)
    try:
        _, reward, done = env.step(env.specs[0].action_id)
        assert reward == -.05 and done
        assert env.decision.cause_ids != truth
        assert env.ledger.credits == 1
        with pytest.raises(ValueError):
            env.step('STOP')
    finally:
        env.close()
