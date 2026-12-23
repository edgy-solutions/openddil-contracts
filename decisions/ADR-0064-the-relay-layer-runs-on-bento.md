# ADR-0064 — The relay layer runs on Bento, not Redpanda Connect

## Status

**PROPOSED 2026-12-22.** The project owner chose the direction on 18 December 2026, after a test, on 17 December, of
every Bloblang mapping under Bento, and the drafts were built that night. The steps are not ordered: merging the drafts
and rolling them are not yet scheduled. The swap rolls after activation, on the owner's own word for it. The code
changes are drafts in openddil-helm, openddil-demo and openddil-customer-bundle-example, and none has merged. This record
becomes accepted when the drafts merge, the owner gives the word to roll, and a one-edge lab trial compares consumer lag
and the relay metrics against Redpanda Connect.
**Supersedes, in part:** the engine named in ADR-0010 (§Decision, "Redpanda Connect Bloblang transforms"). The rest of
ADR-0010 stands: one intake per feed, one common Silver shape, and protocol quirks kept inside the intake.
**Read at:** the draft branches and the two release binaries, 17 to 22 December 2026, and the pinned image, run on
23 December 2026. These are reads and local runs. Nothing here has run in a lab.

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
- **No telemetry flag.** Bento 1.23.0 has no `--disable-telemetry` flag. Run against the pinned image on
  23 December 2026 with the flag in four positions (before and after `run`, with and without a config): each time it
  prints "flag provided but not defined: -disable-telemetry" and its usage, and exits with status 0. A relay started
  with the flag therefore stops at once with a clean exit: where restarts happen only on failure it stays stopped,
  and where a container is always restarted it loops without ever reporting an error. No relay may pass it. Nothing
  replaces it.
- **Metrics.** The relay-stall probe and the chart's render check read `input_received` and `output_sent` from the
  relay's `:4195/metrics`. Read from the pinned image on 23 December 2026, with a config that passes 30 messages:
  both names are served, each with the labels `label` and `path` (`path="root.input"`, `path="root.output"`), and
  both read 30. So the probe and the check are unchanged. The kept test (next point) asserts part of that: both names
  are served, each carries a `label` and a `path` label, and each count is above 0. The two `path` values and "both
  read 30" were seen once, by hand; no test asserts them.
- **How the image was run, and where the run is kept.** Both runs used the image by its pinned digest, in a container
  with no network and no published port, on one machine, while no other test ran on it. The image was already on
  that machine, so those two runs pulled nothing; the test pulls the image by its digest where it is not held. The config
  generates a message every 200 ms and drops it. The metrics were read inside the container, from `127.0.0.1:4195`,
  with the image's own `wget`. The same run is a test in the chart draft:
  `scripts/tests/test_relay_image_run.sh` on openddil-helm's `chore/connect-to-bento`, which reads the image from
  `values.yaml` and which that draft's `Chart checks` workflow runs. Until that draft merges, the run is in no merged
  repository: it was run locally.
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

## Going back

Going back to Redpanda Connect is a chart rollback plus an image pin, and it stays that small only while the rules below hold.

- **What makes it small.** The mappings are unchanged, and every consumer group id, client id, transactional id, topic and
  metric name is kept (Decision 2 and 3). So a relay restarted on Connect resumes from the same offsets, and the dashboards
  and the stall probe read the same names.
- **What has to be undone.** The image pin; the `start_from_oldest` field in the one example-bundle config; the test
  command and the test-file suffix in the golden-case scripts and their CI jobs; and the chart's engine-neutral names
  (Decision 4). The chart refuses the old values key at render time, so values written for one side do not render on the
  other: going back is a rollback of the chart release with its values, not a values edit.
- **What is put back in the chart.** The values key `relay` is `redpandaConnect` again. Under it and under
  `edgeHqBridge`, `image` is `docker.redpanda.com/redpandadata/connect`, tag `4.91.0`, again; that pin has a tag and
  no digest. A deployment that pulls through a mirror names the mirror's copy of that image under the same two keys,
  so the mirror must still hold it.
- **What does not come back.** Nothing stored. In the chart's default render every relay is a Deployment or a Job
  with config maps and scratch space only: no relay has a volume that outlives its pod. Its position is the consumer
  group's offsets, which the broker keeps and both engines read. Messages a Bento relay passed stay passed; a relay
  on Connect goes on from there.
- **What must still be there.** The chart release to go back to: the rollback names a revision in the release's
  history, and Helm keeps ten by default. Once that revision is gone, going back is an install of the earlier chart
  version with the values file that went with it, so both are kept until the trial is over.
- **What it costs at run time.** Every relay workload is replaced on the roll, in either direction, because the workload
  names change. Offsets are kept by the group ids, so the cost is a restart of each relay, not a replay.
- **What would close the way back.** A mapping that uses a function or component only Bento has. None does today. A
  mapping change that adds one is reviewed as a change to this record.

## Not decided here

- **When the steps happen.** The direction is chosen; the order of merging and rolling is not, and the roll waits for
  activation and the owner's word (see Status).
- **Who removes the telemetry flag.** A separate open chart change adds `--disable-telemetry` to the relay containers for
  Connect. Under Bento no relay may pass it (see Consequences). Which change drops it is open: the Bento chart change, the
  change that adds it, or a lab test that fails on it. Until that is settled, the two chart changes must not both merge
  as they are.
- **The broker.** This record does not choose Redpanda, Kafka or another broker.
- **Other processors.** Whether any unit moves from the relay layer to a stream library (Faust, Quix Streams) is decided
  per unit.
- **The engine of customer deployments that copy the example bundle.** They move when they next take the bundle.
