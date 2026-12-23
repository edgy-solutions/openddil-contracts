"""Tests for openddil_labels.door."""

import copy
import pathlib
import sys

import pytest
import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_labels.door import DoorAccepted, DoorRefused, check_dims  # noqa: E402
from openddil_labels.policy import policy_from_data  # noqa: E402

VEC = pathlib.Path(__file__).resolve().parents[1] / "lib" / "python" / "openddil_labels" / "vectors"
BASE = yaml.safe_load((VEC / "policy-first-dimension.yaml").read_text(encoding="utf-8"))

A = "urn:oid:1.3.6.1.4.1.32473.2"
B = "urn:oid:1.3.6.1.4.1.32473.3"
C = "urn:oid:1.3.6.1.4.1.32473.4"
VALUES = ("H1", "H2", "ATL", "BDR", "LOW", "HIGH", "P1", "P2", "X1", "X2")


def make(pid, at, extra=(), roles=None):
    d = copy.deepcopy(BASE)
    p = d["policy"]
    p["id"] = pid
    p["declared_at"] = at
    if roles is not None:
        p["dimensions"][1]["widen_roles"] = roles
    for e in extra:
        p["dimensions"].append(e)
    return policy_from_data(d)


def dim(name, typ, vocab, roles):
    return {"name": name, "type": typ, "author": False, "vocabulary": vocab, "owner": "o", "widen_roles": roles}


PROGRAM = dim("program", "permissive", ["P1", "P2"], ["supervisor"])
LEVEL = dim("level", "hierarchical", ["LOW", "HIGH"], ["supervisor"])
CHANNEL = dim("channel", "exclusionary", ["X1", "X2"], ["supervisor"])
PENDING_AT = "2026-12-03T00:00:00Z"
ACTIVE = make(A, "2026-12-02T04:10:00Z")
PENDING = make(B, PENDING_AT, [PROGRAM, LEVEL, CHANNEL])
HELD = {A: ACTIVE, B: PENDING}


def run(dims, stored=None, role="supervisor", held=None, active=A):
    return check_dims(dims, held or HELD, active, stored=stored, role=role, stewards={})


def refused(res, reason, dimension):
    assert res == DoorRefused(reason, dimension)


def test_plain_accept_sorts_list():
    res = run({"data_rights_holder": ["H2", "H1"]}, role=None)
    assert res == DoorAccepted(A, {"data_rights_holder": ["H1", "H2"]}, (), ())


def test_none_dims_reads_as_empty_then_missing():
    refused(run(None), "dimension_missing", "data_rights_holder")


@pytest.mark.parametrize("dims", [5, [], "x", {1: ["H1"]}])
def test_dims_malformed(dims):
    refused(run(dims), "dims_malformed", None)


def test_nation_key():
    refused(run({"nation": ["ATL"]}), "dimension_undeclared", "nation")


@pytest.mark.parametrize("key", ["Data Rights", "data-rights", "", "_x"])
def test_key_not_normal_form(key):
    refused(run({key: ["H1"]}), "dimension_undeclared", None)


def test_undeclared_by_every_policy_names_first_sorted_key():
    refused(run({"zeta": [], "beta": []}), "dimension_undeclared", "beta")


def test_pending_chosen_by_extra_key():
    res = run({"data_rights_holder": ["H1"], "program": ["P1"]}, role="supervisor")
    assert isinstance(res, DoorAccepted) and res.declared_under == B


def test_active_preferred_over_newer_pending_that_also_declares():
    res = run({"data_rights_holder": ["H1"]})
    assert res.declared_under == A


def test_newest_pending_chosen_by_time_not_text():
    # "...00Z" is later as text than "...00.5Z" ('Z' > '.'), but earlier in time.
    early = make(B, "2026-12-03T00:00:00Z", [PROGRAM])
    late = make(C, "2026-12-03T00:00:00.5Z", [PROGRAM])
    assert early.declared_at > late.declared_at
    held = {A: ACTIVE, B: early, C: late}
    res = run({"data_rights_holder": [], "program": ["P1"]}, held=held, role="supervisor")
    assert res.declared_under == C
    held = {A: ACTIVE, C: late, B: early}
    assert run({"data_rights_holder": [], "program": ["P1"]}, held=held, role="supervisor").declared_under == C


