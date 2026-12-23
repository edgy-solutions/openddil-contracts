"""Tests for the site declaration half of openddil_labels.door."""

import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_labels_door import A, B, C, HELD, PENDING, PROGRAM, LEVEL, make  # noqa: E402
from openddil_labels.door import (  # noqa: E402
    DoorAccepted, DoorRefused, check_site_dims, check_site_withdrawal)

H = "data_rights_holder"
NAMED = "rights-officer"
HELD2 = {A: make(A, "2026-12-02T04:10:00Z", roles=[NAMED]), B: make(B, "2026-12-03T00:00:00Z", [PROGRAM, LEVEL], [NAMED])}


def site(dims, *, kind="site", records=("entity",), replaced=None, role="supervisor", active=A):
    return check_site_dims(dims, HELD2, active, kind=kind, records=list(records), replaced=replaced, role=role)


def withdraw(dims, *, under=A, role="supervisor", active=A):
    return check_site_withdrawal(dims, HELD2, active, declared_under=under, role=role)


REFUSED = DoorRefused("role_not_named_for_dimension", H)


def test_a_supervisor_states_a_holder_and_needs_the_named_role_for_an_empty_set():
    assert site({H: ["H1"]}) == DoorAccepted(A, {H: ["H1"]}, (), ())
    assert site({H: []}) == REFUSED
    assert site({H: []}, role=NAMED) == DoorAccepted(A, {H: []}, (H,), ((H, "central"),))


@pytest.mark.parametrize("dims, reason, dimension", [
    (None, "dimension_missing", H), ({"colour": ["X"]}, "dimension_undeclared", "colour"),
    ({H: ["H9"]}, "value_out_of_vocabulary", H), ({H: "H1"}, "dims_malformed", None)])
def test_the_asset_doors_refusals_hold_for_a_site_and_a_rule(dims, reason, dimension):
    for kind in ("site", "rule"):
        assert site(dims, kind=kind) == DoorRefused(reason, dimension)


@pytest.mark.parametrize("records", [["logistics"], ["spares"], ["logistics", "spares"], ["entity", "logistics"], []])
def test_dims_are_refused_for_records_whose_writers_carry_no_body(records):
    assert site({H: ["H1"]}, records=records) == DoorRefused("dims_not_carried", None)
    assert site({}, records=records) == DoorRefused("dims_not_carried", None)


@pytest.mark.parametrize("records", [["logistics"], ["spares"], ["logistics", "spares"]])
def test_dimension_missing_does_not_apply_to_records_that_carry_no_body(records):
    assert site(None, records=records) == DoorAccepted(A, {}, (), ())


def test_an_exemption_carries_no_dims():
    assert site({H: ["H1"]}, kind="exemption", records=()) == DoorRefused("dims_not_carried", None)
    assert site(None, kind="exemption", records=()) == DoorAccepted(A, {}, (), ())


def test_a_supersede_with_a_value_removed_needs_the_named_role():
    old = ({H: ["H1", "H2"]}, A, True)
    assert site({H: ["H1"]}, replaced=old) == REFUSED
    assert site({H: ["H1"]}, replaced=old, role=NAMED) == DoorAccepted(A, {H: ["H1"]}, (H,), ((H, "central"),))
    assert site({H: ["H1", "H2"]}, replaced=({H: ["H1"]}, A, True)) == DoorAccepted(A, {H: ["H1", "H2"]}, (), ())


def test_a_supersede_that_covers_other_records_counts_as_a_withdrawal():
    old = ({H: ["H1"]}, A, False)
    assert site({H: ["H1"]}, replaced=old) == REFUSED
    assert site({H: ["H1"]}, replaced=old, role=NAMED) == DoorAccepted(A, {H: ["H1"]}, (), ())
    assert site(None, records=["logistics"], replaced=old) == REFUSED
    assert site(None, kind="exemption", records=(), replaced=old) == REFUSED
    # Nothing was named, so there is nothing to lose.
    assert site({H: ["H1"]}, replaced=(None, None, False)) == DoorAccepted(A, {H: ["H1"]}, (), ())


def test_withdrawing_a_declaration_that_names_a_holder_needs_the_named_role():
    assert withdraw({H: ["H1"]}) == REFUSED
    assert withdraw({H: ["H1"]}, role=None) == REFUSED
    assert withdraw({H: ["H1"]}, role=NAMED) is None


def test_withdrawing_no_holder_is_any_declaring_roles():
    for dims in (None, {}, {H: []}):
        assert withdraw(dims) is None


def test_every_value_of_another_type_counts_and_an_unknown_key_is_refused():
    # An empty permissive set admits nobody, so losing it can widen.
    assert withdraw({"program": []}, under=B, role=NAMED) == DoorRefused("role_not_named_for_dimension", "program")
    assert withdraw({"program": []}, under=B) is None
    assert withdraw({"level": "HIGH"}, under=B, role=NAMED) == DoorRefused("role_not_named_for_dimension", "level")
    assert withdraw({"gone": ["X"]}, role=NAMED) == DoorRefused("role_not_named_for_dimension", "gone")


