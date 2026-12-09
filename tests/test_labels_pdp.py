"""Tests for openddil_labels.pdp."""

import copy
import hashlib
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_labels.lk2 import compile_lk2  # noqa: E402
from openddil_labels.pdp import admitted_keys, label_from_body  # noqa: E402
from openddil_labels.policy import load_policy  # noqa: E402

VEC = pathlib.Path(__file__).resolve().parents[1] / "lib" / "python" / "openddil_labels" / "vectors"
CHAIN = json.loads((VEC / "first_dimension_chain.json").read_text(encoding="utf-8"))
POLICY = load_policy(VEC / CHAIN["policy_file"])
POLICIES = {POLICY.policy_id: POLICY}
KEYED = {c["name"]: c["expect"] for c in CHAIN["cases"] if "label_key" in c["expect"]}
REGISTRY = [(e["label_key"], e["body"]) for e in KEYED.values()]
NAME_OF = {e["label_key"]: n for n, e in KEYED.items()}


@pytest.mark.parametrize("v", CHAIN["viewers"], ids=[v["name"] for v in CHAIN["viewers"]])
def test_viewer_table(v):
    got = sorted(NAME_OF[k] for k in admitted_keys(v["viewer"], REGISTRY, POLICIES))
    assert got == sorted(v["admitted"])


def test_red_case_holder_less_viewer_refused_h1_only():
    viewer = {"nation": ["ATL"]}
    keys = admitted_keys(viewer, REGISTRY, POLICIES)
    assert KEYED["h1_only"]["label_key"] not in keys
    assert KEYED["release_bdr_no_holder"]["label_key"] in keys


def test_independent_canonical_hash():
    # The stamp compiles an absent release as [] (ruled 9 December), so the release field is empty, not "~".
    canonical = "lk2|urn:oid:1.3.6.1.4.1.32473.2|nation|ATL||data_rights_holder|H1"
    key = "lk2:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert key == KEYED["h1_only"]["label_key"]


VIEWER = {"nation": ["ATL"], "data_rights_holder": ["H1"]}


def test_unknown_policy_not_admitted():
    assert admitted_keys(VIEWER, REGISTRY, {}) == []
    assert admitted_keys(VIEWER, REGISTRY, {"urn:oid:1.2.3": POLICY}) == []


def test_key_body_mismatch_not_admitted():
    k1 = KEYED["h1_only"]["label_key"]
    b2 = KEYED["release_bdr_no_holder"]["body"]
    assert admitted_keys(VIEWER, [(k1, b2)], POLICIES) == []
    tampered = copy.deepcopy(KEYED["h1_only"]["body"])
    tampered["dims"]["data_rights_holder"] = ["H2"]
    assert admitted_keys(VIEWER, [(k1, tampered)], POLICIES) == []


def test_multi_author_and_rollup_not_admitted():
    multi, body = compile_lk2(
        {"nation": {"author": ["ATL", "BDR"], "release": []}, "data_rights_holder": ["H1"]}, POLICY.declaration, life=None
    )
    roll, rbody = compile_lk2(
        {"nation": {"rollup": True, "release": ["ATL"]}, "data_rights_holder": ["H1"]}, POLICY.declaration, life=None
    )
    assert label_from_body(body) is None and label_from_body(rbody) is None
    assert admitted_keys(VIEWER, [(multi, body), (roll, rbody)], POLICIES) == []


def test_label_from_body_form():
    body = KEYED["h1_only"]["body"]
    assert label_from_body(body) == {"nation": {"author": "ATL", "release": []}, "data_rights_holder": ["H1"]}
    assert label_from_body({"policy": "p", "v": 2, "dims": {}}) is None
    assert label_from_body(None) is None


JUNK_ROWS = [None, 5, "ab", (), ("k",), ("k", None), ("k", {}), ("k", {"policy": 5}), (1, KEYED["h1_only"]["body"]), [[]], {}]


def test_malformed_rows_never_raise():
    reg = JUNK_ROWS + REGISTRY
    assert admitted_keys(VIEWER, reg, POLICIES) == sorted(KEYED[n]["label_key"] for n in ("h1_only", "release_bdr_no_holder"))
    assert admitted_keys(VIEWER, None, POLICIES) == []
    assert admitted_keys(VIEWER, 5, POLICIES) == []
    assert admitted_keys(VIEWER, REGISTRY, None) == []


def test_malformed_viewers_admit_nothing():
    for v in (None, 5, "ATL", [], {"nation": 5}, {1: 2}, {"nation": ["ATL"], "data_rights_holder": 7}):
        assert admitted_keys(v, REGISTRY, POLICIES) == []


def test_output_sorted_and_distinct():
    out = admitted_keys(VIEWER, REGISTRY + REGISTRY, POLICIES)
    assert out == sorted(set(out)) and len(out) == 2