def test_time_tie_by_policy_id():
    one = make(B, PENDING_AT, [PROGRAM])
    two = make(C, PENDING_AT, [PROGRAM])
    assert run({"data_rights_holder": [], "program": ["P1"]}, held={A: ACTIVE, B: one, C: two}, role="supervisor").declared_under == C


@pytest.mark.parametrize(
    "dims",
    [
        {"data_rights_holder": "H1"},
        {"data_rights_holder": ["H1", "H1"]},
        {"data_rights_holder": [1]},
    ],
)
def test_value_shapes_malformed(dims):
    refused(run(dims), "dims_malformed", None)


def test_hierarchical_shapes():
    ok = {"data_rights_holder": [], "program": [], "channel": []}
    refused(run(dict(ok, level=["LOW"])), "dims_malformed", None)
    refused(run(dict(ok, level="")), "dims_malformed", None)


def test_out_of_vocabulary():
    refused(run({"data_rights_holder": ["H9"]}), "value_out_of_vocabulary", "data_rights_holder")
    ok = {"data_rights_holder": [], "program": [], "channel": []}
    refused(run(dict(ok, level="MID")), "value_out_of_vocabulary", "level")


def test_dimension_missing_is_by_active_policy():
    refused(run({}), "dimension_missing", "data_rights_holder")
    # a pending-only key does not have to be present
    assert isinstance(run({"data_rights_holder": []}, role="supervisor"), DoorAccepted)


def test_no_dims_for_nation_only_active_policy():
    d = copy.deepcopy(BASE)
    d["policy"]["dimensions"].pop(1)
    nat = policy_from_data(d)
    res = run({}, held={A: nat}, role=None)
    assert res == DoorAccepted(A, {}, (), ())


def test_addition_by_any_role_accepted_not_widened():
    res = run({"data_rights_holder": ["H1", "H2"]}, stored={"data_rights_holder": ["H1"]}, role=None)
    assert isinstance(res, DoorAccepted) and res.widened == ()
    res = run({"data_rights_holder": ["H1"]}, stored={"data_rights_holder": []}, role="anyone")
    assert res.widened == ()


def test_empty_first_declaration_needs_named_role():
    refused(run({"data_rights_holder": []}, role="clerk"), "role_not_named_for_dimension", "data_rights_holder")
    refused(run({"data_rights_holder": []}, role=None), "role_not_named_for_dimension", "data_rights_holder")
    res = run({"data_rights_holder": []}, role="supervisor")
    assert res.widened == ("data_rights_holder",)


def test_empty_to_empty_and_empty_to_absent_not_widening():
    res = run({"data_rights_holder": []}, stored={"data_rights_holder": []}, role=None)
    assert res.widened == ()
    d = copy.deepcopy(BASE)
    d["policy"]["dimensions"].pop(1)
    nat = policy_from_data(d)
    assert run({}, stored={"data_rights_holder": []}, held={A: nat, B: PENDING}, role=None).widened == ()


def test_removing_a_stored_value_is_widening():
    refused(
        run({"data_rights_holder": ["H1"]}, stored={"data_rights_holder": ["H1", "H2"]}, role="clerk"),
        "role_not_named_for_dimension",
        "data_rights_holder",
    )
    res = run({"data_rights_holder": ["H1"]}, stored={"data_rights_holder": ["H1", "H2"]})
    assert res.widened == ("data_rights_holder",)


def test_h1_to_h2_needs_role():
    stored = {"data_rights_holder": ["H1"]}
    refused(run({"data_rights_holder": ["H2"]}, stored=stored, role="clerk"), "role_not_named_for_dimension", "data_rights_holder")
    assert run({"data_rights_holder": ["H2"]}, stored=stored).widened == ("data_rights_holder",)


def test_dropped_key_with_nation_only_active_needs_role():
    d = copy.deepcopy(BASE)
    d["policy"]["dimensions"].pop(1)
    nat = policy_from_data(d)
    held = {A: nat, B: make(C, PENDING_AT)}
    stored = {"data_rights_holder": ["H1", "H2"]}
    refused(run({}, stored=stored, held=held, role="clerk"), "role_not_named_for_dimension", "data_rights_holder")
    res = run({}, stored=stored, held=held, role="supervisor")
    assert res == DoorAccepted(A, {}, ("data_rights_holder",), (("data_rights_holder", "central"),))


def test_dropped_key_no_policy_declares_it_refused():
    refused(run({"data_rights_holder": []}, stored={"mystery": ["Z"]}), "role_not_named_for_dimension", "mystery")


