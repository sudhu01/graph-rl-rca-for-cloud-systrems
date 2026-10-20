# GCP live demo handoff

## V3 adapter update

The new `scripts/live_v3.py` adapter now provides the learned-policy route.
Use `docs/live_v3_demo.md` for artifact export, the pinned neural environment,
deployment inventory, all eleven scenarios and the three terminal commands.
The legacy commands in section 7 below remain the graph/chat-only fallback.
Section 9 records the earlier integration gap and is superseded by the new
adapter instructions and its verification report. GCP itself still requires
deployment and rehearsal on the team's VM.

Export `runs/live_v3_export/` using the new script. This portable bundle includes
the validation-selected SARSA and hybrid representatives as well as DQN, so it
supersedes the earlier DQN-only transfer inventory for the live adapter. Keep
that inventory as benchmark provenance. The bundle and Docker image archive
remain ignored files and need a separate transfer from Git.

Local verification completed eleven live DQN cases and 99 all-policy shadow
investigations. All eleven live diagnoses were correct. Seven fault cases
received agent-directed repairs; three required injector cleanup, and healthy
operation needed no repair. Each case passed recovery checks. The command
path was also rehearsed with VOI, including safe controller shutdown. Read
`docs/live_v3_verification.md` and `docs/live_v3_handoff_audit.json` before
choosing presentation cases. The adapter retains a 90% repair-confidence gate
and purchased mechanism support, so a correct diagnosis does not always permit
an agent repair. GCP deployment and classifier behaviour on that VM remain
unverified until a remote rehearsal completes.

Prepared 20 October 2026. Use the parent Project1 branch `dqn`; the application
directory is `team-graph-rca/`. No VM deployment or remote rehearsal has been
performed by this chat. Replace the placeholders below with your own values.

## 1. What is ready and what the presentation can claim

The offline experiment collected 440 accepted physical fault captures in 40
sessions, fitted both diagnostic models, trained 25 learner runs, froze both
validation selections, and completed both reserved test comparisons. The
single-cause robustness matrix is complete. Multi-cause robustness was paused
at the user's request to prepare this demo. Its partial results are preserved.
The separate primary benchmark audit/report do not certify full-plan completion.

Read `docs/v3_primary_benchmark_2026-10-20.md` for all baseline/learner results,
resource measurements and the limits of the claims. Its JSON companion and
`experiments/v3/primary-benchmark-audit-2026-10-20.json` preserve the audit and
sealed report identities. DP remains the validation-selected overall policy.
The validation-selected DQN representative is `dqn-11`, with 100% exact-set
accuracy on 110 reserved multi-scope captures, but lower cost-adjusted return
than DP. Across five DQN seeds, mean exact-set accuracy is 97.82%.

The capture catalogue includes healthy, catalogue database stop, user stop,
shipping stop, payment CPU contention, carts memory pressure, payment stop,
orders stop, orders database stop, orders-to-payment path delay, and one pair,
catalogue database stop with payment CPU contention. These are 11 collection
strata. Payment CPU and payment stop share the resource/payment diagnosis, so
the classifier's output is a cause resource or edge, not a mechanism label.

There are two distinct paths in this repository:

| Path | Current implementation | What it demonstrates |
|---|---|---|
| Live monitor + graph + chat | `pipeline/monitor.py`, `kg_builder.py`, `retriever.py`, `llm_chat.py` | Fresh Docker/Prometheus observations, graph anomaly propagation, graph retrieval and LLM explanation |
| V3 learned investigation | `src/rca_investigation/`, v3 models and checkpoints | Budgeted evidence acquisition and diagnoses on coherent captured windows; sealed comparisons include DQN |

A separate local branch, `codex/live-agent-demo` at `c7567d6`, already has a
v2 rolling collector, paid GraphRAG evidence, VOI/DP/SARSA selection, narration,
owned repair and recovery checks. Its recorded October 15 engineering runs
cover five faults plus healthy. It does not implement v3/DQN. A transferable
patch and exact source identities are included as
`docs/live-v2-adapter-reference.patch` and its `.json` companion. See section 11
to inspect that implementation without changing the frozen `dqn` checkout.

The existing live chat does **not** call the trained DQN or execute repairs.
`pipeline/fault_injector.py` has an operator-triggered recovery menu; it is not
an autonomous repair controller. Do not describe either as an already verified
continuous DQN-to-repair loop. The original `main` demo flow can be rehearsed
first; section 9 lists the work needed to demonstrate the full proposed loop.

