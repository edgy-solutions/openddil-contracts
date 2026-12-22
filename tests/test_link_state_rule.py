"""Tests for openddil_link.view and thresholds against the shared vectors."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_link.thresholds import Thresholds, down_after_s  # noqa: E402
from openddil_link.view import Observation, decide  # noqa: E402

_DATA = json.loads(
    (pathlib.Path(__file__).resolve().parents[1] / "lib/python/openddil_link/vectors/state_rule.json").read_text()
)


@pytest.mark.parametrize("case", _DATA["decide_cases"], ids=[c["name"] for c in _DATA["decide_cases"]])
def test_state_vector(case):
    got = decide(Observation(**case["observation"]), Thresholds(**case["thresholds"]))
    assert got.state == case["expected"]["state"]
    assert got.reason == case["expected"]["reason"]


@pytest.mark.parametrize("case", _DATA["down_after_cases"], ids=[c["name"] for c in _DATA["down_after_cases"]])
def test_down_after_vector(case):
    assert down_after_s(case["heartbeat_period_s"], case["relay_commit_period_s"]) == case["expected"]


def test_from_periods_derives_down_after():
    th = Thresholds.from_periods()
    assert (th.down_after_s, th.fresh_max_age_s, th.restore_arrivals) == (15.0, 15.0, 3)
    assert Thresholds.from_periods(5, 5).down_after_s == 20.0
    assert Thresholds.from_periods(fresh_max_age_s=9.0).fresh_max_age_s == 9.0


def test_floor_applies():
    assert down_after_s(1, 1) == 15.0
    assert down_after_s(1, 1, floor_s=2.0) == 4.0
