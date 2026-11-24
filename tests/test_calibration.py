"""Insight's hard day held to how often it held lately (2.5.0b93): the Tesla's 80 % held on 63 % of the days."""

from __future__ import annotations

import pytest

from custom_components.ev_household_planner.insight_model import calibrated

TESLA = [
    {"said": 0.5, "hit": 0.4},
    {"said": 0.6, "hit": 0.47},
    {"said": 0.7, "hit": 0.53},
    {"said": 0.8, "hit": 0.63},
    {"said": 0.9, "hit": 0.83},
]
MERCEDES = [{"said": 0.8, "hit": 0.8}, {"said": 0.9, "hit": 0.87}]


def test_a_level_that_holds_too_rarely_asks_higher() -> None:
    assert calibrated(0.8, TESLA, 30) == pytest.approx(0.885)
    # Even 90 % holds too rarely: on up, never past 99 %.
    assert 0.9 < calibrated(0.9, TESLA, 30) <= 0.99


def test_a_level_that_holds_is_kept_and_too_few_days_change_nothing() -> None:
    assert calibrated(0.8, MERCEDES, 30) == 0.8
    assert calibrated(0.8, [{"said": 0.8, "hit": 0.95}, {"said": 0.9, "hit": 1.0}], 30) == 0.8
    assert calibrated(0.8, TESLA, 10) == 0.8
    assert calibrated(0.8, [], 30) == 0.8
