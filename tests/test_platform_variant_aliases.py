"""
test_platform_variant_aliases.py — Validates platform_variant_aliases.yaml.

Rules checked (from the file header, ADR-0016):
  - File parses and has a top-level 'aliases' mapping
  - 'dis' section exists and is a list (empty is valid)
  - Every feed section is a list
  - Every entry is a mapping with non-empty string 'native' and 'canonical'
  - Every 'canonical' is a key under 'platforms:' in platform_reference.yaml
  - No duplicate 'native' within one feed (exact string match)

The OSS file has no entries, so the entry checks are also exercised on
small in-memory documents, one fault each.
"""
import pathlib

import pytest
import yaml

ONTOLOGY = pathlib.Path(__file__).parent.parent / "ontology"
VARIANTS_PATH = ONTOLOGY / "platform_variant_aliases.yaml"
PLATFORMS_PATH = ONTOLOGY / "platform_reference.yaml"


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _problems(doc, platform_keys):
    """Return one message per fault in doc; each names the feed."""
    problems = []
    for feed, entries in doc["aliases"].items():
        if not isinstance(entries, list):
            problems.append(f"feed '{feed}': section is not a list ({type(entries).__name__})")
            continue
        seen = set()
        for i, entry in enumerate(entries):
            where = f"feed '{feed}' entry {i}"
            if not isinstance(entry, dict):
                problems.append(f"{where}: not a mapping")
                continue
            native = entry.get("native")
            canonical = entry.get("canonical")
            if not _nonempty_str(native):
                problems.append(f"{where}: 'native' missing or not a non-empty string")
            elif native in seen:
                problems.append(f"{where}: duplicate native {native!r}")
            else:
                seen.add(native)
            if not _nonempty_str(canonical):
                problems.append(f"{where}: 'canonical' missing or not a non-empty string")
            elif canonical not in platform_keys:
                problems.append(f"{where}: canonical {canonical!r} not in platform_reference.yaml")
    return problems


@pytest.fixture(scope="module")
def variants():
    with open(VARIANTS_PATH) as f:
        return yaml.safe_load(f)


@pytest.fixture(scope="module")
def platform_keys():
    with open(PLATFORMS_PATH) as f:
        return set(yaml.safe_load(f)["platforms"])


def test_variants_parse_with_aliases_mapping(variants):
    assert isinstance(variants, dict)
    assert isinstance(variants.get("aliases"), dict)


def test_dis_section_is_a_list(variants):
    assert "dis" in variants["aliases"], "'dis' section missing"
    assert isinstance(variants["aliases"]["dis"], list)


def test_every_feed_section_is_a_list(variants):
    for feed, entries in variants["aliases"].items():
        assert isinstance(entries, list), f"feed '{feed}' is not a list"


def test_real_file_has_no_problems(variants, platform_keys):
    assert _problems(variants, platform_keys) == []


KEYS = {"F-16C", "KC-135"}

FAULTS = [
    ("missing_native", {"dis": [{"canonical": "F-16C"}]}, "dis"),
    ("empty_canonical", {"dis": [{"native": "F16", "canonical": "  "}]}, "dis"),
    ("canonical_not_in_platforms", {"dis": [{"native": "F16", "canonical": "X-99"}]}, "dis"),
    (
        "duplicate_native",
        {"dis": [{"native": "F16", "canonical": "F-16C"}, {"native": "F16", "canonical": "KC-135"}]},
        "dis",
    ),
    ("section_is_none", {"dis": [], "adsb": None}, "adsb"),
    ("section_is_mapping", {"dis": [], "adsb": {"native": "F16", "canonical": "F-16C"}}, "adsb"),
    ("entry_is_a_string", {"dis": ["F16"]}, "dis"),
    ("entry_is_a_list", {"dis": [["F16", "F-16C"]]}, "dis"),
    ("entry_is_none", {"dis": [None]}, "dis"),
    ("native_is_an_int", {"dis": [{"native": 16, "canonical": "F-16C"}]}, "dis"),
    ("native_is_a_list", {"dis": [{"native": ["F16"], "canonical": "F-16C"}]}, "dis"),
    ("missing_canonical", {"dis": [{"native": "F16"}]}, "dis"),
    ("canonical_is_none", {"dis": [{"native": "F16", "canonical": None}]}, "dis"),
]


@pytest.mark.parametrize("section", [f[1] for f in FAULTS], ids=[f[0] for f in FAULTS])
def test_fault_yields_one_problem_naming_feed(section, platform_keys):
    feed = next(f[2] for f in FAULTS if f[1] is section)
    problems = _problems({"aliases": section}, KEYS)
    assert len(problems) == 1, problems
    assert f"'{feed}'" in problems[0]


def test_good_two_feed_doc_has_no_problems():
    doc = {
        "aliases": {
            "dis": [{"native": "F16", "canonical": "F-16C", "notes": "ok"}],
            "adsb": [
                {"native": "F16", "canonical": "F-16C"},
                {"native": "K35", "canonical": "KC-135"},
            ],
        }
    }
    assert _problems(doc, KEYS) == []
