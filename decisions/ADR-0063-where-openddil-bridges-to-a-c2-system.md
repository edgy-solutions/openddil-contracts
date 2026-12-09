# ADR-0063 — Where OpenDDIL bridges to a C2 system: what goes out, what comes in, what stays with C2

## Status

**PROPOSED 2026-12-09. Draft. Design only. Nothing here is built.** Ordered by the project owner on 2026-12-08.
The order named the topics and the standards to check, and asked that every claim that could not be checked against
a source be marked.
**Amended 2026-12-09, before the project owner's read,** under the project owner's rulings of 2026-12-08:
- §2c: an XMPP room is a declared destination. Whoever runs the chat server owns the room's membership and declares
  its audience.
- §3d is new: how anything comes back when a route has no return path.
**Builds on:**
- DESIGN-2026-09-06-interface-contracts §1: Contract A, and the thin egress connector that translates and does not
  decide.
- ADR-0043: the egress gate.
- ADR-0046: destinations, routes, kinds, and intake.
- ADR-0056: one identity per thing; every other id is an alias.
- ADR-0061: closed kinds, eligible kinds, one-way routes, and STANAG 4774 labels.
- DESIGN-2026-10-01-cot-bridge: the Cursor on Target connector, built and measured.
**Read at:** contracts main `a719ca9`, 2026-12-09. These are reads, not runs.

## Sources, and how much of each was read

Every statement about a standard below carries one of four marks:
- **(read)**: checked against the source in this table, by section.
- **(read for ADR-0061)**: checked when ADR-0061 was written, and cited from there.
- **(secondary)**: taken from an encyclopaedic or other non-primary public page. Not checked against the standard.
- **(unchecked)**: not checked against any source. A pointer to be read before anything is built on it.

No vendor material is used. Where only vendor material turned up, the point is marked (unchecked).

| Source | What it is | Read |
|---|---|---|
| XEP-0045, Multi-User Chat, version 1.35.6 (2026-11-12), XSF status Stable | The XMPP chat-room standard | Read: the status block, and the glossary of room types (members-only, moderated) and roles |
| XEP-0258, Security Labels in XMPP, version 1.1.1 (2018-11-03), XSF status Stable | The XMPP security-label extension | Read: the status block, §1 (what it does and does not provide), §3 (the `securitylabel` element), §5.2 (use in multi-user chat). The schemas were not checked |
| ADatP-4774 (STANAG 4774), Confidentiality Metadata Label Syntax | The NATO label syntax | Read in full for ADR-0061 |
| ADatP-4778.2, Profiles for Binding Metadata to a Data Object | The NATO binding profiles, including one for XMPP (its Chapter 4) | Read in full for ADR-0061 |
| NATO Interoperability Standards and Profiles (NISP), Baseline 16 catalogue | The NATO catalogue that lists friendly-force tracking and federated mission network profiles | **Not read.** The publisher's server refused the download. Every point that rests on it is marked (unchecked) |
| MIL-STD-6016 (Link 16 messages), MIL-STD-6017 (VMF), MIL-STD-6040 (USMTF), APP-11 (NATO message text formats), MIL-STD-3011 (JREAP), STANAG 5602 (SIMPLE) | Tactical data link and formatted-message standards | **Not read.** MIL-STD-6016 is reported as not publicly released (secondary). The others were not obtained |
| The Cursor on Target base event schema | The event format the existing connector writes | **Not read here.** The connector's design note already marks its `type`, `how`, `point` and `stale` values as unchecked against a fetched schema |

## Context

The framework already sends one picture out. The egress gate (ADR-0043) admits Contract A status records for a C2
destination, and a thin connector turns each admitted record into a Cursor on Target event (DESIGN-2026-10-01).
There is one connector, one destination, and no traffic back.

A C2 system can take more from us, and we need some things from it.
- Readiness belongs in the C2 picture. It should not live only in a logistics screen.
- An alert should reach the people on watch where they already are, which is often a chat room.
- Our assets' positions and identities are already held by C2, and so are their tasking and mission windows. A
  readiness projection without those guesses at demand.

The risk is the other direction. A bridge that grows into a sensor-content processor, a data-link terminal or a chat
reader would take on accreditation, classification and free-text problems the framework is built to avoid. This
record sets the line.

## Decision

