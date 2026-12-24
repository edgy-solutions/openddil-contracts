# ADR-0036: Failure detectability and degraded-mode behaviour

## Status

Accepted — 2026-08-11. **Standing engineering position.** Like ADR-0035,
this consolidates behaviour the system already has and states the rule
that produced it. Unlike ADR-0035, it also carries a **register of
failure modes with no detection story**, which is new and is the point.

## Context

The most expensive class of defect in this project has not been a wrong
answer. It has been a **failure that looks exactly like success**.

`PRINCIPLES.md` records the family; four instances, all found the hard
way:

| | looks like | actually is |
|---|---|---|
| DDS QoS mismatch | a quiet topic | no subscription match |
| a site with no feed | a broken deployment | a site with no feed |
| the edge→HQ buffer probe | a caught-up link | a consumer group that never existed |
| a chart template's header | a rendered component set | two components described and never built |

Each pair is byte-identical from the observer's position. The shape
recurs because *"nothing arrived"* is the natural rendering of both
success and failure, and because the innocent reading is always the
comfortable one.

The buffer probe is the sharpest instance and the reason this ADR
exists. `edge_buffer_monitor.py` queried consumer group `bridge-group`;
the bridges commit under `bridge-group-<edge_id>`. The probe's own
documented contract was *"returns 0 if the group has not committed any
offsets yet."* So it returned **0 on every cluster, for months**, while
the DDIL buffering it was measuring worked correctly the entire time.
Nothing errored. Nothing warned — probe failures logged at DEBUG, which
is invisible at the default level. And `0` was always plausible.

The consequence is worse than a wrong number: **the buffering claim was
unverifiable rather than wrong.** An unverifiable claim cannot be argued
with, and it had been quietly load-bearing for the arc's central
demonstration.

A second, inverse instance arrived the same week. Extra "what did the
policy actually see?" rules were added to a Rego policy *specifically to
avoid a silent-absence trap* — so a `false` decision could be told apart
from a policy that never received input. Those rules returned strings and
arrays; the authorizer's `Is` API errors the entire query if any
requested decision is non-boolean. Every query failed with `undefined
results`, for six iterations, while the bundle had loaded and the policy
was working correctly the whole time. **The anti-silent-absence machinery
produced a loud failure that masked a success** — the mirror image, and
the reason clause 6 below exists.

Separately, ADR-0022 stated severance tolerance for the data plane. Three
other planes were later found non-tolerant — presentation (ADR-0032),
detection (ADR-0034), and a third instance (`cm-service`) surfaced by
[AUDIT-2026-08-08](AUDIT-2026-08-08-severance-tolerance-inventory.md).
All three were found *by accident, from unrelated investigations*. Those
are the same disease as the probe: a property that is claimed, not
implemented, and whose absence produces no signal.

## Decision

**A failure mode is either detectable or registered as undetected. There
is no third state.**

Six clauses, each earned.

### 1. A probe fails distinguishably from its own zero

An instrument whose failure mode is indistinguishable from its healthy
reading is not an instrument. Absence, misconfiguration, and
nothing-to-report must produce different outputs.

Implementation contract, as shipped in `edge_buffer_monitor.py`:

- **Raise on absence rather than returning a value.**
  `BridgeGroupAbsent` is raised when the configured group has committed
  nothing on the bridge topics — and the exception message names the
  likely cause (`the bridge commits under 'bridge-group-<edge_id>'`), so
  the log line is a diagnosis rather than a symptom.
- **Write a sentinel the consumer cannot mistake for data.**
  `LAG_UNKNOWN = -1`, deliberately negative, with `probe_healthy = False`
  written alongside. *A UI showing `-1` prompts a question; a UI showing
  `0` ends one.* Rendering that sentinel legibly is ADR-0035 class 2.
- **Warn at WARNING, deduplicated.** A signal suppressed by default is
  not a signal; and a permanent error emitted 30×/min trains readers to
  filter it exactly as a permanent `0` trained them to trust it.
  `_warn_once` keyed per failure cause.
- **A genuinely healthy zero must still travel the normal path.** A
  caught-up bridge *has* committed offsets and returns `0` through
  `_probe_bridge_lag`'s ordinary return — so the two cases are
  distinguishable at the source and must stay distinguishable at every
  hop above it.

### 2. Absence is never rendered as nominal

The presentation-side rule is ADR-0035's; it is restated here as an
obligation on the *producer*, because a sentinel that no consumer honours
is decoration. A probe that writes a not-a-reading value owns a
consumer-side check that the value is rendered as not-a-reading.

### 3. Fail closed where authorization or labelling is involved

Where a decision gates access, an error is a deny. Where enforcement
depends on data completeness, **label first, enforce second — never the
reverse** (`PRINCIPLES.md` §Ordering; ADR-0029 §7): turning on
enforcement against partially-labelled data silently blanks legitimate
results, and an operator cannot tell that screen from correct
enforcement. Completeness is a hard gate before enforcement, not a
parallel workstream.

Current state, stated plainly rather than aspirationally: Arc 1 runs
**open-access** with the policy sidecar deployed and deciding nothing
(ADR-0032). Deny-unlabeled is designed, fenced, and **not enabled**. This
clause is a rule governing how it lands, not a description of a control
that is live.

### 4. Severance is a degraded mode, not an error

A tier that presents, decides, or detects must be able to do so from what
it locally holds (`PRINCIPLES.md` §Locality). Under severance the
expected behaviour is *continued local operation plus an honest statement
of what is unreachable* — not an error state, not a blank screen, and not
a frozen last-known view presenting as current.

The corollary for new work: when adding any capability, ask which tier it
must work at when the link above is cut, and whether its inputs are
there. **"It reads from the parent" is the failure, whatever the plane is
called.**

[AUDIT-2026-08-08](AUDIT-2026-08-08-severance-tolerance-inventory.md) is
this clause's annex — every service, its tier, its reads and writes, its
external runtime dependencies, and its tolerance classification
(`TBC` / `TBB` / `NT`). Its own scope limits stand: the table is derived
from charts and source, **not from observed behaviour under an actual
sever**, and egress/overlay components are out of its scope. The
per-tier resolution for the four `NT` rows is GD-08 (in-arc).

### 5. Every failure mode has a detection story, or a register row

The methodology claim in the audit — *"three lucky finds is not an audit
methodology"* — generalizes. A failure mode is documented with **how it
would be noticed**, in one sentence, naming the signal. If no such
sentence can be written, the mode goes in the register below, which is
the honest outcome and a schedulable one.