def test_a_withdrawal_is_judged_by_the_active_policy_as_well_as_the_declared_one():
    held = {A: make(A, "2026-12-02T04:10:00Z", roles=[NAMED]), C: make(C, "2026-12-01T00:00:00Z", roles=["supervisor"])}
    assert check_site_withdrawal({H: ["H1"]}, held, A, declared_under=C, role="supervisor") == REFUSED
    assert check_site_withdrawal({H: ["H1"]}, held, A, declared_under=C, role=NAMED) == REFUSED


def test_never_raises_and_never_echoes_a_value():
    bad = DoorRefused("dims_malformed", None)
    assert check_site_dims({H: ["H1"]}, HELD, "unknown", kind="site", records=["entity"], replaced=None, role="x") == bad
    assert check_site_dims({H: ["H1"]}, HELD, A, kind="site", records=["entity"], replaced=3, role="x") == bad
    assert check_site_withdrawal(["H1"], HELD, A, declared_under=None, role="x") == bad
    assert check_site_withdrawal({H: ["H1"]}, None, A, declared_under=None, role="x") == bad
    assert "H1" not in repr(site({H: ["H1"]}, replaced=({H: ["H1", "H2"]}, A, False)))
    assert PENDING.policy_id == B


def test_the_site_door_stays_central_only_under_a_holder_scoped_policy():
    # Holder-scoped widening applies to the asset declare and amend doors only.
    # A site declaration has no stewards, so a holder-scoped role cannot remove
    # a holder here; the central role still can.
    from test_labels_door import REGISTRAR, STEWARD, _held
    held = _held(False)
    old = ({H: ["H1", "H2"]}, A, True)

    def run(role):
        return check_site_dims({H: ["H1"]}, held, A, kind="site", records=["entity"], replaced=old, role=role)

    assert run(STEWARD) == DoorRefused("value_not_stewarded", H)
    assert run(REGISTRAR) == DoorAccepted(A, {H: ["H1"]}, (H,), ((H, "central"),))


def test_site_removal_plus_addition_in_one_change_needs_central():
    # H1 goes out and H2 comes in: the removal widens, so the named role is needed.
    from test_labels_door import REGISTRAR, STEWARD, _held
    held = _held(False)
    old = ({H: ["H1"]}, A, True)

    def run(role):
        return check_site_dims({H: ["H2"]}, held, A, kind="site", records=["entity"], replaced=old, role=role)

    assert run(STEWARD) == DoorRefused("value_not_stewarded", H)
    assert run("clerk") == REFUSED
    assert run(None) == REFUSED
    assert run(REGISTRAR) == DoorAccepted(A, {H: ["H2"]}, (H,), ((H, "central"),))


def test_site_withdrawal_with_dims_is_central_only_under_a_holder_scoped_policy():
    from test_labels_door import REGISTRAR, STEWARD, _held
    held = _held(False)
    stored = {H: ["H1"]}
    # The withdrawal path never reads holder_widen_roles, so a steward gets the
    # plain not-named refusal here, not value_not_stewarded.
    assert check_site_withdrawal(stored, held, A, declared_under=A, role=STEWARD) == REFUSED
    assert check_site_withdrawal(stored, held, A, declared_under=A, role="clerk") == REFUSED
    assert check_site_withdrawal(stored, held, A, declared_under=A, role=None) == REFUSED
    assert check_site_withdrawal(stored, held, A, declared_under=A, role=REGISTRAR) is None
    # An empty restrictive set names no holder, so any role may withdraw it.
    assert check_site_withdrawal({H: []}, held, A, declared_under=A, role=STEWARD) is None


def test_site_mixed_judges_a_holder_role_in_one_policy_and_central_in_the_other_is_refused():
    from test_labels_door import PROGRAM as PROG, REGISTRAR, STEWARD, _hpolicy
    from openddil_labels.policy import policy_from_data
    # The active policy names the steward role centrally; the pending one, which is
    # chosen because it also declares program, names it as a holder role only.
    _, da = _hpolicy(A, "2026-12-02T04:10:00Z", holder_roles=(), roles=(STEWARD,))
    _, db = _hpolicy(B, "2026-12-03T00:00:00Z")
    db["policy"]["dimensions"].append(PROG)
    held = {A: policy_from_data(da), B: policy_from_data(db)}
    old = ({H: ["H1", "H2"], "program": ["P1"]}, A, True)

    def run(role):
        return check_site_dims({H: ["H1"], "program": ["P1"]}, held, A, kind="site",
                               records=["entity"], replaced=old, role=role)

    # The site door has no stewards, so the holder route is closed in the pending policy.
    assert run(STEWARD) == DoorRefused("value_not_stewarded", H)
    # The central role of the pending policy is not named by the active one.
    assert run(REGISTRAR) == REFUSED
