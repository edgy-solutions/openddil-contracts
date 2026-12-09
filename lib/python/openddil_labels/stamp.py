"""The stamp, with no default (ADR-0055 sections 1a and 2).

A label is stamped from what the row declares. Nothing is filled in: an absent
dimension is a NoKey, an empty list is a value.

One mapping, ruled 9 December: an absent release (None) compiles as []. The
store writes an absent release as an empty array and cannot tell absent from
empty, so a null release would give a key the store refuses. This maps no
dimension and fills no value the row did not carry.
"""

import json
import pathlib
import sys
from collections.abc import Mapping
from dataclasses import dataclass

from . import admission
from .admission import VALUE_MALFORMED
from .lk2 import NO_POLICY, NoKey, compile_label, verify_label


@dataclass(frozen=True)
class Stamped:
    label_key: str
    body: dict


def declared_from_row(originator_nation, releasable_to, dims):
    """Copy the declared values into the label mapping. Never fills a value; an
    absent release is [], as the store reads it."""
    try:
        if dims is None:
            dims = {}
        if not isinstance(dims, Mapping):
            return NoKey("dims_malformed", None)
        if "nation" in dims:
            return NoKey(admission.DIMENSION_UNDECLARED, "nation")
        if releasable_to is None:
            rel = []
        elif isinstance(releasable_to, (list, tuple)):
            rel = list(releasable_to)
        else:
            rel = releasable_to
        out = {"nation": {"author": originator_nation, "release": rel}}
        out.update(dims)
        return out
    except Exception:
        return NoKey(VALUE_MALFORMED, None)


def stamp(declared, policy, *, life):
    """Stamped, or a NoKey. Never raises."""
    try:
        if policy is None:
            return NoKey(NO_POLICY, None)
        if isinstance(declared, NoKey):
            return declared
        decl = policy.declaration
        valid = admission.validate(declared, decl)
        if isinstance(valid, admission.Refused):
            return NoKey(valid.reason, valid.dimension)
        res = compile_label(valid.label, decl, life=life)
        if isinstance(res, NoKey):
            return res
        key, body = res
        if not verify_label(key, body, declaration=decl):
            return NoKey(VALUE_MALFORMED, None)
        return Stamped(key, body)
    except Exception:
        return NoKey(VALUE_MALFORMED, None)


def declared_from_two_rows(originator_nation, releasable_to, asset_dims, site_dims, declaration):
    """Combine an asset declaration and a site declaration into one label mapping, or a NoKey.

    The nation pair is chosen by precedence by the caller and is never changed here.
    Every other dimension takes the stricter of the two (ADR-0055 section 3b high-water).
    A value out of vocabulary or malformed in either declaration refuses the record.
    Never raises.

    The caller cites every declaration whose dims it passed (not None): both, when both
    were passed, even when they state the same values.
    """
    try:
        for dims in (asset_dims, site_dims):
            if dims is None:
                continue
            if not isinstance(dims, Mapping):
                return NoKey("dims_malformed", None)
            if "nation" in dims:
                return NoKey(admission.DIMENSION_UNDECLARED, "nation")
        if asset_dims is None:
            return declared_from_row(originator_nation, releasable_to, site_dims)
        if site_dims is None:
            return declared_from_row(originator_nation, releasable_to, asset_dims)
        keys = list(asset_dims) + [k for k in site_dims if k not in asset_dims]
        for_asset = {k: (asset_dims[k] if k in asset_dims else site_dims[k]) for k in keys}
        for_site = {k: (site_dims[k] if k in site_dims else asset_dims[k]) for k in keys}
        valid = []
        for dims in (for_asset, for_site):
            label = declared_from_row(originator_nation, releasable_to, dims)
            if isinstance(label, NoKey):
                return label
            res = admission.validate(label, declaration)
            if isinstance(res, admission.Refused):
                return NoKey(res.reason, res.dimension)
            valid.append(res.label)
        out = admission.high_water(valid, declaration, single_authorship=True)
        if out is None:
            return NoKey(VALUE_MALFORMED, None)
        return out
    except Exception:
        return NoKey(VALUE_MALFORMED, None)


