"""
test_usage_meters.py — the usage meter declarations (ontology/usage_meters.yaml).

Provisional. Nothing reads the file yet. These tests hold the rules its
header states, so a later edit cannot quietly break one, and they tie its
entries to the baselines this repository ships.
"""
import pathlib

import pytest
import yaml

ROOT = pathlib.Path(__file__).parent.parent
FILE = ROOT / "ontology" / "usage_meters.yaml"
BASELINES = ROOT / "baselines"
ADR = ROOT / "decisions" / "ADR-0051-failure-records-for-fracas.md"

# The closed set of meter kinds, in the order ADR-0051 §3 lists them.
KINDS = ("count:rounds", "count:moves", "duration:emitting")


class _NoRepeatedKeys(yaml.SafeLoader):
    """safe_load keeps the last of two equal keys and says nothing."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            assert key not in seen, (
                f"repeated key at line {key_node.start_mark.line + 1}")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _load_text(text):
    return yaml.load(text, Loader=_NoRepeatedKeys)  # noqa: S506 (a SafeLoader)


def _load():
    return _load_text(FILE.read_text(encoding="utf-8"))


def _baseline_variants():
    out = set()
    for path in sorted(BASELINES.glob("*.yaml")):
        out.add(yaml.safe_load(path.read_text(encoding="utf-8"))["platform_variant"])
    return out


def test_top_level_shape():
    doc = _load()
    assert set(doc) == {"schema_version", "variants"}
    assert doc["schema_version"] == 1 and not isinstance(doc["schema_version"], bool)
    assert isinstance(doc["variants"], dict) and doc["variants"]


def test_each_entry_declares_known_kinds_once():
    for variant, entry in _load()["variants"].items():
        assert isinstance(variant, str) and variant == variant.strip() and variant
        assert isinstance(entry, dict) and set(entry) == {"meters"}, variant
        meters = entry["meters"]
        assert isinstance(meters, list), variant
        for kind in meters:
            assert kind in KINDS, variant
        assert len(set(meters)) == len(meters), variant


def test_the_loader_here_refuses_a_repeated_key():
    # The check above is only worth something if the loader really refuses.
    with pytest.raises(AssertionError, match="repeated key at line 3"):
        _load_text("variants:\n  A: {meters: []}\n  A: {meters: []}\n")
    with pytest.raises(AssertionError, match="repeated key at line 4"):
        _load_text("variants:\n  A:\n    meters: []\n    meters: []\n")


def test_entries_are_exactly_the_variants_that_have_a_baseline():
    # The header says so. A baseline added without an entry would leave its
    # variant with no declared meter; an entry with no baseline names a
    # variant nothing here describes.
    baselines = _baseline_variants()
    assert baselines, "no baselines found"
    assert set(_load()["variants"]) == baselines


def test_every_entry_declares_the_two_meters_that_exist():
    # So reading the file changes no record. Which meter a variant wears by
    # is the project owner's to say; changing an entry is that decision.
    for variant, entry in _load()["variants"].items():
        assert entry["meters"] == ["count:rounds", "count:moves"], variant


def test_no_entry_declares_the_emitting_meter():
    # Nothing accumulates it yet (ADR-0051 §3). An entry may declare it once
    # something does.
    for variant, entry in _load()["variants"].items():
        assert "duration:emitting" not in entry["meters"], variant


def test_the_kinds_are_the_ones_the_decision_record_lists():
    text = ADR.read_text(encoding="utf-8")
    section = text.split("### 3. Usage is a declared meter per variant", 1)[1]
    section = section.split("\n### ", 1)[0]
    rows = [line.split("|")[1].strip().strip("`")
            for line in section.splitlines()
            if line.startswith("| `")]
    assert tuple(rows) == KINDS


def test_the_header_names_every_kind():
    header = "".join(
        line for line in FILE.read_text(encoding="utf-8").splitlines(True)
        if line.startswith("#"))
    for kind in KINDS:
        assert f"#   {kind} " in header, kind
