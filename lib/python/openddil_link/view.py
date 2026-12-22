"""The state decision (design section 1, "The states, and the thresholds").

The decision reads only what the receiver observed. It takes no imposed
condition as input: that is the observed-over-imposed rule.
"""

from dataclasses import dataclass
from typing import NamedTuple

from .thresholds import Thresholds


class Decision(NamedTuple):
    """state: unknown, up, idle, degraded, down.
    reason: warm-up, unheard, restoring, lagging, lossy, silent, or None."""

    state: str
    reason: str | None


@dataclass(frozen=True)
class Observation:
    receiver_uptime_s: float
    heartbeat_age_s: float | None  # None: nothing heard since the receiver started
    was_down: bool  # the previous decision's state was "down"
    fresh_in_a_row: int  # consecutive fresh arrivals
    traffic: str  # "active", "idle" or "unspecified"
    declared_active: bool | None  # the tier's declaration; None if it has none
    backlog_growing_for_s: float
    loss_ratio: float | None


def decide(obs: Observation, th: Thresholds) -> Decision:
    """First match wins."""
    if obs.heartbeat_age_s is None and obs.receiver_uptime_s < th.down_after_s:
        return Decision("unknown", "warm-up")
    if obs.heartbeat_age_s is None or obs.heartbeat_age_s > th.down_after_s:
        return Decision("down", "unheard")
    if obs.was_down and obs.fresh_in_a_row < th.restore_arrivals:
        return Decision("down", "restoring")
    if obs.traffic == "active" and obs.backlog_growing_for_s > th.down_after_s:
        return Decision("degraded", "lagging")
    if obs.loss_ratio is not None and obs.loss_ratio > th.loss_ratio_max:
        return Decision("degraded", "lossy")
    if obs.traffic == "idle" and obs.declared_active is True:
        return Decision("degraded", "silent")
    if obs.traffic == "idle":
        return Decision("idle", None)
    return Decision("up", None)
