# V3 implementation progress

Work is on the `dqn` branch of the parent `Project1` repository. Commit
`646a999` contains the initial work from this chat. The nested repository's
branch has not been changed.

## What the project measures

The original pipeline builds a live Neo4j dependency graph and offers an LLM
investigation interface. The separate `rca_investigation` package runs the
controlled evidence-acquisition experiments. It uses a fixed Sock Shop topology,
immutable physical capture windows, separately stored private labels and a
training-fitted diagnostic model. An acquisition policy buys a tool result,
stops or defers. The diagnostic model chooses the root on STOP.

The parent `rca_sim` package is the earlier synthetic PPO simulator. It is not
the implementation target for this plan. PPO and arbitrary unseen fault
combinations remain outside v3.

The revised v2c report records 93.3% main-test accuracy for VOI and depth-two DP.
SARSA did not pass its promotion criteria. The original failed encoder remains
preserved. V3 will use a fresh cohort rather than relabeling those captures.

## Completed software and healthy checks

- Phase 0 has a pre-change checkout archive, an index of 64,308 old artifact
  checksums, live resource/image identities, the helper identity and a final
  experiment declaration. The final declaration supersedes the preliminary
  inventory-pending declaration. Its preserved runtime hash comes from the
  archive, not the subsequently edited checkout.
- Phase 1 has canonical empty/singleton/pair cause sets, separate DEFER
  decisions, private component mechanisms and receipts, exact-set utility,
  descriptive root metrics, explicit record decoding, a joint prototype model,
  replay transitions, JSON round trips and multiple-root explanations.
- Phase 2 has independent auth and shipping operation contracts, fresh login
  sessions, and checkout against a basket prepared while healthy. Twenty healthy
  checks of each operation passed. The v3 capability registry has separate paths.
- Phase 3 has exact-identity stops, a persisted CPU lease, a composed injection
  journal, independent component verification and cleanup of every component.
  Twenty-one of thirty mechanics pilots have been accepted separately from
  evaluation captures. Rejected attempts and confirmed recovery remain recorded.
- The eight decision fixtures have hand-calculated depth-one and depth-two
  references. All 24 fixture runs, eight each for Expected SARSA, two-step SARSA
  and DQN, matched those references under separate synthetic paths.
- Vanilla DQN has a public numeric schema, masked exploration/inference and
  bootstrap, uniform training-only replay, Huber loss, an Adam optimizer, hard
  target copies and episode-boundary checkpoints. Neural checks passed in the
  isolated pinned CPU environment, including deterministic continuation and
  preserved sampling/action counts. Checkpoints record active training time and
  the OS-reported peak resident memory of the whole process, including validation.
- The 440-slot primary controller, fixed session split, raw bundle checksums,
  separate single/multi projections and train-only encoder fitting are implemented.
  The per-stratum validation gate prevents training before the diagnostic model
  passes. These paths have not yet consumed a physical evaluation cohort.
- Balanced training and validation-only selection are wired to the existing
  tabular policies and separate DQN trainer. Comparison manifests pin source,
  inputs, checkpoint bytes and the CPU environment. Both distinct scopes must
  be sealed before either reserved comparison can run. Validation and reserved
  evaluation save resumable partial results.

The baseline regression passed 197 tests before the v3 changes. The final
isolated neural regression passed all 226 tests in 201.59 seconds, including
collector failure handling, checkpoint continuation, encoder fitting, schedule
integrity and comparison sealing. Primary collection has not started.

## Physical scope and recovery

Shipping is service availability only. The upstream shipping POST handler
returns success even when sending to its queue fails. This experiment does not
establish completed fulfilment or lost shipments. The availability workload
checks the actual shipping application entry in `/health` through the existing
front-end container's Node runtime.

The prepared basket survives checkout. Repeated v3 checkout therefore sends
`POST /orders` without performing catalogue-dependent basket preparation during
the fault window. Failed account/basket preparation is a generator error and
cannot become invented checkout evidence.

The first orders-db pilot restarted the database but failed its immediate
application recovery check. That attempt was rejected and its measurements were
retained. A subsequent explicit recovery confirmed auth 200, checkout 201 and
shipping health 200 before clearing the owned block. The pilot controller now
allows a bounded 90-second readiness wait after component cleanup. Engineering
source revisions are recorded explicitly and retain already accepted slots.
This revision mechanism is unavailable to the primary evaluation cohort.

Repeated Docker CLI startup reduced one stopped-resource window to 47 state
samples, below the declared minimum of 48. That attempt was rejected. The
collector now uses one owned Docker stats stream; a bounded healthy check
produced 21 samples per resource across ten resources in twelve seconds.
Stream failure and queue overflow reject collection instead of silently losing
samples. This change still needs the remaining mechanics pilots.

## Work still required

Five successful mechanics pilots per new scenario and healthy control must
finish. The lab is currently held by a separate `verify_live_workflow.py`
process, PID 26764, through the shared lease. This chat has not stopped that
process or removed its lock. Physical work can resume after its owner releases
the lab and any recovery block is resolved.

Primary collection, physical model fitting, the diagnostic gate and physical
training/comparisons remain pending. The robustness matrix is declared, but its
runner, phase orchestration and completion audit still require implementation.
No physical-cohort DQN or v3 SARSA training has started. No v3 accuracy or
promotion claim has been made. Freeze the final software before evaluation;
the controller refuses changed source once accepted primary slots exist.

The durable pilot state is `runs/adaptive_v3_multi/capture_pilot/schedule.json`.
The shared lab ownership and recovery gate remain in `runs/adaptive_v2/lab` so
old and new controllers cannot inject concurrently. Do not remove those files
because their timestamps look old. The phase status is in
`runs/adaptive_v3_multi/phase-status.json`.

## Commands currently available

```powershell
.\.venv\Scripts\python.exe -m rca_investigation.cli validate-profile --config configs/investigation_v3_multi.yaml
.\.venv\Scripts\python.exe -m rca_investigation.cli validate-multicause-fixtures
.\experiments\v3\neural\.venv\Scripts\python.exe -m pytest -q tests/test_dqn_v3.py --basetemp .pytest-v3-neural
.\experiments\v3\neural\.venv\Scripts\python.exe scripts/validate_v3_learners.py
.\.venv\Scripts\python.exe scripts/run_v3_pilots.py --declare-software-revision
```

Run the pilot command only when the shared lab lease is available. Engineering
revisions preserve accepted pilot receipts and the preceding manifests. Profile
commands use explicit v3 collection/fitting implementations and reject remaining
unsupported v3 operations without dispatching them to a v2 controller.
