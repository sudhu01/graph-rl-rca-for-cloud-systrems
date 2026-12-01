# Graph RL for Cloud Systems RCA

A research simulator for studying how a reinforcement learning agent can investigate a cloud service incident by gathering evidence, updating a diagnosis, and deciding when to stop.

The project models incidents in a small service dependency graph. It combines a training fitted diagnostic model with an evidence acquisition policy. The policy chooses whether to purchase an available evidence probe, stop and diagnose, or defer. On a stop decision, the diagnostic model predicts the supported root cause set.

The latest V3 implementation lives in `team-graph-rca`. Its controlled investigation package is separate from the repository’s other RCA components.


## What’s included

- A fixed Sock Shop service topology with physical incident captures.
- Immutable observation windows, privately stored incident labels, and an encoder fitted on training data.
- Single cause diagnosis, healthy incident handling, and a limited multi cause scope.
- Evidence acquisition policies: DQN, Expected SARSA, two step SARSA, and hybrid variants.
- Baseline investigators, including dynamic programming (DP), value of information (VOI), random valid actions, and an expanded rule.
- A live Docker adapter that runs fresh incidents through a selected frozen policy and can perform supported repairs.
- Receipts and checksums for capture, training, comparison, and recovery artifacts.


## Supported live scenarios

The live adapter supports eleven declared scenarios:

| Scenario | Condition |
| --- | --- |
| `healthy` | No injected fault |
| `catalogue_db_stop` | Catalogue database stopped |
| `orders_stop` | Orders service stopped |
| `payment_cpu` | Bounded payment CPU contention |
| `orders_payment_delay` | 800 ms delay on the orders-to-payment path |
| `carts_memory` | Bounded retained memory pressure |
| `payment_stop` | Payment service stopped |
| `orders_db_stop` | Orders database stopped |
| `user_stop` | User/authentication service stopped |
| `shipping_stop` | Shipping service stopped |
| `catalogue_db_payment_cpu` | Catalogue database stopped with payment CPU contention |


## Benchmark

The primary benchmark uses 440 physical incidents across 40 independent capture sessions. The single cause scope excludes 40 declared pair incidents. The scopes share physical captures.

| Reserved test comparison | Captures | Exact set accuracy | Mean return | Mean credits | Median decision time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single cause DP | 100 | 100.0% | 0.7455 | 5.090 | 4,784.342 ms |
| Multi cause DP | 110 | 100.0% | 0.7327 | 5.345 | 5,821.737 ms |
| Multi cause DQN, seed 11 | 110 | 100.0% | 0.6532 | 6.936 | 0.813 ms |

DP achieved the best cost adjusted score. The selected DQN matched DP’s exact set accuracy in the multi cause test and had lower decision compute time, while spending more evidence credits. Decision time excludes the observation window, telemetry collection, network time, and LLM narration.

## Setup and validation

Use Python 3.12 and the locked project environments from the `team-graph-rca` directory. The default V3 investigation install does not require Torch, a GPU, a provider key, or a running lab. The neural training environment is separate.

Run the V3 profile and fixture checks in PowerShell:

.\.venv\Scripts\python.exe -m rca_investigation.cli validate-profile --config configs/investigation_v3_multi.yaml
.\.venv\Scripts\python.exe -m rca_investigation.cli validate-multicause-fixtures

Run the isolated neural checks:

.\experiments\v3\neural\.venv\Scripts\python.exe -m pytest -q tests/test_dqn_v3.py --basetemp .pytest-v3-neural
.\experiments\v3\neural\.venv\Scripts\python.exe scripts/validate_v3_learners.py
.\experiments\v3\neural\.venv\Scripts\python.exe scripts/validate_v3_software.py

For the V3 live adapter, see [`docs/live_v3_demo.md`](team-graph-rca/docs/live_v3_demo.md). It covers exporting and checking the frozen artifacts, preparing the Docker lab, and running the controller, narration viewer, and scenario selector.

## Scope and limitations

The benchmark evaluates a fixed task and a restricted set of supported incidents. It does not establish performance on unseen fault combinations or a continuously running live agent. Multi cause robustness is incomplete. The live adapter’s confidence threshold is a safety gate, not proof that confidence is calibrated accuracy. The GCP deployment guide is not evidence that deployment has been verified.

For implementation status, commands, and experiment details, see [`docs/v3_implementation.md`](team-graph-rca/docs/v3_implementation.md), [`docs/v3_primary_benchmark_2026-10-20.md`](team-graph-rca/docs/v3_primary_benchmark_2026-10-20.md), and [`docs/live_v3_verification.md`](team-graph-rca/docs/live_v3_verification.md).
