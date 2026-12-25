"""
test_usage_meters.py — the usage meter declarations (ontology/usage_meters.yaml).

Provisional. No service or library in this repository reads the file; the
architecture dictionary lists its term. These tests hold the rules its
header states, so a later edit cannot quietly break one, and they tie its
entries to the baselines this repository ships. The same check runs on the
shipped file and on documents that break one rule each.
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


def _refusal(doc):
    """Why a parsed document breaks the header's rules, or None when it
    breaks none. Whole file or none: the first broken rule refuses it."""
    if not isinstance(doc, dict) or set(doc) != {"schema_version", "variants"}:
        return "top-level keys"
    version = doc["schema_version"]
    if isinstance(version, bool) or not isinstance(version, int) or version != 1:
        return "schema_version"
    if not isinstance(doc["variants"], dict):
        return "variants is not a mapping"
    if not doc["variants"]:
        return "no variant listed"
    for variant, entry in doc["variants"].items():
        if not isinstance(variant, str) or not variant or variant != variant.strip():
            return "variant name"
        if not isinstance(entry, dict) or set(entry) != {"meters"}:
            return "entry shape"
        meters = entry["meters"]
        if not isinstance(meters, list):
            return "meters is not a list"
        for kind in meters:
            if not isinstance(kind, str) or kind not in KINDS:
                return "unknown kind"
        if len(set(meters)) != len(meters):
            return "kind listed twice"
    return None


def test_the_shipped_file_breaks_no_rule():
    doc = _load()
    assert _refusal(doc) is None


# One good document, and the same document with one rule broken each time.
GOOD = """\
schema_version: 1
variants:
  A:
    meters:
      - "count:rounds"
      - "count:moves"
  B:
    meters: []
"""

BAD = [
    # a mapping where a list belongs
    ("meters is a mapping",
     ('    meters:\n      - "count:rounds"\n      - "count:moves"\n',
      '    meters:\n      "count:rounds": true\n      "count:moves": true\n'),
     "meters is not a list"),
    ("meters is one string",
     ('    meters: []\n', '    meters: "count:rounds"\n'),
     "meters is not a list"),
    ("meters is null",
     ('    meters: []\n', '    meters:\n'),
     "meters is not a list"),
    # an unknown meter kind
    ("a kind outside the closed set",
     ('      - "count:moves"\n', '      - "count:hours"\n'),
     "unknown kind"),
    ("a known kind in another case",
     ('      - "count:moves"\n', '      - "Count:Moves"\n'),
     "unknown kind"),
    ("a kind that is a number",
     ('      - "count:moves"\n', '      - 7\n'),
     "unknown kind"),
    ("a kind that is a mapping",
     ('      - "count:moves"\n', '      - count: moves\n'),
     "unknown kind"),
    # a duplicate meter kind
    ("a kind listed twice",
     ('      - "count:moves"\n', '      - "count:rounds"\n'),
     "kind listed twice"),
    # an unknown variant shape
    ("an entry that is a list",
     ('  B:\n    meters: []\n', '  B:\n    - "count:rounds"\n'),
     "entry shape"),
    ("an entry that is null",
     ('  B:\n    meters: []\n', '  B:\n'),
     "entry shape"),
    ("an entry with no meters key",
     ('  B:\n    meters: []\n', '  B: {}\n'),
     "entry shape"),
    ("an entry with a key the rules do not name",
     ('    meters: []\n', '    meters: []\n    wears_by: "count:moves"\n'),
     "entry shape"),
    ("a variant name that is a number",
     ('  B:\n', '  7:\n'),
     "variant name"),
    ("a variant name with a space after it",
     ('  B:\n', '  "B ":\n'),
     "variant name"),
    ("an empty variant name",
     ('  B:\n', '  "":\n'),
     "variant name"),
    # the file as a whole
    ("a top-level key the rules do not name",
     ('schema_version: 1\n', 'schema_version: 1\nnote: x\n'),
     "top-level keys"),
    ("no schema_version",
     ('schema_version: 1\n', ''),
     "top-level keys"),
    ("schema_version 2",
     ('schema_version: 1\n', 'schema_version: 2\n'),
     "schema_version"),
    ("schema_version true",
     ('schema_version: 1\n', 'schema_version: true\n'),
     "schema_version"),
    ("schema_version as text",
     ('schema_version: 1\n', 'schema_version: "1"\n'),
     "schema_version"),
]
NO_VARIANTS = (GOOD.split("variants:\n", 1)[1], "")
BAD.append(("a variants mapping with nothing in it",
            ("variants:\n" + NO_VARIANTS[0], "variants: {}\n"),
            "no variant listed"))
BAD.append(("a variants key with no value",
            ("variants:\n" + NO_VARIANTS[0], "variants:\n"),
            "variants is not a mapping"))
VARIANTS_AS_A_LIST = 'schema_version: 1\nvariants:\n  - A\n  - B\n'


def test_the_good_document_breaks_no_rule():
    # Without this, a check that refused everything would pass every case
    # below.
    assert _refusal(_load_text(GOOD)) is None


@pytest.mark.parametrize("name, change, want", BAD, ids=[c[0] for c in BAD])
def test_a_document_that_breaks_one_rule_is_refused(name, change, want):
    old, new = change
    assert GOOD.count(old) == 1, name
    assert _refusal(_load_text(GOOD.replace(old, new))) == want


def test_variants_that_is_not_a_mapping_is_refused():
    assert _refusal(_load_text(VARIANTS_AS_A_LIST)) == "variants is not a mapping"
    assert _refusal(_load_text("- 1\n")) == "top-level keys"
    assert _refusal(_load_text("")) == "top-level keys"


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
    # This also holds that no entry declares duration:emitting, which the
    # decision record marks as needing an accumulator.
    for variant, entry in _load()["variants"].items():
        assert entry["meters"] == ["count:rounds", "count:moves"], variant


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


def _header():
    return "".join(
        line for line in FILE.read_text(encoding="utf-8").splitlines(True)
        if line.startswith("#"))


def _header_text():
    """The header as running text: comment marks and line breaks out."""
    words = []
    for line in _header().splitlines():
        words.extend(line.lstrip("#").split())
    return " ".join(words)


def test_the_header_ties_each_marker_to_its_own_case():
    # Whole clauses, so that the two markers swapped do not pass.
    text = _header_text()
    assert "A variant listed here with no meter is marked `not_declared`." in text
    assert "A variant the reader does not find here is marked `not_read`." in text
    assert ("A declared kind the reader cannot read is marked `not_read`, "
            "with the reason.") in text
    assert text.count("`not_declared`") == 1
    assert text.count("`not_read`") == 2


def test_the_header_says_that_neither_marker_is_a_zero():
    text = _header_text()
    assert "None of these is a zero." in text
    assert "a meter that is missing from a record is not a zero" in text


def test_the_header_says_a_file_with_no_variant_is_refused():
    assert "A file that lists no variant is refused as well." in _header_text()


def test_the_header_gives_the_closed_list_as_this_file_s_own_rule():
    # The decision record's section says the opposite of a fixed list, so
    # the header may not put its name on this rule.
    text = _header_text()
    assert "METER KINDS The three kinds below" in text
    assert "This file's own rule, which the decision record does not state:" in text
    assert "The set is closed" not in text
