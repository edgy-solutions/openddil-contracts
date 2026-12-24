# Audit — severance-tolerance inventory (overlay classes)

**Date:** 2026-12-24 · **Box:** a reading task, two tables, no fixes
**Companion to:** ADR-0036 UD-3, `AUDIT-2026-08-08-severance-tolerance-inventory.md`,
`PRINCIPLES.md` §"Public twin, declared by manifest"
**Read at:** openddil-helm `2e277ee`, openddil-demo `33ca635`,
openddil-starter-kit `e6f53a9`
**Status of every class below: derived, not observed** (ADR-0036 UD-2's
wording, for the same reason: this is a reading of charts and source, and no
row has been watched under a cut)

## Why

The 2026-08-08 inventory excluded egress and customer-overlay components by
scope, so ADR-0036 UD-3 records that whether an egress connector degrades
honestly under severance is unknown rather than known-good. Its closing shape
asks for the same table over the overlay's component classes, read through the
public manifest, so the sweep can be stated without naming private material.

The public manifest is
`openddil-starter-kit/tools/init-overlay/template/overlay-manifest.yaml`
(version 1). It declares eight artifact classes. Every real overlay is checked
to be a superset of them. This audit asks, for each class, what consumes it
**at run time**, then gives that consumer a row in the 2026-08-08 table's
shape. A class consumed only by a check in CI cannot be severed at run time,
and the first table says so rather than leaving the row out.

**Classification key** (the 2026-08-08 key, unchanged)
`TBC` tolerant-by-construction (local inputs, local outputs) ·
`TBB` tolerant-by-buffering (degrades gracefully, catches up) ·
`NT` **non-tolerant** (needs the uplink to do its job) ·
`n/a` not applicable (root-tier or infrastructure by nature)

Two cuts matter for egress, and the rows below keep them apart:
- **the leaf uplink** (edge to root), the cut the 2026-08-08 table is about;
- **the outside link** (the root to a destination system outside the
  deployment), which only the egress connectors have.

## The classes

Where the paths in both tables are:
- `checks.sh`, `README.md`, `overlay-manifest.yaml` and `values/` are in the
  manifest's folder;
- `templates/` and `values.yaml` are in `openddil-helm/openddil-demo/`, and a
  bare `:N` in the component table is a line of `templates/egress.yaml`;
- `decisions/` and `scripts/` are in this repository;
- `egress/` is in `openddil-demo`.

| Class (manifest id) | Overlay path | Consumed at run time by | Evidence |
|---|---|---|---|
| `kinds` | `kinds/` | The hub egress Deployments, through a copy: the overlay's check holds `kinds/` equal to the `egress.kinds` value, and that value is the `-egress-kinds` ConfigMap the gate, assembler, intake and forwarder mount. The folder itself is never read by the chart. | ConfigMap `templates/egress.yaml:184-186`; mounts `:159`, `:351`, `:554`, `:729`; the equality check is `checks.sh:76` (README check 5, `README.md:50`) |
| `dimensions` | `dimensions.yaml` | **None.** Read by the overlay's own dimension check and fed to the contract-b validator, both in CI. No template reads it. | `checks.sh:73`, `:96`; the word appears in three templates only as prose |
| `declarations` | `declarations/` | **None.** Each file is a request body for the site-declaration route, which the design records as not built. The only loader is an operator-run script, and it refuses on a 404. No chart Job or ConfigMap posts or mounts these files. | `checks.sh:74`; `decisions/DESIGN-2026-11-06-site-declaration.md:3`; `scripts/migrate_site_declarations.py:5-16`, `:553` |
| `enumeration` | `enumeration/` | **None in this chart.** The manifest names the DIS simulator as its reader. The simulator runs outside this chart, and no chart path mounts the file. The chart's stub adapter (off by default) takes its simulator script from a ConfigMap the operator supplies. | `checks.sh:75`; `overlay-manifest.yaml:25-27`; `values.yaml:2632-2639` |
| `algorithms` | `algorithms/` | **None from the overlay.** The overlay's units are tested against the harness in CI. A pod loads its units from the bundle (`/bundle/agents/algorithms`), and the chart reads its own `files/algorithms/` only to validate at render. | `checks.sh:147-173`; `templates/_algorithms.tpl:12-17` |
| `values` | `values/` | **Every row of the component table.** This is the helm values chain, in `chain.txt` order, applied at install and upgrade time. | `values/chain.txt`; `values/egress.yaml`; `checks.sh:78` |
| `contract-b` | `contract-b/` | **None.** It is a replay file for the offline validator, run in CI. | `checks.sh:92-97` |
| `ci` | `.github/workflows/` | **None.** It is the workflow that runs `checks.sh`. | `README.md:57` |

The eight rows are the manifest's eight `id:` lines, in the manifest's order. Nothing ties the two mechanically. See *Blocked / not covered*.

## The components

These are the components that consume `values` and `kinds` when the template
overlay's chain is rendered. All of them are hub (root) components: the
template marks egress "HUB ONLY" (`templates/egress.yaml:16-18`), sets every
egress pod's broker to the root broker (`:20`), sets the policy decision point
to the root's (`:21`), and gives each pod the root Postgres. TAK and the CoT
adapter are off in the template overlay, and the picture service is off by
default, so none of them has a row.

