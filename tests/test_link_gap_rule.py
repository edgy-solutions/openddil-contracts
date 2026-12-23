"""Tests for openddil_link.gap against the shared vectors (design section 1)."""

import contextlib
import json
import pathlib
import random
import signal
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_link.gap import (  # noqa: E402
    DUPLICATE,
    OLDER_SENDER,
    OUTSIDE_WINDOW,
    STORED,
    UNSEQUENCED,
    GapTally,
    GapTracker,
)

VECTORS = json.loads(
    (pathlib.Path(__file__).resolve().parents[1] / "lib/python/openddil_link/vectors/gap_rule.json").read_text()
)["cases"]


@contextlib.contextmanager
def _deadline(seconds: float = 5.0):
    """Fail the test cleanly if the body does not return in `seconds`.

    pytest-timeout is not a dependency, so use an interval timer. Without
    SIGALRM (Windows) the guard is skipped and the test runs unguarded.
    """
    if not hasattr(signal, "SIGALRM"):
        yield
        return

    def _expired(signum, frame):
        raise AssertionError(f"gap tally did not return within {seconds}s: it is walking the seq range")

    old = signal.signal(signal.SIGALRM, _expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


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
    with _deadline():
        got = t.tally(200.0)
    assert time.perf_counter() - start < 0.5
    # The qualifying max is the huge seq itself: everything between is lost.
    assert (got.received, got.lost, got.in_flight) == (2, big - 6, 0)
    assert got.loss_ratio == pytest.approx(59 / 60)
    # Not yet fresh enough to qualify: the whole run is in flight.
    with _deadline():
        early = t.tally(105.0)
    assert (early.received, early.lost, early.in_flight) == (2, 0, big - 6)
    assert early.loss_ratio is None


def test_jump_split_by_limit_into_lost_and_in_flight():
    t = GapTracker(15.0, 60)
    t.observe(5, "A", 0, 0.0)
    t.observe(10**15, "A", 1, 1.0)  # lagging arrival never qualifies
    t.observe(50, "A", 0, 2.0)
    with _deadline():
        got = t.tally(100.0)
    # limit is 50: seqs 6..49 are lost; 51..10**15-1 are in flight.
    assert (got.received, got.lost, got.in_flight) == (3, 44, 10**15 - 51)
    # 6..49 is 44 seqs, 5 and 50 received; 1 + 44 + 1 = 46 decided < 60.
    assert got.loss_ratio is None


def test_one_huge_seq_reads_near_total_loss_until_the_boot_changes():
    # Pinned behaviour: a seq that jumps far ahead becomes the boot's maximum,
    # and everything below it counts as lost until the boot id changes.
    huge = 2**40
    window = 5
    t = GapTracker(15.0, window)
    for i in range(1, 21):
        t.observe(i, "A", 0, float(i))
    t.observe(huge, "A", 0, 21.0)
    for i in range(21, 41):  # in order, all below the huge seq
        t.observe(i, "A", 0, float(i + 1))
    with _deadline():
        got = t.tally(1000.0)
    # Pruning keeps the 5 highest seqs: 37..40 and the huge one. The gap
    # 41..huge-1 is all lost; the window (5 decided) is the huge seq plus 4 lost.
    assert (got.received, got.lost, got.in_flight) == (5, huge - 41, 0)
    assert got.loss_ratio == pytest.approx(4 / 5)
    # A new boot id: the old boot is dropped once the window fills with it.
    for i in range(1, window + 1):
        t.observe(i, "B", 0, 2000.0 + i)
    after = t.tally(3000.0)
    clean = GapTracker(15.0, window)
    for i in range(1, window + 1):
        clean.observe(i, "B", 0, 2000.0 + i)
    assert after == clean.tally(3000.0)
    assert (after.received, after.lost, after.in_flight) == (window, 0, 0)
    assert after.loss_ratio == 0.0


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


def test_observe_says_unsequenced():
    t = GapTracker(15.0, 5)
    assert t.observe(0, "A", 0, 1.0) == UNSEQUENCED
    assert t.observe(3, "", 0, 2.0) == UNSEQUENCED
    assert t.observe(-1, "A", 0, 3.0) == UNSEQUENCED
    assert t.saw_unsequenced
    assert t.stored_seqs == 0


def test_observe_says_older_sender():
    t = GapTracker(15.0, 2)
    for seq in (1, 2):
        t.observe(seq, "A", 0, float(seq))
    for seq in (1, 2):
        assert t.observe(seq, "B", 0, 10.0 + seq) == STORED
    # Boot A was dropped when boot B filled the window.
    assert t.observe(3, "A", 0, 20.0) == OLDER_SENDER
    assert t.stored_seqs == 2


def test_observe_says_duplicate():
    t = GapTracker(15.0, 5)
    assert t.observe(4, "A", 0, 1.0) == STORED
    assert t.observe(4, "A", 0, 2.0) == DUPLICATE
    assert t.stored_seqs == 1


def test_observe_says_outside_window():
    t = GapTracker(15.0, 2)
    assert t.observe(5, "A", 0, 1.0) == STORED
    assert t.observe(6, "A", 0, 2.0) == STORED
    # Seq 1 is below the two retained seqs and is pruned in the same call.
    assert t.observe(1, "A", 0, 3.0) == OUTSIDE_WINDOW
    assert t.stored_seqs == 2


def test_observe_says_stored():
    t = GapTracker(15.0, 2)
    assert t.observe(1, "A", 0, 1.0) == STORED
    assert t.observe(2, "A", 0, 2.0) == STORED
    # A new top seq is held even though it pushes the lowest one out.
    assert t.observe(3, "A", 0, 3.0) == STORED
    assert t.stored_seqs == 2


@pytest.mark.parametrize("case", VECTORS, ids=[c["name"] for c in VECTORS])
def test_observe_outcomes_leave_vector_tallies_unchanged(case):
    t = GapTracker(case["fresh_max_age_s"], case["loss_window"])
    outcomes = {t.observe(seq, boot_id, lag, at) for seq, boot_id, lag, at in case["arrivals"]}
    assert outcomes <= {UNSEQUENCED, OLDER_SENDER, DUPLICATE, OUTSIDE_WINDOW, STORED}
    got = t.tally(case["now_s"])
    exp = case["expected"]
    assert got.lost == exp["lost"]
    assert got.in_flight == exp["in_flight"]
    if "received" in exp:
        assert got.received == exp["received"]


def test_arrival_of_fully_pruned_boot_is_older_sender_and_not_stored():
    t = GapTracker(15.0, 2)
    for seq in (1, 2):
        assert t.observe(seq, "A", 0, float(seq)) == STORED
    for seq in (1, 2):
        assert t.observe(seq, "B", 0, 10.0 + seq) == STORED
    before = t.tally(100.0)
    # Every seq of boot A was pruned; a late seq of A is refused outright.
    assert t.observe(2, "A", 0, 20.0) == OLDER_SENDER
    assert t.observe(9, "A", 0, 21.0) == OLDER_SENDER
    assert t.stored_seqs == 2
    assert t.tally(100.0) == before
    assert before == GapTally(received=2, lost=0, in_flight=0, loss_ratio=0.0)


def test_pruned_seq_arriving_twice_is_outside_window_each_time():
    t = GapTracker(15.0, 2)
    for seq in (5, 6, 7):
        assert t.observe(seq, "A", 0, float(seq)) == STORED
    # Seq 5 was stored, then pruned when 7 arrived (6 and 7 remain).
    before = t.tally(100.0)
    assert t.observe(5, "A", 0, 20.0) == OUTSIDE_WINDOW
    assert t.observe(5, "A", 0, 21.0) == OUTSIDE_WINDOW  # not DUPLICATE: it is not held
    assert t.stored_seqs == 2
    assert t.tally(100.0) == before
    assert before == GapTally(received=2, lost=0, in_flight=0, loss_ratio=0.0)


def _fill_boots(t, count):
    # Boot i sends seqs 1 and 2. With a window of 2, each boot removes the one before it whole.
    for i in range(count):
        for seq in (1, 2):
            assert t.observe(seq, f"boot-{i}", 0, float(i)) == STORED


def test_boot_removed_1024_boots_ago_is_still_an_older_sender():
    t = GapTracker(15.0, 2)
    cap = GapTracker._TOMBSTONES
    assert cap == 1024
    _fill_boots(t, cap + 1)  # boots 0..1024 seen, so boots 0..1023 were removed: exactly the cap
    before = t.tally(10000.0)
    assert t.observe(7, "boot-0", 0, 5000.0) == OLDER_SENDER
    assert t.observe(7, f"boot-{cap - 1}", 0, 5000.0) == OLDER_SENDER
    assert t.stored_seqs == 2
    assert t.tally(10000.0) == before


def test_known_gap_boot_removed_more_than_1024_boots_ago_reads_as_a_new_boot():
    # KNOWN GAP: the tracker remembers the ids of the last 1024 removed boots. One more
    # removal forgets the oldest id, and a late heartbeat from that boot is then stored
    # as if it were the newest boot. It should still read as OLDER_SENDER. The cost is
    # bounded: it takes one place in the loss window until a boot after it fills the
    # window. Today's behaviour is pinned here.
    t = GapTracker(15.0, 2)
    cap = GapTracker._TOMBSTONES
    assert cap == 1024
    _fill_boots(t, cap + 2)  # boots 0..1025 seen, boots 0..1024 removed: one past the cap
    assert t.observe(7, "boot-1", 0, 5000.0) == OLDER_SENDER  # the oldest id still remembered
    assert t.observe(7, "boot-0", 0, 5000.0) == STORED  # forgotten: taken for a new boot
    assert t.stored_seqs == 2  # it pushed one seq of the real newest boot out of the window
    assert t.tally(10000.0) == GapTally(received=2, lost=0, in_flight=0, loss_ratio=0.0)
    # The real newest boot goes on; the stray seq keeps its place.
    assert t.observe(3, f"boot-{cap + 1}", 0, 5001.0) == STORED
    assert t.stored_seqs == 2
    # A boot after it fills the window and removes both; the old id is remembered again.
    for seq in (1, 2):
        assert t.observe(seq, "boot-next", 0, 5002.0) == STORED
    assert t.observe(8, "boot-0", 0, 5003.0) == OLDER_SENDER
    assert t.stored_seqs == 2