A note that identifies a hazard and ships anyway is a confession, not a
control (`PRINCIPLES.md` §A documented hazard is not a mitigated one).
One of three must accompany it: change the default, open a tracked row
naming the replacement and the trigger, or add a pre-flight check that
fails with the real reason.

### 6. Observability is part of the system and inherits its verification burden

A diagnostic that has not been seen to produce a **correct** reading is
not yet a diagnostic. A guard that has not been seen to **fail** is not
yet evidence — both replacement checks after the YAML-separator defect
were run against the unfixed artifact and confirmed red before being
trusted (`PRINCIPLES.md` §Match structure, not prose).

This clause is not symmetric decoration on clause 1. It is the lesson of
the Rego instance: hardening added to avoid a silent failure is new code,
and new code fails. The buffer-monitor fix itself was verified against a
real cluster before/after — `0 0 0 0 0` versus `30 65 97 130 165` against
a broker-confirmed `32 66 99 132 165` — which is the standard, not an
unusual level of rigour.

## Register — failure modes with no detection story

Open rows. Each is a mode that would currently pass unnoticed, or whose
detection is weaker than the claim it supports.

`Status: open`

**UD-1 — The severance detector depends on the uplink whose loss it
detects.** *Restated 2026-11-11: the probe described here was
replaced on 2026-10-05 (openddil-projector 556d4ec). The flag is now
derived from local observables, as the fix shape below asks: the
`LinkReachability` class (`openddil-projector/src/edge_buffer_monitor.py:196`)
reads the relay group's own commits and lag, with a sever threshold
(`LINK_SEVER_AFTER_S`, `:100`) and restore hysteresis. The rest of
this paragraph is the record of the old probe. The row stays open until
a severance rehearsal reads the new flag; see FOLLOW-UPS.md,
"hq_link_severed tracks the simulator, not reachability".*
`edge_buffer_monitor._probe_hq_link_severed` read the
toxiproxy API at a **root-tier** service. Its companion lag probe reads
the tier's own broker and works while severed; the link probe does not.
Observed in rehearsal on a pre-0.1.42 build: the link-down flag appeared
correctly at +20s and **flapped back to `false` at +80s**. The buffer
count is the load-bearing signal and it is locally sourced, so the
severance proof holds — but the flag beside it is a clause-4 violation
inside the very mechanism that demonstrates clause 4. Recorded in
`PILOT-RUNBOOK.md` §5 as a caveat operators must report on; recorded here
as an open failure mode. *Fix shape: derive the severed state from local
observables (bridge produce failures, lag derivative) rather than from a
remote control-plane read.*

`Status: open`

**UD-2 — No classification in the severance inventory has been observed
under an actual sever.** The `TBC`/`TBB`/`NT` table is a reading of
charts and source. It is almost certainly right and it is not evidence.
The pilot runbook's rung (iii) produces the first real observation, for
**one** service set at **one** site. *Closing shape: fleet rollout
re-runs the ladder per site; until then the table's status is "derived",
and it says so.*

`Status: open`

**UD-3 — Egress and overlay components are outside every tolerance
sweep.** Deployment-overlay components are not core chart, were excluded
from the 2026-08-08 audit by scope, and have no equivalent inventory.
Whether a customer egress connector degrades honestly under severance is
currently unknown rather than known-good. *Closing shape: the same table,
run over the overlay's component classes via the public manifest, so the
sweep is expressible without naming private material.*

`Status: open`

**UD-4 — A pre-sync zero on the buffer tile.** ADR-0035 IH-1, restated
here because its *cause* is instrument-side: the surface has no way to
distinguish "no reading yet" from "a reading of zero" because nothing
distinguishes them in what it receives before the first shape sync.

`Status: open`

**UD-5 — Middleware-participation health has no observable yet.**
ADR-0030 records the DDS class's characteristic trap as an architectural
requirement: **QoS mismatch fails silently** — no match, no data, no
error — so discovery/matching state must be a first-class observable and
data flow alone is not a health signal. The requirement is recorded; the
observable does not exist, because the participation sidecar does not
exist. Registered so the sidecar cannot ship without it and call the
silence nominal.

`Status: open`

**UD-7 — A resource failure can manifest on a component that did not cause
it.** *(Found 2026-08-12; the chart instance is fixed, the class is not.)*

The NFS escape hatch swapped a PVC for an `emptyDir` and, in doing so,
dropped the size bound the PVC path carried — the branches rendered
`emptyDir: {}` while `persistence.redpandaSize` / `restateSize` bounded the
`volumeClaimTemplates` they replaced.

**The detectability problem is not the missing field; it is where the
failure surfaces.** An unbounded `emptyDir` is charged against the *node's*
ephemeral storage with no cap. A broker filling that disk triggers kubelet
eviction **across the whole node**, and eviction selects victims by usage —
so the pods killed are frequently **not** the pod that caused it. The
operator sees unrelated components dying on a node where nothing local looks
wrong, and the component actually at fault may survive.

Every clause-1 instinct fails here, because they all assume the failing
component is the one to instrument. **The signal has to be sought at the
node, not at the victim**, and nothing in this system currently looks there.

*Detection story, as required by clause 5 — partial, which is why this is a
register row and not a closed item.* `sizeLimit` (chart 0.1.46) converts the
node-wide, misattributed failure into a **pod-local, correctly-attributed**
one: the offending pod alone is evicted, for a legible reason. That is a
real improvement and it is **not detection** — nothing yet *reports* node
ephemeral-storage pressure, and the other 21 `emptyDir` volumes in the chart
are bounded by construction rather than by policy, which is an argument, not
an observable.

*The generalizable half, which outlives this chart:* **an escape hatch that
silently drops a constraint is a second failure mode hiding inside a
workaround for the first.** The hatch was added to fix `ENOLCK`
CrashLoopBackOff on NFS clusters and it does that correctly; nobody noticed
it also removed a bound, because **the removal is invisible in the diff that
adds the branch** — the new code is all additions, and the constraint that
disappeared lived in the path not taken. Any conditional that substitutes
one mechanism for another should be read for *what the replaced path was
carrying*, not only for what the new path does.

`Status: open`

**UD-6 — Undetected-failure coverage is itself unaudited.** This register
was assembled from known findings, not from a systematic pass over the
component set. It is a starting inventory. *Per `PRINCIPLES.md`
§"Not found" is not "cleared": the absence of a row is not evidence that
a component has no undetected failure modes.*

