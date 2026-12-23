"""Vector vocabulary against link_view.proto, and Thresholds.from_periods derivations."""

import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib" / "python"))

from openddil_link.thresholds import Thresholds, down_after_s  # noqa: E402

PROTO = (ROOT / "proto/openddil/link/v1/link_view.proto").read_text()
VECTOR_DIR = ROOT / "lib/python/openddil_link/vectors"


def _enum_names(enum: str) -> set[str]:
    body = re.search(r"enum\s+" + enum + r"\s*\{(.*?)\}", PROTO, re.S).group(1)
    return set(re.findall(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*\d+\s*;", body, re.M))


def _named(node, key):
    """Every string value stored under `key`, anywhere in a JSON tree."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, str):
                yield v
            yield from _named(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _named(v, key)


@pytest.mark.parametrize(
    "key,enum,prefix",
    [("state", "LinkState", "LINK_STATE_"), ("reason", "LinkReason", "LINK_REASON_"),
     ("vantage", "LinkVantage", "LINK_VANTAGE_")],
)
def test_vector_strings_match_proto_value_names(key, enum, prefix):
    names = _enum_names(enum)
    assert prefix + "UNSPECIFIED" in names
    found = set()
    for f in ("state_rule.json", "gap_rule.json"):
        found |= set(_named(json.loads((VECTOR_DIR / f).read_text()), key))
    for value in found:
        assert prefix + value.upper().replace("-", "_") in names, (key, value)


def test_from_periods_with_every_argument_set():
    t = Thresholds.from_periods(
        heartbeat_period_s=1.0,
        relay_commit_period_s=7.0,
        fresh_max_age_s=9.0,
        restore_arrivals=5,
        loss_ratio_max=0.1,
        loss_window=20,
    )
    # down_after = max(15, 3 * 1 + 7) = 15 (the floor wins)
    assert t.down_after_s == 15.0
    assert t == Thresholds(
        heartbeat_period_s=1.0,
        relay_commit_period_s=7.0,
        down_after_s=15.0,
        fresh_max_age_s=9.0,
        restore_arrivals=5,
        loss_ratio_max=0.1,
        loss_window=20,
    )


def test_from_periods_down_after_above_floor():
    t = Thresholds.from_periods(heartbeat_period_s=5.0, relay_commit_period_s=7.0)
    assert t.down_after_s == 3 * 5.0 + 7.0 == down_after_s(5.0, 7.0)


def test_fresh_max_age_none_follows_down_after():
    t = Thresholds.from_periods(heartbeat_period_s=5.0, relay_commit_period_s=7.0, fresh_max_age_s=None)
    assert t.fresh_max_age_s == t.down_after_s == 22.0
