"""Tests for openddil_labels.policy."""

import copy
import io
import pathlib
import sys
from contextlib import redirect_stderr, redirect_stdout

import pytest
import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_labels import policy as pol  # noqa: E402
from openddil_labels.policy import PolicyError, load_policy, policy_from_data  # noqa: E402

VEC = pathlib.Path(__file__).resolve().parents[1] / "lib" / "python" / "openddil_labels" / "vectors"
EXAMPLE = VEC / "policy-first-dimension.yaml"


def base():
    return yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))


def problems_of(data):
    with pytest.raises(PolicyError) as ei:
        policy_from_data(data)
    return ei.value


def pairs(err):
    return {(p.member, p.reason) for p in err.problems}


def test_example_loads():
    p = load_policy(EXAMPLE)
    assert p.policy_id == "urn:oid:1.3.6.1.4.1.32473.2"
    assert [d.name for d in p.declaration.dimensions] == ["nation", "data_rights_holder"]
    assert p.exports_4774 is False and p.review_period is None and p.supersedes is None


def mut(fn):
    d = base()
    fn(d["policy"])
    return d


def drop(key):
    return lambda p: p.pop(key)


def setv(key, value):
    return lambda p: p.__setitem__(key, value)


def dim(i, key, value):
    return lambda p: p["dimensions"][i].__setitem__(key, value)


def dimdrop(i, key):
    return lambda p: p["dimensions"][i].pop(key)


def export_on(p):
    p["exports_4774"] = True
    p["review_period"] = "P90D"


def export_two_hier(p):
    export_on(p)
    p["dimensions"][1]["type"] = "hierarchical"
    p["dimensions"].append(
        {"name": "level", "type": "hierarchical", "author": False, "vocabulary": ["a", "b"], "owner": "rights-steward"}
    )


