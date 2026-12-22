"""Tests for openddil_link.gap against the shared vectors (design section 1)."""

import json
import pathlib
import random
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_link.gap import GapTally, GapTracker  # noqa: E402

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


def _reference_tally(t: GapTracker, now_s: float) -> GapTally:
    """The original range walk, kept only to check the subtraction version."""
    received = lost = in_flight = 0
    decided: list[bool] = []
    for seqs in t._boots.values():
        lo, hi = min(seqs), max(seqs)
        limit = t._qualifying_max(seqs, now_s)
        for s in range(lo, hi + 1):
            if s in seqs:
                received += 1
                decided.append(True)
            elif s < limit:
                lost += 1
                decided.append(False)
            else:
                in_flight += 1
    ratio = None
    if len(decided) >= t._window > 0:
        recent = decided[-t._window:]
        ratio = recent.count(False) / len(recent)
    return GapTally(received, lost, in_flight, ratio)


@pytest.mark.parametrize("case", VECTORS, ids=[c["name"] for c in VECTORS])
def test_tally_matches_reference_on_vectors(case):
    t = GapTracker(case["fresh_max_age_s"], case["loss_window"])
    for seq, boot_id, lag, at in case["arrivals"]:
        t.observe(seq, boot_id, lag, at)
    assert t.tally(case["now_s"]) == _reference_tally(t, case["now_s"])


def test_tally_matches_reference_on_random_arrivals():
    rng = random.Random(20240607)
    for _ in range(600):
        t = GapTracker(float(rng.randint(1, 10)), rng.randint(1, 12))
        for i in range(rng.randint(1, 40)):
            t.observe(
                rng.randint(0, 60),
                rng.choice(["A", "B", "C", ""]),
                rng.choice([0, 0, 1, -1]),
                float(i),
            )
        now = float(rng.randint(0, 60))
        assert t.tally(now) == _reference_tally(t, now)


def test_huge_jump_tallies_without_walking_the_range():
    big = 10**15
    t = GapTracker(15.0, 60)
    t.observe(5, "A", 0, 0.0)
    t.observe(big, "A", 0, 100.0)
    start = time.perf_counter()
    got = t.tally(200.0)
    assert time.perf_counter() - start < 0.5
    # The qualifying max is the huge seq itself: everything between is lost.
    assert (got.received, got.lost, got.in_flight) == (2, big - 6, 0)
    assert got.loss_ratio == pytest.approx(59 / 60)
    # Not yet fresh enough to qualify: the whole run is in flight.
    early = t.tally(105.0)
    assert (early.received, early.lost, early.in_flight) == (2, 0, big - 6)
    assert early.loss_ratio is None


def test_jump_split_by_limit_into_lost_and_in_flight():
    t = GapTracker(15.0, 60)
    t.observe(5, "A", 0, 0.0)
    t.observe(10**15, "A", 1, 1.0)  # lagging arrival never qualifies
    t.observe(50, "A", 0, 2.0)
    got = t.tally(100.0)
    # limit is 50: seqs 6..49 are lost; 51..10**15-1 are in flight.
    assert (got.received, got.lost, got.in_flight) == (3, 44, 10**15 - 51)
    # 6..49 is 44 seqs, 5 and 50 received; 1 + 44 + 1 = 46 decided < 60.
    assert got.loss_ratio is None


def test_non_monotonic_arrival_equals_in_order():
    a, b = GapTracker(15.0, 3), GapTracker(15.0, 3)
    for seq, at in [(5, 0.0), (3, 1.0), (4, 2.0)]:
        a.observe(seq, "A", 0, at)
    for seq, at in [(3, 1.0), (4, 2.0), (5, 0.0)]:
        b.observe(seq, "A", 0, at)
    assert a.tally(100.0) == b.tally(100.0)


@pytest.mark.parametrize("bad", [-1, 2**64, True, 1.5, "7", None], ids=repr)
def test_malformed_seq_is_ignored_as_unsequenced(bad):
    t = GapTracker(15.0, 5)
    t.observe(bad, "A", 0, 1.0)
    assert t.saw_unsequenced
    assert t.stored_seqs == 0


def test_largest_uint64_seq_is_accepted():
    t = GapTracker(15.0, 5)
    t.observe(2**64 - 1, "A", 0, 1.0)
    assert not t.saw_unsequenced
    assert t.stored_seqs == 1
