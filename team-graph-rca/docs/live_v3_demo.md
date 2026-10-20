# V3 live policy and repair demo

This adapter runs fresh Docker incidents through the frozen v3 cause-set model
and a selected evidence policy. It supports all eleven declared scenarios.
It does not train, refit the encoder, open reserved incident responses or alter
benchmark reports. Run it from `team-graph-rca` on branch `dqn`.

## What this mode measures

The protocol is `live_v3_window120_r1`. Prepare healthy operations, apply one
owned scenario, settle for 30 seconds, collect a coherent 120-second window and
allow ten seconds for logs. The chosen policy then buys incident-scoped packets
from Neo4j. This is windowed live investigation, not v2's early-decision mode.
Do not promise sub-120-second v3 diagnosis from its fast DQN compute time.
Receipt diagnosis and recovery times start after the injection command returns.
They include settling, observation, log ingestion and policy inference; initial
healthy preparation is separate.

The shared lab lease and graph-writer lease prevent overlap with benchmark
collection or the legacy monitor. The adapter keeps its own `LiveV3Resource`
and `LiveV3Evidence` graph namespace and reuses the existing GraphRAG anomaly
retrieval and dependency traversal. It reads the topology back from Neo4j and
checks it against the frozen topology. The policy receives the original public
observation and paid evidence. Graph candidates do not override learned choices.

## Export the trained artifacts on the owner laptop

Use the pinned neural interpreter. Windows example:

```powershell
Set-Location 'C:\Users\jacks\OneDrive\Desktop\Project1\team-graph-rca'
$py = '.\experiments\v3\neural\.venv\Scripts\python.exe'
& $py scripts/live_v3.py export --bundle runs/live_v3_export
& $py scripts/live_v3.py check --bundle runs/live_v3_export
```

Export refuses an existing destination. Keep old bundles intact and choose a
new directory for a deliberately changed export. The bundle contains resolved
configuration, the training-fitted encoder and model, validation-selected DQN
and SARSA representatives, hybrid checkpoints, frozen provenance, source and
dependency checksums, and the bounded helper binary. DP, VOI, random selection
and the expanded rule baseline need no trained policy weights.

Transfer the whole `runs/live_v3_export/` directory separately from Git. It is
ignored. Copying the repository alone does not transfer the model or weights.
Do not copy a Windows virtual environment. The adapter loads unchanged weights
on CPU, checks the DQN schema and records its own relocation identity. Original
absolute checkpoint paths remain preserved in `frozen.json`.

## GCP setup

Use an x86-64 Linux VM and the same service topology and resource limits. Follow
the VM, SSH tunnels and volume-preservation guidance in `GCP_LIVE_DEMO_HANDOFF.md`.
For this adapter, use the pinned neural environment instead of `.venv-demo`:

```bash
cd /absolute/path/Project1/team-graph-rca
uv sync --locked --project experiments/v3/neural
PY="$PWD/experiments/v3/neural/.venv/bin/python"
"$PY" scripts/live_v3.py check --bundle runs/live_v3_export
```

Do not upgrade torch or numpy to get past an inference check. Resolve a failed
locked installation explicitly. Record Linux package versions. The adapter
compares the frozen Python source as text using canonical original path names,
so the move to Linux does not require rewriting benchmark hashes.

The full lab also needs the leased CPU/memory helpers and the payment path
proxy. The older basic compose launch alone does not provide them. Transfer
the owner lab's exact image archive using `scripts/export_live_v3_images.py`
and load it with `docker load -i <archive>`. Use the resolved compose file that
script exports, with its recorded owner bind mounts relocated to the VM.
Review `compose-images.json` and verify image IDs.
Never use `latest` as a silent replacement.

Owner-side image export and VM preparation:

```bash
# Owner host, after the local rehearsal has finished
python scripts/export_live_v3_images.py --save --output runs/live_v3_images
# Transfer runs/live_v3_images/ and runs/live_v3_export/ to the VM.

# On the VM, from its application directory
docker load -i runs/live_v3_images/images.tar
"$PY" scripts/prepare_live_v3_compose.py --input runs/live_v3_images
docker compose -p rca-lab -f runs/live_v3/compose-vm.json config
mkdir -p neo4j/data
chmod 0755 runs/live_v3_export/helper
# Verify Neo4j's container user can write neo4j/data before starting.
docker compose -p rca-lab -f runs/live_v3/compose-vm.json up -d
```