*Amended 2026-12-23 (anchor: openddil-helm master 2e277ee, the chart's
default render; the service repositories at their default branches on the
same date):* **a first pass over every workload in the default render.**
This is a reading of charts and source, so it can say what would go unseen
but not that it has gone unseen anywhere (ADR-0037 §1: a finding document
derived from source cannot prove runtime behaviour). It is one row per
workload, not one row per failure mode, and it stops at the first mode found.
UD-6 therefore stays open. "Read" means the code path was read; "inferred"
means the row rests on chart configuration, names or documented third-party
behaviour.

Two facts apply to every row:

- **The chart scrapes no metrics.** No ServiceMonitor, PodMonitor or scrape
  annotation appears in the templates, so every counter a service exports
  is read by no one unless someone looks.
- **The checks that see a stalled pipeline are run by hand.**
  `scripts/check-advancing.sh`, `scripts/check-subscription-liveness.sh` and
  `scripts/check-topic-partitions.sh` (openddil-helm) are called by no
  workflow. `check-advancing.sh` names its pods by a fixed release prefix,
  and it covers two edges, not three.

| Workload | Would go unseen | Check that would see it | Row | Basis |
|---|---|---|---|---|
| sensor-ingest (per edge) | No input at all, for example a wrong port or a silent sender. The liveness probe fails only when input grew and output did not, and there is no readiness probe. | Hand-run `check-advancing.sh` (two edges only). Shape: an input-arrival check per edge. | UD-14 family | inferred: source not in these repositories |
| redpanda-connect (per edge) | Every message failing its mapping. The chart says the mapper's configuration, which ships in the runtime bundle, routes unparseable records to `ingress-dlq` on the same broker. The stall probe sums `output_sent` over every output, so the dead-letter output counts as output, and nothing reads `ingress-dlq`. | Hand-run `check-advancing.sh`. Shape: a dead-letter rate check, or a probe that counts the primary output only. | UD-8 family | inferred: the routing rests on the chart's comment (`openddil-demo/templates/edge.yaml`, the produces-topics annotation); the probe's sum was read |
| faust-edge (per edge) | Already UD-14: silent at `1/1 Running`, with no probe. A second mode: a unit whose step raises on every sample is logged and skipped, so it writes nothing while the process lives. | Shape: an output-advances-while-input-advances liveness check, as sensor-ingest has. | UD-14 | read |
| edge-hq-bridge (per edge) | A consumer that stops consuming. The stall probe passes "input idle" as healthy, and it also passes when the metrics cannot be read, for example while the relay gate loops on a wrong destination. | Hand-run `check-advancing.sh`. Shape: source-side consumer-group lag that grows. | UD-14 | read |
| projector (per edge) | One topic consumer's task raising. Each consumer is a bare task, and the process waits only for the stop signal, so that topic stops projecting while the process stays up. The exception surfaces only at shutdown, where it is gathered and dropped. | Shape: task supervision (a dead task ends the process), plus a liveness probe. | none (UD-11 is a different mode) | read |
| electric-sync | Replication from postgres-hq stalling while the HTTP API keeps serving the shapes it already holds. There is no probe. | Shape: a probe on the sync service's replication status. | UD-4 related | inferred |
| restate-hub | It is never invoked. It serves a saga service on its port, but the chart gives it no Service, and nothing registers it with the Restate server, so it reads as a running component. | Shape: a check that every Restate-serving deployment is registered. | UD-9 shape | read |
| cm-service | Restate no longer invoking it. Its producer-health probe can fail only after a produce was attempted, so a starved input reads as healthy. | Hand-run `check-subscription-liveness.sh` (STALLED). | UD-10, UD-12 family | read |
| asset-registry-service | Every event failing to decode, for example a schema mount problem. Each failure is logged at DEBUG under a chart log level of INFO, and its output topic stays empty. There is no probe. | Shape: a decode-failure ratio, exposed and checked. | none | read |
| logistics-fusion-service | Already UD-13: records dropped before any produce, while the 30-second emit timer keeps output advancing past the producer-stall probe. | As in UD-13. | UD-13 | inferred: source not in these repositories |
| projector-hq | A handler raising. The error is logged and counted, and the offset is committed past the record, so the row is lost for good. The counter is not scraped. | Shape: an alert on the handler-exception count. | UD-8 family | read |
| frontend | A missing or malformed deployment description. The app renders its built-in default, a root with no tiers, edges or link status. The render guard checks the ConfigMap, not what the browser loaded. | Shape: an in-browser "configuration not loaded" state, plus an end-to-end fetch. | UD-9 family | read |
| logistics-sim | Running but matching no asset profile, so it publishes nothing. The sensor view then falls back to seeded values, which the chart's own comment calls keeping the demo looking alive. | Shape: synthesized values marked as such, plus a check that the element telemetry topic advances. | UD-4, clause 2 related | inferred: source not in these repositories |
| faust-regional (per region) | Every source dying. The heartbeat emits a fleet summary every 30 seconds, stamped now, from whatever its table holds, so the rollups keep advancing and `check-advancing.sh` reads them as green. | Shape: an input-freshness field (the newest source time) in the summary. | none | read |
| restate-server | A compressed batch on a subscribed topic that its Kafka ingress cannot read. The ingress task dies and restarts forever, and fusion gets no invocations while the pod reads Running. There is no probe. The chart's own comment records this behaviour. | Hand-run `check-subscription-liveness.sh` (STALLED). | none | read (chart comment) |
| redpanda (each edge, and hq) | A filling data volume. Readiness runs a cluster health check and liveness opens a socket, so neither sees free space, and several topics keep data forever. | Shape: a free-space check on the volume. | UD-7 (the emptyDir variant) | inferred |
| postgres-hq | WAL piling up behind an inactive logical replication slot. `pg_isready` sees nothing until the disk is full. | Shape: a replication-slot lag check. | none | inferred |
| images-pullable hook | A revoked credential or a removed image reference on a node that already holds the image. Each probe container pulls with `IfNotPresent`, so the Job passes without asking the registry. | Shape: `Always` on the probe containers. | none | read |
| redpanda-auto-create-off hook | Topics that auto-create made before the flag was set. The hook sets the flag and reads it back, but takes no census of the live topics. | Shape: a census of live topics against the spec list. | none | read |
| cm-service-bootstrap hook | A failed subscription list. It returns an empty list, so the prune deletes nothing, and a failed delete only logs a warning. The Job succeeds, its log is deleted, and a retired subscription survives. | Shape: the prune fails the Job when the list or a delete fails. | UD-12 | read |
| logistics-fusion-bootstrap hook | As the cm-service-bootstrap row: a failed subscription list prunes nothing, and the Job succeeds. | As in the row above. | UD-12 | inferred: same library as the cm-service hook |
| topic-init (per edge) | A failed config change on an existing topic. `topic create` and `alter-config` both end in `\|\| true`, so a topic keeps its old compression, the Job succeeds and its log is deleted. That feeds the restate-server row above. | Shape: a read-back of the topic's config that fails the Job. `check-topic-partitions.sh` reads partition counts only. | none | read |
| topic-init (hub) | A topic whose create failed. The drift check prints it as missing but never fails the Job, and auto-create is off. | Hand-run `check-topic-partitions.sh` (MISSING). | none | read |
| postgres-schema-init hook | A destructive migration. "Expand-only for one release" is a comment, not a check, and a rollback has no schema stage, so old pods meet a dropped or renamed column. The projector logs each failed write and skips it. | Shape: a migration lint that rejects destructive statements. | none | read |