## 2. Intended architecture and three terminals

```text
Laptop: three SSH terminals + browser
  |
  +-- SSH / local port forwarding --> GCP VM
       +-- Docker Sock Shop, Prometheus, Loki, Neo4j, fault helpers
       +-- Terminal 1: one continuous collector / graph writer
       +-- Terminal 2: GraphRAG chat / narration
       +-- Terminal 3: fault injection and recovery control
       +-- V3 investigation adapter and repair controller: integration required
```

Keep all demo processing on the VM. This is a new deployment, not a resumption
of the laptop benchmark controller. Do not run `scripts/run_v3_phases.py` on the
VM: it is a benchmark orchestration command, not a live demo service.

## 3. VM preparation and repository transfer

Use an x86-64 Linux VM because the compose file specifies `linux/amd64` images.
An engineering starting allocation is 8 vCPUs, 32 GiB RAM and 100 GiB disk;
this is a capacity estimate, not a measured minimum or cost quote. The pinned
service memory limits alone total roughly 11 GiB; leave headroom for Python,
Neo4j, image extraction and logs. The teammate owns provisioning and budget.

Install Git, Python 3.12, a compiler if needed, Docker Engine and the Docker
Compose plugin. Follow the maintained Docker installation instructions:
https://docs.docker.com/engine/install/ubuntu/
Configure Docker access for the SSH user, reconnect, and verify `docker info`
and `docker compose version` before continuing.

```bash
git clone --branch dqn <PROJECT1_GIT_URL> Project1
cd Project1
git branch --show-current
git rev-parse HEAD
cd team-graph-rca
export RCA_DEMO_ROOT="$PWD"
python3.12 -m venv .venv-demo
. .venv-demo/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[explain,legacy]'
mkdir -p runs/live_demo
python -m pip freeze > runs/live_demo/python-dependencies.txt
docker version > runs/live_demo/docker-version.txt
git -C .. rev-parse HEAD > runs/live_demo/source-commit.txt
```

The handoff commit must be present on the remote before cloning. A local
commit alone does not make it available to the teammate. Do not check out
`main` after cloning `dqn`. The nested directory can have separate Git history
on the author's laptop; do not fetch/reset that nested history over the parent
branch's files.

The final audit found a generic CLI status-output collision: v3 encoder fitting
had overwritten `runs/adaptive_v2/fit-encoder.json`. The original v2 receipt was
restored to its exact frozen SHA256 and the overwritten v3 receipt preserved.
See `experiments/v3/primary-benchmark-receipt-recovery-2026-10-20.json`.
For any separate fitting command, set an explicit new `--output` path. Do not
rerun fitting for this demo or change frozen package source to fix the default.

**Cloning is not enough for learned inference.** `datasets/`, `runs/`, trained
weights and some experiment artifacts are local/ignored. A graph/chat-only
demo does not need the benchmark dataset. A learned-policy demo additionally
needs a deliberately exported inference artifact set: fitted encoder, model,
resolved action configuration, chosen checkpoint, state-vector schema,
topology, and hashes/dependencies from the frozen run. Obtain those from the
experiment owner. Do not train again or select a better seed using test results.
Do not copy Windows virtual environments to Linux.

The exact owner-side transfer inventory, including SHA256 and byte sizes, is
`experiments/v3/demo-inference-transfer-inventory-2026-10-20.json`. Key files:

| Artifact | Owner-side application-relative path |
|---|---|
| Fitted encoder | `experiments/v3/multi/encoder.json` |
| Fitted diagnostic model | `runs/adaptive_v3_multi/model.json` |
| Validation-selected DQN checkpoint | `runs/adaptive_v3_multi/training/dqn/11/best.pt` |
| Action/objective configuration | `configs/investigation_v3_multi.yaml` |
| Feature schema | Embedded in the checkpoint as `feature_schema`; implementation in `src/rca_investigation/state_vector.py` |
| Frozen selection and source | `runs/adaptive_v3_multi/final.json`, `experiments/v3/final-runtime-source.json` |

The checkpoint is about 80 MB and includes training state. Transfer it without
rewriting it for this handoff. Confirm each received file against the inventory
with `sha256sum <file>`. The inventory is included in Git; ignored model/run
files require a separate transfer. The inference adapter should record Linux
dependency versions and any supported relocation without modifying the frozen
training artifacts. The old resource registry is provenance only, never a list
of containers the VM repair controller may act on.

