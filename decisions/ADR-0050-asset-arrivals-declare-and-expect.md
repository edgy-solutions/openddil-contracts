# ADR-0050 — An asset enters the fleet only by a person's declaration: arrivals are declared or expected, never created

## Status

**ACCEPTED as amended — ruled by the project owner 2026-11-27** (proposed 2026-10-15). Design only. See
[the amendment of 2026-11-27](#amendment-2026-11-27-ruled-unlabelled-arrivals-who-sees-them-and-the-count). It
names two exceptions to ADR-0029, both for null-label rows only: they are shown at their own edge to declare roles,
and they are counted as a single number per tier.

**Proposed 2026-10-15.** Extends ADR-0029 §3 (labels propagate, never default) with a second label source: a
declaration record in the owning tier's store. Uses ADR-0047 (the observed id is opaque; serial correlation is the
mapper's concern) and ADR-0044 (lifecycle columns unchanged). Adds a fielding record to Contract B
(DESIGN-2026-09-06 §2), read side.

**Amended 2026-11-04:** a store outage serves the last known answer per asset. See
[the amendment](#amendment-2026-11-04-a-store-outage-serves-the-last-known-answer).

**Amendment ruled 2026-11-06:** a default is not a declaration, so step 3 of item 2.6 is replaced by a cited
site declaration, following ADR-0055 §1a, signed the same date. It takes effect on each deployment only in
load-before-amend order. See [the amendment](#amendment-2026-11-06-ruled-a-default-is-not-a-declaration).

**Amendment ruled 2026-12-23:** the declaring account and central read a declaration, and nobody else. Whether an
asset's existence is hidden is a deployment setting; the labs' "not hidden" is a lab setting, not a product default.
With hiding on, the arrivals listing is served only to central and to an account with a declaration at that edge.
See [the amendment](#amendment-2026-12-23-ruled-who-reads-a-declaration-and-whether-an-asset-is-hidden).

## Context

- **Labels come from one file today.** Ingress stamps `originator_nation` and `releasable_to` from the deployment's
  `releasability.yaml`. No runtime path writes a label.
- **An entity missing from the file is withheld.** Its rows exist in the store with null labels. The PEP's predicate
  hides them, and the egress gate refuses them as unlabelled. The only visible trace is a count.
- **So a new arrival has two exits, both wrong.**
  - An operator edits the chart file and rolls the pods: a deploy, not a decision, with no record of who.
  - Or the entity stays invisible forever.
- **There is no "create asset" verb, and there must not be one.** A free-text create would mint fleet members that
  nothing observed.

## Decision

### 1. Three states before the fleet, and one write that ends them

An entity can be in exactly one of these states before it is a fleet asset. Each state is shown as itself.

| state | what is true | shown as |
|---|---|---|
| **observed-undeclared** | the tier hears an entity; no declaration names its id | a row in the edge's Arrivals panel; a count at every tier above |
| **expected-unobserved** | a fielding record names a serial for this tier; no declaration correlates that serial | an expected row in Arrivals, flagged **overdue** past `due_by` and never hidden |
| **expected-observed-unconfirmed** | an undeclared entity's resolved variant matches an open expected serial at the same tier | the undeclared row offers **Confirm as \<serial\>**. It is a candidate, never a match |

- **The one write that ends all three is the declaration record (§2).** It has two sources:
  - `declare`: a person signs for an observed entity;
  - `expect-confirm`: a person confirms an observed entity as an expected serial.
- **Nothing is auto-matched.** A matching variant only offers the confirm. An undeclared entity stays undeclared
  until a person declares it.
- **An expected serial that is never observed stays expected.** It is flagged overdue, and nothing expires it.

### 2. The declaration record (custody-grade, at the owning tier)

| field | value |
|---|---|
| `asset_id` | the id as observed (opaque, ADR-0047) |
| `serial` | the serial, or `none` |
| `unit` | an id from the deployment's declared unit list (`arrivals.units`) |
| `originator_nation` | a nation from the deployment's `releasability.yaml` |
| `releasable_to` | a list of those nations, excluding the originator |
| `baseline_id` | one of the resolved variant's loaded baselines, or `none` |
| `declared_by` | the subject from the session, never from the body |
| `declared_at` | set by the PEP |
| `source` | `declare` or `expect-confirm` |
| `edge_id`, `owning_tier` | where it was declared |

**The owning tier** is the edge's tier node when the edge has one. Otherwise it is the root, which already holds that
edge's records.

**The write path.** Every step is local to the owning tier, and none calls the hub, so a declaration works while the
edge is cut.

1. **The PEP that serves the edge's screen checks the request:**
   - session subject present;
   - role in `arrivals.declareRoles`;
   - the chosen nation is in the subject's `allowed_nations`, by the read path's own predicate (one PDP question,
     ADR-0029);
   - unit and nations are from the declared lists;
   - the baseline is one of the variant's baselines;
   - the id is currently observed-undeclared.
2. **It logs one local decision line** (`resource: arrival:declare`). The line carries the declarer, the id, the
   nation, the source and the serial, for allows and refusals alike.
3. **It posts the record to the tier's declaration intake.** That is a Connect `http_server`, the cm-intake pattern.
   The intake writes topic `asset-declarations`, compacted and keyed by `asset_id`.
4. **When `baseline_id` is not `none`,** the PEP posts a `BaselineAssigned` CmEvent to cm-intake with
   `recordedBy` = the declarer. This is the baseline assignment.
   - cm-service also reads the declaration record whenever an asset is first seen with empty state: a new asset,
     or every asset after the state wipe an upgrade or reset runs. A declared baseline that is loaded is used over
     the variant default. One that is not loaded warns and falls back to the variant default. So the assignment
     survives a state wipe without the event being replayed.
5. **The projector writes the store.**
   - `asset_declaration` always gets a row.
   - `asset_correlation` (`serial` ↔ `asset_id`) gets a row when a serial is given.
   - The topic bridges up with the other edge topics. Region and hub project the same rows when it arrives, so a cut
     edge's declaration reaches HQ on heal.
6. **The releasability row for the id is the declaration row itself.**
   - Ingress looks the id up in this order:
     1. the owning store's `asset_declaration`, through a short-TTL cached query;
     2. else the file's `assets` row;
     3. else the file's `default_originator_nation` (a deployment default, e.g. per edge);
        *(ruled 2026-11-06: replaced by a cited site declaration, load before amend. See the amendment.)*
     4. else unlabelled.
   - The file's rows win over a declaration for the same id, so a declaration for an id the file already labels
     is refused (already in fleet). Only `assets` rows count; the default never does.
   - An asset labelled only by a default is still undeclared and may be declared.
   - A failed lookup stamps nothing. A store outage serves the store's last answer per asset, withholds a record
     with no answer and no file row, and never mislabels. See the amendment of 2026-11-04.

**From that record forward the asset is in the fleet.**
- The next sample carries labels.
- Fusion, CM, the registry and the egress gate already relabel on a positive statement and never clear one
  (ADR-0029 §3).
- Rollups, lifecycle and egress take the asset from that sample on, with no step of their own.

**Limits, stated:**
- **`baseline_id: none` writes no CM event.** CM keeps its first-seen state: REGISTERED when the variant has no
  baseline loaded, otherwise the variant default.
- **Samples before the cache refresh** (≤ the TTL) still arrive unlabelled.

**Reset.** By default, the full reset keeps the declaration and correlation tables and the `asset-declarations`
topic, and confirms that they are unchanged. Declarations are custody records, not exercise state. With
`exerciseControl.resetJob.clearExerciseDeclarations: true` (a lab exercising the arrival beat), the reset clears all
three tables and trims the topic, and the id returns to observed-undeclared on its next sample. Fielding records are
exercise state and are always cleared. The decision log is not cleared: decision lines are
permanent (ADR-0029).

**Roles.**
- The deployment has no `maintainer` role.
- "Maintainer and above" is declared as `arrivals.declareRoles`, default `[edge-operator, regional-operator,
  supervisor]`.
- `observer` and `auditor` are refused.
- This is the PEP's second role gate after the reset, for the same reason: a declaration creates custody state.

### 3. The edge screen: an Arrivals panel

- **Undeclared rows.** The panel lists the edge's observed-undeclared entities: id, first seen (registry
  `assigned_at`), last seen, resolved variant or `UNKNOWN`, and position.
  - The PEP serves these rows from a dedicated route, only to declare roles.
  - The route returns these columns only. The withheld set stays withheld from every other read.
  - (amended 2026-11-27, ruled) These are the null-label rows, at their own edge. An undeclared entity that
    carries labels is listed only where the viewer's nations admit it. See the amendment, items 1 and 2.
- **Expected rows.** The panel also lists expected-unobserved rows: serial, variant, unit, due-by and overdue. They are
  filtered by the viewer's nations, because a fielding record carries its owning nation.
- **One action per row:**
  - **Declare**, or **Confirm as \<serial\>** where §1's candidate rule holds.
  - Either action opens one form pre-filled from the observation (and from the fielding record for a confirm).
  - Submit writes §2's record. The row then leaves the panel and the asset appears in the fleet.

### 4. Expected: a fielding record in Contract B

- **The record.** Contract B's read side gains a fielding record: `serial`, `platform_variant`, `unit`,
  `owning_nation`, `releasable_to`, `fielded_to` (tier id) and `due_by`.
- **Where it travels.**
  - It is produced by the logistics system of record; logistics-sim is the stand-in.
  - It goes onto the fielded-to edge's broker as topic `asset-fielding`, compacted and keyed by serial.
  - It is projected to `asset_fielding` and bridges up like any edge topic.
- **When a serial is expected.** A serial is expected while no `asset_correlation` row names it.
- **On the wire** it is Contract B's fielding plane (DESIGN-2026-09-06, amendment 2026-10-15). `fielded_to` is the
  plane's `site`, `due_by` is `due_by_ns`, and the owning nation and `releasable_to` are the labels under
  `provenance`.

### 5. Every tier sees the unknowns

The HQ fleet summary shows **undeclared N · expected M** per edge.
- **N** is a count of null-label rows by edge. It names no ids, the same shape as the egress pane's withheld count.
  (amended 2026-11-27, ruled) It is a single number per tier, never broken down by any attribute. Labelled
  undeclared rows are not in it. See the amendment, item 3.
- **M** is the open fielding rows for that edge.

## Alignment declared (ADR-0038 C1 intake)

**By concept name only.** No schema text, element names or code lists are copied here or into the record.

| OpenDDIL | aligned to | concepts named |
|---|---|---|
| declaration record | hand receipt / sign-for (property accountability practice) | an item on hand at a location, signed for by a named person, at a time |
| fielding record | property book fielding | an item owned by a unit, en route or due to a location |
| `asset_id`, `unit`, `asset_correlation` | JC3IEDM | object item (materiel), the holding unit (organisation), the association between them; reporting data (who reported, when) |
| fielding record, `serial`, baseline | ASD S5000F | product instance (serialized item), operator organisation, configuration of the fielded instance |

The field names are OpenDDIL-local, with a declared alignment intent. Binding them to named elements is owed before any
field is frozen.

## Amendment 2026-11-04: a store outage serves the last known answer

Item 2.6 said a store outage withholds. Withholding every record would take every asset on that tier off the wire for
the whole outage, and a last answer is still a declared label, which is what the item protects. So, on a failed lookup
at ingress:

1. **An asset with an answer keeps it.** The process serves the store's last answer for that asset.
2. **A record with no answer is withheld,** unless the file's `assets` row labels it. That row is the one source a
   declaration may not contradict, so it stands.
3. **No stamp and no default.** Neither labels a record whose lookup failed with no answer.

**The class this closes:** a store outage puts a declared asset's Entity State record under its stamp or a default. It
was seen twice before `openddil-demo` 2309dc5, which makes it impossible.

**Outside that class, each a row in `FOLLOW-UPS.md`:**

- A stored "no row" is an answer. An asset declared after the process last read it can take that answer into an outage.
- A file row added after a declaration, with a restart in an outage, wins for that time.
- A Fire record has no declaration lookup at all, store up or down, so this amendment does not reach it.

**Not proven:** a real declaration under a real outage. The outage branch was read with a row inserted directly and on
the real binary. A real declaration was read with the store up.

## Amendment 2026-11-06 (ruled): a default is not a declaration

**Ruled by the project owner, 2026-11-06, with ADR-0055 §1a signed the same date.** It takes effect on each deployment only in the order below.

**Why.** Item 2.6 step 3 lets a deployment default label a record. The 2026-11-04 amendment refuses a default only
after a failed lookup. Both sit against this record's own summary of ADR-0029 §3, "labels propagate, never default"
(Status, and Related). A default is a label nobody stated about the record. This amendment makes the summary true.

**Step 3 becomes a site declaration.** The lookup order is:
1. the owning store's `asset_declaration`;
2. else the file's `assets` row;
3. else a **site declaration** that covers the record: a stored statement of scope, dimension values, owner and
   date, through this record's intake. The stamp cites its id.
4. else unlabelled, so withheld.

- Two site declarations at one tier that cover a record and disagree give nothing, and a named exception to both
  owners. The case across two tiers is in ADR-0055 §1a.
- A per-asset declaration outranks a site declaration. So an asset labelled only by a site declaration is still
  undeclared and may be declared, as an asset labelled only by a default may be today.
- The 2026-11-04 amendment stands. A last known answer from a site declaration is a declared answer. "No stamp and
  no default" now reads "no stamp": the default is gone.
- The file's `assets` row keeps its place, and carries an owner and a date, as a site declaration does. Without
  them it is a default (ADR-0055 §1a).

**Order: load before amend.** On each deployment:
1. Write a site declaration for every default in use, stating the same answer.
2. Load them, and confirm every record a default labelled now cites one with the same value. The labelled and
   unlabelled counts must not change.
3. Only then remove step 3 and the defaults.

In the other order, every record labelled only by a default is withheld at the change.

**What it reaches.** Each row is a default today. Each becomes a cited declaration or stops stamping. The paths are
in ADR-0055 Findings 3.
- The logistics sim's edge default, its document default, and its `site_nation` fallback.
- The publisher's spares, under a site declaration scoped to the site.
- The DIS mapping's stamp-then-default.
- The ingest's nation stamp:
  - its per-entity overrides become per-asset declarations;
  - its geofence and marking rules become site declarations scoped by rule;
  - its country-code rules become a declared mapping between schemes (ADR-0055 §6).
- The effector's path, already open in `FOLLOW-UPS.md` because it has no declaration lookup.

**Not established.** The site declaration has no schema yet. No deployment has loaded one. Nothing here was run.

## Amendment 2026-11-27 (ruled): unlabelled arrivals, who sees them, and the count

**Ruled by the project owner, 2026-11-27.** With it, this record is accepted as amended.

**Why.** ADR-0029 §1 (accepted) has every UI view read an already-filtered stream. The PEP's rule hides a null-label
row from everyone. An observed-undeclared entity is a null-label row until someone declares it, and since the
2026-11-06 amendment no default labels it. A row nobody may see can't be declared, and declaring it is the only way it
gets labels. So §3's panel and §5's count each need an exception to the accepted record, and each is named here. Read
at `openddil-demo` `01b5ae4`, the arrivals routes also served undeclared rows that do carry labels (labelled by a site
declaration), with no label clause, and counted them in N. Item 1 closes that.

1. **An undeclared entity that carries labels follows the label rule.** It is listed in the panel, and counted, only
   where the viewer's nations admit it, like any labelled row. This is no exception. Only null-label rows are
   exceptions (items 2 and 3).
2. **A null-label row is shown only at its own edge, only to declare roles.** This is the first named exception to
   ADR-0029 §1.
   - The roles are those in `arrivals.declareRoles` (§2, "Roles"), at the edge that observed the entity.
   - The route returns only §3's columns: id, first seen, last seen, resolved variant or `UNKNOWN`, position, and
     candidate serials.
   - A null-label row is never served at another tier, to another role, through a shape, or through egress.
   - **Why:** the person who can declare the row is the person whose declaration gives it an audience.
   - **The risk it leaves:** an entity that belongs to another nation, but whose lookup returned no answer, shows
     unlabelled to a declarer of any nation at that edge. A first arrival during a store outage is one such case
     (the 2026-11-04 amendment, item 2). The fixed columns bound what that declarer sees. The declaration names its
     declarer, so a wrong one is a signed act, not a silent one.
3. **The count at every tier is N, the null-label rows, as a single number per tier.** This is the second named
   exception, to ADR-0029's addendum of 2026-09-08.
   - **The limit:** N is one number per tier, never broken down by variant, type, position, time or any other
     attribute, so it can't be used to work out what is there.
   - N names no id and no nation.
   - Labelled undeclared rows are not in N. They are counted under item 1, only where the viewer's nations admit them.
   - It is open to any known subject at every tier, as §5 says.
   - **Why:** the addendum's intersection is over the rows' effective audiences. A null-label row has no audience
     yet, so N holds no one's data. "The unknowns are visible at every tier" (Consequences) is the operational point,
     and one number is the least that delivers it.
4. **Expected and overdue counts (M) stay filtered** by the fielding rows' labels, as §3 and §5 already say. The read
   of `asset_correlation` that removes correlated serials is not filtered. It only removes serials from a list the
   viewer may already see, so it reveals nothing the list did not.

**What stays as it was.** Site declarations stay with the supervisor only (DESIGN-2026-11-06, O3, ruled
2026-11-06). The declare roles for one asset, and §2's declaration record, are unchanged.

**Not established.** Design only. The code read at `openddil-demo` `01b5ae4` does not yet do items 1 and 3. Nothing
here was run.

## Amendment 2026-12-23 (ruled): who reads a declaration, and whether an asset is hidden

**Ruled by the project owner, 2026-12-23,** in three parts, recorded here as E, G and the listing rule. The record
held no rule for the first two before this amendment.

**Why.** §2 says who may write a declaration and that it names its declarer. It does not say who may read one back,
and a declaration says which holder an asset's data belongs to. Nor does any part of this record say whether a viewer
who may not see an asset's data learns that the asset exists.

1. **E: the declaring account and central read a declaration, and nobody else.** That sentence is the ruling.
   - **How it was built, not ruled.** The draft build adds the points below. Each is stricter than the ruling or
     defines a word in it, and none is in the ruling's words:
     - It is one rule for every deployment.
     - The label filter runs first. E only narrows what it admits, and never widens it.
     - The declaring account is the one whose subject equals the record's declarer. An empty subject matches no
       record.
     - A read by any other account is refused, and the refusal is recorded like any other refusal.
     - Central means a role the declaration door names as able to widen (its `widen_roles`).
   - How a read, which has no request, asks the door's question is not ruled here (see "Not decided").
2. **G: whether an asset's existence is hidden is a deployment setting.** On the labs it is not hidden, and that is a
   lab setting, not a product default. The ruling says no more about the default.
   - "Hidden" means that a viewer who may not see a part of an asset's record is not told that the part exists.
     "Not hidden" means the part is marked as withheld.
3. **The arrivals listing, with hiding on, is served only to central and to an account with a declaration at that
   edge.** Any other account is refused, and the refusal is recorded like the others.
   - Only a person's declaration at that edge counts. A label row from the deployment's file does not.
   - With hiding off, the listing is as §3 and the 2026-11-27 amendment describe.

**What the switch does not cover.**

- **The own-declaration gap.** An account with a declaration at an edge is served the listing, and the listing leaves
  out every asset already declared there. So that account can still tell that other declarations exist at that
  edge. The listing rule does not close this. The same holds for the summary's counts at that account's own
  edges. Tests on the `openddil-demo` branch `feat/arrivals-listing-hidden`, not merged, pin both as the behaviour
  of that draft, so the rule is not read as complete. No test on a merged branch pins them yet.
- **Places still open,** each of which can tell an account about something its labels do not admit. Whether "hidden"
  covers each is not ruled:
  1. The arrivals summary, with hiding off, lists every edge that holds any asset, with zero counts where the
     viewer may see none. The counts are filtered; the list of edges is not. The draft listing build (the
     `openddil-demo` branch `feat/arrivals-listing-hidden`, not merged) gates the summary by the listing's rule
     when hiding is on: an account that is not central is shown only the edges where it holds its own declaration,
     and an account with none is refused. Once that build merges, this place is closed with hiding on and stays
     open with hiding off. Gating the summary is how it was built; the listing ruling does not name the summary.
  2. The declare route answers that a serial is already correlated to an asset from a lookup not filtered by label.
  3. The arrivals listing drops an expected serial when any correlation holds it, from the same unfiltered lookup.
  4. The site declaration routes answer a stored rule that does not decode before the admission test, and an
     exemption, which every declarer sees, carries the asset id.
  5. An unlabelled, undeclared asset is listed and counted for every account that may declare at its edge. That is
     the 2026-11-27 amendment's item 2 and item 3, by design.
  6. The route that amends a declaration's dimensions reads the stored declaration by label only, not by declarer, so
     its answer can tell an account the record's labels admit that another account's declaration exists.
  7. The same route answers 404, "asset has no declaration at this edge", from its label-filtered read before it
     answers 409, 403 or with the declaration door's own refusal. So an account that may not amend there still
     learns, from a 409 or 403 where it would otherwise get the 404, that a declaration its labels admit exists at
     that edge. The route is served only when its own switch is on, and that switch is off by default.

**What it changes in the 2026-11-27 amendment.** Item 2 shows a null-label row at its own edge to the declare roles.
With hiding on, a declare role with no declaration at that edge is refused the listing, so it is not shown those
rows, and a first declaration at an edge cannot start from the listing. The declare route itself is unchanged. With
hiding off, as on the labs, item 2 stands as written. Whether item 2 should hold with hiding on is not ruled.

Item 3 opens N to any known subject at every tier. Once the draft listing build merges, that holds only with hiding
off. With hiding on, an account that is not central and holds no declaration is refused the summary, and so is not
given N. Whether item 3 should hold with hiding on is not ruled.

**Not decided.**
- **The default.** The builds so far take "hidden" as the default, the stricter choice, so a deployment that sets
  nothing discloses nothing. The ruling marks the labs' value as not the default and does not name the default.
- The setting's name and where it is set.
- What "hidden" means for counts that include an asset the viewer cannot see.
- Whether "hidden" covers each place listed above.
- Whether the listing rule applies to the arrivals summary, as the draft build applies it.
- How central is judged for a read: per dimension or for every dimension, and against which held policy while a
  newer policy is held.

**Not established.** The read rule, the setting and the listing rule are built in draft changes to `openddil-demo`,
not merged. Nothing here has run on a lab.

## Consequences

### Positive
- No fleet member exists without a named declarer. The decision log says who signed for what, and when.
- The unknowns are visible at every tier as counts. They are not hidden where they sit.

### Negative
- Ingress gains a store lookup. While the store is down, new arrivals stay withheld. That is the safe direction, but
  it is a dependency.
- The PEP gains a second role gate and a route that reads null-label rows, with fixed columns, for declare roles.

### Neutral
- The file stays the deployment's label source for the planned fleet. Declarations add to it at runtime and never
  edit it.

## Related
- ADR-0029: one PDP, labels never default. A declaration is a positive statement.
- ADR-0044: lifecycle columns are unchanged. Declaration is membership, not lifecycle.
- ADR-0046: intake pattern and the local decision line at the owning tier.
- ADR-0047: the observed id is opaque; serial correlation is a separate record.
- DESIGN-2026-09-06 §2: Contract B read side.

- 2026-10-15: §2 item 6 amended to declaration, then row, then default, then unlabelled. A default must never beat a person's declaration.
- 2026-10-15: §2 item 4: cm-service reads the declaration on first-seen registration, so a declared baseline survives a state wipe. Reset: declarations are kept unless `clearExerciseDeclarations` is set.
- 2026-11-06 (ruled): §2 item 6 step 3, the deployment default, replaced by a cited site declaration; load before amend. See the amendment.
- 2026-11-27 (ruled): labelled undeclared rows follow the label rule; null-label rows are shown at their own edge to declare roles only; N is a single number per tier, never broken down. Accepted as amended. See the amendment.
- 2026-12-23 (ruled): the declaring account and central read a declaration; hiding an asset's existence is a deployment setting, and the labs' "not hidden" is a lab setting, not a product default; with hiding on, the arrivals listing goes only to central and to an account with a declaration at that edge. The own-declaration gap and seven other places stay open; the first, the summary's list of edges, closes with hiding on once the draft listing build merges. See the amendment.