Not covered by this pass: the tier-node and egress workloads, which are not
in the default render; and the internals of the sync service and the broker,
whose rows rest on their documented behaviour. Rows marked "none" in the Row
column are candidates for register entries of their own. Whether each one
becomes an entry is not decided here.

`Status: open`

**UD-8 — A message rebuilt field by field drops what it was never told to
carry, and the loss is invisible at the seam.** *(Found 2026-09-05, three
times in one night, in three separate components. All three instances fixed;
the class is not.)*

Adding coalition releasability labels to the wire (ADR-0029 P0/P1) required
every hop to carry them. Three hops did not, for the same reason and with
the same signature:

| Component | Site | What it drops |
|---|---|---|
| prognostics derivation | builds a fresh `EntityTelemetryEvent` field by field | anything not explicitly assigned |
| cm-service | `_dict_to_record` — a hand-written constructor whose inverse is `dataclasses.asdict` | any dataclass field added later |
| cm-service | `_recompute`'s preservation block, around a `record → proto → record` round-trip | any field the proto does not carry |

**None of the three produced an error, a warning, or a log line.** The
consumer receives a message with no label and **cannot distinguish "the
source had none" from "a hop lost it"** — which is exactly the distinction
the ADR-0029 §7 completeness gate exists to make one layer down, and exactly
the distinction the gate cannot make when the loss happens upstream of it.

**What makes this a detectability problem rather than a bug report:** the
symptom appears on the WRONG COMPONENT. With ingress, projector, fusion and
cm-service all correct, `telemetry_latest_state` and `asset_cm_state` went
fully labelled while `asset_logistics_status` sat at zero. Every instinct
points at fusion — it owns that table — and fusion was already fixed. The
actual gap was two hops upstream, in a derivation engine nobody had listed
as a participant, because **fusion does not consume `raw-sensor-stream` at
all**: its inbound handlers are `derived-sustainment`, `asset-cm-state` and
`asset-capability-snapshot`.

Same family as UD-7: the failing component is not the one to instrument.

**Two asymmetries are the deep cause, and both look like good code:**

1. **An automatic serialiser paired with a manual deserialiser.**
   `dataclasses.asdict` is total and free; its hand-written inverse is
   neither. A new field therefore serialises out correctly and vanishes on
   the way back in — and the round-trip only fails on the SECOND event for a
   given key, because the first is still in memory. Reading the serialiser
   tells you nothing about its inverse.
2. **A field-by-field copy reads as exhaustive and careful.** Nothing about
   the code says "incomplete"; it says the opposite. That is why review does
   not catch it and why the three instances were found by running a pipeline
   and noticing one table out of three.

**Detection shapes worth considering** (none built; recording the options is
the point of the row):

- A **conservation check** at each hop: assert the output carries every
  provenance field the input carried, generically, rather than per field.
  Cheap, and it fails on the hop that dropped rather than at the reader.
- A **proto-level round-trip test** per converter — cm-service has one for
  full state (`test_round_trip_preserves_full_state`), and it is exactly the
  right instrument; the gap is that nothing obliges a new converter to have
  one.
- **Making the copy exhaustive by construction** — `CopyFrom` the provenance
  submessage and then overwrite the fields the hop genuinely owns, rather
  than assigning a chosen subset. Inverts the default from *forget* to
  *carry*, which is the correct direction for provenance specifically.

The third is the real fix and is not a sweep: each site has a reason it
chose the subset, and ADR-0038 C4(a) already records the *opposite* hazard
for submessages (an all-default stamp asserts "stamped with nothing" where
absence means "unstamped"). So `CopyFrom` is right for a hop that is
**passing provenance through** and wrong for one that is **originating** it,
and telling those apart is a per-site judgement rather than a mechanical
edit.

`Status: open`

**UD-9 — A configuration setting whose consumer does not exist fails
silently, and the comment beside it is the only thing asserting it works.**
*(The tier-node INSTANCE was fixed 2026-09-05 — the dead `ELECTRIC_URL` and
its false comment are gone, the read upstream is driven by names the
entrypoint substitutes and fails on, and a cross-artifact check now asserts
the chart emits a config the frontend accepts. **The row stays open**, for
two reasons that are not the same as the instance: the CLASS has no
mechanical detection, and the pilot rung that should have caught this one
still verifies its two halves separately and infers the join. A fixed defect
and a check that could not have detected it are different facts, and only one
of them changed.)*
*(Found 2026-09-05 while inventorying the frontend for the tier-presentation
arc. Three instances; one is live-when-enabled and unfixed.)*

A setting that nothing reads produces no error at any layer. The template
renders, the container starts, the pod is Ready, and the behaviour is
whatever the default was. Every individual fact along the way is true.

**The instance that matters.** `tier-node.yaml` sets, on every tier's
frontend:

```yaml
env:
  # Targets THIS tier's Electric. No parent-hosted asset on the
  # critical path — the ADR-0032 §e corollary.
  - name: ELECTRIC_URL
    value: "<release>-tier-electric-<tier>:3000"
```

