"""Whether the house's meter counts the cars: the chargers' steps against the house's reading (2.5.0b77)."""

from __future__ import annotations

from datetime import datetime, timedelta

from custom_components.ev_household_planner.house_meter import MeterWatch, includes, vote

T0 = datetime(2026, 11, 23, 20, 0)


def minutes(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


def charge(watch: MeterWatch, start: float, house: float, car: float, *, counts: bool) -> bool:
    """A charge that starts at ``start`` minutes and stops 30 minutes later, read once a minute."""
    changed = False
    for m in range(int(start), int(start) + 40):
        on = start + 1 <= m < start + 31
        cars = car if on else 0.0
        changed |= watch.add(minutes(m), house + (cars if counts else 0.0), cars)
    return changed


def test_one_step_votes() -> None:
    assert vote(11.2, 11.0) is True
    assert vote(-10.6, -11.0) is True
    assert vote(0.3, 11.0) is False
    assert vote(5.0, 11.0) is None  # half of it: says nothing
    assert vote(1.0, 1.0) is None  # too small a step


def test_three_charges_that_agree_decide_it() -> None:
    watch = MeterWatch()
    assert not charge(watch, 0, 0.8, 11.0, counts=False)  # two steps: two votes, not yet three
    assert watch.learned is None and watch.votes == [False, False]
    assert charge(watch, 100, 0.8, 11.0, counts=False)
    assert watch.learned is False
    # The charger was moved behind the house's meter: three more steps say so.
    assert not charge(watch, 200, 0.8, 11.0, counts=True)
    assert watch.learned is False and watch.votes == [False, True, True]
    assert charge(watch, 300, 0.8, 11.0, counts=True)
    assert watch.learned is True


def test_a_step_that_moves_again_or_has_no_reading_says_nothing() -> None:
    watch = MeterWatch()
    watch.add(minutes(0), 1.0, 0.0)
    watch.add(minutes(1), 12.0, 11.0)  # a step
    watch.add(minutes(2), 1.0, 0.0)  # and back before it settled
    watch.add(minutes(3), 1.0, 0.0)
    watch.add(minutes(4), 1.0, 0.0)
    assert watch.votes == []
    watch = MeterWatch()
    watch.add(minutes(0), 1.0, 0.0)
    watch.add(minutes(1), 12.0, 11.0)
    watch.add(minutes(2), None, 11.0)  # the meter went away
    watch.add(minutes(4), 12.0, 11.0)
    assert watch.votes == []
    # Read too late after a step: it says nothing.
    watch.add(minutes(5), 1.0, 0.0)
    watch.add(minutes(6), 1.0, 11.0)
    watch.add(minutes(12), 12.0, 11.0)
    assert watch.votes == []
    # Too long since the reading before the step: not a step.
    watch.add(minutes(20), 1.0, 0.0)
    watch.add(minutes(25), 12.0, 11.0)
    watch.add(minutes(28), 12.0, 11.0)
    assert watch.votes == []


def test_what_is_kept() -> None:
    watch = MeterWatch(learned=False, votes=[False, False, False])
    again = MeterWatch()
    again.load(watch.to_store())
    assert again.learned is False and again.votes == [False, False, False]
    again.load({"learned": "maybe", "votes": "no"})
    assert again.learned is None and again.votes == []
    again.load(None)
    assert again.learned is None


def test_chosen_over_learned() -> None:
    assert includes("auto", None) is True
    assert includes("auto", False) is False
    assert includes("yes", False) is True
    assert includes("no", True) is False
    assert includes(None, True) is True
