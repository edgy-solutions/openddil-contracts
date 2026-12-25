"""Tests for the public central-role helpers in openddil_labels.door."""

import dataclasses
import logging
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import openddil_labels  # noqa: E402
from openddil_labels.door import (  # noqa: E402
    DIMS_MALFORMED,
    ROLE_NOT_NAMED_FOR_DIMENSION,
    DoorAccepted,
    DoorRefused,
    _declaring,
    central_dimensions,
    check_dims,
    check_site_dims,
    check_site_withdrawal,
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
        if role in ("supervisor", "auditor"):
            assert res == DoorAccepted(A, {DRH: ["H2"]}, (DRH,), ((DRH, "central"),)), role
        else:
            assert res == DoorRefused(ROLE_NOT_NAMED_FOR_DIMENSION, DRH), role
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


# k. a fault in a helper surfaces; malformed input is told apart from "not central"

LOGGER = "openddil_labels.door"


def _good():
    return {A: make(A, EARLY, roles=["supervisor"])}


def _raiser(exc):
    def boom(*args, **kwargs):
        raise exc("fault")

    return boom


@pytest.mark.parametrize("target", ["_newest", "_declaring"])
@pytest.mark.parametrize("exc", [RuntimeError, TypeError])
def test_a_fault_in_a_helper_surfaces(monkeypatch, target, exc):
    import openddil_labels.door as door

    monkeypatch.setattr(door, target, _raiser(exc))
    held = _good()
    with pytest.raises(exc):
        central_dimensions(held, A, "supervisor")
    with pytest.raises(exc):
        is_central(held, A, "supervisor")
    with pytest.raises(exc):
        newest_declaring(held, DRH)


def _bad_at(at="not-a-time"):
    return {A: dataclasses.replace(make(A, EARLY), declared_at=at)}


def _bare_roles():
    return {A: dataclasses.replace(make(A, EARLY), widen_roles={DRH: "admin"})}


HELD_CASES = [
    (None, "held_not_mapping"),
    ([], "held_not_mapping"),
    ("abc", "held_not_mapping"),
    ({A: object()}, "policy_malformed"),
    (_bad_at(), "policy_malformed"),
    (_bad_at("2026-13-45T00:00:00Z"), "policy_malformed"),
    (_bad_at("2026-12-02T25:61:61Z"), "policy_malformed"),
    (_bare_roles(), "policy_malformed"),
]


def _with_dims(dims):
    p = make(A, EARLY)
    decl = dataclasses.replace(p.declaration)
    object.__setattr__(decl, "dimensions", dims)
    return {A: dataclasses.replace(p, declaration=decl)}


def _non_str_name():
    p = make(A, EARLY)
    d = p.declaration.dimensions[0]
    bad = dataclasses.replace(d)
    object.__setattr__(bad, "name", 5)
    return _with_dims((bad,) + tuple(p.declaration.dimensions[1:]))


def _with_entry(entry):
    return _with_dims(tuple(make(A, EARLY).declaration.dimensions) + (entry,))


BAD_DIMENSIONS = [
    _with_entry(None),
    _with_entry({"name": "x"}),
    _non_str_name(),
    _with_dims(None),
]


def _lines(caplog):
    return [r for r in caplog.records if r.name == LOGGER]


def _one(caplog, func, word):
    recs = _lines(caplog)
    assert len(recs) == 1, [r.getMessage() for r in recs]
    assert recs[0].levelno == logging.WARNING
    msg = recs[0].getMessage()
    assert func in msg and word in msg
    caplog.clear()


@pytest.mark.parametrize("held,word", HELD_CASES)
def test_malformed_held_is_told_apart(caplog, held, word):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    assert newest_declaring(held, DRH) is None
    _one(caplog, "newest_declaring", word)
    assert declared_dimensions(held) == ()
    _one(caplog, "declared_dimensions", word)
    assert central_dimensions(held, A, "supervisor") == ()
    _one(caplog, "central_dimensions", word)
    assert is_central(held, A, "supervisor") is False
    _one(caplog, "is_central", word)


def test_name_not_a_string(caplog):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    assert newest_declaring(_good(), 5) is None
    _one(caplog, "newest_declaring", "name_not_string")


@pytest.mark.parametrize(
    "active,role,word",
    [
        (B, "supervisor", "active_not_held"),
        (["a"], "supervisor", "active_not_held"),
        (A, 5, "role_not_string"),
        (A, ["supervisor"], "role_not_string"),
    ],
)
def test_malformed_active_or_role_is_told_apart(caplog, active, role, word):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    assert central_dimensions(_good(), active, role) == ()
    _one(caplog, "central_dimensions", word)
    assert is_central(_good(), active, role) is False
    _one(caplog, "is_central", word)


@pytest.mark.parametrize("role", ["nobody", None, ""])
def test_a_real_no_writes_nothing(caplog, role):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    held = _good()
    assert central_dimensions(held, A, role) == ()
    assert is_central(held, A, role) is False
    assert caplog.records == []


def test_no_value_in_the_line(caplog):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    base = make(A, EARLY)
    held = {
        "MARKER-KEY": dataclasses.replace(base, declared_at="MARKER-AT", widen_roles={DRH: "MARKER-ROLES"}),
    }
    central_dimensions(held, "MARKER-ACTIVE", "supervisor")
    is_central(held, "MARKER-ACTIVE", "supervisor")
    newest_declaring(held, "MARKER-NAME")
    declared_dimensions(held)
    good = {A: make(A, EARLY)}
    central_dimensions(good, A, ["MARKER-ROLE"])
    is_central(good, "MARKER-ACTIVE", ["MARKER-ROLE"])
    assert caplog.records
    assert "MARKER" not in caplog.text


def test_empty_role_guard():
    policy = make(A, EARLY)
    held = {A: dataclasses.replace(policy, widen_roles={DRH: [""]})}
    assert central_dimensions(held, A, "") == ()
    assert is_central(held, A, "") is False


def test_bare_string_role_list_is_not_substrings():
    policy = make(A, EARLY)
    held = {A: dataclasses.replace(policy, widen_roles={DRH: "admin"})}
    assert central_dimensions(held, A, "adm") == ()


def test_the_door_does_not_take_a_bare_string_role_list_as_substrings():
    # A hand-built policy whose role list for a dimension is a bare string is
    # malformed. The door used to test the role as a substring and accept
    # "adm" as central; it now refuses the map.
    policy = make(A, EARLY)
    held = {A: dataclasses.replace(policy, widen_roles={DRH: "admin"})}
    res = check_dims({DRH: ["H2"]}, held, A, stored={DRH: ["H1"]}, role="adm", stewards={})
    assert res == DoorRefused(DIMS_MALFORMED, None)


@pytest.mark.parametrize("held", BAD_DIMENSIONS, ids=["none_entry", "dict_entry", "non_str_name", "dimensions_none"])
def test_malformed_declared_dimensions_is_told_apart(caplog, held):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    assert newest_declaring(held, DRH) is None
    _one(caplog, "newest_declaring", "policy_malformed")
    assert declared_dimensions(held) == ()
    _one(caplog, "declared_dimensions", "policy_malformed")
    assert central_dimensions(held, A, "supervisor") == ()
    _one(caplog, "central_dimensions", "policy_malformed")
    assert is_central(held, A, "supervisor") is False
    _one(caplog, "is_central", "policy_malformed")


def test_declared_at_leap_second_is_malformed(caplog):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    assert newest_declaring(_bad_at("2026-01-01T00:00:60Z"), DRH) is None
    _one(caplog, "newest_declaring", "policy_malformed")


@pytest.mark.parametrize(
    "at",
    [
        "\u0662\u0660\u0662\u0666-01-01T00:00:00Z",
        "2026-01-01T1\u0662:00:00Z",
        "2026-01-01T00:00:1\u0660Z",
        "2026-01-01T00:00:00.\u0665Z",
    ],
    ids=["date_digits", "time_digits", "seconds_digits", "fraction_digits"],
)
def test_declared_at_non_ascii_digits_is_malformed(caplog, at):
    # Arabic-Indic digits are not an ISO timestamp, though \d and strptime
    # both accept them.
    caplog.set_level(logging.WARNING, logger=LOGGER)
    assert newest_declaring(_bad_at(at), DRH) is None
    _one(caplog, "newest_declaring", "policy_malformed")


NON_ASCII_TIME = "2026-01-01T1\u0662:00:00Z"
MALFORMED = DoorRefused(DIMS_MALFORMED, None)


def test_check_dims_refuses_when_the_newest_declaring_policy_has_a_non_ascii_time():
    # The active policy lacks "program", so the door must choose the newest held
    # policy that declares it, and reading that policy's time fails. The same
    # request is accepted when B's time is well formed.
    def held(at):
        b = dataclasses.replace(make(B, LATE, [prog(["supervisor"])]), declared_at=at)
        return {A: make(A, EARLY), B: b}

    req = {DRH: ["H2"], "program": ["P1"]}
    args = dict(stored={DRH: ["H1"]}, role="supervisor", stewards={})
    assert isinstance(check_dims(req, held(LATE), A, **args), DoorAccepted)
    assert check_dims(req, held(NON_ASCII_TIME), A, **args) == DoorRefused(DIMS_MALFORMED, None)


def test_check_dims_refuses_a_malformed_time_it_would_not_have_read():
    # The active policy declares every named dimension, so the door chooses no
    # newest policy and would read no declared_at. A held map with a malformed
    # time is refused all the same, as the read helpers above refuse it.
    good = {A: make(A, EARLY)}
    bad = _bad_at(NON_ASCII_TIME)
    args = dict(stored={DRH: ["H1"]}, role="supervisor", stewards={})
    assert isinstance(check_dims({DRH: ["H2"]}, good, A, **args), DoorAccepted)
    assert check_dims({DRH: ["H2"]}, bad, A, **args) == MALFORMED
    assert newest_declaring(bad, DRH) is None


# m. every door refuses a held map with any malformed entry, read or not


def _bystander(**changes):
    return dataclasses.replace(make(B, MID), **changes)


BAD_ENTRIES = {
    "not a policy": lambda: object(),
    "none": lambda: None,
    "time not text": lambda: _bystander(declared_at=5),
    "time no pattern": lambda: _bystander(declared_at="not-a-time"),
    "time month 13": lambda: _bystander(declared_at="2026-13-45T00:00:00Z"),
    "time hour 25": lambda: _bystander(declared_at="2026-12-02T25:61:61Z"),
    "time non-ascii digit": lambda: _bystander(declared_at=NON_ASCII_TIME),
    "roles not a mapping": lambda: _bystander(widen_roles=[("x", ["y"])]),
    "roles a bare string": lambda: _bystander(widen_roles={DRH: "admin"}),
    "roles hold a number": lambda: _bystander(widen_roles={DRH: [5]}),
    "holder roles not a mapping": lambda: _bystander(holder_widen_roles=[("x", ["y"])]),
    "holder roles a bare string": lambda: _bystander(holder_widen_roles={DRH: "admin"}),
    "holder roles hold a number": lambda: _bystander(holder_widen_roles={DRH: [5]}),
    "declaration not a declaration": lambda: _bystander(declaration={}),
}


def _doors(held):
    """Every door entry, on a request the active policy alone can judge."""
    return {
        "check_dims": check_dims({DRH: ["H2"]}, held, A, stored={DRH: ["H1"]}, role="supervisor", stewards={}),
        "site, carried": check_site_dims(
            {DRH: ["H1"]}, held, A, kind="site", records=["entity"], replaced=None, role="supervisor"
        ),
        "site, not carried": check_site_dims(
            None, held, A, kind="exemption", records=["entity"], replaced=None, role="supervisor"
        ),
        "withdrawal": check_site_withdrawal({DRH: ["H1"]}, held, A, declared_under=A, role="supervisor"),
        "withdrawal of nothing": check_site_withdrawal(None, held, A, declared_under=A, role="supervisor"),
    }


def test_every_door_passes_the_well_formed_map_the_cases_below_spoil():
    got = _doors({A: make(A, EARLY, roles=["supervisor"]), B: make(B, MID)})
    assert isinstance(got.pop("check_dims"), DoorAccepted)
    assert isinstance(got.pop("site, carried"), DoorAccepted)
    assert isinstance(got.pop("site, not carried"), DoorAccepted)
    assert got == {"withdrawal": None, "withdrawal of nothing": None}


@pytest.mark.parametrize("door", ["check_dims", "site, carried", "site, not carried", "withdrawal",
                                  "withdrawal of nothing"])
@pytest.mark.parametrize("case", sorted(BAD_ENTRIES))
def test_a_malformed_entry_no_door_reads_is_refused(case, door):
    # B is not the active policy and nothing in the request makes a door look
    # at it: the active policy declares the one named dimension.
    held = {A: make(A, EARLY, roles=["supervisor"]), B: BAD_ENTRIES[case]()}
    assert _doors(held)[door] == MALFORMED


@pytest.mark.parametrize("role", ["adm", "admin", "a", ""])
def test_a_bare_string_role_list_on_the_active_policy_names_no_role(role):
    # "adm" in "admin" is true of text. A role list that is one string is
    # malformed, so no role is found in it by any door.
    held = _bare_roles()
    assert check_dims({DRH: ["H2"]}, held, A, stored={DRH: ["H1"]}, role=role, stewards={}) == MALFORMED
    assert check_site_withdrawal({DRH: ["H1"]}, held, A, declared_under=A, role=role) == MALFORMED


def _holder_bare(roles):
    """A map whose one policy lets holder roles `roles` remove stewarded values."""
    p = make(A, EARLY, roles=[])
    return {A: dataclasses.replace(p, holder_widen_roles=dict(p.holder_widen_roles, **{DRH: roles}))}


@pytest.mark.parametrize("role", ["adm", "admin", "a", ""])
def test_a_bare_string_holder_role_list_names_no_role(role):
    # The same fault in the holder list: one string where a list of roles
    # belongs. A well-formed list with the role lets it remove a stewarded value.
    args = dict(stored={DRH: ["H1", "H2"]}, role=role, stewards={DRH: ["H2"]})
    assert check_dims({DRH: ["H1"]}, _holder_bare("admin"), A, **args) == MALFORMED
    good = check_dims({DRH: ["H1"]}, _holder_bare(("admin",)), A, **dict(args, role="admin"))
    assert isinstance(good, DoorAccepted) and good.authority == ((DRH, "holder"),)


@pytest.mark.parametrize("roles", ["admin", [5], 5])
def test_the_read_helpers_call_a_malformed_holder_role_list_malformed(caplog, roles):
    held = _holder_bare(roles)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert central_dimensions(held, A, "supervisor") == ()
    _one(caplog, "central_dimensions", "policy_malformed")


@pytest.mark.parametrize("field", ["widen_roles", "holder_widen_roles"])
@pytest.mark.parametrize("roles", [[("x", ["y"])], None, "admin"])
def test_the_read_helpers_answer_and_do_not_raise_on_roles_that_are_no_mapping(caplog, field, roles):
    held = {A: dataclasses.replace(make(A, EARLY), **{field: roles})}
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert central_dimensions(held, A, "supervisor") == ()
    _one(caplog, "central_dimensions", "policy_malformed")


def test_a_refused_map_leaves_no_log_line_naming_a_value(caplog):
    held = {A: make(A, EARLY, roles=["supervisor"]), B: _bystander(declared_at="PLANTED-zq7-MARKER")}
    with caplog.at_level(logging.DEBUG):
        assert list(_doors(held).values()) == [MALFORMED] * 5
    assert "PLANTED-zq7-MARKER" not in caplog.text


@pytest.mark.parametrize("case", sorted(BAD_ENTRIES))
def test_the_read_helpers_and_the_doors_agree_on_each_malformed_map(caplog, case):
    # One map, both families: each read helper gives its empty answer with one
    # warning line, and each door refuses, writing none.
    held = {A: make(A, EARLY, roles=["supervisor"]), B: BAD_ENTRIES[case]()}
    caplog.set_level(logging.WARNING, logger=LOGGER)
    assert newest_declaring(held, DRH) is None
    _one(caplog, "newest_declaring", "policy_malformed")
    assert declared_dimensions(held) == ()
    _one(caplog, "declared_dimensions", "policy_malformed")
    assert central_dimensions(held, A, "supervisor") == ()
    _one(caplog, "central_dimensions", "policy_malformed")
    assert is_central(held, A, "supervisor") is False
    _one(caplog, "is_central", "policy_malformed")
    assert _doors(held) == dict.fromkeys(
        ["check_dims", "site, carried", "site, not carried", "withdrawal", "withdrawal of nothing"], MALFORMED
    )
    assert _lines(caplog) == []


# n. a declaration that carries no dims, given dims: answered before any policy is read


class _NeverRead(dict):
    """A held map that fails the test's door call if the door looks at it."""

    def _no(self, *a, **k):
        raise AssertionError("the door read the held map")

    __getitem__ = __contains__ = __iter__ = __len__ = _no
    get = items = keys = values = _no


_NOT_CARRIED_HELD = {
    **{f"entry: {case}": (lambda c=case: {A: make(A, EARLY, roles=["supervisor"]), B: BAD_ENTRIES[c]()})
       for case in BAD_ENTRIES},
    "held none": lambda: None,
    "held a list": lambda: [],
    "held text": lambda: "abc",
    "held empty": lambda: {},
    "active id not held": lambda: {B: make(B, MID)},
    "active entry malformed": lambda: {A: object()},
    "held never read": lambda: _NeverRead(),
}


@pytest.mark.parametrize("dims", [{DRH: ["H1"]}, {}, {"colour": ["X"]}, {DRH: "H1"}, 5],
                         ids=["a value", "empty", "undeclared", "malformed", "not a mapping"])
@pytest.mark.parametrize("kind,records", [("exemption", ["entity"]), ("exemption", []), ("site", ["logistics"]),
                                          ("rule", ["entity", "logistics"]), ("site", [])],
                         ids=["exemption", "exemption no records", "site logistics", "rule mixed", "site no records"])
@pytest.mark.parametrize("case", sorted(_NOT_CARRIED_HELD))
def test_dims_not_carried_answers_before_the_held_map_is_checked(caplog, case, kind, records, dims):
    # The one path where a malformed held map does not get dims_malformed: the
    # door answers from the request alone and reads no policy. With no dims on
    # the same request the held map is checked, as for every other request.
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    ask = dict(kind=kind, records=records, replaced=None, role="supervisor")
    assert check_site_dims(dims, _NOT_CARRIED_HELD[case](), A, **ask) == DoorRefused("dims_not_carried", None)
    assert _lines(caplog) == []
    if case != "held never read":
        assert check_site_dims(None, _NOT_CARRIED_HELD[case](), A, **ask) == MALFORMED