Nothing reads it. The application's `ELECTRIC_URL` is a TypeScript export
derived from `import.meta.env.VITE_ELECTRIC_URL` — a **Vite build-time**
value baked into the bundle by the Dockerfile — and a container env var
cannot reach a value that was compiled in. nginx proxies `/electric/` to its
own placeholder, which defaults to `electric-sync`: the ROOT's unprefixed
alias Service.

So a tier node's UI would read the **root's** store while the comment
asserts tier-locality, and the ADR-0032 §e corollary it cites would be
violated by the data path itself. Under severance it would keep showing the
root's data, because it was never reading the tier's.

**Blast radius is zero today** (`tierNode.enabled: false`) and becomes real
the moment Phase 3 turns it on — the same "real, inert, waiting for the
phase that enables it" shape as the reference specimen that could not
encode.

**Two prior instances, which is what makes this a class rather than a bug:**

- **GD-09's edit trap** — per-edge connect configs shipped in the bundle and
  read by nothing after the chart began generating them. The hazard recorded
  there was that the obvious repair is to edit the file you can see, which
  has no effect and no error.
- **VE-9's path filters** — notify triggers naming paths the bundle no longer
  carried, alongside paths it did carry that were not named. Incomplete and
  over-broad simultaneously, while reading as authoritative.

**Why detection is hard, and where it is not.** The general case is hard: a
setting is data, its consumer may be in another repository or another
language, and "is this read?" is a whole-system question. But the specific
case here is nearly free and was found by asking it once —

> **for each configuration value a template sets, name the file that reads
> it.**

An answer of "the application" is not an answer. `ELECTRIC_URL` had a
plausible-looking consumer (`ELECTRIC_URL` in the frontend source) that was a
DIFFERENT VARIABLE WITH THE SAME NAME, resolved at build time from a
different one. A grep for the name found it and confirmed nothing.

**Candidate mechanisms, none built:**

- A render-time check that every `env:` name in the chart appears in the
  corresponding image's source or entrypoint. Cross-repository, so it needs
  the sibling paths at CI time — the same constraint VE-9's candidate hit.
- A start-up assertion in the consumer: the frontend's entrypoint already
  fails on an unsubstituted placeholder (added 2026-09-05). The inverse —
  fail on an env var the entrypoint does not recognise — would have caught
  this one, and is a few lines. It has a false-positive cost (env vars set
  for other reasons) that needs thinking about before it is worth doing.
- Nothing, plus the discipline of naming the reader. Honest, and it is what
  found this — but it is a habit, and ADR-0036 exists to distrust habits.

**The asymmetry worth remembering:** a MISSPELLED setting and an UNREAD
setting are indistinguishable from the template's side, and both look
exactly like a correctly-wired one. The only difference is at the consumer,
which is where nobody is looking when they write the template.

**ADDENDUM 2026-09-05 — the existing check for this would pass, and the
proof artifact it guards would be false.** Checked after the row was
written, on the theory that the pilot ladder already covered it.

`PILOT-RUNBOOK.md` §4 rung **(i)** is headed *"The tier serves its own UI
from its own store."* Its procedure opens the UI, confirms assets load, then
runs `psql` **against the tier's postgres** and confirms one distinct
`edge_id`. **It verifies two things separately and infers the join.** Under
this row's defect the UI reads the root's Electric while the tier's store is
independently perfect — so both steps pass and the heading is false. Nothing
in the procedure observes what the UI is reading.

Worse, rung **(iii)** is the arc's proof artifact, marked *RECORD THIS*, and
its first capture is *"the UI stays live — reload the page while severed."*
The sever is toxiproxy on `hq-link`, which sits on the **Kafka** path; the
UI is reading the root's Electric over **HTTP**, which that sever does not
touch. **The reload succeeds for the opposite of the stated reason** — the
page survives because it never depended on the tier. A recording made today
would show the right picture and prove the wrong thing.

Captures 2–4 of that rung are `psql` and `rpk` queries and remain valid.
**Only the visual capture is invalid, and it is the one that gets
recorded.**

*The generalizable point, and it is the reason this addendum is longer than
the row it hangs off:* **a check that verifies A and verifies B and concludes
"A is joined to B" is not a check on the join.** Both rungs are well
constructed for what they measure. Neither measures the conjunction its
heading claims, and the conjunction is the whole property. Same shape as the
buffer probe recorded elsewhere in this ADR — except the observer here is a
human with the screen in front of them, and the screen looks right.

Both rungs now carry a warning citing this row, so the ladder cannot be
walked into innocently before the tier-presentation arc lands.

`Status: open`

**UD-10 — A tier node and the root share consumer-group names on a shared
broker, so the tier's detection plane goes silent after one burst and looks
perfectly healthy doing it.** *(Found 2026-09-05 by enabling one tier node
on the lab to red-check per-tier authorization. Pre-existing; not introduced
by that work. **Blocks the severance capstone.**)*

The tier's Restate registers its subscriptions against the **root-managed
edge broker** using the **same `group.id` the root's Restate already uses**:

```
root Restate:  kafka://openddil-edge-01/raw-sensor-stream
               group.id = cm-service-silver-edge-01
tier Restate:  kafka://openddil-edge-01/raw-sensor-stream
               group.id = cm-service-silver-edge-01      <-- identical
```

Observed on the running group:

```
GROUP    cm-service-silver-edge-01
STATE    Stable      MEMBERS  2
TOPIC              PARTITION  LAG  MEMBER-ID
raw-sensor-stream  0          6    restate-728a82bb…   <- one member holds it
```

**Two consumers, one group, one partition.** Kafka assigns the partition to
exactly one member; the other is a silent standby. Every tier subscription
collides the same way — `fusion-service-silver-*`,
`fusion-service-derived-*`, `cm-service-cm-events-*`.

**THE INVERTED-SEVERANCE PROPERTY, and it is the reason stopping short of a
green mattered by a wide margin.** *(Added on review; the original writing
of this row did not see it.)*

Cut the link, and **the root's consumer drops out of the group.** The
rebalance hands the partition to the tier, and the tier starts working. So:

> **The tier functions ONLY WHILE SEVERED, and freezes while connected.**

A severance recording against a tier in this state would pass — the UI would
serve live data while cut — and it would pass **because severance removed
the competitor**, not because the tier is severance-tolerant. That is
precisely UD-9's shape, and it is the most convincing false positive this
arc could have produced: the demo would be more compelling for being wrong.