def test_stored_wrong_shape_counts_as_widening():
    refused(run({"data_rights_holder": ["H1"]}, stored={"data_rights_holder": "H1"}, role="clerk"),
            "role_not_named_for_dimension", "data_rights_holder")
    assert run({"data_rights_holder": ["H1"]}, stored={"data_rights_holder": "H1"}).widened == ("data_rights_holder",)


def test_exclusionary_follows_restrictive_rule():
    base = {"data_rights_holder": [], "program": [], "level": "LOW"}
    # [] first declaration widens
    refused(run(dict(base, channel=[]), stored={"data_rights_holder": [], "program": [], "level": "LOW"}, role="clerk"),
            "role_not_named_for_dimension", "channel")
    res = run(dict(base, channel=["X1"]), stored=dict(base), role="clerk")
    assert res.widened == ()


def test_permissive_and_hierarchical_additions_need_role():
    base = {"data_rights_holder": ["H1"], "channel": ["X1"]}
    refused(run(dict(base, program=["P1"], level="LOW"), stored=dict(base), role="clerk"),
            "role_not_named_for_dimension", "level")
    refused(run(dict(base, program=["P1"], level="LOW"), stored=dict(base, level="LOW"), role="clerk"),
            "role_not_named_for_dimension", "program")
    res = run(dict(base, program=["P1"], level="LOW"), stored=dict(base), role="supervisor")
    assert res.widened == ("level", "program")


def test_permissive_unchanged_not_widening_but_change_is():
    full = {"data_rights_holder": ["H1"], "channel": ["X1"], "program": ["P1", "P2"], "level": "LOW"}
    assert run(dict(full, program=["P2", "P1"]), stored=full, role=None).widened == ()
    refused(run(dict(full, program=["P1"]), stored=full, role="clerk"), "role_not_named_for_dimension", "program")
    refused(run(dict(full, level="HIGH"), stored=full, role="clerk"), "role_not_named_for_dimension", "level")


def test_unknown_active_id_and_internal_errors():
    refused(run({}, active="urn:oid:9"), "dims_malformed", None)
    refused(check_dims({}, None, A, stored=None, role=None, stewards={}), "dims_malformed", None)
    refused(run({"data_rights_holder": []}, stored=5), "dims_malformed", None)
    refused(check_dims({"data_rights_holder": []}, {A: object()}, A, stored=None, role=None, stewards={}), "dims_malformed", None)


def test_nothing_echoes_a_value():
    cases = [
        run({"data_rights_holder": ["H9"]}),
        run({"data_rights_holder": ["H1", "H1"]}),
        run({"data_rights_holder": ["H2"]}, stored={"data_rights_holder": ["H1"]}, role="clerk"),
        run({"nation": ["ATL"]}),
    ]
    for r in cases:
        assert isinstance(r, DoorRefused)
        text = repr(r)
        for v in VALUES:
            assert v not in text.replace("data_rights_holder", "")


def test_a_pending_policys_roles_do_not_reach_a_dimension_the_active_policy_governs():
    # The pending policy names "operator" for data_rights_holder; the active one does not.
    pending = make(B, PENDING_AT, [PROGRAM], roles=["operator", "supervisor"])
    held = {A: ACTIVE, B: pending}
    stored = {"data_rights_holder": ["H1", "H2"], "program": ["P1"]}
    dims = {"data_rights_holder": ["H1"], "program": ["P1"]}
    refused(run(dims, stored, role="operator", held=held), "role_not_named_for_dimension", "data_rights_holder")
    assert run(dims, stored, role="supervisor", held=held).declared_under == B


def test_a_pending_type_change_is_judged_under_both_types():
    # Restrictive when active, permissive when pending: an added value widens only under the second.
    pending = copy.deepcopy(BASE)
    pending["policy"].update(id=B, declared_at=PENDING_AT)
    pending["policy"]["dimensions"][1]["type"] = "permissive"
    pending["policy"]["dimensions"].append(PROGRAM)
    held = {A: ACTIVE, B: policy_from_data(pending)}
    dims = {"data_rights_holder": ["H1", "H2"], "program": ["P1"]}
    refused(run(dims, {"data_rights_holder": ["H1"], "program": ["P1"]}, role="operator", held=held),
            "role_not_named_for_dimension", "data_rights_holder")