CASES = [
    ("top_not_mapping", lambda: ["x"], "(file)", "file_malformed"),
    ("top_extra_key", lambda: dict(base(), other={}), "(file)", "file_malformed"),
    ("policy_not_mapping", lambda: {"policy": []}, "(file)", "file_malformed"),
    ("id_missing", lambda: mut(drop("id")), "policy.id", "member_missing"),
    ("reason_missing", lambda: mut(drop("reason")), "policy.reason", "member_missing"),
    ("supersedes_missing", lambda: mut(drop("supersedes")), "policy.supersedes", "member_missing"),
    ("review_period_missing_member", lambda: mut(drop("review_period")), "policy.review_period", "member_missing"),
    ("unknown_member", lambda: mut(setv("extra", 1)), "policy.extra", "member_unknown"),
    ("dim_unknown_member", lambda: mut(dim(0, "extra", 1)), "policy.dimensions[0].extra", "member_unknown"),
    ("dim_member_missing", lambda: mut(dimdrop(1, "owner")), "policy.dimensions[1].owner", "member_missing"),
    ("id_not_oid", lambda: mut(setv("id", "plain-id")), "policy.id", "policy_id_not_urn_oid"),
    ("id_not_str", lambda: mut(setv("id", 5)), "policy.id", "policy_id_not_urn_oid"),
    ("identifier_blank", lambda: mut(setv("policy_identifier", "  ")), "policy.policy_identifier", "policy_identifier_missing"),
    ("identifier_null", lambda: mut(setv("policy_identifier", None)), "policy.policy_identifier", "policy_identifier_missing"),
    ("exports_not_bool", lambda: mut(setv("exports_4774", 1)), "policy.exports_4774", "member_malformed"),
    ("exports_true_no_period", lambda: mut(setv("exports_4774", True)), "policy.review_period", "review_period_missing"),
    (
        "exports_true_bad_period",
        lambda: mut(lambda p: (export_on(p), p.__setitem__("review_period", "P0D"))),
        "policy.review_period",
        "review_period_missing",
    ),
    ("exports_false_period", lambda: mut(setv("review_period", "P30D")), "policy.review_period", "review_period_unexported"),
    ("export_two_hierarchical", lambda: mut(export_two_hier), "policy.dimensions", "export_dimensions_refused"),
    (
        "export_exclusionary",
        lambda: mut(lambda p: (export_on(p), p["dimensions"][1].__setitem__("type", "exclusionary"))),
        "policy.dimensions",
        "export_dimensions_refused",
    ),
    ("supersedes_bad", lambda: mut(setv("supersedes", "old")), "policy.supersedes", "policy_id_not_urn_oid"),
    ("supersedes_self", lambda: mut(setv("supersedes", "urn:oid:1.3.6.1.4.1.32473.2")), "policy.supersedes", "member_malformed"),
    ("declared_by_blank", lambda: mut(setv("declared_by", "")), "policy.declared_by", "declaration_unowned"),
    ("reason_blank", lambda: mut(setv("reason", " ")), "policy.reason", "declaration_unowned"),
    ("reason_long", lambda: mut(setv("reason", "x" * 513)), "policy.reason", "declaration_unowned"),
    ("reason_long_bytes", lambda: mut(setv("reason", "é" * 257)), "policy.reason", "declaration_unowned"),
    ("declared_at_format", lambda: mut(setv("declared_at", "2026-12-02")), "policy.declared_at", "declaration_unowned"),
    ("declared_at_not_real", lambda: mut(setv("declared_at", "2026-13-45T04:10:00Z")), "policy.declared_at", "declaration_unowned"),
    ("dimensions_empty", lambda: mut(setv("dimensions", [])), "policy.dimensions", "member_malformed"),
    ("dimension_not_mapping", lambda: mut(lambda p: p["dimensions"].append("x")), "policy.dimensions[2]", "member_malformed"),
    ("dim_name_not_str", lambda: mut(dim(1, "name", 7)), "policy.dimensions[1].name", "dimension_name_invalid"),
    ("dim_name_invalid", lambda: mut(dim(1, "name", "!!!")), "policy.dimensions[1].name", "dimension_name_invalid"),
    (
        "dim_name_duplicate",
        lambda: mut(lambda p: p["dimensions"].append(dict(p["dimensions"][1], name="Data Rights Holder"))),
        "policy.dimensions[2].name",
        "dimension_name_invalid",
    ),
    ("dim_type_invalid", lambda: mut(dim(1, "type", "optional")), "policy.dimensions[1].type", "dimension_type_invalid"),
    ("dim_author_not_bool", lambda: mut(dim(1, "author", "no")), "policy.dimensions[1].author", "member_malformed"),
    ("dim_owner_blank", lambda: mut(dim(1, "owner", "")), "policy.dimensions[1].owner", "declaration_unowned"),
    ("first_not_nation", lambda: mut(lambda p: p["dimensions"].reverse()), "policy.dimensions[0]", "declaration_not_lk2"),
    ("nation_not_permissive", lambda: mut(dim(0, "type", "restrictive")), "policy.dimensions[0]", "declaration_not_lk2"),
    ("nation_no_author", lambda: mut(dim(0, "author", False)), "policy.dimensions[0]", "declaration_not_lk2"),
    ("other_has_author", lambda: mut(dim(1, "author", True)), "policy.dimensions[1].author", "declaration_not_lk2"),
    ("vocab_empty", lambda: mut(dim(1, "vocabulary", [])), "policy.dimensions[1].vocabulary", "declaration_not_lk2"),
    ("vocab_not_list", lambda: mut(dim(1, "vocabulary", "H1")), "policy.dimensions[1].vocabulary", "declaration_not_lk2"),
    ("vocab_not_str", lambda: mut(dim(1, "vocabulary", ["H1", 5])), "policy.dimensions[1].vocabulary[1]", "declaration_not_lk2"),
    ("vocab_duplicate", lambda: mut(dim(1, "vocabulary", ["H1", "H1"])), "policy.dimensions[1].vocabulary[1]", "declaration_not_lk2"),
    ("nation_value_bad", lambda: mut(dim(0, "vocabulary", ["ATL", "bdr"])), "policy.dimensions[0].vocabulary[1]", "declaration_not_lk2"),
    ("value_bad", lambda: mut(dim(1, "vocabulary", ["H 1"])), "policy.dimensions[1].vocabulary[0]", "declaration_not_lk2"),
]


