"""Tests for openddil_labels.stamp.declared_from_two_rows (ADR-0055 section 3b, ruling C-2 (b))."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_labels.lk2 import NoKey  # noqa: E402
from openddil_labels.policy import load_policy  # noqa: E402
from openddil_labels.stamp import (  # noqa: E402
    Stamped,
    declared_from_row,
    declared_from_two_rows,
    generate_combine_vectors,
    stamp,
)

VEC = pathlib.Path(__file__).resolve().parents[1] / "lib" / "python" / "openddil_labels" / "vectors"
CASES = json.loads((VEC / "combine.json").read_text(encoding="utf-8"))
POLICIES = {n: load_policy(VEC / n) for n in {c["policy"] for c in CASES}}
FIRST = POLICIES["policy-first-dimension.yaml"]


def run(case):
    pol = POLICIES[case["policy"]]
    combined = declared_from_two_rows(
        case["originator_nation"], case["releasable_to"], case["asset_dims"], case["site_dims"], pol.declaration
    )
    return stamp(combined, pol, life=None)


def test_vector_file_is_what_the_generator_produces():
    assert CASES == json.loads(json.dumps(generate_combine_vectors()))


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_vector_reproduces(case):
    res = run(case)
    exp = case["expect"]
    if "key" in exp:
        assert isinstance(res, Stamped)
        assert (res.label_key, res.body) == (exp["key"], exp["body"])
    else:
        assert res == NoKey(exp["no_key"], exp["dimension"])


def holders(asset):
    res = stamp(
        declared_from_two_rows("ATL", [], asset, {"data_rights_holder": ["H1", "H2"]}, FIRST.declaration),
        FIRST,
        life=None,
    )
    assert isinstance(res, Stamped)
    return res.body["dims"]["data_rights_holder"]


def test_an_asset_naming_fewer_holders_cannot_drop_the_sites_holder():
    assert "H1" in holders({"data_rights_holder": ["H2"]})
    assert "H1" in holders({"data_rights_holder": []})


@pytest.mark.parametrize(
    "asset,site,decl",
    [
        (5, {"data_rights_holder": ["H1"]}, FIRST.declaration),
        ({"data_rights_holder": ["H1"]}, "x", FIRST.declaration),
        ({"data_rights_holder": ["H1"]}, {"data_rights_holder": ["H1"]}, None),
        ({"data_rights_holder": 5}, {"data_rights_holder": ["H1"]}, FIRST.declaration),
        ({"data_rights_holder": ["H1"]}, {"data_rights_holder": ["H1"]}, "x"),
    ],
)
def test_never_raises(asset, site, decl):
    res = declared_from_two_rows("ATL", [], asset, site, decl)
    assert isinstance(res, (dict, NoKey))


@pytest.mark.parametrize("dims", [None, {"data_rights_holder": ["H1"]}, {"nation": "x"}, 5])
def test_one_source_is_declared_from_row(dims):
    d = FIRST.declaration
    assert declared_from_two_rows("ATL", ["BDR"], dims, None, d) == declared_from_row("ATL", ["BDR"], dims)
    assert declared_from_two_rows("ATL", ["BDR"], None, dims, d) == declared_from_row("ATL", ["BDR"], dims)


def _canonical(res):
    if isinstance(res, Stamped):
        return ("stamped", res.label_key, json.dumps(res.body, sort_keys=True, separators=(",", ":")).encode())
    return ("nokey", res)


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_no_site_declaration_stamps_byte_equal_to_the_single_source_stamp(case):
    """With no site declaration, the combine changes nothing: the stamp is the single-source stamp, key and body bytes."""
    pol = POLICIES[case["policy"]]
    orig, rel, asset = case["originator_nation"], case["releasable_to"], case["asset_dims"]
    combined = stamp(declared_from_two_rows(orig, rel, asset, None, pol.declaration), pol, life=None)
    single = stamp(declared_from_row(orig, rel, asset), pol, life=None)
    assert _canonical(combined) == _canonical(single)
