"""Bounded synthetic learner checks. These establish no physical accuracy."""
import argparse
import json
from pathlib import Path
import numpy as np
from rca_investigation.contracts import digest
from rca_investigation.dataset import atomic_json
from rca_investigation.environment import score_decision
from rca_investigation.multicause_fixtures import decision_definitions, set_fixture_environment, validate_decision_fixtures
from rca_investigation.state_vector import StateVectorSchema
from rca_investigation.train import train_loop as train_tabular
from rca_investigation.train_dqn import train_loop as train_neural


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--episodes', type=int, default=2500)
    parser.add_argument('--output', type=Path, default=Path('runs/adaptive_v3_multi/synthetic_learners'))
    args = parser.parse_args()
    if not 1 <= args.episodes <= 10000:
        raise ValueError('fixture episodes must be bounded')
    report = validate_decision_fixtures()
    report['learners'] = {}
    for name, definition in decision_definitions().items():
        settings = {'episodes': args.episodes, 'validation_interval': 250, 'epsilon_start': .2, 'epsilon_end': .05,
                    'epsilon_decay_episodes': min(2000, args.episodes), 'alpha': .1, 'gamma': 1.}
        sample, _ = set_fixture_environment(definition)
        schema = StateVectorSchema.build(sample.specs, sample.model, budget=definition.get('budget', 10))
        model_hash = sample.model.hash
        sample.close()
        def factory(identifier): return set_fixture_environment(definition, int(identifier))
        def validate(policy):
            returns, credits = [], []
            for row in range(len(definition['labels'])):
                env, truth = factory(row)
                try:
                    while not env.terminated:
                        env.step(policy.choose(env.observation()))
                    returns.append(env.probe_return + score_decision(env.decision, truth))
                    credits.append(env.ledger.credits)
                finally:
                    env.close()
            return {'mean_return': float(np.mean(returns)), 'mean_credits': float(np.mean(credits))}
        for method in ('expected-sarsa', 'two-step-sarsa', 'dqn'):
            destination = args.output / name / method
            ids = tuple(str(i) for i in range(len(definition['labels'])))
            if method == 'dqn':
                result = train_neural(factory, ids, validate, schema, {'fixture_hash': digest(definition),
                    'neural_lock': digest(Path('experiments/v3/neural/uv.lock').read_text())}, settings, destination,
                    resume=(destination / 'latest.pt').exists())
            else:
                result = train_tabular(factory, ids, validate, model_hash, digest(definition), settings, destination, method=method,
                    resume=(destination / 'latest.json').exists())
            selected_return = result['selection']['value'][0]
            # Every learner must honor masks/reward; failed optimal acquisition
            # remains a measured fixture result, not a rewritten reference value.
            report['learners'][f'{name}/{method}'] = {'passed': selected_return >= definition['depth2']-1e-9,
                'selected_return': selected_return, 'reference_return': definition['depth2'], 'training': result}
            atomic_json(args.output / 'report.json', report)
            print(json.dumps({'fixture': name, 'method': method, 'return': selected_return}), flush=True)
    report['passed'] &= all(row['passed'] for row in report['learners'].values())
    atomic_json(args.output / 'report.json', report)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
