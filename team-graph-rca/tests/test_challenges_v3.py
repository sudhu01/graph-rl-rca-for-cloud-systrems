from dataclasses import replace
import numpy as np
import pytest
from rca_investigation.multicause_fixtures import pair_environment
from rca_investigation.challenges_v3 import perturb, price_policy, mixture_summary
from rca_investigation.catalogue import catalogue_hash
from rca_investigation.state_vector import StateVectorSchema


def test_declared_mixture_uses_group_means_and_requires_measured_pairs():
    rows = [{'truth': (), 'correct': True, 'return_value': 1., 'credits': 0, 'probes': 0},
            {'truth': ('one',), 'correct': False, 'return_value': -.1, 'credits': 2, 'probes': 1},
            {'truth': ('one', 'two'), 'correct': True, 'return_value': .8, 'credits': 4, 'probes': 2}]
    value = mixture_summary(rows, {'healthy': .5, 'singleton': .4, 'pair': .1})
    assert value['correct'] == pytest.approx(.6)
    assert value['return_value'] == pytest.approx(.54)
    with pytest.raises(ValueError, match='measured'): mixture_summary(rows[:-1], {'healthy': .5, 'singleton': .4, 'pair': .1})


def test_price_challenge_keeps_network_weights_and_frozen_scaling():
    pytest.importorskip('torch')
    from rca_investigation.policies.dqn import DQNPolicy
    env, _ = pair_environment()
    try:
        policy = DQNPolicy(StateVectorSchema.build(env.specs, env.model))
        weights = {k: v.detach().clone() for k, v in policy.online.state_dict().items()}
        before = policy.schema.encode(env.observation())
        scales = policy.schema.values['scales']
        altered, _ = perturb(env.specs, (), 'double-prices')
        price_policy({'kind': 'dqn'}, policy, altered, env.model, None)
        observation = {**env.observation(), 'prices': {s.action_id: s.credits for s in altered},
                       'catalogue_hash': catalogue_hash(altered)}
        after = policy.schema.encode(observation)
        assert policy.schema.values['scales'] == scales and not np.array_equal(before, after)
        for k, v in policy.online.state_dict().items(): assert np.array_equal(v.detach().numpy(), weights[k].numpy())
        with pytest.raises(ValueError): policy.schema.encode(env.observation())
    finally: env.close()


def test_outage_changes_only_selected_packet_families():
    env, _ = pair_environment()
    try:
        packets = tuple(env.backend.execute(s) for s in env.specs)
        # The perturbation never changes prices or creates a new incident.
        altered, changed = perturb(env.specs, packets, 'container_stats')
        assert altered == env.specs and len(changed) == len(packets)
        assert changed[0] == packets[0]
        assert changed[1].availability == 'ERROR' and changed[1].response_code == 'UNAVAILABLE'
        changed[1].validate_context(env.specs[1], env.incident)
        with pytest.raises(ValueError): perturb(env.specs, packets, 'unseen-combination')
    finally: env.close()