## 4. Start an isolated Docker lab

Use compose project `rca-lab`, which the graph writer expects. On a new VM,
creation is intentional. The laptop's existing container-ID registry must not
be reused as if it described VM containers.

```bash
cd "$RCA_DEMO_ROOT"
docker compose -p rca-lab -f docker-compose.yml -f configs/lab_pinned.yaml config > runs/live_demo/compose-resolved.yaml
docker compose -p rca-lab -f docker-compose.yml -f configs/lab_pinned.yaml pull
docker compose -p rca-lab -f docker-compose.yml -f configs/lab_pinned.yaml up -d
docker compose -p rca-lab -f docker-compose.yml -f configs/lab_pinned.yaml ps -a
docker ps -a --filter label=com.docker.compose.project=rca-lab --no-trunc > runs/live_demo/containers.txt
```

The pinned override includes repaired database images and resource limits.
Use it instead of silently falling back to the legacy database tags. If an
image fails to pull, resolve that explicitly before rehearsal. Do not replace
it with `latest` and claim benchmark-equivalent deployment.

On an existing VM lab, inspect identities and pending recovery first; prefer
`start` for stopped containers. Do not use `down -v`, volume deletion or pruning
to repair a failed demo.

Keep GCP ingress restricted to the team's SSH access. Access application and
database ports through SSH tunnels; do not expose this lab's default Neo4j
credentials publicly. Current pipeline modules hardcode the local Neo4j
credentials matching compose, so a password change requires consistent
configuration in both modules and the database.

## 5. Laptop browser tunnel

Keep Terminal 1 connected with forwarding (use local port 8080 for the shop):

```bash
gcloud compute ssh <INSTANCE> --project <PROJECT> --zone <ZONE> -- \
  -L 8080:127.0.0.1:80 \
  -L 7474:127.0.0.1:7474 \
  -L 7687:127.0.0.1:7687 \
  -L 9090:127.0.0.1:9090
```

Equivalent OpenSSH form, if your team already has SSH authentication configured:

```bash
ssh -L 8080:127.0.0.1:80 -L 7474:127.0.0.1:7474 \
    -L 7687:127.0.0.1:7687 -L 9090:127.0.0.1:9090 <USER>@<VM_IP>
```

Open `http://localhost:8080` (shop), `http://localhost:7474` (Neo4j) and
`http://localhost:9090` (Prometheus) on the laptop. Neo4j browser connects to
`bolt://localhost:7687`; the repository defaults are `neo4j` / `password123`.
Do not start a second tunnel on the same local ports in the other terminals.

## 6. Baseline checks before showing the audience

Run on the VM, from the application directory:

```bash
curl -fsS http://localhost:80/ > /dev/null
curl -fsS http://localhost:9090/-/ready
curl -fsS http://localhost:3100/ready
curl -fsS http://localhost:7474/ > /dev/null
docker compose -p rca-lab -f docker-compose.yml -f configs/lab_pinned.yaml logs --tail 40 neo4j
```

Wait for database/service warm-up and complete actual shop operations: browse
the catalogue, log in, modify a cart, and perform checkout. A healthy homepage
or `up` scrape alone is insufficient. The experiment's shipping check measures
service availability, not shipment fulfilment; describe it accordingly.

Only one graph writer may run. `monitor.py` owns `data/graph_writer.lock`;
do not also run `collect.py`. For a stale lock, inspect its recorded PID and
verify the owning process is gone before removing that specific stale file.

## 7. Run the three terminals

In every SSH session, first set `RCA_DEMO_ROOT` to the absolute application
directory and activate `.venv-demo`.

**Terminal 1 — continuous collector and graph monitor**

```bash
cd "$RCA_DEMO_ROOT"
. .venv-demo/bin/activate
python pipeline/monitor.py
```

It polls every 30 seconds; the first cycle has a warm-up grace period. Require
at least two fresh cycles and inspect all service states before injecting.

**Terminal 2 — chat and GraphRAG narration**

Provision `pipeline/.env` locally on the VM using a team-managed API key; never
commit or paste it into a handoff/log. Choose the provider/model available to
your account. Supported environment fields are `LLM_PROVIDER=gemini`,
`GEMINI_API_KEY`, `GEMINI_MODEL`, or `LLM_PROVIDER=groq`, `GROQ_API_KEY`,
`GROQ_MODEL`. Rehearse a real API call; do not assume repository model defaults
remain available.

