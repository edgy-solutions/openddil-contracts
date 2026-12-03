# Sample Fleet System: CV-3 Capability Phasing (DoDAF 2.02)

built on OpenDDIL 0.1.169

From UAF 1.2 Strategic-Roadmap-Phasing (St-Rm-P).

Where each capability in [Strategic-Taxonomy](../../views/St-Tx.md) stands, read from the record. Phase and evidence are computed at render from [capability-record.yaml](../../capability-record.yaml), and every citation in it has to resolve or the render fails. A capability with no phase also fails the render.

Phases: 11 measured, 7 built unmeasured, 7 accepted design, 4 proposed, 2 row.

| Capability | Lane | Phase | Evidence | Built | Decisions | Rows |
|---|---|---|---|---|---|---|
| DataAcquisition | Condition monitoring | measured | 2026-09-26, lab A, The pre-flight: advancing: exit 0 | templates/edge.yaml | ADR-0038 §1, ADR-0010 §decision | SV-1 |
| DataManipulation | Condition monitoring | measured | 2026-09-26, lab A, The pre-flight: tier feed: clean, 45 consumers, zero unfed / unentitled / null-keyed | templates/tier-node.yaml | ADR-0038 §1 | SV-2 |
| StateDetection | Condition monitoring | measured | 2026-09-26, lab A, The pre-flight: derive stage: COMPLETING — edge-01 +100/+16, edge-02 +80/+12, region-east +180/+56 | templates/tier-node.yaml | ADR-0038 §1 | SV-3 |
| HealthAssessment | Condition monitoring | built unmeasured | not measured | templates/tier-node.yaml | ADR-0038 §1 | SV-4 |
| PrognosticAssessment | Condition monitoring | measured | 2026-11-26, lab B, Declared analytic units: the wear unit: 5,938 of 5,938 and 5,276 of 5,276 derived records at two edges carried the unit's stamp and their own edge as the tier | templates/tier-node.yaml | ADR-0038 §3, ADR-0020 §decision | AE-4, SV-5 |
| AdvisoryGeneration | Condition monitoring | built unmeasured | not measured | templates/tier-node.yaml | ADR-0038 §3 | AE-2, SV-6 |
| InformationPresentation | Condition monitoring | measured | 2026-09-26, lab A, The pre-flight: shape sizes: TOTAL 85 KiB one client load; worst in-flight 194 KiB vs 256Mi limit | templates/tier-node.yaml | ADR-0032 §decision, ADR-0035 §decision | - |
| DeclaredAnalyticUnits | Condition monitoring | measured | 2026-11-26, lab B, Declared analytic units: the thermal unit, on a fixture: one runaway event with every predicted field equal, carried to the region and headquarters and to no other edge; 2026-11-26, lab B, Declared analytic units: three hold reads, all late: 17 of 17 rows at each, about 38 h after the roll; 2026-11-19, lab B, Bundle pinning: the pinned bundle at the roll: 54 of 54 bundle-loading containers on the one digest | templates/edge.yaml | ADR-0057 §1 | - |
| HierarchicalAggregation | Hierarchy | measured | 2026-09-26, lab A, E. Severance, both dimensions: rollup 4 partials / 15 assets: was 3 / 14: ⚠ see FINDING-03 §3a | templates/regional.yaml | ADR-0022 §decision | SV-7 |
| TierLocalDecision | Isolation increments, done: PDP per tier | built unmeasured | not measured | templates/tier-node.yaml | ADR-0029 §6 | - |
| TierLocalSignIn | Isolation increments, 1: Identity per tier | built unmeasured | not measured | templates/tier-identity.yaml | ADR-0045 §1 | - |
| TierLocalMaintenanceChain | Isolation increments, 2: Maintenance chain per tier | accepted design | not measured | - | ADR-0046 §2 (record: accepted; index: proposed) | SV-8 |
| TierLocalWorkflow | Isolation increments, 3: Workflow per tier | built unmeasured | not measured | templates/tier-node.yaml | ADR-0034 §decision | SV-9 |
| OneSession | Isolation increments, 4: One session | proposed | not measured | - | ADR-0045 §still-open-and-why (names it still open) | - |
| EdgeReasoning | Isolation increments | accepted design | not measured | - | ADR-0031 §decision | - |
| EdgeWorkflow | Isolation increments | proposed | not measured | - | decision pending | SV-10 |
| TacticalSustainmentCorrelation | Correlation | accepted design | not measured | - | ADR-0039 §1, ADR-0039 §2 | SV-11 |
| ConfigurationStatusAccounting | Correlation | measured | 2026-10-30, lab B, G. Things that will bite if forgotten: (2026-10-30, the first roll on the new image): through the Restate wipe, the in-compliance fixture asset stayed in compliance in its tier store and at HQ, with its stored part and mod times byte-identical, one restore line in the log, and no event re-sent. | templates/tier-node.yaml | ADR-0009 §decision | SV-12 |
| ArrivalDeclaration | Correlation | built unmeasured | not measured | templates/hub.yaml | ADR-0050 §1 | SV-13 |
| LabelledReadEnforcement | Releasability | measured | 2026-09-26, lab A, The pre-flight: completeness: ALL 4 STORES PASS, 7 populated tables, zero unlabelled; 2026-09-19, lab A, C. Releasability: Gate passes on all four stores, zero unlabelled values anywhere.; 2026-11-17, lab B, Read-path growth fix: no growth at rest, +6 to +24 h: no pod replaced, no restart, 0 handles over the age ceiling, and the shape store at 220 kB at every read | templates/tier-node.yaml | ADR-0029 §1, ADR-0029 §6 | - |
| GatedRelease | Releasability | measured | 2026-11-23, lab B, Closed failure records and the release gate: one filed fault through the release gate, 2026-11-22: 1 of 1 admitted, delivered once to a stand-in receiver (202), 1 row added to the delivery ledger, 0 restarts; 2026-12-03, lab A, Tier reports on lab A: one filed fault through the release gate, 2026-12-02: delivered once to an outside workflow system, which answered with a case id, and 1 row added to the delivery ledger | templates/egress.yaml | ADR-0043 §1, ADR-0043 §7 | SV-14 |
| GatedIntake | Releasability | built unmeasured | not measured | templates/egress.yaml | ADR-0046 §5 (record: accepted; index: proposed) | - |
| DeclaredLabelDimensions | Releasability | accepted design | not measured | - | ADR-0055 §1, ADR-0055 §2, ADR-0061 §1, ADR-0061 §4 | - |
| OneIdentityPerThing | Data management | proposed | not measured | - | ADR-0056 §1, ADR-0056 §4 | - |
| DeclaredCards | Operator interaction | proposed | not measured | - | ADR-0058 §1, ADR-0058 §2a | SV-15 |
| SustainmentFeasibility | Anticipated | row | not measured | - | - | AE-3, AE-5, GD-10, SV-16 |
| AdvisoryProvenance | Anticipated | row | not measured | - | - | AE-2, SV-17 |
| OfflineIntentReconciliation | Anticipated | accepted design | not measured | - | ADR-0040 §4, ADR-0042 §1 | - |
| FailureReporting | Anticipated | measured | 2026-11-23, lab B, Closed failure records and the release gate: one closed failure record: 1 row in the store of the edge where it closed, 0 withheld, 0 at headquarters; 2026-11-28, lab B, Tier reports: one closed failure record at three tiers: edge, region and headquarters stores equal column for column, 0 conflicts, and nothing at the other edge; 2026-11-28, lab B, Tier reports: +24 h, on time: 8 of 8 rows, with +6 h and +12 h also 8 of 8; 2026-12-03, lab A, Tier reports on lab A: closed failure records at three tiers: 4 rows each at the edge, region and headquarters, 0 at the other edge and 0 withheld, at all four reads | templates/tier-node.yaml | ADR-0051 §1, ADR-0051 §6 | GD-15, SV-18 |
| SafetyInterlockRefusal | Anticipated | accepted design | not measured | - | ADR-0052 §2, ADR-0052 §6 | GD-16, SV-19 |
| DisagreementDetection | Anticipated | accepted design | not measured | - | ADR-0053 §1, ADR-0053 §4 | GD-17, SV-20 |

