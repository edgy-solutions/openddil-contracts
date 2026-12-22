"""Link thresholds (design section 1, "The states, and the thresholds").

Each threshold is derived from the tier's own periods, with the derivation
written next to the setting.
"""

from dataclasses import dataclass


def down_after_s(
    heartbeat_period_s: float,
    relay_commit_period_s: float,
    floor_s: float = 15.0,
) -> float:
    """Seconds without an arrival before a link reads DOWN.

    down_after = max(floor, 3 * heartbeat period + relay commit period)

    Three heartbeat periods let two heartbeats go missing before the link is
    called down. The relay commit period is added because a heartbeat can sit
    in the relay for one commit before it is delivered. The floor keeps a tier
    with short periods from flapping. At the defaults (2 s, 5 s) this is 15 s,
    the receiver's current figure; at (5 s, 5 s) it is 20 s.
    """
    return max(floor_s, 3 * heartbeat_period_s + relay_commit_period_s)


@dataclass(frozen=True)
class Thresholds:
    """The seven fields of LinkThresholds."""

    heartbeat_period_s: float
    relay_commit_period_s: float
    down_after_s: float
    fresh_max_age_s: float
    restore_arrivals: int
    loss_ratio_max: float
    loss_window: int

    @classmethod
    def from_periods(
        cls,
        heartbeat_period_s: float = 2.0,
        relay_commit_period_s: float = 5.0,
        # The demo's link_monitor sets LINK_FRESH_MAX_AGE_S to its
        # LINK_DOWN_AFTER_S (15 s) when the variable is unset, so the default
        # here follows down_after_s the same way. None means "use down_after_s".
        fresh_max_age_s: float | None = None,
        restore_arrivals: int = 3,
        # PLACEHOLDERS: 0.05 and 60 are still to be set by the design owners.
        loss_ratio_max: float = 0.05,
        loss_window: int = 60,
    ) -> "Thresholds":
        """Build thresholds, deriving down_after_s from the two periods."""
        down = down_after_s(heartbeat_period_s, relay_commit_period_s)
        return cls(
            heartbeat_period_s=heartbeat_period_s,
            relay_commit_period_s=relay_commit_period_s,
            down_after_s=down,
            fresh_max_age_s=down if fresh_max_age_s is None else fresh_max_age_s,
            restore_arrivals=restore_arrivals,
            loss_ratio_max=loss_ratio_max,
            loss_window=loss_window,
        )