```bash
cd "$RCA_DEMO_ROOT"
. .venv-demo/bin/activate
python pipeline/llm_chat.py
```

Ask: "What dependencies does orders have?", then after a fault, "What is the
root-cause candidate and what evidence supports it?". The LLM explains graph
context. It does not operate Docker or invoke DQN in this existing path.

**Terminal 3 — operator fault and recovery control**

For the first rehearsal use a bounded service stop, not an unbounded resource
burn. Record and verify the exact container before touching it:

```bash
cd "$RCA_DEMO_ROOT"
TARGET_ID=$(docker compose -p rca-lab -f docker-compose.yml -f configs/lab_pinned.yaml ps -q catalogue-db)
test -n "$TARGET_ID" || exit 1
docker inspect --format '{{.Id}} {{.Config.Labels}} {{.State.Status}}' "$TARGET_ID"
docker stop --time 3 "$TARGET_ID"
# Observe monitor and graph; ask chat for evidence, then recover that SAME ID.
docker start "$TARGET_ID"
```

Do not close this terminal while the fault is active. If interrupted, start the
recorded ID and repeat the baseline operations before another fault. An
optional legacy interactive menu is `python pipeline/fault_injector.py`, but
its CPU loops and memory command are not the v3 leased helpers and its service
discovery is permissive. Use only after reviewing/rehearsing it in this lab.
Its "bad deploy" is a payment stop simulation, not an actual config rollout.

In Neo4j Browser:

```cypher
MATCH (n)-[r]->(m) RETURN n, r, m;
MATCH (n) WHERE n.anomaly_flag = true RETURN n;
MATCH (a)-[r:TRIGGERS]->(b) RETURN a, r, b;
MATCH (n) WHERE n.role IS NOT NULL
RETURN n.name, n.status, n.cpu_usage, n.memory_usage, n.error_rate
ORDER BY n.name;
```

Re-run queries to refresh the view. Keep a small presentation sequence:
healthy state -> database stop -> observed propagation -> evidence-backed
chat explanation -> operator recovery -> fresh successful operations.

## 8. Recovery acceptance and stopping the VM

After each repair, require the exact container to be running, fresh telemetry,
successful auth/catalogue/cart/checkout operations, and subsequent monitor
cycles without the injected fault. Do not equate the chat's resolved message
or the absence of anomaly rows with measured end-to-end recovery: the current
chat can announce resolution simply when its anomaly query becomes empty.

Quit chat with `exit`; stop the monitor with Ctrl+C. Preserve
`runs/live_demo/`, fault logs, chat transcripts and container IDs. Stop the
existing compose lab with `docker compose ... stop` if desired, then stop the
VM through your team's GCP process. Do not delete volumes. Ensure no injection
or recovery transaction is pending before stopping.

## 9. Work needed for the full live learned-policy/repair architecture

The teammate must implement and rehearse these before claiming an end-to-end
DQN repair demo. They are not supplied by starting the three legacy scripts.
Reuse the existing v2 live adapter where applicable; do not rebuild its
ownership, paid-evidence and recovery plumbing from scratch.

1. Create a **VM-specific demo registry** of exact container IDs, images,
   resource limits and helper identities. Never overwrite laptop benchmark
   registry/provenance. Keep demo captures under `runs/live_demo/` or a new
   dedicated dataset, outside reserved benchmark partitions.
2. Capture a coherent 120-second observation with the declared workload and
   required source timestamps. Resolve the existing encoder; never refit it
   on the demo. Replay acquired public evidence through the same environment
   and model. Do not use a private injector log as the agent's observation.
3. Load the **validation-selected** DQN representative with its original
   weights/schema/scales. The CLI `investigate --help` documents explicit
   checkpoint replay; it does not by itself collect a live incident. Frozen
   benchmark manifests contain host identities/paths: do not edit them to
   pass VM checks. An inference export/adapter must record original hashes and
   relocation separately. Keep DP available as the validation-selected overall
   baseline, and distinguish DQN from any planner fallback.
4. Publish the structured diagnosis, acquired evidence IDs, probe costs,
   confidence and model identity to the graph/chat context. Narration must
   reflect that result, including defer/uncertainty and capture time.