# Holder-scoped widening: a steward role removes only the values it stewards.
REGISTRAR = "rights-registrar"
STEWARD = "rights-steward"


def _hpolicy(pid, at, holder_roles=(STEWARD,), roles=(REGISTRAR,)):
    d = copy.deepcopy(BASE)
    p = d["policy"]
    p["id"] = pid
    p["declared_at"] = at
    p["dimensions"][1]["widen_roles"] = list(roles)
    p["dimensions"][1]["holder_widen_roles"] = list(holder_roles)
    return p, d


def _held(two):
    _, da = _hpolicy(A, "2026-12-02T04:10:00Z")
    held = {A: policy_from_data(da)}
    if two:
        _, db = _hpolicy(B, PENDING_AT)
        # a pending policy that also declares a second dimension, so it is the chosen one
        db["policy"]["dimensions"].append(PROGRAM)
        held[B] = policy_from_data(db)
    return held


def hrun(dims, stored, role, stewards, two, held=None):
    held = held or _held(two)
    dims = dict(dims)
    stored = None if stored is None else dict(stored)
    if two:
        dims["program"] = ["P1"]
        stored = dict(stored or {}, program=["P1"])
    return check_dims(dims, held, A, stored=stored, role=role, stewards=stewards)


DRH = "data_rights_holder"
BOTH = pytest.mark.parametrize("two", [False, True], ids=["one-policy", "two-policies"])


@BOTH
def test_steward_removes_own_holder_from_a_set(two):
    r = hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, STEWARD, {DRH: ["H1"]}, two)
    assert isinstance(r, DoorAccepted)
    assert r.widened == (DRH,)
    assert r.authority == ((DRH, "holder"),)
    assert (r.declared_under == B) is two


@BOTH
def test_steward_cannot_remove_another_holder(two):
    r = hrun({DRH: ["H1"]}, {DRH: ["H1", "H2"]}, STEWARD, {DRH: ["H1"]}, two)
    refused(r, "value_not_stewarded", DRH)


@BOTH
def test_last_holder_removal_needs_central(two):
    r = hrun({DRH: []}, {DRH: ["H1"]}, STEWARD, {DRH: ["H1"]}, two)
    refused(r, "value_not_stewarded", DRH)
    r = hrun({DRH: []}, {DRH: ["H1"]}, REGISTRAR, {}, two)
    assert r.authority == ((DRH, "central"),)


@BOTH
def test_first_empty_declaration_needs_central(two):
    refused(hrun({DRH: []}, None, STEWARD, {DRH: ["H1"]}, two), "value_not_stewarded", DRH)
    r = hrun({DRH: []}, None, REGISTRAR, {}, two)
    assert r.widened == (DRH,) and r.authority == ((DRH, "central"),)


def test_key_removed_needs_central():
    # The active policy declares only nation, so the key can go; the policy that declares it judges.
    d = copy.deepcopy(BASE)
    d["policy"]["dimensions"].pop(1)
    _, db = _hpolicy(B, PENDING_AT)
    held = {A: policy_from_data(d), B: policy_from_data(db)}
    stored = {DRH: ["H1"]}
    r = check_dims({}, held, A, stored=stored, role=STEWARD, stewards={DRH: ["H1"]})
    refused(r, "value_not_stewarded", DRH)
    r = check_dims({}, held, A, stored=stored, role=REGISTRAR, stewards={})
    assert r.widened == (DRH,) and r.authority == ((DRH, "central"),)


@BOTH
def test_registrar_removes_one_holder_centrally(two):
    r = hrun({DRH: ["H1"]}, {DRH: ["H1", "H2"]}, REGISTRAR, {}, two)
    assert r.widened == (DRH,) and r.authority == ((DRH, "central"),)


@pytest.mark.parametrize("role", [None, STEWARD, REGISTRAR, "clerk"])
@BOTH
def test_adding_a_holder_needs_no_role(two, role):
    r = hrun({DRH: ["H1", "H2"]}, {DRH: ["H1"]}, role, {}, two)
    assert isinstance(r, DoorAccepted)
    assert r.widened == () and r.authority == ()


