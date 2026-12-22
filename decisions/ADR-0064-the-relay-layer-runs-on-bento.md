# ADR-0064 — The relay layer runs on Bento, not Redpanda Connect

## Status

**PROPOSED 2026-12-22.** The move was ordered by the project owner on 18 December 2026. That followed a test, on 17 December, of
every Bloblang mapping under Bento. The code changes are drafts in openddil-helm, openddil-demo and
openddil-customer-bundle-example, and none has merged. This record becomes accepted after the drafts merge and a
one-edge lab trial compares consumer lag and the relay metrics against Redpanda Connect.
**Supersedes, in part:** the engine named in ADR-0010 (§Decision, "Redpanda Connect Bloblang transforms"). The rest of
ADR-0010 stands: one intake per feed, one common Silver shape, and protocol quirks kept inside the intake.
**Read at:** the draft branches and the two release binaries, 17 to 22 December 2026. These are reads and local runs. Nothing
here has run in a lab.

## Context

The relay layer is the set of stream processors that run Bloblang mappings between topics, and between tiers. It covers the DIS
mapper, the edge relay, the edge-to-HQ bridge, the two intake relays and the tier uplink. Until now it ran on Redpanda
Connect 4.91.0.

- **Licence.** Redpanda Connect mixes Apache 2.0 components with components under Redpanda's own licences. Its image
  carries a licence flag and sends anonymous telemetry. Bento (`warpstreamlabs/bento`) is an MIT-licensed fork of the
  same code base. Bloblang, the mapping language, is MIT in both.
- **Coverage.** Every Bloblang mapping and config in OpenDDIL was run under both binaries: 63 files, 30 of them Bloblang
  (3,860 lines). Each one that passes under Connect also passes under Bento.
  - Connect has 15 Bloblang functions and methods that Bento lacks. None of the 15 appears in any of the 63 files.
  - Every component we use is in Bento's open-source set: the kafka, kafka_franz, amqp_0_9, mqtt, http_server and broker
    inputs; the kafka, kafka_franz, amqp_0_9 and reject outputs; and the sql_select, http, cache, cached, protobuf, metric,
    for_each and resource processors.
  - We use neither Connect's own `redpanda` input and output nor any licensed component.
- **Broker choice.** This record is about the processor only. It does not choose the broker, which is decided separately.

## Decision

1. **The relay layer runs on Bento 1.23.0**, as `ghcr.io/warpstreamlabs/bento:1.23.0`. The image is pinned by its index
   digest, and the mirror keeps the digest. A version change is a reviewed change to that pin.
2. **The mappings do not change.** The Bloblang files, the Bloblang interpolation in the chart, and the opaque-id checker
   for Bloblang (`tools/check_asset_id_opaque.py` in this repository) are unchanged.
3. **Names that other systems depend on are kept.** The following stay as they are, so no offsets move and no dashboard or alert
   changes:
   - every Kafka consumer group id, including `connect-dis-mapper`;
   - every client id, transactional id and topic;
   - every metric name.
4. **Names that describe the engine change.** In the chart, the workloads, values key, container and config file are named
   for the layer ("relay"), not for an engine. File names owned by other repositories keep their names until those
   repositories rename them.

## Consequences

- **One Kafka input field changes.** Connect's `start_offset` is Bento's `start_from_oldest`, in one example-bundle config.
  It is the only edit outside names and paths.
- **The test command differs.**
  - Bento's `test` has no `--verbose`, and `-r` goes before `test`.
  - Bento looks for `<name>_bento_test.yaml` where Connect looked for `<name>_benthos_test.yaml`.
  - The golden-case scripts and their CI jobs follow these rules.
- **No telemetry flag.** Bento 1.23.0 has no `--disable-telemetry` flag. Given the flag, before or after `run`, it prints
  its usage and exits with status 0, so a relay started with it stops without reporting an error. No relay may pass it.
  Nothing replaces it.
- **Metrics.** The relay-stall probe and the chart's render check read `input_received` and `output_sent` from the
  relay's `:4195/metrics`. Bento 1.23.0 serves both under the same names, checked against the pinned image on
  22 December 2026, so the probe and the check are unchanged.
- **Supply chain.** Bento's images are signed with cosign, but its release binaries are not. The CI jobs that fetch the binary
  for golden cases check it against a pinned sha256. Each image-building repository generates a CycloneDX SBOM in CI.
- **Earlier records keep their wording.** These name Redpanda Connect as the engine of their day, and are history, not
  instructions:
  - ADR-0010 (line 16);
  - ADR-0021 (line 196);
  - ADR-0023 (lines 59 and 179);
  - ADR-0038 (line 61);
  - ADR-0059 (line 418);
  - FOLLOW-UPS, GENERALIZATION-DEBT, AUDIT-2026-08-08 and PLAN-arc2-slice2-opening-package.
  
  The architecture views take their names from the pinned chart and bundle. They follow when those pins move past the
  merged drafts, with the specimen refreshed and the annotation exceptions updated in the same change.

## Not decided here

- **The broker.** This record does not choose Redpanda, Kafka or another broker.
- **Other processors.** Whether any unit moves from the relay layer to a stream library (Faust, Quix Streams) is decided
  per unit.
- **The engine of customer deployments that copy the example bundle.** They move when they next take the bundle.
