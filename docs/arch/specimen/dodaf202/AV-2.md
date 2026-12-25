# Sample Fleet System: AV-2 Integrated Dictionary (DoDAF 2.02)

built on OpenDDIL 0.1.161

From UAF 1.2 Information-Dictionary (Am-If).

The terms the ontology declares, generated from [`ontology/`](../../../../ontology/) when the view is rendered. Each row is one declared term: its file, its path in the file, its shape, how many entries it holds and the field names those entries use. No entry is listed, so the dictionary describes the vocabulary and states nothing a deployment declares. A file with no row, or a row whose term the file does not hold, fails the render.

| File | Term | Kind | Entries | Fields |
|---|---|---|---|---|
| asset_identity_aliases.yaml | aliases.dis | records | 3 | canonical_asset_id, dis_entity_id, notes |
| closure_reasons.yaml | reasons | map of records | 5 | aligned_to, alignment, basis, candidate, censors_life, confirms_failure, ends_life, in_bit_counts, in_reliability, meaning |
| dis_appearance.yaml | populating_sources | map of records | 1 | declared_by, declared_on, note |
| dis_appearance.yaml | appearance | map of records | 2 | damage, deactivated, firepower_kill, launcher, mobility_kill, power_plant, siso_ref |
| dis_condition.yaml | level_order | values | 7 | none |
| dis_condition.yaml | source_order | values | 4 | none |
| dis_condition.yaml | appearance | record | 4 | damage, power_plant_off, deactivated, zero_after_claim |
| dis_condition.yaml | emission.populating_sources | map of records | 1 | declared_by, declared_on, note |
| dis_condition.yaml | emission.baselines | empty map | 0 | none |
| dis_condition.yaml | data_health | record | 6 | populating_sources, datum_id, scale, degraded_below, critical_below, max_age_s |
| dis_entity_types.yaml | mappings | map of records | 14 | cbm_schema, cm_schema, default_baseline, deployment_signal, domain_authority, handling, nomenclature, platform_family, platform_variant, siso_description, siso_ref |
| platform_reference.yaml | platforms | map of records | 3 | domain_authority, fuel_capacity, weight_class |
| platform_variant_aliases.yaml | aliases.dis | empty list | 0 | none |
| repair_types.yaml | types | map of records | 6 | aligned_to, alignment, kind, meaning, requires |
| usage_meters.yaml | variants | map of records | 4 | meters |

An entry count of 0 is a term the public ontology declares and leaves empty for a deployment to fill. The platform variants a deployment uses: {{slot:platform-variants}}. [Resources-Information](../../views/Rs-If.md) shows the same files on the wire, and [Standards-Taxonomy](../../views/Sd-Tx.md) shows the standards they cite.

CI checks every entity type in the ontology against the SISO reference table, by both its number and the name SISO gives it. A permanent red step plants a type that SISO holds under another platform's name and requires the check to refuse it.

## Terms

Terms the decision records use that the ontology does not declare. From [ADR-0059](../../../../decisions/ADR-0059-condition-monitoring-bit-and-usage-alignment.md) §6 on, the first two are written out in full, never as "CM".

| Term | Meaning here |
|---|---|
| Configuration management | What an item is built to and what has been done to it: baselines, modifications and their compliance, and status accounting. "CM" survives only inside identifiers that already carry it, such as `cm-service`, and there it means this |
| Condition monitoring | What state an item is in, from what it reports and what is measured: detection, health, prognosis and advice |
| Condition-based maintenance | Maintenance decided from condition monitoring rather than from a fixed interval |
| Built-in test | A test an item runs on itself, reporting a result and a fault. Today it arrives only as free fault-code strings |
| Fault code | A key into a deployment's fault catalog. It is not a failure mode |
| Failure mode | The manner in which a failure occurs (IEC 60812). No record carries one today |
| Episode | One fault on one component of one asset, from open to close, kept after it closes (ADR-0051) |
| Usage meter | A declared, monotonic measure of use per variant, with its unit, such as rounds fired (ADR-0051 §3) |
| Remaining useful life | Remaining time, or use, before health falls below a defined failure threshold (ISO 13381-1). Today's wear value is a percentage of an authored life, not this |
| Sample | A measured value with its unit, entity and time: a SOSA observation. SOSA also has a class named "Sample", whose definition was not read; the shared name is not a mapping |

## Sources

| Claim | Source | Decision | Evidence |
|---|---|---|---|
| The table | [`ontology/`](../../../../ontology/) | Generated | Generated |
| Entity types checked against the SISO reference, with a red check | [ontology-siso.yml](../../../../.github/workflows/ontology-siso.yml) | Standing | Built |
| The terms | [ADR-0059](../../../../decisions/ADR-0059-condition-monitoring-bit-and-usage-alignment.md) | Proposed | Design only |
