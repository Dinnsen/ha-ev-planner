"""Several cars on one supply: the house first, then each car's must, then the rest."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.ev_household_planner.planner import PriceSlot
from custom_components.ev_household_planner.supply import (
    MIN_AMPS,
    HouseForecast,
    SharedCar,
    SupplyPlan,
    amps_for,
    cheap_hours,
    kw,
    plan_supply,
    share_room,
)

TZ = ZoneInfo("Europe/Copenhagen")
NOW = datetime(2026, 11, 9, 22, 0, tzinfo=TZ)
DEADLINE = NOW + timedelta(hours=8)  # 06:00


def slots(prices: list[float]) -> list[PriceSlot]:
    return [PriceSlot(NOW + timedelta(hours=i), NOW + timedelta(hours=i + 1), p) for i, p in enumerate(prices)]


NIGHT = slots([2.5, 2.4, 2.2, 2.0, 1.9, 2.1, 2.3, 2.6])


def car(vid: str, must: float, want: float | None = None, *, priority: int = 1, adjustable: bool = True) -> SharedCar:
    return SharedCar(
        vid,
        must,
        want if want is not None else must,
        max_amps=16,
        deadline=DEADLINE,
        priority=priority,
        adjustable=adjustable,
    )


def delivered(plan: SupplyPlan, vid: str) -> float:
    return sum(kw(amps, 3) * (end - start).total_seconds() / 3600 for start, end, amps in plan.amps[vid])


def test_units() -> None:
    assert kw(16, 3) == pytest.approx(11.04)
    assert amps_for(11.04, 3) == pytest.approx(16)


def test_one_car_takes_the_cheapest_hours_under_the_limit() -> None:
    plan = plan_supply(NIGHT, [car("a", 20)], NOW, limit=25, house=lambda slot: 5)
    # Enough, and at most a slot at the least current more (the car stops by itself).
    assert 20 <= delivered(plan, "a") <= 20 + kw(MIN_AMPS, 3)
    hours = {start.hour for start, _end, _amps in plan.amps["a"]}
    assert 2 in hours and hours <= {1, 2, 3}
    assert all(amps <= 16 for _s, _e, amps in plan.amps["a"])
    assert plan.short_kwh["a"] == 0


def test_two_cars_share_and_never_go_over_the_limit() -> None:
    plan = plan_supply(NIGHT, [car("a", 30), car("b", 30)], NOW, limit=23, house=lambda slot: 8)
    for start, _end, _limit, house in plan.capacity:
        used = sum(amps for vid in ("a", "b") for s, _e, amps in plan.amps[vid] if s == start)
        assert used + house <= 23 + 1e-6
    assert 30 <= delivered(plan, "a") <= 30 + kw(MIN_AMPS, 3)
    assert 30 <= delivered(plan, "b") <= 30 + kw(MIN_AMPS, 3)


def test_not_enough_for_both_the_must_comes_first_then_priority() -> None:
    # 15 A for the cars for 8 hours: about 83 kWh. Both must have 30; both want 60.
    plan = plan_supply(NIGHT, [car("a", 30, 60, priority=0), car("b", 30, 60)], NOW, limit=23, house=lambda slot: 8)
    assert delivered(plan, "b") >= 30 - 1e-6
    assert delivered(plan, "a") > delivered(plan, "b")
    assert plan.short_kwh["b"] > plan.short_kwh["a"]


def test_a_charger_that_can_only_be_on_or_off_takes_turns() -> None:
    cars = [car("a", 20, adjustable=False), car("b", 20, adjustable=False)]
    plan = plan_supply(NIGHT, cars, NOW, limit=23, house=lambda slot: 5)
    for start, _end, _limit, _house in plan.capacity:
        on = [vid for vid in ("a", "b") if any(s == start for s, _e, _a in plan.amps[vid])]
        assert len(on) <= 1  # 2 x 16 A does not fit in 18 A
    assert all(amps == 16 for vid in ("a", "b") for _s, _e, amps in plan.amps[vid])
    assert delivered(plan, "a") >= 20 and delivered(plan, "b") >= 20


def test_never_under_the_least_a_charger_gives_and_never_after_the_deadline() -> None:
    plan = plan_supply(NIGHT, [car("a", 2)], NOW, limit=25, house=lambda slot: 22)
    assert plan.amps["a"] == [] and plan.short_kwh["a"] == 2  # 3 A is too little to charge at all
    plan = plan_supply(NIGHT, [car("a", 1)], NOW, limit=25, house=lambda slot: 0)
    assert all(amps >= MIN_AMPS for _s, _e, amps in plan.amps["a"])
    early = SharedCar("a", 10, 10, max_amps=16, deadline=NOW + timedelta(hours=3))
    plan = plan_supply(NIGHT, [early], NOW, limit=25, house=lambda slot: 0)
    assert early.deadline is not None and all(end <= early.deadline for _s, end, _a in plan.amps["a"])
    first = plan.segments("a")[0]["start"]
    assert plan.amps_at("a", first) is not None
    assert plan.amps_at("a", NOW - timedelta(hours=1)) is None


def test_the_house_forecast_learns_cheap_hours_apart() -> None:
    forecast = HouseForecast()
    assert forecast.predict(2, True, reserve=6) == 6
    for amps in (8, 9, 10, 11, 12):
        forecast.add(2, True, amps)
    for amps in (3, 3, 4):
        forecast.add(2, False, amps)
    assert forecast.predict(2, True, reserve=6) == 12  # 80th percentile of five days
    assert forecast.predict(2, False, reserve=6) == 4
    assert forecast.predict(3, False, reserve=6) == 6
    for _ in range(20):
        forecast.add(2, True, 1)
    assert len(forecast.samples["02c"]) == 14
    again = HouseForecast.from_dict(forecast.to_dict())
    assert again.predict(2, True, reserve=6) == 1
    assert HouseForecast.from_dict(None).samples == {}


def test_cheap_hours_are_the_cheapest_third_of_each_day() -> None:
    # 22-23 on one day, 00-05 on the next: the cheapest of each.
    assert {start.hour for start in cheap_hours(NIGHT)} == {23, 1, 2}


def test_a_cars_rules_are_followed_as_far_as_its_target_allows() -> None:
    """A price ceiling: the hours under it first, and dearer ones only for what is still missing."""
    ruled = SharedCar("a", 0, 20, max_amps=16, deadline=DEADLINE, avoid=lambda slot: slot.price > 2.0)
    plan = plan_supply(NIGHT, [ruled], NOW, limit=25, house=lambda slot: 5)
    # 20 kWh fits in the two hours at 2.0 and 1.9 (11 kW each): nothing dearer is used.
    assert {start.hour for start, _end, _amps in plan.amps["a"]} == {1, 2}
    assert plan.short_kwh["a"] == 0

    more = SharedCar("a", 0, 30, max_amps=16, deadline=DEADLINE, avoid=lambda slot: slot.price > 2.0)
    plan = plan_supply(NIGHT, [more], NOW, limit=25, house=lambda slot: 5)
    hours = {start.hour: amps for start, _end, amps in plan.amps["a"]}
    # The two hours under the ceiling are filled, and the rest comes in the cheapest hour over it (2.1).
    assert hours[1] == 16 and hours[2] == 16 and set(hours) == {1, 2, 3}
    assert plan.short_kwh["a"] == 0


def test_what_a_car_must_have_follows_its_rules_first_too() -> None:
    ruled = SharedCar("a", 30, 30, max_amps=16, deadline=DEADLINE, avoid=lambda slot: slot.price > 2.0)
    plan = plan_supply(NIGHT, [ruled], NOW, limit=25, house=lambda slot: 5)
    hours = {start.hour: amps for start, _end, amps in plan.amps["a"]}
    assert hours[1] == 16 and hours[2] == 16 and set(hours) == {1, 2, 3}


def test_an_earliest_start_holds_until_the_target_needs_more() -> None:
    late = SharedCar(
        "a", 0, 20, max_amps=16, deadline=DEADLINE, avoid=lambda slot: slot.start < NOW + timedelta(hours=5)
    )
    plan = plan_supply(NIGHT, [late], NOW, limit=25, house=lambda slot: 5)
    assert min(start for start, _end, _amps in plan.amps["a"]) >= NOW + timedelta(hours=5)


def test_what_a_car_must_have_comes_whatever_its_rules() -> None:
    ruled = SharedCar("a", 20, 20, max_amps=16, deadline=DEADLINE, avoid=lambda slot: True, never=lambda slot: True)
    plan = plan_supply(NIGHT, [ruled], NOW, limit=25, house=lambda slot: 5)
    assert delivered(plan, "a") >= 20 and plan.short_kwh["a"] == 0


def test_a_departure_at_the_cheapest_prices_never_goes_over_them() -> None:
    cheap = SharedCar("a", 0, 30, max_amps=16, deadline=DEADLINE, never=lambda slot: slot.price > 2.0)
    plan = plan_supply(NIGHT, [cheap], NOW, limit=25, house=lambda slot: 5)
    assert {start.hour for start, _end, _amps in plan.amps["a"]} == {1, 2}
    assert plan.short_kwh["a"] > 5


def test_the_room_is_shared_the_one_kept_longest_first() -> None:
    # Room for all: each gets what it may have, in whole amps.
    assert share_room([(6, 16), (6, 16)], 40) == [16.0, 16.0]
    # Not for all: shared evenly, or the one set to come first before the other.
    assert share_room([(6, 16), (6, 16)], 20.5) == [10.0, 10.0]
    assert share_room([(6, 16), (6, 16)], 20, [1, 0]) == [6.0, 14.0]
    # Not even the least for the last one: it has to stop.
    assert share_room([(6, 16), (6, 16)], 11) == [11.0, 0.0]
    assert share_room([(6, 16)], 5.9) == [0.0]
    # Never more than each takes, and a car that can only be switched has all or nothing.
    assert share_room([(6, 8), (16, 16)], 30) == [8.0, 16.0]
    # No room for the one that takes all or nothing: it stops, and the other has what is left.
    assert share_room([(6, 16), (16, 16)], 20) == [16.0, 0.0]


def test_a_car_charging_now_goes_on_in_the_slot_it_charges_in() -> None:
    """PLANREGLER.md, rule 23 (GitHub #55, #56): a car charging now in its plan is not stopped so that what is left
    can go in a later, cheaper slot. It keeps what it had in the slot it charges in; from the next slot on, as before."""
    running = SharedCar("a", 10, 10, max_amps=16, deadline=DEADLINE, running=((NOW, NOW + timedelta(hours=1), 16.0),))
    plan = plan_supply(NIGHT, [running], NOW + timedelta(minutes=20), limit=25, house=lambda slot: 0)
    first = sorted(plan.amps["a"])[0]
    assert first[0] == NOW and first[2] > 0  # on in the slot it charges in (22:00, the dearest hour)
    assert delivered(plan, "a") >= 10  # (the slot it is in is counted whole here)
    # Without it: the cheapest hours, as before.
    plan = plan_supply(NIGHT, [car("a", 10)], NOW + timedelta(minutes=20), limit=25, house=lambda slot: 0)
    assert NOW not in {start for start, _end, _amps in plan.amps["a"]}


def test_a_car_charging_now_gets_no_more_than_the_limit_leaves() -> None:
    """Rule 23: the limit comes first. With no room now the car waits, and what it needs goes in the cheapest slots."""
    running = SharedCar("a", 10, 10, max_amps=16, deadline=DEADLINE, running=((NOW, NOW + timedelta(hours=1), 16.0),))
    plan = plan_supply(NIGHT, [running], NOW, limit=25, house=lambda slot: 23 if slot.start == NOW else 0)
    assert NOW not in {start for start, _end, _amps in plan.amps["a"]}
    assert 10 <= delivered(plan, "a") <= 10 + kw(MIN_AMPS, 3)
    for start, _end, _limit, house in plan.capacity:
        used = sum(amps for s, _e, amps in plan.amps["a"] if s == start)
        assert used + house <= 25 + 1e-6


def test_a_car_charging_now_keeps_no_more_than_it_had_and_shares_the_rest() -> None:
    """Rule 23: what it had in this slot, no more; the rest of what it needs in the cheapest slots, and another car's
    share in this slot is as it was."""
    running = SharedCar("a", 30, 30, max_amps=16, deadline=DEADLINE, running=((NOW, NOW + timedelta(hours=1), 8.0),))
    other = car("b", 5)
    plan = plan_supply(NIGHT, [running, other], NOW, limit=25, house=lambda slot: 0)
    now_amps = [amps for start, _end, amps in plan.amps["a"] if start == NOW]
    assert now_amps == [8.0]
    hours = [start.hour for start, _end, _amps in sorted(plan.amps["a"])]
    assert hours[0] == 22 and 23 not in hours  # the hour it charges in, then the cheapest ones
    assert 30 <= delivered(plan, "a") <= 30 + kw(MIN_AMPS, 3)
    assert delivered(plan, "b") >= 5 - 0.1  # (amps in tenths)


def test_a_car_in_one_go_charges_in_one_stretch_from_its_first_slot() -> None:
    """PLANREGLER.md, rule 25 (GitHub #55, #56): a car with "Én periode" (or "Lad færdig i ét stræk" that made its plan
    one period) that needs fewer slots than its period has gets them in one stretch from the first slot it gets, not
    the cheapest of them with gaps between. Charging now and ahead of its plan, it goes on to the end."""
    falling = slots([2.6, 2.5, 2.3, 2.45, 2.2, 2.35, 2.1, 2.0])

    def hours(plan: SupplyPlan, vid: str) -> list[int]:
        return [start.hour for start, _end, amps in sorted(plan.amps[vid]) if amps > 0]

    running = ((NOW, NOW + timedelta(hours=1), 16.0),)
    gaps = SharedCar("a", 30, 30, max_amps=16, deadline=DEADLINE, running=running)
    one_go = SharedCar("a", 30, 30, max_amps=16, deadline=DEADLINE, running=running, one_go=True)
    before = plan_supply(falling, [gaps], NOW + timedelta(minutes=20), limit=25, house=lambda slot: 0)
    after = plan_supply(falling, [one_go], NOW + timedelta(minutes=20), limit=25, house=lambda slot: 0)
    assert hours(before, "a") != list(range(22, 22 + len(hours(before, "a"))))  # cheapest-first left a gap
    got = hours(after, "a")
    assert got[0] == 22 and [h % 24 for h in range(22, 22 + len(got))] == got  # one stretch from now
    assert delivered(after, "a") >= delivered(before, "a") - 0.1
    assert after.short_kwh["a"] <= before.short_kwh["a"] + 0.1
    # Not charging yet: one stretch from the first slot the cheapest-first plan gave it, ending no later.
    late = plan_supply(falling, [car("a", 20)], NOW, limit=25, house=lambda slot: 0)
    late_one_go = plan_supply(
        falling, [SharedCar("a", 20, 20, max_amps=16, deadline=DEADLINE, one_go=True)], NOW, limit=25, house=lambda s: 0
    )
    got = hours(late_one_go, "a")
    assert got[0] == hours(late, "a")[0] and got[-1] <= hours(late, "a")[-1] + 24 * (got[-1] < got[0])
    assert [h % 24 for h in range(got[0], got[0] + len(got))] == got
    # The limit first: another car's share is as it was, and no slot goes over.
    other = car("b", 10)
    shared = plan_supply(falling, [one_go, other], NOW + timedelta(minutes=20), limit=25, house=lambda slot: 0)
    for start, _end, _limit, house in shared.capacity:
        used = sum(amps for vid in ("a", "b") for s, _e, amps in shared.amps[vid] if s == start)
        assert used + house <= 25 + 1e-6
    assert delivered(shared, "b") >= 10 - 0.1


def test_a_car_charging_now_with_a_little_left_finishes_before_the_other_takes_its_turn() -> None:
    """PLANREGLER.md, rule 29 (2.5.2b28): two cars behind a limit that is not room for both. The plug-in hybrid
    (16 A on one phase) charged 22-00 and had 0.9 kWh left at midnight; the joint plan gave 00-04 to the other car
    and the rest to 04.00, so it was stopped with a few minutes left and started again hours later. It now finishes
    first, when no car ends shorter for it."""
    midnight = NOW + timedelta(hours=2)
    night = slots([2.65, 2.65, 2.05, 2.47, 1.94, 2.24, 2.30, 2.35])

    def hours(plan: SupplyPlan, vid: str) -> list[int]:
        return [start.hour for start, _end, amps in sorted(plan.amps[vid]) if amps > 0]

    def phev(finishing: bool) -> SharedCar:
        return SharedCar("b", 0.9, 0.9, max_amps=16, deadline=DEADLINE, phases=1, adjustable=False, finishing=finishing)

    big = SharedCar("a", 41.2, 41.2, max_amps=16, deadline=DEADLINE, adjustable=False)
    before = plan_supply(night, [big, phev(False)], midnight, limit=25, house=lambda slot: 0)
    after = plan_supply(night, [big, phev(True)], midnight, limit=25, house=lambda slot: 0)
    assert hours(before, "b") != [0]  # it waited for a later slot
    assert hours(after, "b") == [0]  # it goes on now
    assert 0 not in hours(after, "a")
    assert after.short_kwh == before.short_kwh == {"a": 0.0, "b": 0.0}
    for start, _end, _limit, house in after.capacity:
        used = sum(amps for vid in ("a", "b") for s, _e, amps in after.amps[vid] if s == start)
        assert used + house <= 25 + 1e-6
    # Not when the other car would end shorter for it: as before.
    tight = SharedCar("a", 41.2, 41.2, max_amps=16, deadline=midnight + timedelta(hours=4), adjustable=False)
    kept = plan_supply(night, [tight, phev(True)], midnight, limit=25, house=lambda slot: 0)
    plain = plan_supply(night, [tight, phev(False)], midnight, limit=25, house=lambda slot: 0)
    assert kept.amps == plain.amps
    # Half an hour before midnight with 2.7 kWh left: the rest of this hour and the next, not 04.00.
    half = NOW + timedelta(hours=1, minutes=30)
    phev_now = SharedCar("b", 2.7, 2.7, max_amps=16, deadline=DEADLINE, phases=1, adjustable=False, finishing=True)
    early = plan_supply(night, [big, phev_now], half, limit=25, house=lambda slot: 0)
    assert hours(early, "b") == [23, 0] and early.short_kwh == {"a": 0.0, "b": 0.0}
    # More left than that: as before.
    much = SharedCar("b", 8.0, 8.0, max_amps=16, deadline=DEADLINE, phases=1, adjustable=False, finishing=True)
    same = SharedCar("b", 8.0, 8.0, max_amps=16, deadline=DEADLINE, phases=1, adjustable=False)
    assert (
        plan_supply(night, [big, much], half, limit=25, house=lambda slot: 0).amps
        == plan_supply(night, [big, same], half, limit=25, house=lambda slot: 0).amps
    )
    # A car alone: as before.
    alone = plan_supply(night, [phev(True)], midnight, limit=25, house=lambda slot: 0)
    assert alone.amps == plan_supply(night, [phev(False)], midnight, limit=25, house=lambda slot: 0).amps