**What it looks like from outside, which is the point.** The tier's
cm-service is `1/1 Running`. It logged a normal startup, processed a burst
during the rebalance, registered every asset it saw, and then received
nothing further. Its store holds **plausible, complete-looking, frozen
data**: 8 assets, correct edge attribution, sensible values — a snapshot of
the moment it briefly held the partition. Nothing errors. Nothing restarts.
No probe in the ladder distinguishes "this tier is processing" from "this
tier processed once."

**How it surfaced, which is an argument for the instrument.** The per-tier
completeness gate (`--tier`) reported **3 unlabelled `asset_cm_state` rows
at the tier while the root store was fully labelled**. Chasing those three
led here. Without a gate that asks each store its own question, the tier
would have read as healthy: its telemetry and logistics tables were fully
labelled, because those had been written during the same burst.

*That is the gate earning itself on its first run against a real tier, and
it is worth noting the shape:* **the three unlabelled rows were not the
defect — they were the only externally visible trace of it.**

**CORRECTION — this is consumer ownership, not broker location.** The first
writing of this row framed it as an ADR-0032 §a question about whose broker
it is. That was wrong in a way worth keeping visible: **the broker is
already at the edge.** `redpanda-edge-01` runs where the tier runs, so its
placement is fine and severance-tolerant physically. Nobody should read this
row and conclude the fix involves moving brokers.

The defect is a **cross-tier CONSUMER on a tier's raw stream.** §a stands
unchanged; its actionable form is:

> **No consumer above a tier reads that tier's raw streams. Parents consume
> derived state through the bridge.**

**THE GROUP-SUFFIX PATCH IS REJECTED, and for a sharper reason than "it
leaves the design undecided".** Distinct group ids make **both** consumers
receive **every** message. The tier then computes severity for this edge and
the root computes severity for this edge, independently, from one raw
stream — **two severity truths for one asset, arbitrated by whichever
projector wrote last.**

That is the two-truths disease this project has killed on sight every time
it appeared — two authz corpora, two read paths, two policy stores — and it
would arrive in the DETECTION plane wearing a one-line config fix. The
symptom would vanish and the disease would be worse, because a frozen tier
is at least detectable and a silently-arbitrated severity is not.

**The fix is a cutover, not a rename** — see §Detection cutover below.

**Consequence for the capstone, stated plainly.** A severance recording made
against a tier in this state would show the UI serving data while severed —
and the data would be a frozen snapshot that was never going to change,
severed or not. **It would pass for the same reason UD-9's version passed:
the thing being severed was not the thing the screen depended on.** The
severance capstone is blocked on this, not on the per-tier PDP work, which
is complete and verified as far as the decision path goes.

**Detection shapes, none built.** The honest one is cheap: a tier's
projector or cm-service reporting *time since last processed message*, and
the ladder asserting it advances. Liveness of a stream is not liveness of a
pod, and every probe currently in the ladder measures the second.

### Detection cutover — the fix, landed 2026-09-05

**When an edge gets a tier node, the root's downward subscription for that
edge RETIRES**, and the root consumes that edge's **derived** state through
the bridge instead: `asset-logistics-status` and `asset-cm-state`, with
releasability labels already stamped by the tier's own fusion and
cm-service.

That is **ADR-0026's rule — coupled interim mechanisms retire together —
applied to the detection reachback.** The root's direct subscription *was*
the interim: detection ran once, centrally, because no tier had a detection
plane of its own (ADR-0034). Tier-local detection is its replacement, and a
replacement that leaves the interim running is not a replacement.

Deployment-configured, and derived from ONE predicate
(`openddil.isTierManaged`) read by both the root's subscription list and the
bridge's topic list — so the two cannot disagree about which edges those
are.

**The topic names at HQ do not change**, only the producer: the root's
HQ-cluster fusion subscription needed no edit at all. The root reaching down
became the tier publishing up.

> **CORRECTION, 2026-09-05, from the severance red-check.** The sentence
> above originally also claimed *"the root's projector ... needed no edit at
> all."* **That was false, and it was the load-bearing error.** The root's
> per-edge projector still reaches down. See **UD-11**. The cutover as
> landed covers the DETECTION plane only; the PROJECTION plane was left
> reaching into the edge, and this ADR asserted otherwise for a day.

**Resolves GD-08 for tier-managed edges as a side effect**, which is a sign
it is the right cut rather than a workaround for the symptom.

Guarded mechanically (`check-tier-config.sh`): no edge may appear in both
the root's list and the tier-managed set, the bridge must carry derived
state whenever the root stops computing — *otherwise HQ loses that edge
entirely, a silent hole in place of a duplicate one* — and with no tier node
the root's list must be unchanged.

`Status: fixed 2026-09-05`

**UD-11 — The detection cutover retired the subscription and left the
projector reaching down; a severance red-check found it, and the guard
written for the cutover could not.** The root stops *detecting* for a
tier-managed edge (`$cmEdgeClusters` excludes it, Restate holds no
`cm-service-silver-edge-01`), and this was verified live. But
`openddil-projector-edge-01` — a **root-owned** Deployment writing the
**root's** store — still runs, still points `KAFKA_BROKERS` at
`openddil-redpanda-edge-01:9092`, and reaches it **directly, bypassing
toxiproxy**. `openddil.isTierManaged` is consulted in exactly two places,
the bridge's topic list and the subscription list. The per-edge projector
Deployment is not one of them.

**How it was caught, and why nothing else would have caught it.** With
`hq-link` severed the tier's `telemetry_latest_state` advanced — 15:43:11 →
15:44:34, tier severity still computing at 1–3s lag — and **the root's view
of edge-01 advanced with it, matching to the microsecond.** The root was not
holding stale data through the cut; it was being fed live through a path the
cut does not touch.

Before the sever, the root's edge-01 rows read `lag_s = 0` with no Restate
subscription, and **I read that as proof the bridge was carrying them.** It
was not proof. It was consistent with the bridge, and equally consistent
with a second feed nobody had retired. *Freshness identifies no provenance —
it is exactly the observation that cannot distinguish two live sources.*
Severance is what separates them, which is the whole reason this check was
demanded before the recordings rather than after.

**The guard is the sharper half of this row.** `check-tier-config.sh`
asserts the root's `CM_EDGE_CLUSTERS` excludes tier-managed edges and passes
— correctly, and uselessly. It was written from the same understanding that
produced the defect, so it inspects the half that was fixed and is blind to
the half that was not. *A guard authored alongside a fix inherits the fix's
blind spot; it can only fail if the fix regresses, never if the fix was
incomplete.* That is a different property from being wrong, and it is why
the live red-check is not redundant with the render-time guard.