### 1. Every bridge is a thin connector behind the gate, one per consumer

- **Out:** a bridge reads only the gate's sink for its destination, as the Cursor on Target connector does. It
  translates. It never decides releasability, severity or identity (DESIGN-2026-09-06 §1; ADR-0029 §1).
- **In:** a bridge writes only to an intake (ADR-0046 §5), which validates the kind, logs a decision and stores the
  record at the owning tier.
- **One connector per consumer and format.** A second consumer is a second destination and a second connector, not a
  fan-out inside one.
- **A connector holds no state the framework needs.** Losing one loses delivery, never a record.

### 2. What we emit

Each item is a **declared kind** (ADR-0046 §3), closed under ADR-0061 Decision 3, and released by the gate to a
destination that `accepts` it.

**2a. Asset readiness and capability status, as formatted messages.**
- The kind is Contract A's status record: readiness (FMC, PMC or NMC), the constraining factors, the capability
  status, and the lifecycle columns (ADR-0044).
- **The connector renders the kind into whatever formatted message the consumer reads.** No message format is chosen
  here, because none has been read:
  - Link 16's platform and system status messages are reported to sit in the J13 family (secondary). The sub-label
    per platform type and the fields are not public, so they are not stated (unchecked).
  - VMF's K-series and USMTF hold status messages too (secondary for VMF; unchecked for USMTF). Their identifiers are
    not stated.
  - NATO's APP-11 message text formats hold logistics reports. Their names and whether one fits equipment readiness
    are not stated (unchecked).
- **We do not generate Link 16 J-series messages ourselves.** That needs the standard, a terminal and a data-link
  accreditation (§4). A C2 or gateway that already holds them translates our formatted message, or our
  Cursor on Target event, into J-series.
- **Preference, to be confirmed by reading:** a logistics or readiness report format suits this data better than any
  ISR format, because readiness is a property of equipment, not a sensor product. Which NATO logistics format fits
  best is an open question (Owed, item 1).

**2b. Status attached to friendly-force positions, beside the existing Cursor on Target feed.**
- The Cursor on Target connector stays as it is. Its `detail` element carries our status and the label, and a
  receiver that does not know them keeps and ignores them (DESIGN-2026-10-01).
- A second connector may write NATO Friendly Force Information (NFFI) for a consumer that reads it. It is reported as
  STANAG 5527, published as ADatP-36, with an IP-based transport profile preferred (unchecked: from the NISP
  catalogue, which was not read).
- **Whether an NFFI record has a field for operational status, and what it may hold, is not known here**
  (unchecked). Until ADatP-36 is read, an NFFI connector carries status only if the format has a declared place for
  it. If it has none, the connector sends nothing for that consumer, and Cursor on Target carries the status.
- **Position is never ours to assert.** We attach status to a friendly force the C2 already tracks, by the alias that
  C2 knows (§6). We do not publish positions for our assets as if we were their source.

**2c. Templated alerts to XMPP chat rooms.**
- **The room is a destination,** with its own route and its own sink, as the Cursor on Target consumer has.
- **The message is a template over a fixed list of fields from the admitted record.**
  - The template has no logic and no attribute access. An unknown placeholder refuses the template at start.
  - Code appends the release line after the template, so no template can drop it. An empty releasable-to list shows
    as "originator only" (ADR-0029).
  - Because every field is bounded, the rendered message is not free text in the sense of ADR-0061 Decision 3. The
    template itself is a declared artefact and is reviewed like a schema.
- **The room is a declared destination** (ruled by the project owner, 2026-12-08).
  - Whoever runs the chat server owns the room's membership and declares the room's audience. That declaration is
    the destination's entitlement: the audience stands where a person would in the release rule (ADR-0043 §1).
  - **We release only what that audience may see.** The gate decides each record against the declared audience, as
    for any destination. It cannot see who is in the room, and it does not try to. Keeping the membership inside the
    declared audience is the chat server operator's responsibility, not ours.
  - **We record the declaration.** The destination entry records who declared the audience, when, and what it is. A
    changed audience is a new declaration, recorded with its own time; the old one is kept. A record released to the
    room can then be traced to the declaration in force when it was sent.
  - The declaration states that the room is members-only. A members-only room is one a user cannot enter without
    being on its member list (XEP-0045 glossary, read). A room that is not declared members-only has no audience
    narrower than everyone who can reach the server, and is not a destination.
