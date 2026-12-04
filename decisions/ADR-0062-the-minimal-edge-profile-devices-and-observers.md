# ADR-0062 — The minimal edge profile: devices and observers

**Cites:** `invincible-agent/docs/adr/ADR-0053-measure-modules-computation-as-a-declared-versioned-pluggable-unit.md` at `74b48f6`
**Cites:** `invincible-agent/docs/adr/ADR-0068-the-edge-tier-profiles-a-case-journal-one-owning-tier-per-step.md` at `74b48f6`

## Status

**PROPOSED — 2026-12-02. Design only. Nothing here is built, nothing is deployed, and nothing has been measured.**
- Ordered by the project owner 2026-11-15 ("the radar as the always-on node, the controls as visitors"). Drafted
  2026-11-17. Re-framed by the project owner around two actors, devices and observers, and rewritten 2026-11-26.
  Proposed for ruling 2026-12-02. The project owner ruled the open questions of §9 on 2026-12-03, except Q5,
  ruled earlier; the rulings are in §10.
- Every statement carries one mark:
  - **[accepted]**: an accepted decision record says it, cited;
  - **[proposed]**: this record or a proposed record proposes it, cited where a record does;
  - **[not established]**: nobody has read, measured or decided it.
  - **[ruled]**: the project owner ruled it on 2026-12-03 (§10); the ADR is still proposed.
- Record statuses are as read on this repository's main at `a719ca9` and on invincible-agent's master at `74b48f6`.
- Two rulings of 2026-11-18 stand. The longest cut is **seven days**, interim, declared per tier (Q5). Q4
  (sign-in at a cut edge) has an interim rule since 2026-12-03 (§10); its full answer waits on invincible-agent's
  realm question, which was due 2026-11-27; no invincible-agent record at `74b48f6` answers it.

## The question

What is the least an edge runs and still does its job when it is cut, when the thing at the edge is a device that
may be off, and the people who use it come and go?

## 1. Two actors

**Devices.** A device is a sensor or other equipment that produces observations about itself and its surroundings.
A radar is the first example.

**Observers.** An observer is a person, or a station a person works at, that reads what devices produce, records
what people decide, and sends intent. The controls of the 2026-11-17 draft are observers.

- [proposed] These are the only two actors at the edge. A tier's stack is something an observer runs, or something
  that runs on a device's behalf. It is never a third producer.

## 2. The device

**The device is the only producer of its own records, and the authority for its own state.**
- [proposed] No other actor writes a record that states the device's state. An observer may write a record that
  disagrees with it (§4), and never one that overwrites it.
- [accepted] The device's identity is opaque and minted once; mappers translate at the boundaries (ADR-0047,
  accepted). [proposed] That one identity is minted once for every system (ADR-0056, proposed).
- [accepted] A device enters by declaration, not by first sight (ADR-0050, accepted as amended 2026-11-27).

**It keeps a buffer, under custody.**
- [proposed] What the device has produced and not yet handed on is held in a buffer the device owns. Handing a record
  on moves custody, and the device drops its copy only when the next holder has acknowledged it. This is the tier
  rail's custody rule (ADR-0042 §1, proposed) applied one hop earlier.
- [proposed] When the buffer is full, it drops by a **declared rule** (for example oldest first, or heartbeats before
  one-shot events), and it **counts what it drops**. A count of zero is a statement; a missing count is not.
- [proposed] A device that stops reporting is a record, not an absence (ADR-0044, proposed).
- [proposed] **It records only while powered.** A gap while off is a gap, declared as one, never back-filled by
  anyone else.

**Events are computed on the device, beside its function and never inside it.**
- [proposed] An event (a threshold crossed, a fault, a band change) is computed on the device from its own samples.
  Each event carries:
  - the **raw-sample window** it was computed from, or a reference to it;
  - a **producer stamp**: which computation, at which version, on which device. This is the shape of
    `iagent:ADR-0053`'s declared, versioned measure modules (accepted there 2026-09-11), applied on a device;
  - a **declared retention** for the event and for its window.
- [proposed] The event computation runs beside the device's own function, as a separate process with its own failure.
  If it fails, the device still does its job, and the failure is itself counted.
- [not established] What the device's own function is, and what it can host beside it: compute, storage, power. Q-A.

