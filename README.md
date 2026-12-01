# Graph RL for Cloud Systems RCA

A research simulator for studying how a reinforcement learning agent can investigate a cloud service incident by gathering evidence, updating a diagnosis, and deciding when to stop.

The project models incidents in a small service dependency graph. An agent selects metric or log probes under a synthetic credit budget. An exact belief estimator updates the candidate root-cause probabilities from acquired evidence. A PPO policy is being developed to choose probes and determine when to stop.

> This is a synthetic research environment. Probe credits are experimental units, not dollars or measured cloud costs. Results from this simulator do not establish real-world AWS diagnosis accuracy or cost savings.

## What’s included

- A generated directed acyclic service dependency graph.
- Synthetic incidents with one root-cause service, one fault type, and a background workload.
- Metric and log probes at different scopes, with fixed synthetic costs.
- An immutable evidence ledger and an exact Bayesian belief estimator.
- A Gymnasium investigation environment with masked actions, budget limits, and a STOP action.
- Baseline investigators, including immediate STOP, random probe selection, scripted investigation, and one-step value of information.
- A small shared policy network and PPO training components.
- Finite decision fixtures, validation checks, and evaluation utilities.

The current policy network uses shared service scoring and pooled context. Although the observation includes graph adjacency, the network does not perform graph message passing and should not be described as a GNN.

## Environment

- Python 3.12
- `uv` for dependency and environment management
- PyTorch CPU, Gymnasium, NumPy, PyYAML, pandas, and matplotlib

## Setup

From the repository root:

uv sync --locked

Run the test suite:

uv run --locked pytest -q

## Validate the simulator

Run the simulator validation checks:

uv run --locked python -m rca_sim.validate

To save a JSON validation report:

uv run --locked python -m rca_sim.validate --output runs/validation.json

## Train a PPO policy

Training requires simulator and PPO configuration files. For example:

uv run --locked python -m rca_sim.train \
  --sim-config configs/sim_v0.yaml \
  --ppo-config configs/ppo_v0.yaml \
  --seed 101 \
  --total-transitions 102400 \
  --run-id ppo-pilot

Optional arguments let you select a fixture, training and validation case directories, a credit budget, or a cost penalty. Run the module with `--help` for the available options.

## Evaluate investigators

The evaluation module compares baseline methods on a directory of cases:

uv run --locked python -m rca_sim.evaluate \
  --cases cases \
  --output runs/evaluation

Use `--help` to select methods, probe budgets, action seeds, and scripted confidence thresholds. Evaluation writes per-episode results and method-level summaries to the output directory.

## Repository layout

configs/       Simulator and PPO configuration
cases/         Incident case data
runs/          Validation, training, and evaluation artifacts
src/rca_sim/   Simulator, belief estimator, policies, training, and evaluation
tests/         Automated tests
DEVELOPMENT.md Development notes and implementation details

## Scope and limitations

This project focuses on a small, closed-set simulator. It does not currently connect to AWS or use production telemetry. The incident cause is selected from the simulator’s supported services and fault types. Synthetic costs and evidence likelihoods are model assumptions, not measurements of cloud operations.

See [DEVELOPMENT.md](DEVELOPMENT.md) for implementation details and [Small_Simulator_RL_Execution_Plan.md](Small_Simulator_RL_Execution_Plan.md) for the simulator’s design and research scope.
