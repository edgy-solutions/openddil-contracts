"""Tests for the public central-role helpers in openddil_labels.door."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import openddil_labels  # noqa: E402
from openddil_labels.door import (  # noqa: E402
    DoorAccepted,
    _declaring,
    central_dimensions,
    check_dims,
    declared_dimensions,
    is_central,
    newest_declaring,
)
from test_labels_door import A, B, C, CHANNEL, LEVEL, PROGRAM, dim, make  # noqa: E402

DRH = "data_rights_holder"
EARLY = "2026-12-02T04:10:00Z"
MID = "2026-12-03T00:00:00Z"
LATE = "2026-12-04T00:00:00Z"


def prog(roles, **more):
    return dict(dim("program", "permissive", ["P1", "P2"], roles), **more)


# a. newest_declaring


def test_newest_by_time_not_text():
    early = make(B, "2026-12-03T00:00:00Z", [PROGRAM])
    late = make(C, "2026-12-03T00:00:00.5Z", [PROGRAM])
    assert early.declared_at > late.declared_at
    assert newest_declaring({A: make(A, EARLY), B: early, C: late}, "program") is late
    assert newest_declaring({C: late, B: early}, "program") is late


def test_newest_tie_goes_to_larger_policy_id():
    one = make(B, MID, [PROGRAM])
    two = make(C, MID, [PROGRAM])
    assert newest_declaring({B: one, C: two}, "program") is two
    assert newest_declaring({C: two, B: one}, "program") is two


def test_newest_none_when_nobody_declares():
    assert newest_declaring({A: make(A, EARLY)}, "program") is None
    assert newest_declaring({}, "program") is None


@pytest.mark.parametrize("held", [None, [], "abc", 5])
def test_newest_bad_held(held):
    assert newest_declaring(held, DRH) is None


def test_newest_same_object_as_private():
    held = {A: make(A, EARLY), B: make(B, MID, [PROGRAM, LEVEL]), C: make(C, LATE, [LEVEL])}
    for name in ("nation", DRH, "program", "level", "channel"):
        assert newest_declaring(held, name) is _declaring(held, name)
    assert newest_declaring(held, "level").policy_id == C


# b. declared_dimensions


def test_declared_dimensions_union_and_no_nation():
    held = {A: make(A, EARLY), B: make(B, MID, [PROGRAM]), C: make(C, LATE, [CHANNEL])}
    assert declared_dimensions(held) == ("channel", DRH, "program")
    assert "nation" not in declared_dimensions(held)
    assert isinstance(declared_dimensions(held), tuple)


@pytest.mark.parametrize("held", [None, [], "abc", 5, {A: object()}])
def test_declared_dimensions_bad_held(held):
    assert declared_dimensions(held) == ()


# c. one active policy


def test_single_active_policy():
    held = {A: make(A, EARLY)}
    assert central_dimensions(held, A, "supervisor") == (DRH,)
    assert central_dimensions(held, A, "clerk") == ()


# d. newer and older held policies


def test_newer_policy_dropping_role_removes_it():
    held = {A: make(A, EARLY), B: make(B, MID, roles=["clerk"])}
    assert central_dimensions(held, A, "supervisor") == ()
    assert central_dimensions(held, A, "clerk") == ()


def test_newer_policy_adding_role_does_not_make_it_central():
    held = {A: make(A, EARLY), B: make(B, MID, roles=["supervisor", "clerk"])}
    assert central_dimensions(held, A, "clerk") == ()
    assert central_dimensions(held, A, "supervisor") == (DRH,)


def test_older_policy_naming_extra_role_is_not_central_and_active_role_stays():
    held = {A: make(A, MID), B: make(B, EARLY, roles=["supervisor", "clerk"])}
    assert central_dimensions(held, A, "clerk") == ()
    assert central_dimensions(held, A, "supervisor") == (DRH,)


# e. dimension only a non-active policy declares


def test_dimension_only_non_active_declares_uses_newest_declaring():
    old = make(B, MID, [prog(["clerk"])])
    new = make(C, LATE, [prog(["auditor"])])
    held = {A: make(A, EARLY), B: old, C: new}
    assert central_dimensions(held, A, "auditor") == ("program",)
    assert central_dimensions(held, A, "clerk") == ()
    # data_rights_holder is declared by all three; only the shared role is central for it
    assert central_dimensions(held, A, "supervisor") == (DRH,)


# f. nation and holder roles


def test_nation_never_listed_and_holder_roles_not_central():
    nat = make(A, EARLY)
    nat.widen_roles["nation"] = ["supervisor"]
    held = {A: nat}
    assert "nation" not in central_dimensions(held, A, "supervisor")
    chan = dict(CHANNEL, widen_roles=["clerk"], holder_widen_roles=["steward"])
    holder = make(B, EARLY, [chan], roles=["clerk"])
    assert central_dimensions({B: holder}, B, "steward") == ()
    assert central_dimensions({B: holder}, B, "clerk") == ("channel", DRH)


# g. bad inputs


@pytest.mark.parametrize("role", [None, "", 5, ["supervisor"], b"supervisor"])
def test_bad_role(role):
    assert central_dimensions({A: make(A, EARLY)}, A, role) == ()
    assert is_central({A: make(A, EARLY)}, A, role) is False


def test_active_id_not_held():
    assert central_dimensions({A: make(A, EARLY)}, B, "supervisor") == ()
    assert central_dimensions({A: make(A, EARLY)}, None, "supervisor") == ()


@pytest.mark.parametrize("held", [None, [], "abc", 5, {A: object()}])
def test_bad_held(held):
    assert central_dimensions(held, A, "supervisor") == ()
    assert is_central(held, A, "supervisor") is False


# h. the tie to the door


def test_agrees_with_door_when_active_is_newest():
    older = make(B, EARLY, roles=["clerk", "admin"])
    active = make(A, LATE, roles=["supervisor", "auditor"])
    held = {A: active, B: older}
    roles = ["supervisor", "auditor", "clerk", "admin", "nobody"]
    seen = set()
    for role in roles:
        res = check_dims({DRH: ["H2"]}, held, A, stored={DRH: ["H1"]}, role=role, stewards={})
        door_central = isinstance(res, DoorAccepted) and (DRH, "central") in res.authority
        assert door_central == (DRH in central_dimensions(held, A, role)), role
        seen.add(door_central)
    assert seen == {True, False}


def _door_central(res, name):
    return isinstance(res, DoorAccepted) and (name, "central") in res.authority


def test_door_asks_the_active_policy_alone_for_a_request_it_covers():
    # a newer held policy drops the role: the door still calls it central for a
    # request the active policy covers; the function, asking both, does not
    held = {A: make(A, EARLY), B: make(B, MID, roles=["clerk"])}
    res = check_dims({DRH: ["H2"]}, held, A, stored={DRH: ["H1"]}, role="supervisor", stewards={})
    assert _door_central(res, DRH)
    assert central_dimensions(held, A, "supervisor") == ()
    # the role only the newer policy names is central for neither
    res = check_dims({DRH: ["H2"]}, held, A, stored={DRH: ["H1"]}, role="clerk", stewards={})
    assert not _door_central(res, DRH)
    assert central_dimensions(held, A, "clerk") == ()


def test_door_can_be_narrower_for_a_request_naming_a_dimension_the_active_policy_lacks():
    # B is the newest policy declaring both named dimensions and drops the role;
    # C is newer still, declares data_rights_holder alone and keeps the role
    held = {
        A: make(A, EARLY),
        B: make(B, MID, [prog(["supervisor"])], roles=["clerk"]),
        C: make(C, LATE),
    }
    res = check_dims(
        {DRH: ["H2"], "program": ["P1"]}, held, A, stored={DRH: ["H1"]}, role="supervisor", stewards={}
    )
    assert not _door_central(res, DRH)
    assert DRH in central_dimensions(held, A, "supervisor")


# i. is_central


def test_is_central_over_two_dimensions():
    held = {A: make(A, EARLY, [prog(["supervisor", "clerk"])])}
    assert is_central(held, A, "supervisor") is True
    assert is_central(held, A, "clerk") is False
    assert central_dimensions(held, A, "clerk") == ("program",)
    assert is_central(held, A, "nobody") is False


def test_is_central_nation_alone_nobody():
    held = {A: _nation_only()}
    assert declared_dimensions(held) == ()
    assert is_central(held, A, "supervisor") is False


def _nation_only():
    import copy

    from openddil_labels.policy import policy_from_data
    from test_labels_door import BASE

    d = copy.deepcopy(BASE)
    d["policy"]["dimensions"] = d["policy"]["dimensions"][:1]
    return policy_from_data(d)


@pytest.mark.parametrize("held", [None, [], 5])
def test_is_central_bad_input(held):
    assert is_central(held, A, "supervisor") is False


# j. exports


@pytest.mark.parametrize("name", ["newest_declaring", "declared_dimensions", "central_dimensions", "is_central"])
def test_exported(name):
    assert getattr(openddil_labels, name) is getattr(sys.modules["openddil_labels.door"], name)
    assert name in openddil_labels.__all__