**It may hold a scoped replica of records about itself.**
- [proposed] A device may hold copies of records other actors wrote about it (a maintenance action, a label, an
  operator's note), so a person standing at it can read them while it's cut. The replica is bounded:
  - only the device's **own** records;
  - to a **declared depth** (a count or an age);
  - **never the only copy**: the observer or tier that wrote the record keeps it;
  - the **label check** applies to what is copied, at copy time (ADR-0029, accepted; ADR-0055, proposed, with §1a
    decided);
  - **encryption at rest**;
  - a **capture purge rule**: what is erased, and how, if the device is lost.
- [not established] Whether any device can carry this. ADR-0031 §2.1 (accepted) named a minimal edge-local store and
  did not choose it: it "risks becoming a second projector with a different schema". A replica that is only copies, of
  one device's records, with no schema of its own, is the narrowest reading of that option. Q3.

## 3. The observer

**Observers produce human records and intent.**
- [accepted] An observer's act is intent, replicated, and not state (ADR-0040 §4, accepted). Two observers' acts are
  never merged into one record; each stands, and the conflict is resolved by whoever is entitled to decide.
- [proposed] Intent is held under custody until its parent takes it (ADR-0042 §1 and §3, proposed).

**An observer must work with the device off.**
- [proposed] Everything an observer needs to read, it reads from its own tier's copies, never from the device live.
  A device being off changes what is fresh, not what can be read.
- [proposed] **A command to a device that is off is refused, or queued with an expiry.** Which, per command kind, is
  declared. A queued command that expires is a record of its own, shown to the observer who sent it. A command is never
  held open without a bound.
- [accepted] At a cut edge, nobody new signs in (ADR-0045 v2, accepted: a severed tier refuses visitors at the broker
  step). [not established] Whether an observer signed in elsewhere can act at a cut edge with keys held locally. That
  waits on invincible-agent's realm question (§8). Q4.

## 4. Many devices, few or many observers

- [proposed] **A record about more than one device is owned by an observer**, or by the tier the observer works at,
  never by one of the devices.
- [proposed] **A registry and manifests show coverage.** The registry lists which devices exist, from their
  declarations (ADR-0050, accepted). A manifest says which devices an observer or tier covers. A device in the
  registry that no manifest covers is a finding, shown.
- [proposed] **One owner per step.** Each step of a case has one owning tier, and ownership moves only by a handover
  entry from the current owner (`iagent:ADR-0068` §4, proposed there).
- [not established] **"ADR-0053 interest."** Read here as: an observer declares interest in a set of devices; two
  observers who read one device differently show the difference as a disagreement, surfaced and not resolved, the way
  ADR-0053 (accepted) surfaces a disagreement between two sources. Neither ADR-0053 here nor `iagent:ADR-0053` uses
  the word "interest". Q-E.
- [proposed] **Parts carry their history.** A part moved from one device to another takes its records with it, keyed
  by the part, not the device. [not established] No record yet keys history by part. ADR-0028 (asset registry
  lineage, proposed) covers asset to edge to region, not parts.
- [proposed] **Couriers and idempotent ids.** Where no link exists, records may be carried by hand or by a passing
  device. Every record has an id fixed by its producer, so a record that arrives twice, by courier and by link, is the
  same record. [not established] No courier path is designed.

## 5. Why clustering Postgres, Redpanda or Restate doesn't fit, and when it does

- [proposed] **It doesn't fit across devices.** Each of the three keeps one truth by agreement among a quorum of
  members that are expected to be up. Devices are off by design, and each is the authority for its own state, so there
  is nothing for peers to agree on. A cluster across devices would stall or evict members on every power cycle, and
  would join the failure of one device to the others. ADR-0040 §4 (accepted) already chose to replicate intent, not
  state: a cluster replicates state.
- [proposed] **It doesn't fit across tiers.** A cut is expected, not a fault. A quorum split by a cut leaves the
  smaller side unable to write, which is the opposite of an edge that runs while cut (ADR-0021, accepted: edge to HQ
  is a topology, joined by the tier rail).
- [proposed] **It fits within one tier, among nodes that are always on together**: the same power, a local network
  that is not cut, and an operator who runs them as one. There a cluster buys the tier's own store and broker
  availability through a node loss. That is a choice per tier, and it changes nothing above.

## 6. What it reuses

Each of these exists in the decisions now. None is new here.

| Reused | Record | Status | Built? |
|---|---|---|---|
| The tier rail, with custody | ADR-0021; ADR-0042 §1 | accepted; proposed | the bridge and severable proxy are built; intent custody is not |
| Idempotent ids, fixed by the producer | ADR-0042 §1 ("the id is the record key… the authority deduplicates") | proposed | not established |
| Entry by declaration | ADR-0050 | accepted as amended 2026-11-27 | the declaration intake and ingress lookup are built |
| Episode ids | ADR-0051 | accepted | partly: episodes are written; not established for devices |
| One owner per step | `iagent:ADR-0068` §4 | proposed there | no |
| Decisions replicated, never merged | ADR-0040 §4 | accepted | no |
| Labels at ingest | ADR-0029; ADR-0055 | accepted; proposed, §1a decided | the ingest stamp is built |
| Electric shapes, for tier reads | ADR-0032 | accepted | built |

## 7. What is unbuilt

- [not established] **The device profile**: what runs on a device, what it declares (drop rule, retention, event
  computations, replica depth, purge rule), and how it hands on.
- [not established] **A peer rail**: device to device, or device to observer, without a tier between them.
- [not established] **The replica** of §2.
- [not established] **Buffer sizing against the seven-day target.** As read at chart 0.1.161, the edge broker keeps
  the bridged topics for 24 h, against seven days declared (Q5, interim). A record older than that is deleted before
  the bridge forwards it. The disk this costs at a device's rate is unmeasured.
- [not established] **Clock drift.** A device that is off for days comes back with a clock that has drifted. Its
  stamps order its own records, and nobody else's. How a tier orders records from devices with drifted clocks is not
  designed. The hub's seven-day out-of-order window is unmeasured.

## 8. What waits on others

- **Sign-in with keys at the edge.** invincible-agent's realm question (one realm per tier, or a shared realm with keys
  held locally) was due 2026-11-27 and is not answered in its records at `74b48f6`. Q4 turns on it. The device case
  argues for keys held at the edge, as input to that question, not a ruling.