@pytest.mark.parametrize("name,make,member,reason", CASES, ids=[c[0] for c in CASES])
def test_each_refusal(name, make, member, reason):
    err = problems_of(make())
    assert (member, reason) in pairs(err)
    text = str(err)
    for leaked in ("ATL", "BDR", "CRD", "H1", "H2", "H9", "bdr", "H 1"):
        assert leaked not in text or leaked in member


def test_null_is_present_not_absent():
    d = mut(setv("review_period", None))
    assert policy_from_data(d).review_period is None


def test_several_problems_all_reported():
    d = base()
    p = d["policy"]
    p["id"] = "nope"
    p["declared_by"] = ""
    p["dimensions"][1]["type"] = "weird"
    del p["reason"]
    got = pairs(problems_of(d))
    assert {
        ("policy.id", "policy_id_not_urn_oid"),
        ("policy.declared_by", "declaration_unowned"),
        ("policy.dimensions[1].type", "dimension_type_invalid"),
        ("policy.reason", "member_missing"),
    } <= got


def write(tmp_path, text):
    f = tmp_path / "p.yaml"
    f.write_bytes(text.encode("utf-8"))
    return f


def example_text():
    return EXAMPLE.read_text(encoding="utf-8")


def test_duplicate_key_top_level(tmp_path):
    f = write(tmp_path, example_text() + "policy:\n  id: x\n")
    with pytest.raises(PolicyError) as ei:
        load_policy(f)
    assert ei.value.problems[0].reason == "file_malformed"


def test_duplicate_key_in_dimension(tmp_path):
    f = write(tmp_path, example_text().replace("      author: false\n", "      author: false\n      author: false\n"))
    with pytest.raises(PolicyError) as ei:
        load_policy(f)
    assert ei.value.problems[0].reason == "file_malformed"


def test_bad_utf8_and_missing_file(tmp_path):
    f = tmp_path / "b.yaml"
    f.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(PolicyError) as ei:
        load_policy(f)
    assert (ei.value.problems[0].member, ei.value.problems[0].reason) == ("(file)", "file_malformed")
    with pytest.raises(PolicyError):
        load_policy(tmp_path / "absent.yaml")


def test_unquoted_timestamp_stays_str(tmp_path):
    text = example_text().replace('"2026-12-02T04:10:00Z"', "2026-12-02T04:10:00Z")
    p = load_policy(write(tmp_path, text))
    assert p.declared_at == "2026-12-02T04:10:00Z"


def test_unquoted_no_refused(tmp_path):
    text = example_text().replace("[H1, H2]", "[H1, NO]")
    with pytest.raises(PolicyError) as ei:
        load_policy(write(tmp_path, text))
    err = ei.value
    assert ("policy.dimensions[1].vocabulary[1]", "declaration_not_lk2") in pairs(err)
    assert "quote" in str(err) and "NO" not in str(err).replace("NOT", "").replace("NO_", "")