- **Labels in the room.** XEP-0258 defines a `securitylabel` element for messages. A room has a clearance, and the
  server must deliver a labelled message only to participants cleared for it, including in room history (§5.2,
  read). ADatP-4778.2 Chapter 4 profiles binding a label to an XMPP element (read for ADR-0061).
  - The connector writes the label in a `securitylabel` element **and** in the appended release line.
  - Whether the destination's chat server enforces XEP-0258 is a fact about that server. The destination entry
    declares it. If it is not declared, the release line is the only label, and the room's membership is the only
    control.
- **Send-only.** The connector joins with no history, sends `groupchat` messages, and drops every incoming stanza
  unread. It takes no commands and sends no replies or receipts. It sends on change only: a new revision or a new
  severity for an asset.

**2d. Tier reports as documents.**
- A tier report is a document rendered from declared kinds. Its label is the high-water of the records it includes,
  computed as a derived record's label (ADR-0055 §3). The report states that label on its first page and in its
  metadata.
- It goes to a destination by file drop. ADR-0061 named the file drop as the next one-way transport, and
  ADatP-4778.2 §9.5 profiles a sidecar binding for a file (read for ADR-0061).
- A tier report is not free text. Every sentence in it comes from a template over declared fields, under the same
  rule as 2c.

### 3. What we take in

Each item is an **inbound kind** with its own intake and its own route. Nothing comes in as a reply on an outbound
route. Where the far side is across a boundary with no return path, the inbound route is its own one-way route
(3d).

**3a. Position and identity of our assets.**
- From NFFI or from Link 16 tracks, **always through a gateway** that already terminates the data link and publishes
  over IP. JREAP (MIL-STD-3011) and SIMPLE (STANAG 5602) are reported as standards for carrying J-series over IP
  (secondary). The gateway is the C2's, not ours.
- **An inbound position is an observation, never an identity.** A track number or unit id is an alias (§6). An
  observation whose alias finds no binding row is kept against that alias and does not create an asset (ADR-0056 §1,
  §3: observation never mints).
- What is taken: the alias, the time, the position, and the source's own identity claim. A field the kind does not
  declare is refused (ADR-0061 Decision 3).

**3b. Tasking and mission windows.**
- An inbound kind with the asset (by alias), the mission window's start and end, and a declared mission type from a
  closed list. It feeds the readiness projection as demand: which assets are needed, and when (ADR-0038's anticipated
  capability envelope).
- **No free-text tasking.** An order's narrative stays in C2. If a consumer can send tasking only as free text, we
  take only the bounded fields of it, or nothing.
- The source format is not chosen here (Owed, item 2).

**3c. Health signals from sensor-product metadata only.**
- A sensor product's metadata can show that a sensor is producing: a timestamp, the platform and sensor that made
  it, a mode. That is evidence of the sensor's health, and it is the only part we take.
- **The product's content is never taken, stored or forwarded.** Only declared metadata fields are, and the kind is
  closed. Which metadata fields each ISR format exposes is not stated here (unchecked).

**3d. How anything comes back when there is no return path** (ruled by the project owner, 2026-12-08).
- **A one-way route carries nothing back.** It gives no reply and no acknowledgement, and we cannot reach across it
  to poll. Today's intake polls its destination over HTTP (ADR-0046 §5), so it cannot be used across a one-way
  boundary.
- **An action record comes back by a second, separately declared one-way route in the other direction.**
  - The return route has its own source entry, its own boundary device, its own kinds and its own declared label,
    each with an owner.
  - Neither route's declaration implies the other. An outbound one-way route with no declared return route has no
    answers. That is a valid state, not a fault.
  - The return route follows ADR-0061 Decision 5 in the other direction. Its kinds are closed and eligible. The
    sender's manifests let us see a missing record without asking.
- **On our side, intake reads what the boundary device delivers.** That is a topic or a file drop that the device
  writes. Intake never polls across a boundary. Its decision steps are unchanged: the kind's schema, the answered
  record, the label match, and the approvers. Only the way it fetches changes.