## 9. Questions for the project owner

All ruled. The rulings are in §10.

- **Q-A. Durable storage and compute on a device.** What a device can be assumed to carry: disk for a seven-day
  buffer, compute for event computations beside its function, and encryption at rest. Ruled 2026-12-03 (§10).
- **Q-B. Co-on frequency.** How often a device and an observer are on at the same time, and for how long. It sets
  whether queued commands and courier paths are the normal case or the exception. Ruled 2026-12-03 (§10).
- **Q-C. The shared link.** Do devices and observers share one link to the tier, or do they have separate links? A
  shared link means a cut takes both at once. Ruled 2026-12-03 (§10).
- **Q-D. The health and config interface.** What a device exposes for its health and for its configuration, and who
  may write its configuration while it's cut. Ruled 2026-12-03 (§10).
- **Q-E. "ADR-0053 interest."** What it means (§4). Ruled 2026-12-03 (§10).

Carried from the 2026-11-17 draft:
- **Q1.** One always-on node at an edge, or a role any node can take. Ruled 2026-12-03 (§10).
- **Q2.** Do observers ever become residents at an edge? Ruled 2026-12-03 (§10).
- **Q3.** A local read at the edge. Now the replica of §2. Ruled 2026-12-03 (§10).
- **Q4.** Sign-in at a cut edge, with keys held locally. An interim rule, 2026-12-03 (§10); the full answer still
  waits on invincible-agent (§8).
- **Q5.** The longest cut. Ruled 2026-11-18, interim: seven days, declared per tier (Appendix).
- **Q6.** Does ADR-0055 §1a cover the tier identity the stamp takes from the environment (Appendix, F2)? Ruled
  2026-12-03 (§10).

## 10. The rulings of 2026-12-03

The project owner ruled each question in §9 on 2026-12-03. Each ruling below is **[ruled]**. Where it settles a
statement marked [not established] above, that statement is read as ruled here; the text above is left as it was
proposed.

**The design consequence.** What a device carries, whether an observer is intermittent or always on, and whether an
observer is resident or visiting are **declared properties**, of the device or of the observer. The profile assumes
none of them.

- **Q-A. Declared per device.** Each device's profile declares what it carries: disk for its buffer, compute for
  events beside its function, and encryption at rest. A device that declares none of them falls back to the tier: its
  buffer and replica are held there, and what a cut loses on it is counted and declared, never silent.
- **Q-B. Designed for "rarely", declared per observer.** The design takes the worst case, a device and an observer
  rarely on together, so queued commands and hand-carried records are the normal path. An observer is declared as
  **intermittent** (a laptop, for example) or **always on** (a server, for example); this is not assumed.
  - **One known case, recorded:** an observer must be on to power up and configure a device, so the two are always on
    together there. That case is not the norm.
- **Q-C. One shared link.** The design assumes devices and observers share one link to the tier, so a cut takes both
  at once, until a deployment declares separate links.
- **Q-D. A configuration change is a command, by default.** It is refused, or queued with an expiry, declared per
  command kind (§3).
  - **A declared exception:** a device may declare that an observer present at it configures it directly, as in the
    power-up case of Q-B. How that observer signs in while the edge is cut still depends on Q4.
  - **Health is sent as records the device writes,** such as heartbeats and drop counts, not read from it live.
- **Q-E. The reading of §4 is right.** An observer declares interest in a set of devices; two observers who read one
  device differently show a disagreement, surfaced and not resolved, as ADR-0053 does for two sources.
