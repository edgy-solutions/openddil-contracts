"""openddil_link: the reference rules for the link view (pure library).

Design: links-as-an-interface build, section 1 ("The view", "Heartbeat
changes"). These are the rules a receiver applies to heartbeat arrivals. They
take plain numbers and do not import the generated protos. The shared vectors
under vectors/ let another language check itself against these rules.
"""

from .gap import DUPLICATE, OLDER_SENDER, OUTSIDE_WINDOW, STORED, UNSEQUENCED, GapTally, GapTracker
from .thresholds import Thresholds, down_after_s
from .view import Decision, Observation, decide

__all__ = [
    "DUPLICATE",
    "Decision",
    "GapTally",
    "GapTracker",
    "OLDER_SENDER",
    "OUTSIDE_WINDOW",
    "Observation",
    "STORED",
    "Thresholds",
    "UNSEQUENCED",
    "decide",
    "down_after_s",
]