def _combine_cases():
    first, test = "policy-first-dimension.yaml", "policy-combine-test.yaml"
    h = "data_rights_holder"
    cases = [
        ("ruled_asset_subset", first, "ATL", [], {h: ["H2"]}, {h: ["H1", "H2"]}),
        ("ruled_asset_empty", first, "ATL", [], {h: []}, {h: ["H1", "H2"]}),
        ("ruled_asset_other", first, "ATL", [], {h: ["H2"]}, {h: ["H1"]}),
        ("same_values_both", first, "ATL", [], {h: ["H1"]}, {h: ["H1"]}),
        ("only_asset", first, "ATL", [], {h: ["H1"]}, None),
        ("only_site", first, "ATL", [], None, {h: ["H1"]}),
        ("neither", first, "ATL", [], None, None),
        ("site_states_asset_does_not", test, "ATL", [], _full(drop="handling_level"), _full("L2")),
        ("asset_states_site_does_not", test, "ATL", [], _full("L2"), _full(drop="handling_level")),
        ("hierarchical_asset_low", test, "ATL", [], _full("L0"), _full("L2")),
        ("hierarchical_asset_high", test, "ATL", [], _full("L2"), _full("L0")),
        ("permissive_overlap", test, "ATL", [], _full(ms=["M1", "M2"]), _full(ms=["M2", "M3"])),
        ("permissive_disjoint", test, "ATL", [], _full(ms=["M1"]), _full(ms=["M3"])),
        ("exclusionary_union", test, "ATL", [], _full(ex=["X1"]), _full(ex=["X2"])),
        ("site_out_of_vocabulary", first, "ATL", [], {h: ["H1"]}, {h: ["H9"]}),
        ("asset_out_of_vocabulary", first, "ATL", [], {h: ["H9"]}, {h: ["H1"]}),
        ("site_dims_not_mapping", first, "ATL", [], {h: ["H1"]}, ["H1"]),
        ("site_dims_hold_nation", first, "ATL", [], {h: ["H1"]}, {h: ["H1"], "nation": "BDR"}),
        ("site_dims_undeclared_key", first, "ATL", [], {h: ["H1"]}, {h: ["H1"], "bogus": ["Z"]}),
        ("nation_release_absent", first, "ATL", None, {h: ["H1"]}, {h: ["H1"]}),
        ("nation_release_empty", first, "ATL", [], {h: ["H1"]}, {h: ["H1"]}),
        ("nation_release_listed", first, "ATL", ["BDR"], {h: ["H1"]}, {h: ["H1"]}),
    ]
    return cases


def _full(level="L1", ms=None, ex=None, drop=None):
    dims = {
        "data_rights_holder": ["H1"],
        "handling_level": level,
        "mission_set": ["M1"] if ms is None else ms,
        "excluded_party": [] if ex is None else ex,
    }
    dims.pop(drop, None)
    return dims


def generate_combine_vectors():
    """Golden vectors for declared_from_two_rows then stamp, as a list of dicts."""
    from .policy import load_policy

    vec = pathlib.Path(__file__).resolve().parent / "vectors"
    policies = {}
    out = []
    for name, pol, nation, rel, asset, site in _combine_cases():
        if pol not in policies:
            policies[pol] = load_policy(vec / pol)
        policy = policies[pol]
        res = stamp(declared_from_two_rows(nation, rel, asset, site, policy.declaration), policy, life=None)
        if isinstance(res, NoKey):
            expect = {"no_key": res.reason, "dimension": res.dimension}
        else:
            expect = {"key": res.label_key, "body": res.body}
        out.append(
            {
                "name": name,
                "policy": pol,
                "originator_nation": nation,
                "releasable_to": rel,
                "asset_dims": asset,
                "site_dims": site,
                "expect": expect,
            }
        )
    return out


def _write_combine_vectors():
    path = pathlib.Path(__file__).resolve().parent / "vectors" / "combine.json"
    text = json.dumps(generate_combine_vectors(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


if __name__ == "__main__":
    if sys.argv[1:] == ["--write-combine"]:
        _write_combine_vectors()
    else:
        sys.stderr.write("usage: python -m openddil_labels.stamp --write-combine\n")
        sys.exit(2)