Lab A is the first lab cluster and lab B the second lab cluster.

An entry is the last time the readiness doc records that check. It ran against the chart of that date, which can be older than the chart this document was rendered from. "Not measured" means the readiness doc has no entry for the capability, and says nothing about measurements recorded elsewhere.

| Phase | Meaning |
|---|---|
| measured | The readiness doc or the [hold record](../../HOLD-RECORD.md) has an entry for it, with a date and a lab. |
| built unmeasured | The chart renders it, which may be behind a value that is off by default, and neither record has an entry for it. |
| accepted design | A decision record accepts it, and the record cites no chart template for it. |
| proposed | A decision record proposes it or names it as still open. |
| row | It is only a tracked row in a register, with no decision behind it yet. |

## Lane: isolation increments

The order in which tiers become able to work alone. The roadmap note gives an order and its dependencies, and deliberately no dates. A deployment supplies them here: {{slot:increment-dates}}.

```mermaid
flowchart LR
    done["PDP per tier<br/>(done, not counted)"] --> i1["1 Identity per tier"]
    i1 --> i2["2 Maintenance chain per tier"]
    i2 --> i3["3 Workflow per tier"]
    i1 --> i4["4 One session"]
    a["A False-readiness view"] -.folds into.-> i2
    b["B Interlock refusals"] -.folds into.-> i2
    c["C Failure record"] -.folds into.-> i2
    d["D Cyber alerts"] -.side track beside.-> i2
```

None of A to D is on an increment's critical path. Each can be dropped without moving the increment it folds into.

## Sources

| Claim | Source | Decision | Evidence |
|---|---|---|---|
| The order, the dependencies and the fold-ins | [Roadmap note](../../../../decisions/ROADMAP-2026-10-29-isolation-increments.md) | Roadmap note | Not stated |
| Each capability's phase and evidence | [capability-record.yaml](../../capability-record.yaml) | Generated | Generated |

The roadmap note says it is not a decision. An increment's own ADR is the decision.
