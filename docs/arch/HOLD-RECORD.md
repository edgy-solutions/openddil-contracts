# Hold record

What held on a lab, for changes the chart's readiness doc has no entry for. [capability-record.yaml](capability-record.yaml)
cites this file the way it cites the readiness doc: an entry names an anchor line, and a capability cites one line under
it. An entry that names `doc: HOLD-RECORD.md` is read from here.

- **A hold** is a set of rows written down for a change on a lab, then read at about +6 h, +12 h and +24 h without
  changing the lab. Its verdict is recorded only after the last read.
- **The reads are summarised here, and were not made from here.** The raw results are private. Each section gives the
  chart version, the time the verdict was recorded, and what the hold does not show.
- **A miss stays a miss.** A row re-scored after its result was seen says so.
- **A decision record is not evidence,** and this file holds no decision.
- Sections and lines are added. A line the capability record cites is not edited without changing the citation with it.

## Read-path growth fix — chart 0.1.162

HELD 2026-11-17T21:50:39Z on lab B, chart 0.1.162: shape-handle tracking in the read gate, adopted across a restart.

| # | Check | Read |
|---|---|---|
| 1 | no growth at rest, +6 to +24 h | no pod replaced, no restart, 0 handles over the age ceiling, and the shape store at 220 kB at every read |
| 2 | a deliberate restart of the hub's gate, 2026-11-16 | 31 of 31 tracked handles adopted, then all 31 deleted when idle |

What it doesn't show: no card load ran during the 24 hours, so it's growth at rest and not under readers. The hold's rows
were written after the roll. The earlier growth roll missed one of its hold rows; that miss stands, and this roll carries
the fix for it.

## Bundle pinning — chart 0.1.163

HELD 2026-11-19T01:40:38Z on lab B, chart 0.1.163: every container that loads the bundle names it by digest.

| # | Check | Read |
|---|---|---|
| 1 | the pinned bundle at the roll | 54 of 54 bundle-loading containers on the one digest |
| 2 | +6, +12 and +24 h | 80 of 80 pods unchanged, no restart, no read-gate state-write error |

What it doesn't show: no tier was severed, and no tier was started while severed. The first attempt stopped on a row its
prediction had wrong and was rolled back. It is not counted here.

## Closed failure records and the release gate — chart 0.1.165

HELD 2026-11-23T04:34:30Z on lab B, chart 0.1.165: one filed fault crossed the release gate, and one closed record was kept at its tier.

| # | Check | Read |
|---|---|---|
| 1 | one filed fault through the release gate, 2026-11-22 | 1 of 1 admitted, delivered once to a stand-in receiver (202), 1 row added to the delivery ledger, 0 restarts |
| 2 | one closed failure record | 1 row in the store of the edge where it closed, 0 withheld, 0 at headquarters |
| 3 | element band rows, as stored | 11,214 rows since the roll at +24 h, 0 unlabelled |
| 4 | +6, +12 and +24 h, on time | 12 of 12 hold rows at each, under a note written before the reads for the changes rows 1 and 2 make |

What it doesn't show:
- **The gate refused nothing.** Every record put to it here was one it admits, so a refusal with its reason was not exercised.
- The receiver was a stand-in and answered without a case id. Nothing reached an outside system.
- The hold's rows were written after the roll.
- **Three checks missed, and stay missed.** The closed record was predicted at headquarters and appeared at the edge. Who
  may read the band rows was never read through the read gate. An image check on the roll counted four workloads the
  chart doesn't own, and was re-scored after its result was seen.
- No tier was severed.

## Declared analytic units — chart 0.1.167

HELD 2026-11-26T18:11:29Z on lab B, chart 0.1.167: the edge's analytics run as six declared units.

| # | Check | Read |
|---|---|---|
| 1 | the thermal unit, on a fixture | one runaway event with every predicted field equal, carried to the region and headquarters and to no other edge |
| 2 | the wear unit | 5,938 of 5,938 and 5,276 of 5,276 derived records at two edges carried the unit's stamp and their own edge as the tier |
| 3 | the element roll-up unit | 306 of 306 telemetry windows at one edge were its own |
| 4 | three hold reads, all late | 17 of 17 rows at each, about 38 h after the roll |

What it doesn't show:
- The three reads were taken within about three minutes, at about +38 h. They don't show what on-time reads would have
  caught and later cleared.
- The other three units (element bands, posture, trends) produced nothing to read: no band was crossed and no state
  changed. The units that loaded and the thermal unit's configuration hash were not logged.
- One fixture row was re-scored after its result was seen: its check counted records on a compacted topic. The stores
  matched the prediction at all four tiers read.
- The thermal event came from a fixture, not from an asset.

## Tier reports — chart 0.1.169

HELD 2026-11-28T19:29:40Z on lab B, chart 0.1.169: a closed failure record is carried up the tiers.

| # | Check | Read |
|---|---|---|
| 1 | one closed failure record at three tiers | edge, region and headquarters stores equal column for column, 0 conflicts, and nothing at the other edge |
| 2 | the report list through the read gate | 14 of 14 reads as predicted at the roll |
| 3 | +24 h, on time | 8 of 8 rows, with +6 h and +12 h also 8 of 8 |

What it doesn't show:
- **A new filing missed five rows, and they stay missed.** The filing and its resolve reached the edge, the region and
  headquarters. The edge refused the failure record because the asset had no declaration there to label it.
- The first roll stopped on rows whose checks were wrong, and was rolled back. One +6 h row was re-scored after its
  result was seen, for the same kind of reason.
- No tier was severed.

## Tier reports on lab A — chart 0.1.169

HELD 2026-12-03 on lab A, chart 0.1.169: the verdict was given after the +24 h read, which was made at 03:24:56Z.

| # | Check | Read |
|---|---|---|
| 1 | closed failure records at three tiers | 4 rows each at the edge, region and headquarters, 0 at the other edge and 0 withheld, at all four reads |
| 2 | one filed fault through the release gate, 2026-12-02 | delivered once to an outside workflow system, which answered with a case id, and 1 row added to the delivery ledger |
| 3 | one answer from that system, 2026-12-02 | 1 of 1 admitted by the intake at headquarters, after a person released the case there |
| 4 | base, +6, +12 and +24 h, on time | every row passed at each, with no restart, no new pod and the shape stores flat or smaller |

The hold's rows were written before the roll, and they allowed for the one answer in row 3.

What it doesn't show:
- **Neither gate refused anything.** The release gate and the intake each admitted the one record put to them.
- Two of the four closed records were exported before the roll and put back after it. Only the other two closed on this
  chart. The hold compared counts across the tiers, and not the records column for column.
- The sign-in rows signed in at headquarters only, so they say nothing about sign-in at a lower tier.
- No tier was severed, and no reader load ran.
- The first attempt stopped before it changed the chart, on a pod count that included one long-dead pod. The pod was
  deleted and the roll was run again.

## Suite release v2.0.0 — chart 0.1.166

RELEASED 2026-11-24T01:06:19Z as openddil-helm v2.0.0: the suite's images, retagged and not rebuilt.

A release is not a hold, and nothing is cited from this section as evidence. It carries the read-path growth fix, the
bundle pinning and what held on chart 0.1.165. It does not carry the declared analytic units (chart 0.1.167) or the tier
reports (chart 0.1.168 and 0.1.169), which merged after it.