@BOTH
def test_a_role_on_neither_list_is_refused(two):
    for dims, stored in (({DRH: ["H2"]}, {DRH: ["H1", "H2"]}), ({DRH: []}, None), ({DRH: []}, {DRH: ["H1"]})):
        r = hrun(dims, stored, "clerk", {DRH: ["H1"]}, two)
        refused(r, "role_not_named_for_dimension", DRH)
    refused(hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, None, {DRH: ["H1"]}, two), "role_not_named_for_dimension", DRH)


@BOTH
@pytest.mark.parametrize("stewards", [[], ["H1"], {"k": "H1"}, {"k": [1]}, {1: ["H1"]}, None])
def test_stewards_malformed_is_refused_not_raised(two, stewards):
    r = hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, STEWARD, stewards, two)
    refused(r, "dims_malformed", None)


@BOTH
def test_no_refusal_carries_a_value(two):
    cases = [
        hrun({DRH: ["H1"]}, {DRH: ["H1", "H2"]}, STEWARD, {DRH: ["H1"]}, two),
        hrun({DRH: []}, {DRH: ["H1"]}, STEWARD, {DRH: ["H1"]}, two),
        hrun({DRH: []}, None, STEWARD, {DRH: ["H1"]}, two),
        hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, "clerk", {DRH: ["H1"]}, two),
        hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, STEWARD, {"k": [1]}, two),
    ]
    for r in cases:
        assert isinstance(r, DoorRefused)
        text = repr(r).replace(DRH, "")
        for v in VALUES + (STEWARD, REGISTRAR):
            assert v not in text


def test_two_judges_one_naming_the_steward_role_is_refused():
    _, da = _hpolicy(A, "2026-12-02T04:10:00Z", holder_roles=())
    _, db = _hpolicy(B, PENDING_AT)
    db["policy"]["dimensions"].append(PROGRAM)
    held = {A: policy_from_data(da), B: policy_from_data(db)}
    dims = {DRH: ["H2"], "program": ["P1"]}
    stored = {DRH: ["H1", "H2"], "program": ["P1"]}
    r = check_dims(dims, held, A, stored=stored, role=STEWARD, stewards={DRH: ["H1"]})
    refused(r, "value_not_stewarded", DRH)
    # the one policy that names it cannot carry the other
    r = check_dims(dims, held, A, stored=stored, role="clerk", stewards={DRH: ["H1"]})
    refused(r, "role_not_named_for_dimension", DRH)


def test_mixed_judges_central_in_one_holder_in_the_other_reports_holder():
    _, da = _hpolicy(A, "2026-12-02T04:10:00Z", holder_roles=(), roles=(STEWARD,))
    _, db = _hpolicy(B, PENDING_AT)
    db["policy"]["dimensions"].append(PROGRAM)
    held = {A: policy_from_data(da), B: policy_from_data(db)}
    dims = {DRH: ["H2"], "program": ["P1"]}
    stored = {DRH: ["H1", "H2"], "program": ["P1"]}
    r = check_dims(dims, held, A, stored=stored, role=STEWARD, stewards={DRH: ["H1"]})
    assert r.authority == ((DRH, "holder"),)


@BOTH
def test_steward_claim_not_in_the_old_set_removes_nothing_of_theirs(two):
    # The claim names H3, which was never held; removing H1 is not theirs to do.
    r = hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, STEWARD, {DRH: ["H3"]}, two)
    refused(r, "value_not_stewarded", DRH)
    # An extra claim beside the right one does no harm.
    r = hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, STEWARD, {DRH: ["H3", "H1"]}, two)
    assert r.authority == ((DRH, "holder"),)


@BOTH
def test_steward_removal_plus_addition_in_one_change(two):
    # H1 goes out and H2 comes in (the vocabulary holds only H1 and H2).
    r = hrun({DRH: ["H2"]}, {DRH: ["H1"]}, STEWARD, {DRH: ["H1"]}, two)
    assert r.widened == (DRH,) and r.authority == ((DRH, "holder"),)
    # The removed value is not theirs: refused, though the addition is open.
    refused(hrun({DRH: ["H2"]}, {DRH: ["H1"]}, STEWARD, {DRH: ["H2"]}, two), "value_not_stewarded", DRH)


@BOTH
def test_steward_key_in_another_letter_case_grants_nothing(two):
    for key in ("Data_Rights_Holder", "DATA_RIGHTS_HOLDER"):
        r = hrun({DRH: ["H2"]}, {DRH: ["H1", "H2"]}, STEWARD, {key: ["H1"]}, two)
        refused(r, "value_not_stewarded", DRH)