- **The far side quotes our record's key.** A one-way route has no case id (ADR-0061 Decision 5). An answer names
  the record it answers by that record's `key`, as listed in the outbound manifest.
  - Intake looks the key up among the records released on the outbound route it names.
  - An answer with no key, or with a key we never released on that route, is refused as `answered_record_unknown`.
    As today, that refusal is provisional at first and final after the time-out (ADR-0046 §5).
  - The answer's label must still equal the answered record's label (ADR-0046 §5).
- **An inbound record on a return route is labelled with the route's own declared label** where the record carries
  none (§5, "Labels at the boundary").
- **Not specified here:** the return-route build and the push-in intake. The outbound build of ADR-0061 Decision 5
  comes first and is specified separately.

### 4. What we leave to C2

- **Sensor content:** imagery, motion imagery, ground moving target indicator data and electronic intelligence. The
  standards named for these (STANAG 4545, 4559, 4607, 4609 and 4633) are sensor-content and ISR-library standards
  (unchecked: named, not read). Taking content would make the framework an ISR store, with a classification and
  accreditation burden it is not built for.
- **Joining a tactical data link ourselves.** No terminal and no J-series generation (§2a). A data link needs its
  own network management, crypto and accreditation, and a C2 that already holds one is the right place for it.
- **Reading free-form chat.** We post to rooms (§2c). We never parse what people write. A chat message is free text,
  which a format check cannot judge (ADR-0061 Decision 4), and acting on it would make a chat room an unreviewed
  command channel.

### 5. The ADR-0061 rules that apply

**Schema-heavy and closed kinds (Decision 3).** Every bridge kind, in or out, is a declared schema with
`additionalProperties: false`, bounded strings and bounded arrays. **A bridge route starts only on kinds in
`enforce`.** The `report` mode is for a deployment's own records, not for a boundary.

**Eligible kinds (Decision 4).** A bridge kind that crosses a security domain is declared eligible and carries no
free text. The templated alert (2c) and the tier report (2d) render from eligible kinds. The rendered text is a
projection of bounded fields, not a field of the kind.

**One-way (Decision 5).**
- An outbound bridge route **never waits for an answer** from the C2. Its outcome is `handed_off`.
- An outbound route that crosses a domain is a one-way destination, with a topic or file-drop transport, an eligible
  kind and manifests. This is ADR-0061 Decision 5 as written.
- **An XMPP room is not a one-way destination in that sense.** XMPP is a session protocol, and a room is reached
  through a server, not through a boundary device that reads a topic. So:
  - an XMPP destination is **same-domain only**;
  - it is send-only by the connector's rule (2c), not one-way by transport;
  - an alert for another domain goes by a one-way route to a boundary device, and the far side posts it. A chat
    route across a domain is not designed here.
- **Inbound is separate.** Each inbound kind has its own route and intake. An inbound record is never matched to an
  outbound one as its answer, except where ADR-0046 §5 already defines an answer kind. Across a one-way boundary,
  that answer arrives on a separately declared return route and names the record by its `key` (3d).

**Labels at the boundary.**
- Every outbound record carries its label in the format's own place, and also in our own element where the format
  has none:
  - Cursor on Target: our `detail` element (as built);
  - XMPP: XEP-0258's `securitylabel`, plus the appended release line (2c);
  - a document: its first page and its metadata, with a 4778.2 sidecar where a binding is wanted (2d);
  - a formatted message or NFFI: the format's own security field if it has one (unchecked for each).
- **A record whose format has no place for its label is not sent in that format.** No connector drops a label to fit
  a format.
- Every inbound record is labelled at intake, from the source's declared label, or from the destination entry's
  declared default where the source has none. An inbound record with neither is stored unlabelled and served to
  nobody (ADR-0055 §1a).

### 6. The identity mapping: asset id to track or unit id

- **A track number or unit id is an alias** (ADR-0056 §2): a row `{scheme, value, authority, valid_from}`, with a
  `valid_to` once it stops holding.
  - Each source has its own scheme, for example one for a C2's unit ids and one for a data link's track numbers. Each
    scheme is registered with an owner and its value form.
  - The authority is the system or network that assigned the value, never us.
- **Track numbers are reused,** so a track-number alias always carries `valid_from`, and gets a `valid_to` when the
  source drops or reassigns it. A lookup is always by value and time.
