from copy import deepcopy
import numpy as np
import pytest
torch = pytest.importorskip('torch')
from rca_investigation.multicause_fixtures import pair_environment
from rca_investigation.state_vector import StateVectorSchema
from rca_investigation.policies.dqn import DQNPolicy
from rca_investigation.train_dqn import ReplayBuffer, vanilla_targets, DQNTrainer


def schema():
    env, _ = pair_environment()
    result = StateVectorSchema.build(env.specs, env.model)
    env.close()
    return result


def test_masked_greedy_exploration_and_inference_purity():
    env, _ = pair_environment()
    policy = DQNPolicy(schema())
    observation = env.observation()
    observation['mask'] = ('STOP',)
    before = policy.hash
    rng_before = deepcopy(policy.rng.bit_generator.state)
    assert policy.choose(observation) == 'STOP'
    assert policy.hash == before and policy.rng.bit_generator.state == rng_before
    assert all(policy.choose(observation, epsilon=1) == 'STOP' for _ in range(30))
    env.close()


def test_public_vector_excludes_unpurchased_private_fields():
    env, _ = pair_environment()
    state = env.observation()
    encoder = schema()
    vector = encoder.encode(state)
    for key in ('cause_ids', 'mechanism', 'incident_id', 'session_id', 'raw_measurements', 'fault_count'):
        state[key] = 'private-data'
    np.testing.assert_array_equal(vector, encoder.encode(state))
    with pytest.raises(ValueError): encoder.encode({**state, 'model_hash': 'wrong'})
    env.step(env.specs[0].action_id)
    assert not np.array_equal(vector, encoder.encode(env.observation()))
    env.close()


def test_exact_vanilla_targets_and_terminal_all_masked():
    target = torch.nn.Linear(1, 3)
    with torch.no_grad():
        target.weight.fill_(0)
        target.bias.copy_(torch.tensor([2., 50., 4.]))
    rewards = torch.tensor([-.1, .9])
    masks = torch.tensor([[True, False, True], [False, False, False]])
    result = vanilla_targets(target, torch.zeros(2, 1), masks, rewards, torch.tensor([False, True]))
    torch.testing.assert_close(result, torch.tensor([3.9, .9]))
    assert not result.requires_grad
    assert all(p.grad is None for p in target.parameters())
    with pytest.raises(ValueError): vanilla_targets(target, torch.zeros(2, 1), torch.zeros_like(masks), rewards, torch.tensor([False, True]))


def test_replay_training_only_and_copies_inputs():
    replay = ReplayBuffer(2)
    state = np.ones(3, dtype=np.float32)
    replay.add(state, 0, .25, state, np.zeros(2, bool), True)
    state[0] = 99
    assert replay.rows[0][0][0] == 1
    with pytest.raises(ValueError): replay.add(state, 0, 1., state, np.zeros(2, bool), True, split='validation')


def trainer():
    return DQNTrainer(schema(), {'source': 'fixture-source', 'lock': 'fixture-neural-lock'},
                      settings={'batch_size': 2, 'warmup': 2, 'target_sync': 3, 'capacity': 20})


def run(trainer, count):
    results = []
    for _ in range(count):
        row = int(trainer.sampler.integers(4))
        env, truth = pair_environment(row)
        try:
            result = trainer.episode(env, truth, epsilon=.5)
            assert sum(t['terminal'] for t in result['trace']) == 1
            expected = env.probe_return + (1. if env.decision.decision_type == 'DIAGNOSE' and env.decision.cause_ids == truth else .25 if env.decision.decision_type == 'DEFER' else 0.)
            assert result['return'] == pytest.approx(expected)
            results.append(result)
        finally:
            env.close()
    return results


def test_resume_matches_uninterrupted_training(tmp_path):
    continuous = trainer()
    whole = run(continuous, 12)
    interrupted = trainer()
    first = run(interrupted, 5)
    checkpoint = tmp_path / 'latest.pt'
    interrupted.save(checkpoint)
    resumed = trainer().restore(checkpoint)
    rest = run(resumed, 7)
    assert first + rest == whole
    assert resumed.policy.hash == continuous.policy.hash
    assert resumed.gradient_updates == continuous.gradient_updates
    for key in continuous.target.state_dict():
        torch.testing.assert_close(resumed.target.state_dict()[key], continuous.target.state_dict()[key], rtol=0, atol=0)
    assert all(p.grad is None for p in resumed.target.parameters())
    wrong = trainer()
    wrong.identity['lock'] = 'wrong-lock'
    with pytest.raises(ValueError): wrong.restore(checkpoint)


def test_target_sync_occurs_at_declared_gradient_count():
    train = trainer()
    zeros = np.zeros(train.policy.schema.dimension, dtype=np.float32)
    for _ in range(2): train.buffer.add(zeros, 0, 1., zeros, np.zeros(len(train.policy.schema.actions), bool), True)
    initial = deepcopy(train.target.state_dict())
    train.update()
    train.update()
    for key in initial: torch.testing.assert_close(train.target.state_dict()[key], initial[key], rtol=0, atol=0)
    train.update()
    for key in initial: torch.testing.assert_close(train.target.state_dict()[key], train.policy.online.state_dict()[key], rtol=0, atol=0)


def test_train_loop_resume_preserves_sampling_and_action_counts(tmp_path):
    from rca_investigation.train_dqn import train_loop
    def factory(identifier): return pair_environment(int(identifier))
    def validate(policy): return {'mean_return': 0., 'mean_credits': 0.}
    settings = {'episodes': 12, 'epsilon_start': .5, 'epsilon_end': .2,
                'epsilon_decay_episodes': 10, 'validation_interval': 6}
    def train(path, **kwargs):
        return train_loop(factory, ('0', '1', '2', '3'), validate, schema(), {'input': 'synthetic'}, settings,
            path, neural_settings={'batch_size': 2, 'warmup': 2, 'target_sync': 3, 'capacity': 20}, **kwargs)
    whole = train(tmp_path/'whole')
    train(tmp_path/'resumed', stop_after=5)
    resumed = train(tmp_path/'resumed', resume=True)
    for field in ('policy_hash', 'transitions', 'gradient_updates', 'training_action_counts', 'training_incident_counts'):
        assert whole[field] == resumed[field]
    assert sum(resumed['training_action_counts'].values()) == resumed['transitions']
    assert sum(resumed['training_incident_counts'].values()) == 12
    assert resumed['resources']['active_seconds'] > 0
    assert resumed['resources']['process_peak_resident_bytes'] > 0