**FIXED AND VERIFIED 2026-09-05.** The fix is a REPOINT, not a gate. Gating
alone would have left HQ **empty**, because on the HQ broker
`telemetry-latest-state` had a high-watermark of **0** — never produced to —
so every row HQ held for this edge came from the downward projector. The
bridge now carries that topic for tier-managed edges, which gives
`projector-hq`'s existing and until-then idle subscription something to
read. One writer per edge, and for a tier-managed edge it sits behind the
bridge.

Verified by `check-severance-acceptance.sh edge-01`, all four green:

| | assertion | measured |
|---|---|---|
| (a) | tier serves its own fresh data | advanced `17:09:17` → `17:11:49` while isolated |
| (b) | tier severity still computing | 3s old |
| (c) | **HQ goes STALE, not empty, not fresh** | frozen at `17:09:21.822678`, **identical across two samples 40s apart**, 149s behind, 8 rows retained |
| (d) | heal converges | `17:09:21` → `17:10:10`, drained in 6s |

**CORRECTION 2026-09-05, before the claim aged a day.** An earlier writing
of this row said (c) had settled that `asset-registry-service` was not
reaching into the tier's broker, on the reasoning that HQ could not have
frozen otherwise. **That inference was invalid, and the service IS reaching
down** — group `asset-registry-edge-01`, `Stable` on the tier's broker. It
simply does not write `telemetry_latest_state`, so freezing that table said
nothing about it. `openddil-faust-regional-region-east` is reaching down
too, group `region-region-east-source-edge-01`, also `Stable`.

**What (c) established is narrower than "one writer at HQ": HQ's FLEET view
has exactly one writer and it is behind the bridge.** The regional rollup
tables and the asset registry have their own writers and their own paths,
and those paths still descend into a tier-managed edge. The retired
projector's group `projector-telemetry-latest` reads `Empty`, which is
UD-11's fix visible from the broker side — that part holds.

*The general lesson, and it is the one this corpus keeps relearning:* a
severance froze the table it was watching, and the table it was watching
was not the whole of what crosses the boundary. **A cut proves something
about the paths that feed what you measured, and nothing about the paths
that feed what you did not.** The enumeration was the weaker instrument and
was still the one that found these two.

**(c) is also the exactly-one-writer proof FOR THE FLEET VIEW, and for that
table it is stronger than the enumeration that preceded it.** An inventory of pods that read an edge
broker and write the root store is a list of the reachbacks someone thought
to look for; a frozen HQ under a complete cut is a statement about all of
them. It settled an open question the enumeration could not: whether
`asset-registry-service`, which carries an `ASSET_REGISTRY_EDGES` list of
edge brokers while pointing `KAFKA_BROKERS` at HQ, was actually reaching
down. If it had been, HQ could not have frozen.

The control is what makes it evidence: **peer edge-02 stayed fresh at HQ
(1s) throughout.** Without that, a stopped projector, a wedged HQ broker or
a dead postgres would each present as "the severed edge went stale" and
pass.

`Status: fixed 2026-09-05`

**UD-12 — Subscription bootstrap creates and never reconciles; the root
hides it, the tier accumulates it.** `register_subscriptions.py` (both
services) has no delete path — it registers a desired set and never removes
what is absent from it.

- **At the root this is invisible**, because
  `hook-restate-wipe.yaml` deletes the root's Restate PVC on every
  install/upgrade when `restate.ephemeralOnUpgrade` is true. Wipe-and-
  recreate *is* reconciliation, by the blunt route. **So UD-10's retirement
  currently holds by way of a flag that knows nothing about tiers**, and the
  chart's own comment documents `false` as the prod-like setting. Set it,
  and the cutover silently stops retiring anything — with
  `check-tier-config.sh` still green, since it reads the rendered list and
  not the live subscription set.
- **At the tier it is plainly visible**, because the wipe hook covers only
  `<release>-restate-server` and not `<release>-tier-restate-<id>`. Observed:
  **14 subscriptions across 7 distinct (source, sink, group) triples — every
  one duplicated exactly ×2**, one copy per upgrade the tier has seen.

Same group id, so today this is two members of one group on a one-partition
topic: one holds it, one idles, output is correct. **The cost is that it
rebuilds UD-10's own mechanism inside the tier** — a rebalance with a
partition to hand around on every membership change — and it grows by one
copy per upgrade with nothing that will ever report it.

**FIXED AND VERIFIED 2026-09-05.** `prune_subscriptions` deletes both
strays (owned, not desired) and duplicates, scoped by consumer-group prefix
so cm-service and fusion do not delete each other's. The tier's shell
bootstrap is replaced by `register_tier_subscriptions.py` running the same
library the root runs — *the tier is not a different kind of node, so its
bootstrap is not a different kind of program*, and the divergence was never
a decision, just a reimplementation in a language with no JSON parser to
hand.

Observed on the first run against the lab tier: **14 subscriptions in, 7
duplicates deleted by id, 7 kept.** Six unit tests, most asserting what must
SURVIVE — deleting too much is quieter than deleting too little, and the
case that would hurt most is fusion's `fusion-service-cm-state-hq`, which
shares the ownership prefix and carries every tier-managed edge's CM state
INTO the root. Omitting it from the desired set would have pruned it.

`Status: fixed 2026-09-07`

**UD-13 — Fusion discards DIS-sourced telemetry on a premise that expired,
so the tactical→sustainment crossing reaches the read model and never
reaches severity.** `on_proprietary_update` opens with:

```python
# Skip DIS-sourced events — they have no sustainment fields.
if "DIS" in src.upper():
    return
```

That was TRUE when written. It stopped being true on 2026-08-19, when the
appearance-bits mapping gave DIS-sourced events an `operational_state`
carrying `health_state` and `power_state` — the very axis ADR-0039 calls
the crossing from the tactical plane into the sustainment one.

**Measured 2026-09-07, driving one asset with the new per-asset damage
lever:** `dis:1:1:1000` reached `HEALTH_STATE_FAULT` in BOTH the tier store
and HQ — so the chain damage → appearance bits → Stage 1 → Bloblang →
health axis works end to end. Fusion recomputed that asset (`rev=4294,
trigger=telemetry`) and emitted `OK`, because the record carrying the fault
had already been dropped at the guard. `_eval_operational_state` has the
rule (`health_state == FAULT -> CRITICAL, operational.fault`) and never saw
an operational state to apply it to.