- **Q1. A fixed always-on node.** An edge that clusters has a fixed node that is always on, and Postgres, Redpanda or
  Restate cluster only among nodes that are always on together (§5). An edge with no such node runs as devices and
  observers only.
  - **Later, not designed here:** failover to a declared backup node.
- **Q2. Built against visiting observers, with residents allowed when declared.** The design takes observers as
  visitors. Resident observers do exist (the power-up case of Q-B is one), and one is allowed when it is declared. A
  resident observer holds copies only if its equipment is also declared as a tier node. Otherwise it reads like any
  other observer.
- **Q3. The device's replica settles the local read.** The bounded replica of §2: the device's own records, to a
  declared depth, never the only copy. No wider edge-local read (ADR-0031 §2.1's option) is designed.
- **Q4. An interim rule, until invincible-agent answers its realm question (§8).** At a cut edge nobody new signs in,
  and a session signed in before the cut runs to the SSO maximum (ADR-0045, accepted). This is what the system does
  today.
- **Q6. Yes: the tier identity is declared.** ADR-0055 §1a covers the tier identity the stamp takes from the pod's
  environment. A default is not a declaration, so each tier declares its identity, and the stamp refuses to start when
  it is absent. The declared value is the chart's work, and is not built.

## Related

ADR-0021, ADR-0028, ADR-0029, ADR-0031 §2.1, ADR-0032, ADR-0040 §4, ADR-0042 §1 and §3, ADR-0044, ADR-0045 §6,
ADR-0047, ADR-0050, ADR-0051, ADR-0053, ADR-0055 §1a, ADR-0056; `iagent:ADR-0053` (accepted) and `iagent:ADR-0068`
§2 and §4 (proposed).

## Appendix: the findings of 2026-11-17, unchanged

These were read from the chart, the ingest's code and the decision records, at the commits named. None is a
measurement.

**F1. The chart already has a small edge and a large one** (chart templates, read only).
- Every edge runs, with no enable flag: the edge broker; the sensor ingest; the connect mapper (raw to silver, on
  the edge broker); the edge stream processor (per-asset processing); and the edge-to-parent bridge, through the
  severable proxy when link control is on. An edge projector runs too, unless the edge is tier-managed.
- The tier presentation node is gated (`tierNode.enabled`, default off, then per tier). When on, it adds the tier's
  store, projector, Electric, UI, PEP, Restate, fusion, the CM service and its intake, the declaration intake, the
  authorisation seat and the uplink. For a tier-managed edge it replaces the edge projector.

**F2. The ingest needs only its own edge broker** (sensor ingest, origin/HEAD `ab23fb3`).
- Its one outbound connection is the edge broker. It makes no call to a parent tier. A cut reaches the bridge, not
  the ingest.
- Its assignment of entities to this edge is static, from declared rules. An undecided entity's one-shot PDUs are
  dropped (counted as `entity_unresolved`) until its next Entity State decides it.
- The spool covers a broker outage, not a cut. One-shot PDUs are written to disk before the producer and removed on
  the broker's ack. Heartbeats are not spooled. The chart turns it on (64 Mi, 10,000 entries, stall at 90 s), on an
  emptyDir, so a spooled PDU does not survive a reschedule.
- The stamp's tier identity comes from the pod's environment.
- What holds observations through a cut is the edge broker: the bridge forwards the backlog when the link returns.

**F3. ADR-0031 did not choose a minimal edge-local read** (§2.1). Option (c), "minimal edge-local materialization",
was named and not chosen. The lean was (a), one read contract across tiers, "a lean, not a decision".

**F4. Under ADR-0045, a cut edge signs in no visitor** (v2, accepted 2026-10-29, design only). A visitor signed in
before the cut keeps the tier's session until the SSO maximum (a prediction), which the chart sets at 15 minutes by
default (`oidc.sessionTtlSeconds: 900`). Nothing is measured.

**F5. `iagent:ADR-0068` lets an edge act offline, under a snapshot** (proposed there; read at `89aa50e`, and
unchanged at `74b48f6`). §2: an edge that owns a step runs a door that verifies tokens against a locally held key,
the case runner, the case journal, a task list, a versioned policy snapshot and manual copies, with
`snapshot_max_age` and `on_snapshot_stale`. §4: one owning tier per step; ownership moves only by a handover entry.
Neither section names a step.

**Q5, ruled by the project owner 2026-11-18, interim:** seven days, declared per tier. ADR-0044's prune keeps a quiet
asset's rows except in `inventory_items`, still pruned on age alone at 24 h; removing that is required (ruled the same
day; the follow-up entry is in draft PR #51). Prometheus agent mode (two hours) is ruled out as the buffer.