5. Add an allowlisted repair controller: exact target IDs, serialized ownership,
   journal before mutation, recover recorded changes after interruption, and
   auth/checkout/shipping availability checks before claiming recovery. For
   CPU/memory use expiring owned helper leases; do not run the legacy unbounded
   shell loops. Never allow the LLM to generate arbitrary shell commands.
6. Rehearse healthy, catalogue DB stop, user stop, shipping stop, payment CPU,
   carts pressure, payment stop, orders stop, orders DB stop and path delay.
   The path delay needs the dedicated orders-to-payment proxy and measured
   routing; it is absent from the basic compose launch above. Do not claim
   that scenario is live-ready until installed and verified. One declared
   pair exists: catalogue DB stop + payment CPU; arbitrary pairs unsupported.
7. Save successful full-loop evidence for at least one representative fault
   before presenting autonomous repair. Otherwise present the tested graph /
   chat / operator recovery demo and show DQN benchmark results separately.

## 10. Troubleshooting / rehearsal sign-off

| Symptom | Check / next action |
|---|---|
| Empty graph or stale health | One running writer, fresh cycle timestamps, Neo4j connectivity, telemetry errors; do not claim healthy |
| Neo4j exits | Inspect its logs, memory and volume permissions; do not delete its volume |
| Service stopped but `up=1` | Scrape health differs from service/transaction health; inspect exact Docker state and measured operations |
| Chat fails | Provider key/model access and dependency environment; graph monitor can still operate |
| Monitor lock exists | Inspect PID and other writer; remove only a verified stale lease |
| CPU/memory fault not visible | Wrong measurement/target or helper not running; inspect container-level readings and timestamps |
| Checkout fails after recovery | Wait for dependencies, inspect orders logs and DNS; verify full workflow before next scenario |
| Clone has no trained model | Transfer the explicit inference export; do not represent legacy graph diagnosis as DQN |

Sign off the exact commit, resolved compose, VM inventory, dependency list,
fresh healthy baseline, demonstrated fault, recovery evidence, tunnel access,
and an accurate explanation of which policy produced each diagnosis. Capture
a short rehearsal recording as fallback. Full VM readiness remains unverified
until the teammate completes this checklist.

## 11. Existing v2 agent demo as an integration starting point

The patch carries the existing implementation, not a newly tested GCP port.
Apply it only to the exact recorded base in a separate checkout. From the
parent Project1 repository after cloning the published handoff commit:

```bash
HANDOFF_ROOT="$PWD"
git worktree add -b codex/gcp-v2-demo ../Project1-live-demo 5b4f9652bfb472cf85ac8f498fdd5871f24d6021
git -C ../Project1-live-demo apply --check "$HANDOFF_ROOT/team-graph-rca/docs/live-v2-adapter-reference.patch"
git -C ../Project1-live-demo apply "$HANDOFF_ROOT/team-graph-rca/docs/live-v2-adapter-reference.patch"
```

Read the resulting `team-graph-rca/docs/live_agent_demo.md`,
`graph_live_integration.md` and `early_decisions.md`. Their Windows commands
and laptop artifact paths must be translated for the VM and tested. They list
the required original v2 artifacts, pinned helper/proxy, locks and recovery
conditions. The v3 transfer inventory above does not substitute for v2
artifacts. Keep separate model/runtime identities for the two protocols.

The three wrapper commands in that checkout, after Linux setup and supported
artifact relocation, are:

```bash
# Terminal 1, exclusive continuous collector and repair controller
python pipeline/monitor.py --agent-demo --artifacts <ABSOLUTE_V2_ARTIFACT_ROOT>
# Terminal 2, policy controls and narration
python pipeline/llm_chat.py --agent-demo --env-file <ABSOLUTE_ENV_FILE>
# Terminal 3, one controlled case at a time
python pipeline/fault_injector.py --agent-demo
```

These commands are **not available on the plain dqn legacy wrappers**. Keep
the checkout paths explicit in each terminal. Never run both collectors on the
same lab. In the v2 adapter, stop at a safe boundary using
`python scripts/live_demo.py stop`; interrupted recovery uses
`python scripts/live_demo.py recover --artifacts <ABSOLUTE_V2_ARTIFACT_ROOT>`.

The existing v2 adapter has no DQN policy option. Its short-window graph-guided
protocol also changes the action mask and evidence timing relative to the
frozen benchmark. Extending it to v3 requires a separately identified live
adapter and fresh engineering checks. Do not label its old five-fault checks
as v3 benchmark or GCP deployment verification.
