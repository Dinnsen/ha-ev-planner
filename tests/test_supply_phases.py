"""The car's phases from the place's three meters, and the guard's words (GitHub #49, 2.5.2b10)."""

from __future__ import annotations

from custom_components.ev_household_planner.supply import phase_shape
from custom_components.ev_household_planner.timeline import line


def test_a_car_on_one_phase_raises_that_phase_by_all_it_draws() -> None:
    # 3.68 kW on one phase is 16 A there; the others stay as they were.
    assert phase_shape([12.7, 2.0, 1.8], [28.7, 2.1, 1.8], 3.68) == (1, 0)
    assert phase_shape([3.0, 2.0, 1.8], [3.2, 2.0, 17.6], 3.68) == (1, 2)


def test_a_car_on_three_phases_raises_each_by_a_third() -> None:
    # 11 kW on three phases is about 16 A on each.
    assert phase_shape([3.0, 2.0, 1.8], [19.0, 18.1, 17.7], 11.0) == (3, None)


def test_when_the_house_moved_at_the_same_time_it_cannot_be_told() -> None:
    assert phase_shape([3.0, 2.0, 1.8], [19.0, 11.0, 1.8], 3.68) is None
    assert phase_shape([3.0, 2.0], [19.0, 2.0], 3.68) is None
    assert phase_shape([3.0, 2.0, 1.8], [3.5, 2.0, 1.8], 0.3) is None


def test_the_timeline_tells_the_phase_the_house_and_the_car_when_the_guard_stops_a_car() -> None:
    item = {
        "kind": "guard_pause",
        "vehicle": "Golf",
        "stopped": True,
        "phase": 1,
        "reading": 28.7,
        "limit": 25.0,
        "house": 12.7,
        "car_amps": 16.0,
    }
    assert line(item, lang="da") == "Golf sat på pause af vagten: fase L1 28,7 A over 25 A (hus 12,7 A + bil 16,0 A)"
    assert line({"kind": "guard_pause", "vehicle": "Golf"}, lang="en") == "Golf paused by the guard"
    assert (
        line({"kind": "phases_seen", "vehicle": "Golf", "phases": 1, "phase": 0}, lang="da")
        == "Golf lader på 1 fase (L1)"
    )
    assert (
        line({"kind": "phases_seen", "vehicle": "Golf", "phases": 3, "phase": None}, lang="en")
        == "Golf charges on 3 phases"
    )
