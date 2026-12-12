"""Tests for openddil_labels.stamp."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_labels.lk2 import NoKey  # noqa: E402
from openddil_labels.model import Declaration, Dimension  # noqa: E402
from openddil_labels.policy import Policy, load_policy  # noqa: E402
from openddil_labels.stamp import Stamped, declared_from_row, stamp  # noqa: E402

VEC = pathlib.Path(__file__).resolve().parents[1] / "lib" / "python" / "openddil_labels" / "vectors"
CHAIN = json.loads((VEC / "first_dimension_chain.json").read_text(encoding="utf-8"))
POLICY = load_policy(VEC / CHAIN["policy_file"])


def run(case):
    return stamp(declared_from_row(case["originator_nation"], case["releasable_to"], case["dims"]), POLICY, life=None)


@pytest.mark.parametrize("case", CHAIN["cases"], ids=[c["name"] for c in CHAIN["cases"]])
def test_chain_case_reproduces(case):
    res = run(case)
    exp = case["expect"]
    if "label_key" in exp:
        assert isinstance(res, Stamped)
        assert (res.label_key, res.body) == (exp["label_key"], exp["body"])
    else:
        assert res == NoKey(exp["no_key"], exp["dimension"])


def test_absent_is_never_defaulted():
    absent = stamp(declared_from_row("ATL", [], {}), POLICY, life=None)
    empty = stamp(declared_from_row("ATL", [], {"data_rights_holder": []}), POLICY, life=None)
    assert absent == NoKey("dimension_missing", "data_rights_holder")
    assert isinstance(empty, Stamped)
    assert empty.body["dims"]["data_rights_holder"] == []
    assert empty.label_key.startswith("lk2:")


def test_declared_from_row_copies_and_passes_through():
    rel = ["BDR"]
    d = declared_from_row("ATL", rel, {"x": ["a"]})
    assert d == {"nation": {"author": "ATL", "release": ["BDR"]}, "x": ["a"]}
    assert d["nation"]["release"] is not rel
    assert declared_from_row("ATL", None, None) == {"nation": {"author": "ATL", "release": []}}
    assert declared_from_row("ATL", None, 5) == NoKey("dims_malformed", None)
    assert declared_from_row("ATL", None, {"nation": 1}) == NoKey("dimension_undeclared", "nation")


def test_absent_release_compiles_as_empty_list():
    # Ruled 9 December: an absent release compiles as []. The store writes an
    # absent release as an empty array, so it cannot tell absent from empty;
    # the stamp must give the key the store recomputes. The store stays strict.
    dims = {"data_rights_holder": ["H1"]}
    absent = declared_from_row("ATL", None, dims)
    assert absent["nation"]["release"] == []
    a = stamp(absent, POLICY, life=None)
    e = stamp(declared_from_row("ATL", [], dims), POLICY, life=None)
    assert isinstance(a, Stamped) and a == e
    assert a.body["dims"]["nation"]["release"] == []
    # Only absence is mapped: a malformed release is still refused, not emptied.
    assert stamp(declared_from_row("ATL", "BDR", dims), POLICY, life=None) != e


def nation_only_policy():
    d = Declaration(
        "urn:oid:1.3.6.1.4.1.32473.3",
        (Dimension.permissive("nation", ["ATL", "BDR"], "nation-steward", has_author=True),),
    )
    return Policy(d, "nation only", False, None, None, "nation-steward", "2026-12-02T04:10:00Z", "test")


def test_key_form_follows_declaration():
    one = stamp(declared_from_row("ATL", ["BDR"], None), nation_only_policy(), life=None)
    two = run(CHAIN["cases"][0])
    assert isinstance(one, Stamped) and one.label_key.startswith("lk1:")
    assert isinstance(two, Stamped) and two.label_key.startswith("lk2:")


def test_no_policy():
    assert stamp(declared_from_row("ATL", [], {}), None, life=None) == NoKey("no_policy", None)


def test_declared_nokey_is_returned():
    nk = NoKey("dims_malformed", None)
    assert stamp(nk, POLICY, life=None) == nk


JUNK = [None, 0, 5, "x", [], [[]], {}, {"nation": None}, {"nation": {"author": ["A"] * 3}}, {1: 2}, {"a": {"b": [object()]}}]


@pytest.mark.parametrize("junk", JUNK, ids=[str(i) for i in range(len(JUNK))])
def test_garbage_never_raises(junk):
    assert isinstance(stamp(junk, POLICY, life=None), (Stamped, NoKey))
    assert isinstance(stamp(junk, POLICY, life=junk), (Stamped, NoKey))
    assert isinstance(stamp(junk, junk, life=None), (Stamped, NoKey))
    assert isinstance(declared_from_row(junk, junk, junk), (dict, NoKey))
    assert isinstance(stamp(declared_from_row(junk, junk, junk), POLICY, life=None), (Stamped, NoKey))