**Why it hid.** Every symptom pointed elsewhere. The projector writes
`health_state` from the same Silver message, so the read model shows the
fault and the screen would too; fusion logs a recompute, so it looks
engaged; and the rule exists in the code, so reading fusion suggests the
path is wired. Only comparing the store's `health_state` against the
severity fusion produced for the SAME asset shows the disagreement.

*The general shape, and it is not about DIS:* **a guard justified by a
property of the data outlives the property.** The comment states its own
premise honestly, which is what made it findable — but nothing re-checked
that premise when the mapping that falsified it landed, because the
mapping's author had no reason to look inside fusion's ingest guard.

*Fix shape (a merge-semantics decision, deliberately not taken at 04:00):*
the skip exists so a sustainment-less DIS record cannot clobber
`_KEY_TELEMETRY`, which `_recompute` prefers over
`_KEY_DERIVED_TELEMETRY`. Storing DIS records there wholesale would break
wear evaluation for exactly the fleet this is meant to help. The shape that
matches the file's existing design — separate keys with an explicit
merge — is a third key holding the latest OPERATIONAL state regardless of
source, consumed by `_eval_operational_state` alone. Small, but it changes
how severity is computed for every asset, so it wants a decision rather
than a 4 a.m. patch.

**Blocks the injection-control acceptance** (one asset degraded → its
tier's fusion emits one upward-transition alert). The lever itself is
proven as far as the health axis; the alert cannot fire until this guard
learns its premise expired.

## Consequences

**Pros**

- The silent-absence family gets one name, one rule, and one place to
  look — instead of being re-derived after each instance.
- The register converts *"we haven't thought about it"* into *"we have,
  and it is open"*, which is schedulable and which stops a narrow
  finding being received as a broad all-clear.
- Clause 1's contract is concrete enough to copy. The four bullets are
  the actual shipped shape, not a paraphrase — a new probe author has a
  reference implementation.

**Cons**

- Clause 5 is a discipline rule; nothing enforces it mechanically. It
  costs a sentence per documented failure mode and will be skipped under
  pressure, exactly like the follow-up-logging rule it resembles.
- Sentinels and dedup add code to every probe, and clause 6 says that
  code must itself be exercised. The buffer monitor's hardening is
  roughly a third of the file. That is the correct ratio for an
  instrument and it is not free.
- The register will look worse over time before it looks better, because
  a thorough pass (UD-6) adds rows. That is the mechanism working.

**Rejected alternatives**

- *Return `None`/null instead of a negative sentinel.* Rejected at the
  wire layer: the value crosses Postgres → Electric → React, and every
  hop has its own null-coalescing idiom. IH-1 is precisely a `?? 0`
  coalescing a null into a plausible reading. A value that is *wrong on
  its face* survives careless handling in a way that null does not.
- *A generic health-check framework covering all probes.* Rejected for
  now: there are few enough probes that the per-probe contract is
  cheaper than the abstraction, and a framework would have inherited the
  same wrong default in every consumer — see the copied-default
  corollary: **structural similarity carries defects with the authority
  of having shipped.**
- *Treating the severance-tolerance table as verification.* Rejected
  explicitly; it is UD-2.

## Related

- **ADR-0022** — severance tolerance for the data plane; the invariant
  the other planes inherited in claim only.
- **ADR-0032 / ADR-0034** — the presentation-plane and detection-plane
  reachback findings; clause 4's two discovered instances.
- **ADR-0029** — per-tier local authorizers with policy as bundles; the
  pre-empted third instance, and clause 3's ordering gate.
- **ADR-0030** — QoS mismatch as an architectural requirement (UD-5).
- **ADR-0035** — information honesty; the consumer-side companion to
  clauses 1 and 2.
- **ADR-0037** — verification evidence; how clause 6's "seen to fail" is
  recorded rather than remembered.
- **[AUDIT-2026-08-08](AUDIT-2026-08-08-severance-tolerance-inventory.md)**
  — clause 4's annex.
- **`PRINCIPLES.md`** §A probe must fail distinguishably from its own
  zero · §Locality · §Ordering · §A documented hazard is not a mitigated
  one · §Match structure, not prose · §"Not found" is not "cleared".
- **GD-08** (`GENERALIZATION-DEBT.md`) — per-tier detection; the
  in-arc resolution for the `NT` rows.

---

`Status: remedy landed, cause OPEN`

**UD-14 — Four clients wedged at `1/1 Running`, cause unexplained, trigger
narrowed but not found.**

On 2026-09-09 the pipeline had been dead for three and a half hours. Both edge
bridges had stopped consuming — one on a consumer-group generation error, one
with **no error at all** — `faust-edge` at both edges had logged nothing since
21:44, and the DIS mapper at edge-01 nothing since 21:29. Every pod was
`1/1 Running` with zero restarts. Separately, edge-01's sensor-ingest was in a
fatal librdkafka producer state, still receiving and decoding, publishing
nothing.

It was found by a baseline taken before a severance test, because that
baseline asked whether numbers ADVANCE rather than whether they exist.

**What has been ruled out, and what has not.** The first hypothesis was *a
broker restart wedges its clients*, and it is **exonerated**: two deliberate
tests on edge-01's broker — a 6-second pod delete and a 150-second full
scale-to-zero — saw every client reconnect unaided, with the advancing
pre-flight green inside 100 seconds.

But the 21:29 event coincided with a **helm rollout**, which restarts brokers
*and* rewrites configs *and* rolls other pods in an order nobody chose. The
reproductions tested a NARROWER trigger than the event. So:

* broker restart alone — **exonerated by test**
* helm rollout touching the same objects — **untested, and the only
  reproduction that could find this**

That distinction is the whole value of leaving this row open. Closing it on
"broker restarts are fine" would retire the investigation one step before the
thing that actually happened, and the correlation that produced the wrong
hypothesis would be the same correlation that hid the right one.

**Why the remedy does not wait for the cause.** A known trigger can be fixed
at the trigger. An unexplained wedge can only be defended where it shows: a
component that cannot do its job must die, and a component whose output has
stopped while its input advances must be restarted. Those convert an unknown
cause into a visible restart — which is exactly the property that matters when
the cause is unknown, and is why the mechanism landed before the diagnosis.

The declared token is at the head of this entry, where the checker reads it.
An entry carrying a second status sentence in its body would be a second
source of truth for the same fact — which is the drift this register's own
tooling exists to catch.