The relocation script preserves the two declared Docker host mounts and refuses
other paths outside the owner's application root. It does not copy laptop
Neo4j data or launch containers. Review port bindings and firewall rules before
running `up`. Use `start` for a previously created matching lab instead.

After the complete lab is running, create a separate deployment registry:

```bash
"$PY" scripts/live_v3.py inventory --bundle runs/live_v3_export
```

This records new container IDs and images and checks CPU/memory limits against
the training registry. It requires the proxy to exist with zero delay. It does
not overwrite `configs/resources_sockshop_v3.yaml`. Registry creation alone
does not establish equivalent classifier accuracy on another host.

## Three terminals

In each remote terminal, set `PY` and change to the same application directory.
Run exactly one controller and no legacy `monitor.py` or `collect.py` writer.

```bash
# Terminal 1: collection, policy decisions, owned repair and recovery checks
"$PY" scripts/live_v3.py serve

# Terminal 2: readable events and optional narration
"$PY" scripts/live_v3.py chat --env-file pipeline/.env

# Terminal 3: interactive policy and scenario selection
"$PY" scripts/live_v3.py inject
```

The same commands work with `$py` on Windows. Use `--local-narration` in
Terminal 2 to avoid external calls. Groq narration uses the existing local
`.env` settings and receives only diagnosis, confidence and controller outcome
fields. It receives no raw logs, private scenario labels or executable tools.
Configure Neo4j with `NEO4J_URI`, `NEO4J_USER` and `NEO4J_PASSWORD` in the shell.
The original local defaults are retained for the isolated lab.

Terminal 3 accepts `policy dqn`, `policy dp`, `policy voi`,
`policy expected-sarsa`, `policy two-step-sarsa`, either `-hybrid` variant,
`policy random-valid` or `policy expanded-rule`. The default is `dqn`.
Representatives come from validation, never from selecting the best test seed.

Choose one of these scenarios:

| Input | Condition |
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
| `catalogue_db_payment_cpu` | Catalogue database stop plus payment CPU contention |

Wait for confirmed recovery before queueing another incident. `stop` exits
Terminal 1 at a safe incident boundary. Closing Terminal 2 only closes the
viewer. Its API provider cannot execute actions.

In Neo4j Browser, use the v3 namespace so the original graph and earlier v2
demo nodes do not appear in the same view:

```cypher
MATCH (a:LiveV3Resource)-[r:CALLS]->(b:LiveV3Resource) RETURN a,r,b;
MATCH (n:LiveV3Resource) WHERE n.anomaly_flag=true RETURN n;
```

Run `healthy` first to establish a fresh graph and baseline before presenting
a fault. Terminal 2 is a narration viewer; policy and injection commands belong
in Terminal 3. The adapter does not ask the LLM to select shell commands.

To run a single case directly, with no other controller active:

```bash
"$PY" scripts/live_v3.py run --case user_stop --policy dqn
```

## Repair and interruption

Repair requires a diagnosis at 90% model confidence, an exact match to the
injector-owned cause set and purchased evidence supporting each mechanism.
Stopping and CPU contention share a payment root, but require different paid
support before selecting their recorded recovery operation. For the pair,
both roots and both supporting probes are required. Private ownership records
are repair constraints, never policy inputs.

The controller starts exact stopped containers, terminates only leased helper
processes, or resets the owned proxy delay. A wrong, partial or deferred
diagnosis triggers injector cleanup and is not reported as agent repair.
The controller checks five consecutive groups of fresh auth, semantic checkout
and shipping-health operations, running containers, zero proxy delay and memory
release where applicable. Shipping establishes availability, not fulfilment.

An interruption leaves the transaction in `runs/adaptive_v2/lab/blocked-lab.json`.
After confirming the controller has exited, use the same bundle and registry:

```bash
"$PY" scripts/live_v3.py recover
```

Recovery refuses a potentially live lock owner and preserves a failed recovery
gate. Do not delete journals or recreate containers to bypass it.

## Verification records

`scripts/verify_live_v3.py` runs each scenario once with live DQN. After recovery,
it evaluates all nine policy options against that fresh public window. Those
additional evaluations are shadow replay, not nine independent physical
experiments or nine verified live repairs. Each policy can also be selected
individually in the terminal for a fresh physical run.

Receipts, original measurements, purchased responses, model identities, source
snapshots and recovery checks stay under `runs/live_v3*`, outside benchmark
datasets. Accuracy failures remain visible even when cleanup succeeds. GCP
readiness requires a rehearsal on the actual VM; local checks cannot certify it.