| Service | Chart | Tier | Reads | Writes | Ext. runtime dep | Class |
|---|---|---|---|---|---|---|
| `egress-gate-c2` (`egress.yaml:53-55`), one gate and one consumer group for every route (`:42`) | demo (egress) | root | root broker: each route's source topic, and by default `asset-logistics-status`, which reaches the root over the edge bridge; routes and kinds ConfigMaps (`:154`, `:159`) | root broker: each route's sink topic | PDP (root, `:21`) | **TBC** (root-local); leaf-origin input arrives late, not lost, through the bridge (TBB in 2026-08-08) |
| `egress-pane-api` (`:209`) | demo (egress) | root | root Postgres, PDP (root) | serves HTTP | Postgres (root), PDP (root) | **TBC** (root-local) |
| `egress-assembler` (`:267`), when `egress.assembler.enabled` | demo (egress) | root | root broker: `asset-cm-state`, which for a tier-managed edge is bridged up from the edge (`templates/_helpers.tpl:1266-1280`); root Postgres; config and kinds (`:347`, `:351`) | root broker: its output topic | Postgres (root); PDP only when the picture is on | **TBC** (root-local); a severed edge's episodes arrive late through the bridge |
| `egress-intake` (`:423`), when `egress.intake.enabled` | demo (egress) | root | **an outside endpoint, polled**; root broker: its answers topic; root Postgres; PDP (root); config and kinds (`:550`, `:554`) | root broker: its onward topic | **outside endpoint**; a credentials Secret and a CA ConfigMap supplied out of band | **TBB** against the outside link: a failed fetch is logged as a warning, nothing is stored, and the next poll comes after `poll.interval_s` (`egress/intake.py:709-713`, `:1284-1295`). The intake has no stated limit: no count or deadline ends the polling while the link is down. A PDP outage is no decision, not a refusal (`intake.py:462-476`). Registry versions unavailable at start is fatal after backoff (`intake.py:1354-1362`). |
| `egress-forwarder` (`:599`), when `egress.forwarder.enabled` | demo (egress) | root | root broker: its sink topics; the root Postgres delivered-events ledger | **an outside endpoint, by HTTP POST** (and its credential URL) | **outside endpoint**; Postgres (root); Secrets supplied out of band | **TBB** against the outside link: the retry is a loop inside one message with backoff, and nothing is committed until the message has an outcome. After `OPENDDIL_FORWARD_RETRY_MAX_S` (default 86400 s) it is recorded held or failed, then committed (`egress/forwarder.py:18-48`, `:103-105`). While one record retries, every partition assigned to the forwarder is paused, so the records behind it wait (`egress/forwarder.py:27-37`). The ledger turns a replay into `duplicate`. |
| `egress-stub-sink` (`:807`), when `egress.stubSink.enabled` | demo (egress) | root | its artifacts ConfigMap (`:797`) | serves HTTP | — | n/a (a test destination; no template overlay URL points at it) |
| `topic-init` hook Job (`templates/infrastructure.yaml:863-872`) | demo | root | `egress.hubTopics` | creates the root's egress topics | root broker | n/a (install, upgrade and rollback only) |

## Findings

1. **No overlay class makes a run-time component NT under a leaf uplink cut.**
   Every egress component runs at the root and reads only root-local inputs.
   The two inputs that start at a leaf, `asset-cm-state` and
   `asset-logistics-status` for a tier-managed edge, reach the root only
   through the edge bridge. The 2026-08-08 table already classes that bridge
   TBB, so a cut delays these components' input and does not stop them.
2. **The egress connectors' cut is the outside link. The forwarder buffers it;
   the intake polls through it.** The forwarder holds a record, with no commit,
   until it reaches an outcome, and gives up only after a stated limit; what
   happens then is recorded, not silent. The intake has no stated limit: it
   logs a failed poll as a warning and polls again after its interval, for as
   long as the link is down. *Whether a destination
   system itself degrades honestly is outside this sweep.*
3. **Six of the eight classes are consumed only in CI.** A cut cannot reach
   them, and their rows say so. That is the honest answer for those rows, not
   a gap.
4. **`kinds` reaches run time only as a copy.** The ConfigMap is built from
   `egress.kinds` in the values chain, not from `kinds/`. The two are held
   equal by the overlay's check, not by the chart. A real overlay that skips
   the check could run kinds other than the ones in its folder.

## Conclusions

- **UD-3's question is answered for the public classes**, at the depth the
  2026-08-08 table answers its own. Both are derived and neither is observed.
- **The table is written over the manifest's classes**, so a private overlay
  can be read against it without naming its contents: each private component
  is an instance of one of these classes, or it is a class the manifest does
  not declare.
- **ADR-0036's UD-3 status is not changed here.** Whether this reading closes
  it is a ruling, not something this audit can find.
- Not fixed here, per the box.

## Blocked / not covered

- **Nothing ties the class table to the manifest.** The manifest has no field
  that names a class's run-time consumer, and none is added here. A reader
  checks the table by hand: the first column must equal the manifest's `id:`
  lines, in order:
  `grep '^  - id:' openddil-starter-kit/tools/init-overlay/template/overlay-manifest.yaml`.
  If the manifest gains a class, this table is out of date until a row is
  added.
- **Private overlays.** A component a private overlay adds beyond these
  classes is not in this sweep. By the manifest's rule, such an overlay is
  still a superset of the eight classes.
- **Off by default, not read.** TAK, the CoT adapter, the picture service and
  the exercise stub adapter.
- **The DIS simulator** reads the enumeration class outside this chart, and
  is not read here.
- **Live verification of any row.** As for the 2026-08-08 table, no row has
  been observed under a cut (UD-2).