def run_cli(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = pol.main(args)
    return rc, out.getvalue(), err.getvalue()


def test_cli_ok():
    rc, out, err = run_cli(["check", str(EXAMPLE)])
    assert (rc, out, err) == (0, "ok urn:oid:1.3.6.1.4.1.32473.2 dimensions=2\n", "")


def test_cli_problems(tmp_path):
    f = write(tmp_path, example_text().replace("[H1, H2]", "[H1, H1]"))
    rc, out, err = run_cli(["check", str(f)])
    assert rc == 1 and out == ""
    assert "policy.dimensions[1].vocabulary[1]: declaration_not_lk2 (" in err
    assert "H1" not in err.replace("policy.dimensions[1]", "")


def test_cli_usage():
    assert run_cli([])[0] == 2
    assert run_cli(["check"])[0] == 2
    assert run_cli(["bogus", "x"])[0] == 2
    assert run_cli(["check", "a", "b"])[0] == 2


def test_garbage_data_never_escapes():
    for junk in (None, 5, "x", [], {"policy": None}, {"policy": {"dimensions": [None, 5, {"name": []}]}}):
        with pytest.raises(PolicyError):
            policy_from_data(copy.deepcopy(junk))


def test_policy_from_data_needs_only_the_standard_library(tmp_path):
    """A stdlib-only consumer (the demo gateway) vendors this package and
    validates a policy it parsed as JSON. Importing policy.py and calling
    policy_from_data must not import yaml; load_policy still does."""
    import json
    import subprocess

    data = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    doc = tmp_path / "policy.json"
    doc.write_text(json.dumps(data, default=str), encoding="utf-8")
    lib = pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"
    code = (
        "import json, sys\n"
        "sys.modules['yaml'] = None\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from openddil_labels.policy import policy_from_data\n"
        "p = policy_from_data(json.load(open(sys.argv[2], encoding='utf-8')))\n"
        "print(p.policy_id, len(p.declaration.dimensions))\n"
    )
    out = subprocess.run([sys.executable, "-c", code, str(lib), str(doc)],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    expect = load_policy(EXAMPLE)
    assert out.stdout.split() == [expect.policy_id, str(len(expect.declaration.dimensions))]


def _roles(i, value):
    return lambda p: p["dimensions"][i].__setitem__("widen_roles", value)


ROLE_CASES = [
    ("roles_absent", lambda: mut(dimdrop(1, "widen_roles")), "policy.dimensions[1].widen_roles", "member_missing"),
    ("roles_not_list", lambda: mut(_roles(1, "supervisor")), "policy.dimensions[1].widen_roles", "member_malformed"),
    ("roles_not_str", lambda: mut(_roles(1, [5])), "policy.dimensions[1].widen_roles", "member_malformed"),
    ("roles_duplicate", lambda: mut(_roles(1, ["a", "a"])), "policy.dimensions[1].widen_roles", "member_malformed"),
    ("roles_bad_format", lambda: mut(_roles(1, ["Sup"])), "policy.dimensions[1].widen_roles", "member_malformed"),
    ("roles_too_long", lambda: mut(_roles(1, ["a" * 64])), "policy.dimensions[1].widen_roles", "member_malformed"),
    ("roles_nation_not_empty", lambda: mut(_roles(0, ["supervisor"])), "policy.dimensions[0].widen_roles", "member_malformed"),
]


@pytest.mark.parametrize("name,make,member,reason", ROLE_CASES, ids=[c[0] for c in ROLE_CASES])
def test_widen_roles_refusals(name, make, member, reason):
    err = problems_of(make())
    assert (member, reason) in pairs(err)
    assert "supervisor" not in str(err).replace("widen_roles", "")


def test_widen_roles_loaded_and_empty_ok():
    p = load_policy(EXAMPLE)
    assert p.widen_roles == {"nation": (), "data_rights_holder": ("supervisor",)}
    assert policy_from_data(mut(_roles(1, []))).widen_roles["data_rights_holder"] == ()


def _holder(i, value):
    return lambda p: p["dimensions"][i].__setitem__("holder_widen_roles", value)


def _holder_on_type(typ, value):
    def f(p):
        p["dimensions"][1]["type"] = typ
        p["dimensions"][1]["holder_widen_roles"] = value

    return f


HOLDER_PATH = "policy.dimensions[%d].holder_widen_roles"
HOLDER_CASES = [
    ("holder_nation", lambda: mut(_holder(0, ["rights-steward"])), 0),
    ("holder_nation_empty", lambda: mut(_holder(0, [])), 0),
    ("holder_hierarchical", lambda: mut(_holder_on_type("hierarchical", ["rights-steward"])), 1),
    ("holder_permissive", lambda: mut(_holder_on_type("permissive", ["rights-steward"])), 1),
    ("holder_not_list", lambda: mut(_holder(1, "rights-steward")), 1),
    ("holder_not_str", lambda: mut(_holder(1, [5])), 1),
    ("holder_duplicate", lambda: mut(_holder(1, ["a", "a"])), 1),
    ("holder_bad_format", lambda: mut(_holder(1, ["Sup"])), 1),
    ("holder_also_central", lambda: mut(_holder(1, ["supervisor"])), 1),
]


@pytest.mark.parametrize("name,make,i", HOLDER_CASES, ids=[c[0] for c in HOLDER_CASES])
def test_holder_widen_roles_refusals(name, make, i):
    err = problems_of(make())
    assert (HOLDER_PATH % i, "member_malformed") in pairs(err)
    assert "rights-steward" not in str(err).replace("holder_widen_roles", "")


def test_holder_widen_roles_absent_loads_empty():
    p = load_policy(EXAMPLE)
    assert not any(p.holder_widen_roles.values())
    assert p.holder_widen_roles.get("data_rights_holder", ()) == ()


@pytest.mark.parametrize("typ", ["restrictive", "exclusionary"])
def test_holder_widen_roles_loads_on_restrictive_and_exclusionary(typ):
    p = policy_from_data(mut(_holder_on_type(typ, ["rights-steward"])))
    assert p.holder_widen_roles["data_rights_holder"] == ("rights-steward",)
    assert p.holder_widen_roles["nation"] == ()
    assert p.widen_roles["data_rights_holder"] == ("supervisor",)


def test_holder_widen_roles_does_not_change_the_policy_id():
    plain = load_policy(EXAMPLE)
    with_it = policy_from_data(mut(_holder(1, ["rights-steward"])))
    assert plain.policy_id == with_it.policy_id


# held_policies: one policy id, one set of widen roles.


def _with_roles(roles, pid=None):
    d = base()
    d["policy"]["dimensions"][1]["widen_roles"] = list(roles)
    if pid is not None:
        d["policy"]["id"] = pid
    return policy_from_data(d)


def _pair(a, b):
    p, q = _with_roles(a), _with_roles(b)
    assert p.policy_id == q.policy_id
    return p, q


def _held_err(items):
    with pytest.raises(PolicyError) as ei:
        pol.held_policies(items)
    return ei.value


def test_held_clash_refused():
    p, q = _pair(["supervisor"], ["auditor"])
    err = _held_err([p, q])
    assert len(err.problems) == 1
    pr = err.problems[0]
    assert pr.reason == pol.WIDEN_ROLES_DIFFER_UNDER_ONE_ID
    assert p.policy_id in pr.member
    assert "supervisor" not in str(err) and "auditor" not in str(err)


def test_held_equal_roles_keep_first():
    p, q = _pair(["supervisor"], ["supervisor"])
    assert pol.held_policies([p, q])[p.policy_id] is p


def test_held_role_order_ignored():
    p, q = _pair(["a", "b"], ["b", "a"])
    held = pol.held_policies([p, q])
    assert len(held) == 1 and held[p.policy_id] is p


def test_held_different_ids_both():
    p = _with_roles(["supervisor"])
    q = _with_roles(["auditor"], pid="urn:oid:1.3.6.1.4.1.32473.3")
    assert p.policy_id != q.policy_id
    assert pol.held_policies([p, q]) == {p.policy_id: p, q.policy_id: q}


def test_held_empty():
    assert pol.held_policies([]) == {}
    assert pol.held_policies(iter(())) == {}


def test_held_three_one_problem():
    p, q = _pair(["a"], ["b"])
    r = _with_roles(["a"])
    err = _held_err([p, r, q])
    assert len(err.problems) == 1


def test_held_two_ids_two_problems():
    other = "urn:oid:1.3.6.1.4.1.32473.3"
    p, q = _pair(["a"], ["b"])
    r, s = _with_roles(["a"], pid=other), _with_roles(["b"], pid=other)
    assert r.policy_id == s.policy_id != p.policy_id
    err = _held_err([p, r, q, s])
    assert len(err.problems) == 2
    assert {x.member for x in err.problems} == {"policy[%s].widen_roles" % i for i in (p.policy_id, other)}
