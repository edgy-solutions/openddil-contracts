"""Tests for openddil_link.gap against the shared vectors (design section 1)."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_link.gap import GapTracker  # noqa: E402

VECTORS = json.loads(
    (pathlib.Path(__file__).resolve().parents[1] / "lib/python/openddil_link/vectors/gap_rule.json").read_text()
)["cases"]


@pytest.mark.parametrize("case", VECTORS, ids=[c["name"] for c in VECTORS])
def test_gap_vector(case):
    t = GapTracker(case["fresh_max_age_s"], case["loss_window"])
    for seq, boot_id, lag, at in case["arrivals"]:
        t.observe(seq, boot_id, lag, at)
    got = t.tally(case["now_s"])
    exp = case["expected"]
    assert got.lost == exp["lost"]
    assert got.in_flight == exp["in_flight"]
    if exp["loss_ratio"] is None:
        assert got.loss_ratio is None
    else:
        assert got.loss_ratio == pytest.approx(exp["loss_ratio"])
    if "received" in exp:
        assert got.received == exp["received"]


def test_older_sender_arrival_is_recorded_only_as_seen():
    t = GapTracker(15.0, 5)
    t.observe(0, "", 0, 1.0)
    t.observe(3, "", 0, 2.0)  # no boot_id: still an older sender
    assert t.saw_unsequenced
    assert t.stored_seqs == 0


def test_memory_is_bounded_over_10000_heartbeats():
    window = 60
    t = GapTracker(15.0, window)
    peak = 0
    for i in range(1, 10001):
        t.observe(i, "A" if i <= 5000 else "B", 0, float(i))
        peak = max(peak, t.stored_seqs)
    assert peak <= 2 * window
    assert t.tally(20000.0).loss_ratio == 0.0


def test_loss_inside_window_survives_pruning():
    t = GapTracker(15.0, 60)
    for i in range(1, 501):
        if i != 480:
            t.observe(i, "A", 0, float(i))
    got = t.tally(1000.0)
    assert got.lost == 1
    assert got.loss_ratio == pytest.approx(1 / 60)
