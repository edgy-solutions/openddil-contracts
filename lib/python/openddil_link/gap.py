"""The gap rule (design section 1, "Heartbeat changes").

A relay that buffers during a cut delivers the held heartbeats late, in order,
after the heal. A gap in seq is therefore not loss until the relay has caught
up. The rule, within one boot_id:

  A seq is missing when it lies between that boot's lowest and highest seen seq
  and has not arrived. It is LOST only when both hold:
    - a later seq from the SAME boot_id has arrived carrying bridge_lag == 0;
    - now minus that arrival's arrival time is at least fresh_max_age_s.
  Otherwise it is IN FLIGHT.

Seqs below a boot's lowest seen seq are never counted (the receiver may have
started late). A missing seq whose only later arrivals come from another
boot_id stays in flight: another boot's lag says nothing about this boot's
relay backlog.

loss_ratio = lost / (received + lost) over the most recent loss_window decided
seqs (received or lost; in-flight ones are excluded), ordered by boot (in the
order of each boot's first arrival), then by seq. It is None when fewer than
loss_window seqs are decided, or when only older-sender arrivals were seen. It
is never 0 by default. The tally does not walk the seq range: it works from the
stored seqs and counts each run of missing seqs by subtraction, so one large
jump in seq costs the same as a small one.

Memory: received seqs older than the loss_window-th most recent received seq
can never fall in the window (the window takes the most recent decided seqs,
and that many received ones already sit above them), so they are dropped. The
stored seqs stay at about loss_window. received, lost and in_flight in a tally
count what is retained, which covers at least the window.

The ids of removed boots are remembered so that a late arrival from one reads
as OLDER_SENDER. Only the last 1024 removed ids are kept. A boot removed longer
ago than that is forgotten, and a late arrival from it is stored as a new boot:
it takes one place in the window until a boot after it fills the window.

Both bounds are counts, not bytes: about loss_window seqs, about that many
live boot ids at most, and 1024 removed ones. A boot_id is kept as the sender
gave it. Neither observe nor the heartbeat message limits its length, so the
bytes held are those counts times the length of the ids a sender sends.

GapTracker.observe returns one string per arrival, saying what the rule did
with it, so a receiver can count each case:

  UNSEQUENCED     the seq is malformed or zero, or the boot_id is empty;
                  saw_unsequenced is set and nothing is stored.
  OLDER_SENDER    the boot_id belongs to a boot already dropped; nothing is
                  stored.
  DUPLICATE       the seq is already held for that boot; nothing changes.
  OUTSIDE_WINDOW  the seq was stored and pruning removed it in the same call
                  (it lies below the retained window); it is not held when
                  observe returns. A seq of a boot that was removed whole is
                  OLDER_SENDER, never this.
                  A re-sent seq that was already pruned counts here, not as
                  DUPLICATE, so duplicates are undercounted once pruning has
                  started.
  STORED          the seq is held when observe returns.
"""

from collections import deque
from dataclasses import dataclass

_MAX_SEQ = 2**64 - 1

UNSEQUENCED = "unsequenced"
OLDER_SENDER = "older_sender"
DUPLICATE = "duplicate"
OUTSIDE_WINDOW = "outside_window"
STORED = "stored"


@dataclass(frozen=True)
class GapTally:
    received: int
    lost: int
    in_flight: int
    loss_ratio: float | None


class GapTracker:
    """One per link."""

    _TOMBSTONES = 1024

    def __init__(self, fresh_max_age_s: float, loss_window: int):
        self._fresh = fresh_max_age_s
        self._window = loss_window
        # boot_id -> {seq: (arrived_at_s, bridge_lag)}; dict order = boot first arrival
        self._boots: dict[str, dict[int, tuple[float, int]]] = {}
        self._dropped: deque[str] = deque(maxlen=self._TOMBSTONES)
        self.saw_unsequenced = False

    @property
    def stored_seqs(self) -> int:
        return sum(len(b) for b in self._boots.values())

    def observe(self, seq: int, boot_id: str, bridge_lag: int, arrived_at_s: float) -> str:
        # seq is uint64 on the wire; anything else (bool included) is malformed
        # and is treated like an unsequenced arrival.
        if (
            not isinstance(seq, int)
            or isinstance(seq, bool)
            or not 0 <= seq <= _MAX_SEQ
            or seq == 0
            or boot_id == ""
        ):
            self.saw_unsequenced = True
            return UNSEQUENCED
        if boot_id in self._dropped:
            return OLDER_SENDER
        seqs = self._boots.setdefault(boot_id, {})
        if seq in seqs:
            return DUPLICATE
        seqs[seq] = (arrived_at_s, bridge_lag)
        self._prune()
        if seq in self._boots.get(boot_id, ()):
            return STORED
        return OUTSIDE_WINDOW

    def _prune(self) -> None:
        # Walk received seqs newest-first to find the loss_window-th.
        need = self._window
        boots = list(self._boots.items())
        for i in range(len(boots) - 1, -1, -1):
            boot_id, seqs = boots[i]
            if len(seqs) < need:
                need -= len(seqs)
                continue
            cutoff = sorted(seqs)[len(seqs) - need]
            for old_id, _ in boots[:i]:
                del self._boots[old_id]
                self._dropped.append(old_id)
            for s in [s for s in seqs if s < cutoff]:
                del seqs[s]
            return

    def _qualifying_max(self, seqs: dict[int, tuple[float, int]], now_s: float) -> int:
        best = 0
        for s, (at, lag) in seqs.items():
            if lag == 0 and now_s - at >= self._fresh and s > best:
                best = s
        return best

    def tally(self, now_s: float) -> GapTally:
        received = lost = in_flight = 0
        # Decided entries as (is_received, count) runs, in boot then seq order.
        runs: list[tuple[bool, int]] = []
        for seqs in self._boots.values():
            ordered = sorted(seqs)
            limit = self._qualifying_max(seqs, now_s)
            received += len(ordered)
            runs.append((True, 1))
            for prev, cur in zip(ordered, ordered[1:]):
                missing = cur - prev - 1
                if missing:
                    # Missing seqs are prev+1 .. cur-1; those below limit are lost.
                    gap_lost = max(0, min(cur, limit) - prev - 1)
                    lost += gap_lost
                    in_flight += missing - gap_lost
                    if gap_lost:
                        runs.append((False, gap_lost))
                runs.append((True, 1))
        ratio = None
        if received + lost >= self._window > 0:
            need = self._window
            window_lost = 0
            for is_received, count in reversed(runs):
                take = min(count, need)
                if not is_received:
                    window_lost += take
                need -= take
                if need == 0:
                    break
            ratio = window_lost / self._window
        return GapTally(received, lost, in_flight, ratio)