- **The binding is declared, with an owner.** An inbound track binds to one of our identities only through a
  declared alias row. It never binds by name, callsign or proximity (ADR-0056 §4: never by similarity).
- **Out:** a connector writes the alias the destination knows, for the scheme the destination declares. If the asset
  has no alias row for that scheme, the record is withheld for that destination and counted. It is never sent under
  our `asset_id` as if that were the C2's id, and no id is guessed.
- **Never parsed** (ADR-0047). A track number's digits, or a unit id's structure, mean nothing to us.
- **The existing Cursor on Target connector** writes `uid` = `asset_id` today. That stays for the stand-in C2, which
  declares `asset_id` as its scheme. A real consumer declares its own scheme, and the connector reads the alias.

## Alignment declared

| Item | Aligned to | Mark |
|---|---|---|
| Chat rooms, members-only | XEP-0045 | read |
| Labels on chat messages | XEP-0258 `securitylabel`; ADatP-4778.2 Chapter 4 | read; read for ADR-0061 |
| Label syntax | ADatP-4774 | read for ADR-0061 |
| File-drop binding | ADatP-4778.2 §9.5 | read for ADR-0061 |
| Friendly-force status | NFFI, STANAG 5527 / ADatP-36 | unchecked |
| Platform status on a data link | Link 16 J13 family | secondary for the family; unchecked for sub-labels and fields |
| Formatted status messages | VMF K-series; USMTF; APP-11 | secondary for VMF; unchecked for the others |
| Data link over IP, via a gateway | JREAP (MIL-STD-3011); SIMPLE (STANAG 5602) | secondary |
| Sensor content left to C2 | STANAG 4545, 4559, 4607, 4609, 4633 | unchecked |
| Alias rows | ADR-0056 §2 | (internal) |

No schema text, element names or code lists from an unread standard are written here or into any kind.

## What this does not establish

- That any named message format can carry our readiness data, or our label. Each is unchecked until read.
- That a consumer's chat server enforces XEP-0258 labels. The destination declares it.
- That a room's membership stays inside its declared audience. That is the chat server operator's responsibility
  (2c).
- That any boundary device exists that can carry a return route (3d).
- That any route here is accredited. Eligible is not accredited (ADR-0061 Decision 4).
- Which inbound tasking format a consumer uses.

## Owed

1. **Read the NATO logistics reporting formats** and say which fits equipment readiness: what each carries, and
   whether it has a label field. Until then, 2a names no format.
2. **Read the tasking format** a first consumer sends, before 3b's kind is declared.
3. **Read ADatP-36 (NFFI)** for an operational-status field and a security field, before an NFFI connector is built.
4. **Fetch the Cursor on Target base schema** and check the values the existing connector writes (owed since
   DESIGN-2026-10-01).
5. ~~Decide the label for an XMPP destination with no XEP-0258 enforcement.~~ *Settled 2026-12-09 by the 2026-12-08
   ruling, as read here:* we send only what the room's declared audience may see. So the release line is a marking,
   not the control, and a same-domain room without XEP-0258 enforcement is not refused for that reason. If that
   reading is wrong, this item stands.
6. **Specify the return route and the push-in intake (3d)** after the outbound build of ADR-0061 Decision 5.

## Consequences

### Positive

- The framework's place next to C2 is written down. Each new consumer is a connector and a destination entry, not a
  new design.
- No path brings sensor content, data-link traffic or chat text into the framework, so its accreditation surface
  does not grow.
- Identity across systems follows ADR-0056, so a track number is never mistaken for an identity.

### Negative

- Most formats are unread. Until the Owed items are done, the formatted-message and NFFI connectors cannot be
  specified.
- A record is withheld for a destination when the asset has no alias in that destination's scheme. Someone has to
  own alias declarations for every consumer.
- An XMPP room's membership is a control outside the gate, owned by the chat server's operator, not checked by the
  framework. The framework records the declared audience it relied on.
- An answer across a boundary needs a second boundary device pointed the other way. One device does not give both
  directions.

### Neutral

- The Cursor on Target connector is unchanged.

## Related

- DESIGN-2026-09-06-interface-contracts, DESIGN-2026-10-01-cot-bridge.
- ADR-0029, ADR-0038, ADR-0043, ADR-0044, ADR-0046, ADR-0047, ADR-0055, ADR-0056, ADR-0061.
