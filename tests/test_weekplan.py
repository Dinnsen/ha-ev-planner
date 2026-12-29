"""The week plan: the cheapest hours at home for one or two cars at a charger, hour by hour for a week."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
import random

from custom_components.ev_household_planner.weekplan import (
    WHY_CHEAP,
    WHY_FILL,
    WHY_FULL,
    WHY_LOW,
    WHY_NEED,
    Hour,
    WeekCar,
    leaving,
    plan_week,
    replay,
    stay_end,
    stays,
    stretches,
    summary,
)

# Tuesday evening, 20:00.
START = datetime(2026, 11, 17, 20)


def price(moment: datetime) -> float:
    """Dear from 17 to 21, cheap at noon (cheapest at the weekend), a bit dear in the morning."""
    hour = moment.hour
    if 17 <= hour < 21:
        return 2.1
    if 10 <= hour < 15:
        return 0.72 if moment.weekday() >= 5 else 1.0
    if hour < 6:
        return 1.05
    return 1.4


def week(known: int = 28, prices=price) -> tuple[list[Hour], list[int]]:
    hours, day_of = [], []
    for index in range(168):
        moment = START + timedelta(hours=index)
        guess = index >= known
        hours.append(Hour(moment, prices(moment), "forecast" if guess else "known", 0.2 if guess else 0.0))
        day_of.append((moment.date() - START.date()).days)
    return hours, day_of


def at_work(moment: datetime) -> bool:
    """Home except 7 to 15 on Tuesday, Wednesday and Thursday."""
    return not (moment.weekday() in (1, 2, 3) and 7 <= moment.hour < 15)


def school_run(moment: datetime) -> bool:
    """Home except 7-8 and 14-15 on weekdays."""
    return not (moment.weekday() < 5 and (moment.hour == 7 or moment.hour == 14))


def car(name: str, hours: list[Hour], home, soc: float = 0.5, **kw) -> WeekCar:
    capacity = kw.pop("capacity", 60.0)
    return WeekCar(
        vehicle_id=name,
        capacity=capacity,
        soc=soc * capacity,
        power=kw.pop("power", 10.0),
        minimum=kw.pop("minimum", 0.2 * capacity),
        preferred=[kw.pop("preferred", 0.8) * capacity] * len(hours),
        hard=kw.pop("hard", [20.0] * 8),
        typical=kw.pop("typical", [8.0] * 8),
        reserve=kw.pop("reserve", 0.1 * capacity),
        home=[home(hour.start) for hour in hours],
        **kw,
    )


def enough(plan, cars: list[WeekCar]) -> None:
    """Before every departure each car has its hard day, the reserve and its minimum."""
    for one in cars:
        result = plan[one.vehicle_id]
        assert not result.short
        for hour, _day, need in result.leaves:
            before = result.soc_typical[hour - 1] if hour else one.soc
            assert before >= max(one.minimum, need + one.reserve) - 0.01


def test_one_car_charges_at_the_cheapest_hours_at_home() -> None:
    hours, day_of = week()
    tesla = car("tesla", hours, at_work, soc=0.4)
    plan = plan_week([tesla], hours, day_of)
    enough(plan, [tesla])
    charged = [h for h, kwh in enumerate(plan["tesla"].charge) if kwh > 0]
    assert charged
    # Never in the dear evening hours, never away, never over the preferred level.
    assert all(not 17 <= hours[h].start.hour < 21 for h in charged)
    assert all(tesla.home[h] for h in charged)
    assert max(plan["tesla"].soc_typical) <= 0.8 * 60 + 0.01
    # The weekend's cheap noons are used: the week's cheapest hours at home.
    assert any(hours[h].start.weekday() >= 5 and 10 <= hours[h].start.hour < 15 for h in charged)


def test_a_car_home_by_day_charges_at_noon_not_at_night() -> None:
    hours, day_of = week()
    mercedes = car("mercedes", hours, school_run, soc=0.3, hard=[15.0] * 8, typical=[5.0] * 8)
    plan = plan_week([mercedes], hours, day_of)
    enough(plan, [mercedes])
    # Most of it at noon; only what tomorrow morning needs comes before.
    charge = plan["mercedes"].charge
    noon = sum(kwh for h, kwh in enumerate(charge) if 10 <= hours[h].start.hour < 15)
    assert noon > sum(charge) / 2


def test_two_cars_at_one_charger_never_share_an_hour() -> None:
    hours, day_of = week()
    tesla = car("tesla", hours, at_work, soc=0.3)
    mercedes = car("mercedes", hours, school_run, soc=0.3, hard=[15.0] * 8)
    plan = plan_week([tesla, mercedes], hours, day_of)
    enough(plan, [tesla, mercedes])
    both = [h for h in range(168) if plan["tesla"].charge[h] > 0 and plan["mercedes"].charge[h] > 0]
    assert both == []
    # Each alone (two chargers) may well take the same cheap hours.
    alone_t = plan_week([tesla], hours, day_of)["tesla"]
    alone_m = plan_week([mercedes], hours, day_of)["mercedes"]
    assert any(alone_t.charge[h] > 0 and alone_m.charge[h] > 0 for h in range(168))


def test_a_full_charge_before_a_departure_in_the_cheapest_stay() -> None:
    hours, day_of = week()
    mercedes = car("mercedes", hours, school_run, soc=0.85, full_level=60.0, full_due=0, typical=[2.0] * 8)
    plan = plan_week([mercedes], hours, day_of)["mercedes"]
    assert plan.full_at is not None
    assert plan.soc_typical[plan.full_at - 1] >= 60 - 0.01
    assert WHY_FULL in plan.why
    # Not due this week: none.
    later = car("mercedes", hours, school_run, soc=0.85, full_level=60.0, full_due=None)
    assert plan_week([later], hours, day_of)["mercedes"].full_at is None
    # Due later than any departure: none either.
    late = car("mercedes", hours, school_run, soc=0.85, full_level=60.0, full_due=500)
    assert plan_week([late], hours, day_of)["mercedes"].full_at is None


def test_low_prices_charge_to_their_own_level() -> None:
    hours, day_of = week(known=168, prices=lambda m: 0.1 if m.hour == 3 else 2.0)
    tesla = car(
        "tesla", hours, lambda m: True, soc=0.5, low_price=0.2, low_level=60.0, hard=[0.0] * 8, typical=[0.0] * 8
    )
    plan = plan_week([tesla], hours, day_of)["tesla"]
    assert WHY_LOW in plan.why
    assert max(plan.soc_typical) == 60.0
    # Forecast prices are not trusted for it.
    hours, day_of = week(known=0, prices=lambda m: 0.1 if m.hour == 3 else 2.0)
    tesla = car(
        "tesla", hours, lambda m: True, soc=0.5, low_price=0.2, low_level=60.0, hard=[0.0] * 8, typical=[0.0] * 8
    )
    assert WHY_LOW not in plan_week([tesla], hours, day_of)["tesla"].why


def test_fill_up_tops_every_stay_to_the_preferred_level() -> None:
    hours, day_of = week()
    tesla = car("tesla", hours, at_work, soc=0.5, fill=True)
    plan = plan_week([tesla], hours, day_of)["tesla"]
    assert WHY_FILL in plan.why
    for hour, _day, _need in plan.leaves:
        if hour > 1 and tesla.home[hour - 1]:
            assert plan.soc_typical[hour - 1] >= 0.8 * 60 - 0.01
    # "Every night" fills every car's stays the same way.
    other = car("tesla", hours, at_work, soc=0.5)
    assert WHY_FILL in plan_week([other], hours, day_of, always=True)["tesla"].why


def test_always_cheapest_adds_only_a_charge_worth_starting() -> None:
    hours, day_of = week()
    # Nearly at the preferred level and hardly driving: the cheap hours would add too little to bother.
    calm = car("calm", hours, lambda m: True, soc=0.79, hard=[0.5] * 8, typical=[0.1] * 8)
    plan = plan_week([calm], hours, day_of)["calm"]
    assert sum(plan.charge) == 0
    # Far under it: the cheapest quarter of the hours at home fill it up.
    low = car("low", hours, lambda m: True, soc=0.3, hard=[0.5] * 8, typical=[0.1] * 8)
    plan = plan_week([low], hours, day_of)["low"]
    assert WHY_CHEAP in plan.why
    assert max(plan.soc_typical) <= 0.8 * 60 + 0.01
    # Too few hours at home to tell cheap from dear: nothing extra.
    rare = car("rare", hours, lambda m: m.hour == 3 and m.weekday() == 4, soc=0.3, hard=[0.0] * 8, typical=[0.0] * 8)
    assert sum(plan_week([rare], hours, day_of)["rare"].charge) == 0


def test_a_day_that_cannot_be_met_is_told() -> None:
    hours, day_of = week()
    # Home only for an hour before it leaves, with a long day ahead.
    short = car("short", hours, lambda m: m.weekday() != 2, soc=0.1, hard=[0.0, 0.0, 55.0] + [0.0] * 5, power=3.0)
    plan = plan_week([short], hours, day_of)["short"]
    assert plan.short


def test_a_guess_costs_a_bit_more_than_it_says() -> None:
    now = Hour(START, 1.0, "known")
    guess = Hour(START, 1.0, "forecast", 0.2)
    nothing = Hour(START, None, "none", 0.45)
    assert now.cost == 1.0 and guess.cost == 1.1 and nothing.cost > 1.0


def test_departures_and_stays() -> None:
    hours, day_of = week()
    weekend_home = car("x", hours, at_work)
    leaves = leaving(weekend_home, hours, day_of)
    # Wednesday and Thursday it leaves at 7; the days it is home it takes its driving at the end of the day.
    assert [hours[h].start.strftime("%a %H") for h, _d, _n in leaves[:2]] == ["Wed 07", "Thu 07"]
    assert all(day > 0 for _h, day, _n in leaves)
    assert stays([True, True, False, True]) == [[0, 1], [3]]
    assert stay_end([True, True, False, True]) == 2
    assert stay_end([True, True, True]) is None


def test_summary_for_the_screens() -> None:
    hours, day_of = week()
    tesla = car("tesla", hours, at_work, soc=0.3)
    result = plan_week([tesla], hours, day_of)["tesla"]
    brief = summary(result, tesla, hours)
    assert brief["charges"] and brief["charges"][0]["why"] == WHY_NEED
    first = brief["charges"][0]
    assert first["kwh"] > 0 and first["price"] is not None and first["level"] is not None
    assert len(brief["kwh"]) == len(brief["hard"]) == len(brief["typical"]) == len(brief["home"]) == 168
    assert brief["cost"] == round(sum(c["cost"] for c in brief["charges"]), 2)
    assert any(c["guess"] for c in brief["charges"]) or all(not c["guess"] for c in brief["charges"])
    # A car with no capacity known shows no levels.
    empty = car("none", hours, at_work, capacity=0.0)
    assert summary(plan_week([empty], hours, day_of)["none"], empty, hours)["hard"] == []


def test_replayed_over_days_gone_by() -> None:
    first = datetime(2026, 9, 1, 12)
    prices = {}
    for day in range(40):
        moment = first.date() + timedelta(days=day)
        prices[moment.isoformat()] = [price(datetime(moment.year, moment.month, moment.day, h)) for h in range(24)]
    home = [[not (wd < 5 and 7 <= h < 16) for h in range(24)] for wd in range(7)]
    cars = [
        {
            "id": "a",
            "capacity": 60.0,
            "power": 10.0,
            "minimum": 6.0,
            "target": 48.0,
            "used": {(first.date() + timedelta(days=d)).isoformat(): 8.0 + (d % 3) * 4 for d in range(40)},
            "hard": [16.0] * 7,
            "typical": [10.0] * 7,
            "home": home,
        },
        {
            "id": "b",
            "capacity": 60.0,
            "power": 10.0,
            "minimum": 6.0,
            "target": 48.0,
            # One day longer than any battery: no failing of the plan.
            "used": {(first.date() + timedelta(days=5)).isoformat(): 90.0},
            "hard": [2.0] * 7,
            "typical": [1.0] * 7,
            "home": [[True] * 24 for _ in range(7)],
        },
    ]
    result = replay(cars, prices, first, 28, {"level": 0.9, "reserve": 0.1, "rest": 0.5, "every": False})
    assert result["days"] == 28 and result["per_week"] > 0
    assert result["per"]["a"] > 0 and result["short"] == 0
    assert 0 < result["morning"] <= 100
    every = replay(cars, prices, first, 14, {"level": 0.9, "reserve": 0.1, "rest": 0.9, "every": True})
    assert every["per_week"] >= result["per_week"] - 0.01
    # Home an hour a night at a slow charger, and long days: it runs short.
    away = [{**cars[0], "home": [[h == 1 for h in range(24)] for _ in range(7)], "target": 30.0, "power": 1.0}]
    assert replay(away, prices, first, 7, {"level": 0.9, "reserve": 0.1, "rest": 0.5})["short"] > 0
    # No prices at all: still planned, by the hours alone.
    assert replay(cars[:1], {}, first, 3, {"level": 0.9, "reserve": 0.1, "rest": 0.5})["days"] == 3


def test_the_cable_is_not_moved_at_night() -> None:
    hours, day_of = week()
    window = stretches(hours, (21, 7))
    # Both low, both home only at night: each night is one car's.
    nights = lambda m: m.hour >= 21 or m.hour < 7  # noqa: E731
    a = car("a", hours, nights, soc=0.3, hard=[15.0] * 8, typical=[10.0] * 8)
    b = car("b", hours, nights, soc=0.3, hard=[15.0] * 8, typical=[10.0] * 8)
    plan = plan_week([a, b], hours, day_of, window=window)
    for key in {k for k in window if k is not None}:
        span = [h for h, k in enumerate(window) if k == key]
        who = {vid for vid in ("a", "b") for h in span if plan[vid].charge[h] > 0}
        assert len(who) <= 1, f"two cars in one night: {who}"
    # Without the rule a night may well be shared.
    free = plan_week([a, b], hours, day_of)
    assert any(
        {vid for vid in ("a", "b") for h in [h for h, k in enumerate(window) if k == key] if free[vid].charge[h] > 0}
        == {"a", "b"}
        for key in {k for k in window if k is not None}
    )
    # The car plugged in now keeps tonight; the other waits for its own night.
    held = plan_week([a, b], hours, day_of, window=window, holder="b")
    tonight = [h for h, k in enumerate(window) if k == window[0]]
    assert sum(held["a"].charge[h] for h in tonight) == 0
    # A window within the day, and none at all.
    day = stretches(hours, (1, 5))
    assert day[hours.index(next(h for h in hours if h.start.hour == 3))] is not None
    assert day[0] is None and stretches(hours, None) is None


def test_a_night_the_household_gave_a_car() -> None:
    """PLANREGLER.md, rule 7: "Behold" in Insight's question gives that car tonight's night, nothing else (2.5.0b83)."""
    hours, day_of = week()
    window = stretches(hours, (21, 7))
    nights = lambda m: m.hour >= 21 or m.hour < 7  # noqa: E731
    a = car("a", hours, nights, soc=0.2, hard=[15.0] * 8, typical=[10.0] * 8)
    b = car("b", hours, nights, soc=0.6, hard=[15.0] * 8, typical=[10.0] * 8)
    first = next(k for k in window if k is not None)
    tonight = [h for h, k in enumerate(window) if k == first]
    kept = plan_week([a, b], hours, day_of, window=window, owners={first: "b"})
    assert sum(kept["a"].charge[h] for h in tonight) == 0
    assert all(kept["a"].taken[h] for h in tonight)
    # Another night is not given away, and a car not in the plan is no owner.
    assert plan_week([a, b], hours, day_of, window=window, owners={first: "x"}) == plan_week(
        [a, b], hours, day_of, window=window
    )


def test_the_price_ceiling_except_for_the_least() -> None:
    hours, day_of = week(known=168, prices=lambda m: 3.0 if m.hour < 12 else 1.0)
    # Home only in the dear mornings: under the ceiling it charges nothing, over it only up to its minimum.
    car_ = car(
        "c", hours, lambda m: m.hour < 7, soc=0.1, minimum=12.0, hard=[20.0] * 8, typical=[10.0] * 8, ceiling=2.0
    )
    plan = plan_week([car_], hours, day_of)["c"]
    first = plan.leaves[0][0]
    assert abs(plan.soc_typical[first - 1] - 12.0) < 0.05
    assert plan.short
    # Home at the cheap noons too: the ceiling is kept.
    both = car("d", hours, lambda m: True, soc=0.1, minimum=6.0, hard=[20.0] * 8, typical=[10.0] * 8, ceiling=2.0)
    plan = plan_week([both], hours, day_of)["d"]
    assert all(hours[h].price <= 2.0 for h, kwh in enumerate(plan.charge) if kwh > 0)


def test_not_before_the_earliest_start() -> None:
    hours, day_of = week()
    blocked = [not (h.start.hour >= 22 or h.start.hour < 6) for h in hours]
    tesla = car("t", hours, at_work, soc=0.2, blocked=blocked)
    plan = plan_week([tesla], hours, day_of)["t"]
    assert any(kwh > 0 for kwh in plan.charge)
    assert all(not blocked[h] for h, kwh in enumerate(plan.charge) if kwh > 0)


def test_a_fast_days_target_is_a_requirement() -> None:
    """PLANREGLER.md, rule 4: a Fast day's own target is met before the week's needs, whatever the price (2.5.0b82).

    Tonight's case: 19 % now, Wednesday Fast at 100 %. Before, the week plan only filled up to it in free hours and
    planned 37 %; the car's own planner then aimed at 100 % in another night.
    """
    hours, day_of = week()
    nights = lambda m: m.hour >= 21 or m.hour < 7  # noqa: E731
    plain = car("a", hours, nights, soc=0.19, preferred=0.5, hard=[8.0] * 8, typical=[6.0] * 8)
    wednesday = next(d for d in range(8) if (START + timedelta(days=d)).weekday() == 2)
    required = [0.0] * 8
    required[wednesday] = 1.0 * plain.capacity
    fast = car("a", hours, nights, soc=0.19, preferred=0.5, hard=[8.0] * 8, typical=[6.0] * 8, required=required)
    before = plan_week([plain], hours, day_of)["a"]
    after = plan_week([fast], hours, day_of)["a"]
    leave = next(hour for hour, day, _need in after.leaves if day == wednesday)
    assert before.soc_typical[leave - 1] < 0.9 * plain.capacity
    assert after.soc_typical[leave - 1] >= plain.capacity - 0.05
    assert not after.short
    # Over the price ceiling too, like the minimum.
    capped = car(
        "a", hours, nights, soc=0.19, preferred=0.5, hard=[8.0] * 8, typical=[6.0] * 8, required=required, ceiling=0.1
    )
    assert plan_week([capped], hours, day_of)["a"].soc_typical[leave - 1] >= plain.capacity - 0.05
    # It cannot be had in a night the other car holds: told, not pretended.
    other = car("b", hours, nights, soc=0.3)
    held = plan_week([fast, other], hours, day_of, window=stretches(hours, (20, 7)), holder="b")
    assert all(not held["a"].charge[h] for h in range(len(hours)) if held["a"].taken[h])
    assert any(held["a"].taken)


def test_the_hours_that_are_another_cars() -> None:
    """Rule 2: the hours the other car charges in, or whose night it has, are told for each car."""
    hours, day_of = week()
    # The night starts at 20, as it is now: the car plugged in has it.
    window = stretches(hours, (20, 7))
    assert window is not None and window[0] is not None
    nights = lambda m: m.hour >= 20 or m.hour < 7  # noqa: E731
    a = car("a", hours, nights, soc=0.3, hard=[15.0] * 8, typical=[10.0] * 8)
    b = car("b", hours, nights, soc=0.3, hard=[15.0] * 8, typical=[10.0] * 8)
    plan = plan_week([a, b], hours, day_of, window=window, holder="b")
    tonight = [h for h, k in enumerate(window) if k == window[0]]
    assert all(plan["a"].taken[h] for h in tonight)
    assert not any(plan["b"].taken[h] for h in tonight)
    for vid, other in (("a", "b"), ("b", "a")):
        for h in range(len(hours)):
            if plan[other].charge[h] > 0:
                assert plan[vid].taken[h]
    # One car alone: nothing is another's.
    alone = plan_week([a], hours, day_of, window=window)
    assert not any(alone["a"].taken)


def test_only_known_departures_and_a_car_home_now_stays() -> None:
    """PLANREGLER.md, rule 10 (2.5.0b91): an hour the car is only sometimes out in is no departure."""
    hours, day_of = week()
    # Home now, the hours ahead not sure either way, and known to leave at 07 on Wednesday (its ready-by time).
    gone = [False] * len(hours)
    gone[11] = True
    lone = car("lone", hours, lambda m: True, soc=0.5, gone=gone, hard=[0.0, 20.0] + [0.0] * 6)
    leaves = leaving(lone, hours, day_of)
    assert leaves[0][0] == 11, "the ready-by time is the first departure, not the hour after now"
    # Without known departures the plan is as before: the first hour it is not home.
    assert leaving(car("old", hours, lambda m: m.hour != 21), hours, day_of)[0][0] == 1


def test_fast_is_a_ceiling_as_well_as_a_requirement_and_the_cars_own_limit_too() -> None:
    """PLANREGLER.md, rule 11 (2.5.0b91): a tester's car got 87.7 % for a Fast 80 % and a car that stops at 80 %."""
    hours, day_of = week()
    ready = [False] * len(hours)
    ready[11] = True  # Wednesday 07
    gone = list(ready)
    elroq = car(
        "elroq",
        hours,
        lambda m: True,
        soc=0.54,
        capacity=82.0,
        gone=gone,
        ready=ready,
        required=[0.0, 0.8 * 82.0] + [0.0] * 6,
        hard=[0.0, 63.7] + [0.0] * 6,
        reserve=8.2,
    )
    before = plan_week([elroq], hours, day_of)["elroq"].soc_typical[10]
    assert abs(before - 0.8 * 82.0) < 0.05, "Fast 80 % is what it gets, not the hard day and the reserve"
    # The car's own limit is a ceiling on any day.
    limited = car(
        "limited", hours, lambda m: True, soc=0.5, gone=gone, ready=ready, top=0.7 * 60, hard=[0.0, 50.0] + [0.0] * 6
    )
    week_ = plan_week([limited], hours, day_of)["limited"]
    assert max(week_.soc_typical) <= 0.7 * 60 + 0.05
    # Fast at the ready-by time only: another departure the same day is not held to it.
    other = list(gone)
    other[11], other[15] = False, True  # Wednesday 11, not a ready-by time
    later = car(
        "later",
        hours,
        lambda m: True,
        soc=0.3,
        gone=other,
        ready=ready,
        required=[0.0, 0.8 * 60] + [0.0] * 6,
        hard=[0.0, 5.0] + [0.0] * 6,
        reserve=0.0,
        minimum=0.0,
    )
    assert plan_week([later], hours, day_of)["later"].soc_typical[14] < 0.8 * 60 - 1


def test_the_cars_own_speed_and_buffer() -> None:
    """PLANREGLER.md, rule 11 (2.5.0b91): an hour gives what the car takes, and the buffer's part is not used."""
    hours, day_of = week()
    gone = [False] * len(hours)
    gone[11] = True
    part = [1.0] * len(hours)
    part[10] = 0.0  # a 60 min buffer before 07
    slow = car(
        "slow",
        hours,
        lambda m: True,
        soc=0.2,
        gone=gone,
        ready=list(gone),
        rate=lambda level: 7.5,
        part=part,
        hard=[0.0, 40.0] + [0.0] * 6,
        reserve=0.0,
    )
    result = plan_week([slow], hours, day_of)["slow"]
    assert max(result.charge) <= 7.5 + 1e-6
    assert result.charge[10] == 0


def test_until_its_days_are_known_only_the_minimum_and_fast_are_required() -> None:
    """PLANREGLER.md, rule 12 (2.5.0b91): 19 days of one long trip are no hard day to plan for."""
    hours, day_of = week()
    gone = [False] * len(hours)
    gone[11] = True
    green = car(
        "green", hours, lambda m: True, soc=0.3, gone=gone, ready=list(gone), ripe=False, hard=[0.0, 50.0] + [0.0] * 6
    )
    result = plan_week([green], hours, day_of)["green"]
    assert WHY_NEED not in result.why[:11], "nothing above the minimum is required"


def test_a_trip_later_today_takes_a_typical_day() -> None:
    """A trip this afternoon, not at a ready-by time, does not take the whole hard day (2.5.0b91)."""
    start = START.replace(hour=9)
    hours = [Hour(start + timedelta(hours=h), 2.8 if h < 6 else 1.0) for h in range(48)]
    day_of = [((start + timedelta(hours=h)).date() - start.date()).days for h in range(48)]
    gone = [False] * 48
    gone[5] = True  # 14:00 today, learned
    tesla = car(
        "tesla",
        hours,
        lambda m: True,
        soc=0.2,
        gone=gone,
        ready=[False] * 48,
        minimum=0.2 * 60,
        hard=[15.0, 0.0],
        typical=[5.0, 0.0],
        reserve=6.5,
    )
    before = plan_week([tesla], hours, day_of)["tesla"].soc_typical[4]
    assert before <= 0.2 * 60 + 5.0 + 6.5 + 0.05


def test_the_night_goes_to_the_car_that_lacks_the_most() -> None:
    """PLANREGLER.md, rule 2 (2.5.0b91): not to the car that happens to leave first."""
    hours, day_of = week()
    window = stretches(hours, (20, 7))
    first = [False] * len(hours)
    first[10] = True  # 06 Wednesday: leaves first, lacks little
    later = [False] * len(hours)
    later[11] = True  # 07 Wednesday: leaves later, lacks a lot
    mercedes = car(
        "mercedes",
        hours,
        lambda m: True,
        soc=0.25,
        gone=first,
        ready=list(first),
        hard=[0.0, 2.0] + [0.0] * 6,
        reserve=0.0,
        minimum=0.3 * 60,
    )
    tesla = car(
        "tesla",
        hours,
        lambda m: True,
        soc=0.24,
        gone=later,
        ready=list(later),
        required=[0.0, 60.0] + [0.0] * 6,
        hard=[0.0, 15.0] + [0.0] * 6,
        reserve=0.0,
    )
    plan = plan_week([mercedes, tesla], hours, day_of, window=window)
    night = [h for h in range(len(hours)) if window[h] == window[5]]
    assert sum(plan["tesla"].charge[h] for h in night) > 30
    assert sum(plan["mercedes"].charge[h] for h in night) == 0


def test_the_car_in_the_charger_keeps_it_until_the_plug_is_moved() -> None:
    """PLANREGLER.md, rule 2 (2.5.0b101). 27/11: the Mercedes was plugged in under its minimum from 08:23 to 13:44
    and never charged: each hour was given to the Tesla, which had no cable in it and "left in the next hour"."""
    hours, day_of = week()

    def leaves(at: int) -> list[bool]:
        gone = [False] * len(hours)
        gone[at] = True
        return gone

    def both(**cable) -> dict:
        mercedes = car("mercedes", hours, lambda m: True, soc=0.13, gone=leaves(5), ready=[False] * len(hours))
        tesla = car("tesla", hours, lambda m: True, soc=0.148, gone=leaves(1), ready=[False] * len(hours))
        if cable:
            mercedes, tesla = replace(mercedes, plugged=True), replace(tesla, plugged=False)
        return plan_week([tesla, mercedes], hours, day_of, **({"holder": "mercedes", "keep": True} if cable else {}))

    # As it was: the hour that is now goes to the Tesla, which leaves first.
    before = both()
    assert before["tesla"].charge[0] > 0
    # With the cable known: nothing for the Tesla now, and the Mercedes has its minimum before it leaves.
    after = both(cable=True)
    assert after["tesla"].charge[0] == 0
    assert sum(after["mercedes"].charge[:5]) >= (0.2 - 0.13) * 60 - 1e-6
    assert all(not (after["tesla"].charge[h] > 0 and after["mercedes"].charge[h] > 0) for h in range(len(hours)))
    # "Lad ved lavt batteri" is the household's own choice (rule 14): with it the car in the charger charges at once,
    # and a car without a cable still does not.
    low = plan_week(
        [
            replace(car("tesla", hours, lambda m: True, soc=0.148, urgent=0.2 * 60), plugged=False),
            replace(car("mercedes", hours, lambda m: True, soc=0.13, urgent=0.2 * 60), plugged=True),
        ],
        hours,
        day_of,
        holder="mercedes",
        keep=True,
    )
    assert low["mercedes"].charge[0] > 0
    assert low["tesla"].charge[0] == 0


def test_the_car_in_the_charger_has_the_night_it_charges_in() -> None:
    """PLANREGLER.md, rule 2 (2.5.0b103). 27/11 at 18.50: the Mercedes sat in the charger at 5 %, to leave
    at 10 the next morning. The night was given to the Tesla, which lacked more, had no cable in it and was planned
    at noon; the Mercedes was left with 7 to 8, dearer than the night nobody charged in."""
    hours, day_of = week()
    window = stretches(hours, (22, 7))
    assert window is not None and window[0] is None  # the night has not begun
    quiet = [False] * len(hours)

    def leaves(at: int) -> list[bool]:
        gone = [False] * len(hours)
        gone[at] = True
        return gone

    mercedes = replace(
        car("mercedes", hours, lambda m: True, soc=0.05, capacity=66.5, hard=[4.0] * 8, typical=[3.4] * 8,
            gone=leaves(14), ready=quiet),
        plugged=True,
    )  # fmt: skip
    tesla = replace(car("tesla", hours, lambda m: True, soc=0.1, gone=leaves(28), ready=quiet), plugged=False)
    night = [hour for hour, key in enumerate(window) if key == window[2]]
    lacks = (0.2 - 0.05) * 66.5

    # As it was: the night is the Tesla's by need, and neither car charges in it.
    before = plan_week([tesla, mercedes], hours, day_of, window=window, holder="mercedes")
    assert sum(before["mercedes"].charge[hour] + before["tesla"].charge[hour] for hour in night) == 0
    assert sum(before["mercedes"].charge[:14]) >= lacks - 1e-6
    # The car in the charger keeps it: the night it charges in is its own, at the night's price.
    after = plan_week([tesla, mercedes], hours, day_of, window=window, holder="mercedes", keep=True)
    assert sum(after["mercedes"].charge[hour] for hour in night) >= lacks - 1e-6
    assert {hours[hour].price for hour in range(14) if after["mercedes"].charge[hour] > 0} == {1.05}
    assert sum(after["tesla"].charge[hour] for hour in night) == 0
    # A night the household gave the other car stays that car's (rule 2).
    given = plan_week(
        [tesla, mercedes], hours, day_of, window=window, holder="mercedes", keep=True, owners={window[2]: "tesla"}
    )
    assert sum(given["mercedes"].charge[hour] for hour in night) == 0
    # Nobody in the charger: the night still goes to the car that lacks the most, but only if it charges in it.
    # The Tesla is planned at noon, so the night is free, and the Mercedes is planned in it.
    loose = [replace(tesla, plugged=None), replace(mercedes, plugged=None)]
    as_was = plan_week(loose, hours, day_of, window=window)
    assert sum(as_was["mercedes"].charge[hour] for hour in night) == 0
    nobody = plan_week(loose, hours, day_of, window=window, keep=True)
    assert sum(nobody["mercedes"].charge[hour] for hour in night) >= lacks - 1e-6
    assert all(not (nobody["tesla"].charge[h] > 0 and nobody["mercedes"].charge[h] > 0) for h in range(len(hours)))
    # What the screens get of a departure: the level the car has when it leaves, not the level after the last charge.
    shown = summary(after["mercedes"], mercedes, hours)["leaves"][0]
    assert shown["hour"] == 14 and shown["level"] == round(after["mercedes"].soc_typical[13] / 66.5 * 100, 1)
    # A day it is home all day takes its driving at the day's end: told to the screens as not a departure (2.5.0b104).
    assert shown["end_of_day"] is False
    home_all_day = summary(after["tesla"], tesla, hours)["leaves"]
    assert any(leave["end_of_day"] for leave in home_all_day)


def test_a_night_another_car_requires_is_not_kept_for_a_wish() -> None:
    """PLANREGLER.md, rule 2 (the user, 1/12; 2.5.1b3). The Mercedes was plugged in at 16.03 at 20 % for 30 % and
    kept the night for its cheapest 45 minutes; the Tesla, which must have 100 % at 07.00 (Fast), got 17-20 and left
    with 63 %. The car in the charger keeps only a night the other car does not require: else it charges before the
    night, and the night is the other car's."""
    hours, day_of = week()
    window = stretches(hours, (22, 7))
    assert window is not None and window[0] is None  # Tuesday 20.00: the night has not begun
    night = [hour for hour, key in enumerate(window) if key == window[2]]

    def leaves(at: int) -> list[bool]:
        gone = [False] * len(hours)
        gone[at] = True
        return gone

    # Wednesday 07.00 is hour 11.
    mercedes = replace(
        car("mercedes", hours, lambda m: True, soc=0.1, capacity=66.5, hard=[4.0] * 8, typical=[3.4] * 8,
            gone=leaves(11), ready=leaves(11)),
        plugged=True,
    )  # fmt: skip
    tesla = replace(
        car("tesla", hours, lambda m: True, soc=0.2, gone=leaves(11), ready=leaves(11),
            required=[0.0, 60.0] + [0.0] * 6),
        plugged=False,
    )  # fmt: skip
    plan = plan_week([tesla, mercedes], hours, day_of, window=window, holder="mercedes", keep=True)
    # The Tesla has the night and its 100 % at 07.00.
    assert 11 not in plan["tesla"].short
    assert plan["tesla"].soc_typical[10] >= 60.0 - 0.05
    # The Mercedes charges what it needs before the night, and nothing in it.
    assert sum(plan["mercedes"].charge[hour] for hour in night) == 0
    assert sum(plan["mercedes"].charge[:2]) > 0
    assert not plan["mercedes"].short
    # Never both at once.
    assert all(not (plan["tesla"].charge[h] > 0 and plan["mercedes"].charge[h] > 0) for h in range(len(hours)))

    # The car in the charger needs the night itself: it keeps it (rule 2 as before).
    low = replace(mercedes, soc=0.0, minimum=0.6 * 66.5)
    kept = plan_week([tesla, low], hours, day_of, window=window, holder="mercedes", keep=True)
    assert sum(kept["mercedes"].charge[hour] for hour in night) > 0
    # The Tesla has what it needs: the car in the charger keeps the night, at the night's price.
    calm = replace(tesla, required=None, soc=0.8 * 60)
    wish = plan_week([calm, mercedes], hours, day_of, window=window, holder="mercedes", keep=True)
    assert sum(wish["mercedes"].charge[hour] for hour in night) > 0
    assert sum(wish["mercedes"].charge[:2]) == 0


def test_a_period_under_way_is_charged_to_its_end() -> None:
    """PLANREGLER.md, rule 15 (2.5.0b98): a new plan does not stop the charge that runs; it is for what comes after."""
    hours, day_of = week()
    gone = [False] * len(hours)
    gone[11] = True
    kw = {"soc": 0.3, "gone": gone, "ready": list(gone), "ceiling": 1.0}
    # Tuesday 20:00 is dear and over the ceiling: nothing is planned there by itself.
    assert plan_week([car("one", hours, lambda m: True, **kw)], hours, day_of)["one"].charge[0] == 0
    # It charges now, with 6 kWh left of this hour and 4 of the next: they stay, whatever the new plan would choose.
    held = plan_week([car("one", hours, lambda m: True, held=[6.0, 4.0], **kw)], hours, day_of)["one"]
    assert abs(held.charge[0] - 6.0) < 1e-6 and abs(held.charge[1] - 4.0) < 1e-6
    # Never over the car's own limit, and not in an hour it is away.
    full = plan_week([car("one", hours, lambda m: True, held=[60.0], top=0.35 * 60, **kw)], hours, day_of)["one"]
    assert full.charge[0] <= 0.05 * 60 + 1e-6
    away = plan_week([car("one", hours, lambda m: m.hour != 20, held=[6.0], **kw)], hours, day_of)["one"]
    assert away.charge[0] == 0


def test_lad_straks_charges_from_now_whatever_the_price() -> None:
    """PLANREGLER.md, rule 14 (2.5.0b92): under "Lad ved lavt batteri" it charges at once, inside the week plan."""
    hours, day_of = week()
    gone = [False] * len(hours)
    gone[11] = True
    low = car("low", hours, lambda m: True, soc=0.05, gone=gone, ready=list(gone), urgent=0.2 * 60, ceiling=1.0)
    result = plan_week([low], hours, day_of)["low"]
    # Tuesday 20:00 costs 2.10 and is over its ceiling; it charges then all the same, from the first hour.
    assert result.charge[0] > 0 and result.soc_typical[0] >= 0.05 * 60 + result.charge[0] - 1e-6
    assert min(result.soc_typical[1:11]) >= 0.2 * 60 - 0.01


def test_a_trip_later_the_same_day_is_a_departure_with_its_own_target() -> None:
    """PLANREGLER.md, rules 1, 4 and 11 (2.5.0b105): a requirement is its departure's, not its day's.

    Wednesday: ready by 07 and a trip at 18 with 90 %. Before, the trip was no departure (one a day), and its 90 % was
    asked of the morning, whatever the price, held to the car's own 80 %; at 18 the car had what was left.
    """
    hours, day_of = week()
    cap = 60.0
    ready = [False] * len(hours)
    ready[11] = ready[22] = True  # Wednesday 07 and 18
    gone = [11 <= h < 16 or h == 22 for h in range(len(hours))]
    lift = [h == 22 for h in range(len(hours))]
    old = car(
        "c",
        hours,
        lambda m: True,
        soc=0.5,
        top=0.8 * cap,
        hard=[0.0, 10.0] + [0.0] * 6,
        reserve=0.0,
        gone=gone,
        ready=ready,
        required=[0.0, 0.9 * cap] + [0.0] * 6,
        lift=lift,
    )
    old = replace(old, home=[not g for g in gone])
    before = plan_week([old], hours, day_of)["c"]
    assert 22 not in [hour for hour, _day, _need in before.leaves]
    assert before.soc_typical[21] < 0.9 * cap - 1
    at = [0.0] * len(hours)
    at[22] = 0.9 * cap
    new = replace(old, required_at=at)
    leaves = leaving(new, hours, day_of)
    assert (11, 1, 10.0) in leaves and (22, 1, 0.0) in leaves, "the trip is a departure, the day's driving once"
    after = plan_week([new], hours, day_of)["c"]
    assert after.soc_typical[21] >= 0.9 * cap - 0.05, "the trip's own target at the trip, over the car's limit"
    assert after.soc_typical[10] <= 0.8 * cap + 0.05
    # A Fast time after a learned departure the same day keeps its own target.
    late = [False] * len(hours)
    late[15] = True  # Wednesday 11, its ready-by time; learned out at 07
    learned = [h == 11 or h == 15 for h in range(len(hours))]
    fast = [0.0] * len(hours)
    fast[15] = 0.7 * cap
    kw = {"soc": 0.3, "gone": learned, "ready": late, "hard": [0.0, 5.0] + [0.0] * 6, "reserve": 0.0}
    kw["minimum"] = 0.0
    one_a_day = car("f", hours, lambda m: True, required=[0.0, 0.7 * cap] + [0.0] * 6, **kw)
    assert plan_week([one_a_day], hours, day_of)["f"].soc_typical[14] < 0.7 * cap - 1
    own = car("f", hours, lambda m: True, required_at=fast, **kw)
    assert plan_week([own], hours, day_of)["f"].soc_typical[14] >= 0.7 * cap - 0.05


def test_a_day_without_a_departure_asks_only_the_minimum() -> None:
    """PLANREGLER.md, rule 16 (2.5.0b105): "Ingen afgang" holds the minimum, not the reserve on top."""
    hours, day_of = week()
    kw = {"soc": 0.1, "minimum": 0.15 * 60, "reserve": 0.3 * 60, "hard": [0.0] * 8, "typical": [0.0] * 8}
    gone = [False] * len(hours)
    plain = car("off", hours, lambda m: True, gone=gone, ready=list(gone), **kw)
    before = plan_week([plain], hours, day_of)["off"]
    leave = before.leaves[0][0]
    assert before.soc_typical[leave - 1] >= 0.3 * 60 - 0.05
    off = replace(plain, off_days=[True] * 8)
    after = plan_week([off], hours, day_of)["off"]
    assert abs(after.soc_typical[leave - 1] - 0.15 * 60) < 0.05


def test_low_prices_in_steps_each_hour_to_its_steps_level() -> None:
    """PLANREGLER.md, rule 18 (2.5.0b110): each hour at or under a step may charge up to that step's level.

    The highest level of the steps the hour is at or under, in any order; requirements first; under a Fast target at
    its ready-by time, and under the car's own limit unless EV Planner raises it for the step (as for a trip); only
    published prices, never the forecast (the owner, 28/11). Without steps, as before.
    """

    def prices(moment: datetime) -> float:
        return 0.1 if moment.hour == 3 else 0.6 if moment.hour == 13 else 2.0

    def tesla(hours, **kw) -> WeekCar:
        kw.setdefault("hard", [0.0] * 8)
        kw.setdefault("typical", [0.0] * 8)
        # Filled to no more than it has otherwise: what it gets over that is the low price's.
        return car("tesla", hours, lambda m: True, soc=0.3, preferred=0.3, low_price=0.7, low_level=30.0, **kw)

    hours, day_of = week(known=168, prices=prices)
    # The first step alone: 0.6 and 0.1 are both under 0.7, up to 30 kWh.
    assert max(plan_week([tesla(hours)], hours, day_of)["tesla"].soc_typical) == 30.0
    # A step at 0.1 to 54 kWh: the hours at 0.1 go to 54, the highest of the two.
    steps = [(0.1, 54.0)]
    plan = plan_week([tesla(hours, low_steps=steps)], hours, day_of)["tesla"]
    assert max(plan.soc_typical) == 54.0
    charged = {hours[h].start.hour for h, kwh in enumerate(plan.charge) if kwh > 0 and plan.why[h] == WHY_LOW}
    assert 3 in charged
    # Only the hours at 0.6: they are under the first step only, so 30 kWh, not 54.
    dear, _days = week(known=168, prices=lambda m: 0.6 if m.hour == 13 else 2.0)
    assert max(plan_week([tesla(dear, low_steps=steps)], dear, day_of)["tesla"].soc_typical) == 30.0
    # The steps need not be in order: a step at 2.5 to 18 kWh changes nothing.
    mixed = plan_week([tesla(hours, low_steps=[(2.5, 18.0), (0.1, 54.0)])], hours, day_of)["tesla"]
    assert mixed.charge == plan.charge
    # The car's own limit is the ceiling (rule 11) …
    assert max(plan_week([tesla(hours, low_steps=steps, top=42.0)], hours, day_of)["tesla"].soc_typical) <= 42.05
    # … unless EV Planner raises it for the step: then the step's level, and the rest still under the limit.
    raised = plan_week([tesla(hours, low_steps=steps, top=42.0, low_over_top=True)], hours, day_of)["tesla"]
    assert max(raised.soc_typical) == 54.0
    assert all(raised.why[h] == WHY_LOW for h, kwh in enumerate(raised.charge) if kwh > 0)
    # A Fast target is the ceiling before its ready-by time (Wednesday 07), and a requirement first (rule 4).
    ready = [False] * len(hours)
    ready[11] = True
    fast = tesla(hours, low_steps=steps, gone=list(ready), ready=ready, required=[0.0, 40.0] + [0.0] * 6)
    week_ = plan_week([fast], hours, day_of)["tesla"]
    assert abs(week_.soc_typical[10] - 40.0) < 0.05
    assert max(week_.soc_typical[11:]) == 54.0
    # Also when EV Planner raises the car's limit for the step.
    over = replace(fast, soc=27.0, power=20.0, top=30.0, low_over_top=True)
    assert abs(plan_week([over], hours, day_of)["tesla"].soc_typical[10] - 40.0) < 0.05, "Fast 40, not 47"
    assert plan_week([replace(over, required=None)], hours, day_of)["tesla"].soc_typical[10] > 46.9
    # Requirements first: what a departure needs is a need, and the low price comes on top.
    nights, _days = week(known=168, prices=lambda m: 0.1 if m.hour < 6 else 2.0)
    needy = car("tesla", nights, at_work, soc=0.2, low_price=0.7, low_level=30.0, low_steps=steps)
    result = plan_week([needy], nights, day_of)
    enough(result, [needy])
    assert WHY_NEED in result["tesla"].why
    assert WHY_LOW in result["tesla"].why
    # A forecast price never counts, with one step or several.
    guessed, _days = week(known=0, prices=prices)
    assert WHY_LOW not in plan_week([tesla(guessed, low_steps=steps)], guessed, day_of)["tesla"].why
    assert WHY_LOW not in plan_week([tesla(guessed)], guessed, day_of)["tesla"].why


def test_a_car_without_the_cable_charges_only_in_a_night_it_is_given() -> None:
    """PLANREGLER.md, rule 2 (proposal fix2). Two cars at one charger: the first is in it on Friday at 16.00, the
    second, home without the cable, leaves Saturday at 08.00 for a long trip. It was planned in the evening from 16 to
    21 while the first held the cable (nobody is asked to move it then), so it never looked short, the first kept the
    night for a wish, and the second left at about 30 %. Now it has no cable in the evening: it needs the night, the
    night is given to it (the evening asks about the swap), and the first car has what it needs without it."""
    start = datetime(2026, 11, 20, 16)  # Friday

    def prices(moment: datetime) -> float:
        if 17 <= moment.hour < 21:
            return 2.1
        if moment.hour < 6 or moment.hour >= 21:
            return 0.4 if moment < datetime(2026, 11, 21, 7) else 0.5  # Friday's night is the week's cheapest
        return 1.4

    hours = [Hour(start + timedelta(hours=index), prices(start + timedelta(hours=index))) for index in range(120)]
    day_of = [(hour.start.date() - start.date()).days for hour in hours]
    window = stretches(hours, (21, 7))
    night = [index for index, key in enumerate(window) if key is not None and key == window[5]]
    assert hours[night[0]].start.hour == 21 and hours[night[-1]].start.hour == 6

    def away(day: int, begin: int, end: int):
        return lambda moment: not (moment.weekday() == day and begin <= moment.hour < end)

    first = replace(
        car("first", hours, away(0, 7, 16), soc=0.6, power=11.0, hard=[0.0, 0.0, 0.0, 12.0, 12.0], typical=[0.0] * 5),
        plugged=True,
    )  # fmt: skip
    second = replace(
        car("second", hours, away(5, 8, 20), soc=0.3, power=11.0, hard=[0.0, 40.0, 5.0, 5.0, 5.0],
            typical=[0.0, 34.0, 4.0, 4.0, 4.0]),
        plugged=False,
    )  # fmt: skip
    leave = next(index for index, hour in enumerate(hours) if hour.start == datetime(2026, 11, 21, 8))
    plan = plan_week([first, second], hours, day_of, window=window, holder="first", keep=True, swap=19)
    # No hour for the second car while the first holds the cable before the night.
    assert sum(plan["second"].charge[: night[0]]) == 0
    # The night is the second car's, and it leaves with enough for its trip.
    assert sum(plan["second"].charge[index] for index in night) > 20
    assert sum(plan["first"].charge[index] for index in night) == 0
    assert leave not in plan["second"].short
    assert plan["second"].soc_typical[leave - 1] >= 40.0 + 6.0 - 0.1
    assert not plan["first"].short
    # Never both at once.
    assert all(not (plan["first"].charge[h] > 0 and plan["second"].charge[h] > 0) for h in range(len(hours)))
    # The second car has what it needs without the night: the first keeps it (rule 2 as before).
    calm = replace(second, soc=0.9 * 60)
    kept = plan_week([first, calm], hours, day_of, window=window, holder="first", keep=True, swap=19)
    assert sum(kept["first"].charge[index] for index in night) > 0
    assert sum(kept["second"].charge[index] for index in night) == 0


def test_waiting_for_the_answer_the_car_in_the_charger_keeps_tonight() -> None:
    """PLANREGLER.md, rule 2 (proposal fix2, the owner 29/12). Until the evening question is answered, the car in the
    charger keeps it, tonight too, and the other car gets no hour outside the night while it holds the cable: nothing
    is planned that costs anything if the cable is not moved. Answered "I'll plug it in", tonight is the other car's."""
    start = datetime(2026, 11, 20, 16)  # Friday

    def prices(moment: datetime) -> float:
        if 17 <= moment.hour < 21:
            return 2.1
        if moment.hour < 6 or moment.hour >= 21:
            return 0.4 if moment < datetime(2026, 11, 21, 7) else 0.5  # Friday's night is the week's cheapest
        return 1.4

    hours = [Hour(start + timedelta(hours=index), prices(start + timedelta(hours=index))) for index in range(120)]
    day_of = [(hour.start.date() - start.date()).days for hour in hours]
    window = stretches(hours, (21, 7))
    night = [index for index, key in enumerate(window) if key is not None and key == window[5]]
    assert hours[night[0]].start.hour == 21 and hours[night[-1]].start.hour == 6

    def away(day: int, begin: int, end: int):
        return lambda moment: not (moment.weekday() == day and begin <= moment.hour < end)

    first = replace(
        car("first", hours, away(0, 7, 16), soc=0.6, power=11.0, hard=[0.0, 0.0, 0.0, 12.0, 12.0], typical=[0.0] * 5),
        plugged=True,
    )  # fmt: skip
    second = replace(
        car("second", hours, away(5, 8, 20), soc=0.3, power=11.0, hard=[0.0, 40.0, 5.0, 5.0, 5.0],
            typical=[0.0, 34.0, 4.0, 4.0, 4.0]),
        plugged=False,
    )  # fmt: skip
    leave = next(index for index, hour in enumerate(hours) if hour.start == datetime(2026, 11, 21, 8))
    waiting = plan_week([first, second], hours, day_of, window=window, holder="first", keep=True, swap=19, wait=True)
    assert sum(waiting["first"].charge[index] for index in night) > 0
    assert sum(waiting["second"].charge[index] for index in night) == 0
    assert sum(waiting["second"].charge[: night[0]]) == 0
    assert sum(waiting["first"].charge[: night[0]]) == 0  # no dear evening hours for a hand-over not asked yet
    assert leave in waiting["second"].short  # told, not hidden
    answered = plan_week(
        [first, second],
        hours,
        day_of,
        window=window,
        holder="first",
        keep=True,
        swap=19,
        owners={window[night[0]]: "second"},
    )
    assert sum(answered["second"].charge[index] for index in night) > 20
    assert leave not in answered["second"].short
    assert sum(answered["first"].charge[index] for index in night) == 0


def test_the_nights_in_turn_keep_rule_2s_cases(monkeypatch) -> None:
    """PLANREGLER.md, rule 2 (proposal fix2): with the evening question (``swap``), the nights in turn keep what rule 2
    already says: the car in the charger has the night it charges in (27/11), a night the other car requires is not
    kept for a wish, and the car in the charger that needs the night itself keeps it (1/12)."""
    original = plan_week

    calls = []

    def asked(*args, **kwargs):
        kwargs.setdefault("swap", 19)
        calls.append(kwargs.get("keep"))
        return original(*args, **kwargs)

    monkeypatch.setitem(globals(), "plan_week", asked)
    test_the_car_in_the_charger_has_the_night_it_charges_in()
    test_a_night_another_car_requires_is_not_kept_for_a_wish()
    test_the_car_in_the_charger_keeps_it_until_the_plug_is_moved()
    test_the_cable_is_not_moved_at_night()
    assert True in calls


def _a_week(start: datetime, count: int, price) -> tuple[list[Hour], list[int]]:
    hours = [Hour(start + timedelta(hours=index), price(start + timedelta(hours=index))) for index in range(count)]
    return hours, [(hour.start.date() - start.date()).days for hour in hours]


def test_a_car_home_all_day_keeps_the_cable_past_midnight() -> None:
    """PLANREGLER.md, rule 2 (proposal fix2). Friday 16.00, both cars home all weekend; the first is in the charger and
    keeps the nights. A day a car is home all day counts its driving at the day's end, and that was taken as the car
    leaving: the charger looked free at midnight, and the second car was planned at Sunday's cheap noon while the
    cable was still in the first, hours nobody is asked to move the cable for."""
    start = datetime(2026, 11, 20, 16)  # Friday

    def prices(moment: datetime) -> float:
        if moment.weekday() >= 5 and 10 <= moment.hour < 15:
            return 0.2  # the weekend's noons (solar)
        if 17 <= moment.hour < 21:
            return 2.5
        return 0.9 if moment.hour < 6 or moment.hour >= 21 else 1.5

    hours, day_of = _a_week(start, 120, prices)
    window = stretches(hours, (21, 7))
    work = lambda moment: not (moment.weekday() < 5 and 7 <= moment.hour < 16)  # noqa: E731
    first = replace(
        car("first", hours, work, soc=0.5, power=11.0, hard=[0, 2, 2, 12, 12], typical=[0, 2, 2, 10, 10]), plugged=True
    )
    second = replace(
        car("second", hours, work, soc=0.25, power=11.0, hard=[0, 2, 2, 25, 12], typical=[0, 2, 2, 20, 10]),
        plugged=False,
    )
    nights = sorted({key for key in window if key is not None})[:3]  # Friday, Saturday and Sunday
    plan = plan_week(
        [first, second],
        hours,
        day_of,
        window=window,
        holder="first",
        keep=True,
        swap=20,
        owners=dict.fromkeys(nights, "first"),
    )
    monday = next(index for index, hour in enumerate(hours) if hour.start == datetime(2026, 11, 23, 7))
    assert sum(plan["second"].charge[:monday]) == 0
    assert sum(plan["first"].charge[:monday]) > 0  # the noons are the first car's


def test_the_nights_in_turn_do_not_starve_the_car_without_the_cable() -> None:
    """PLANREGLER.md, rule 2 (proposal fix2). Two commuters home from 21 to 07, 20 kWh a day each; the first is in the
    charger at 50 %, the second at 10 %. In turn (second, first, second) nobody is short. The nights were given one at
    a time with the later ones by need from the levels at the start, and the car in the charger kept a night whenever
    it was short some day later in the week: the first car had all three, and the second left short three days
    running. Now the coming nights are tried together, and the car in the charger keeps a night only when it is short
    without it the next time it leaves."""
    start = datetime(2026, 10, 19, 20)
    hours, day_of = _a_week(start, 168, lambda m: 1.0 if m < start + timedelta(hours=28) else 3.0 + m.hour / 200)
    window = stretches(hours, (21, 7))
    home = lambda moment: moment.hour >= 21 or moment.hour < 7  # noqa: E731
    gone = [not home(hour.start) for hour in hours]
    first = replace(
        car("first", hours, home, soc=0.5, power=10.0, minimum=0.0, preferred=0.8, reserve=6.0, hard=[20.0] * 9,
            typical=[20.0] * 9, top=48.0, gone=gone),
        plugged=True,
    )  # fmt: skip
    second = car("second", hours, home, soc=0.1, power=11.0, capacity=66.5, minimum=0.0, preferred=0.8,
                 reserve=6.65, hard=[20.0] * 9, typical=[20.0] * 9, gone=gone)  # fmt: skip
    plan = plan_week([first, second], hours, day_of, window=window, holder="first", keep=True, swap=20)
    keys = sorted({key for key in window if key is not None})[:3]
    night = {key: [index for index, other in enumerate(window) if other == key] for key in keys}
    owner = {
        key: max(("first", "second"), key=lambda vid, key=key: sum(plan[vid].charge[i] for i in night[key]))
        for key in keys
    }
    assert [owner[key] for key in keys] == ["second", "first", "second"]
    thursday = next(index for index, hour in enumerate(hours) if hour.start == datetime(2026, 10, 22, 7))
    for vid in ("first", "second"):
        assert not [hour for hour in plan[vid].short if hour <= thursday]


def test_a_period_under_way_in_the_charger_is_not_cut_by_the_hand_over() -> None:
    """PLANREGLER.md, rules 2 and 15 (proposal fix2). 17.00: the car in the charger is charging a period to 21. The
    other car needs tonight, which the evening question asks about; the cable was counted as moved from the
    question's hour, and the period under way was cut at it. It is charged to its end: the cable is moved after."""
    start = datetime(2026, 11, 20, 17)  # Friday

    def prices(moment: datetime) -> float:
        return 2.0 if 17 <= moment.hour < 21 else (0.5 if moment.hour < 6 or moment.hour >= 21 else 1.4)

    hours, day_of = _a_week(start, 120, prices)
    window = stretches(hours, (21, 7))
    home = lambda moment: not (moment.weekday() < 5 and 7 <= moment.hour < 16)  # noqa: E731
    first = replace(
        car("first", hours, home, soc=0.3, power=11.0, hard=[0, 10, 10, 10, 10], typical=[0, 8, 8, 8, 8]),
        plugged=True,
        held=[11.0, 11.0, 11.0, 11.0],
    )
    second = replace(
        car("second", hours, home, soc=0.1, power=11.0, hard=[0, 45, 10, 10, 10], typical=[0, 40, 8, 8, 8]),
        plugged=False,
    )
    plan = plan_week([first, second], hours, day_of, window=window, holder="first", keep=True, swap=19)
    assert all(plan["first"].charge[index] > 0 for index in range(4))  # 17 to 21, as under way
    assert sum(plan["second"].charge[4:14]) > 10 and not plan["second"].short  # the night is the second car's
    assert sum(plan["second"].charge[:4]) == 0


def test_an_answered_night_is_never_moved() -> None:
    """PLANREGLER.md, rule 2 (proposal fix2). Answered "I'll plug it in", the night is that car's, whatever the plan
    finds when it is made again (the cable moved, an hour later, other prices): 40 households, two cars, one charger."""
    rng = random.Random(7)
    for _trial in range(40):
        start = datetime(2026, 11, 16 + rng.randrange(7), 19)
        base = [rng.uniform(0.3, 1.2) for _ in range(24)]

        def price(moment: datetime, base: list[float] = base) -> float:
            return round(base[moment.hour] + (1.5 if 17 <= moment.hour < 21 else 0.0), 3)

        specs = []
        for vid in ("a", "b"):
            leave, back = rng.choice([6, 7, 8]), rng.choice([15, 16, 17, 18])
            specs.append(
                (vid, rng.choice([50.0, 60.0, 75.0]), rng.uniform(0.1, 0.8), rng.choice([7.4, 11.0]), leave, back,
                 [rng.choice([10, 30, 50, 80, 120, 200]) * 0.17 for _ in range(9)])
            )  # fmt: skip
        for later in (0, 1):
            now = start + timedelta(hours=later)
            hours, day_of = _a_week(now, 120, price)
            window = stretches(hours, (21, 7))
            tonight = next(key for key in window if key is not None)
            cars = [
                WeekCar(
                    vehicle_id=vid,
                    capacity=cap,
                    soc=soc * cap,
                    power=power,
                    minimum=0.2 * cap,
                    preferred=[0.8 * cap] * 120,
                    hard=[km * 1.1 for km in drive],
                    typical=list(drive),
                    reserve=0.1 * cap,
                    plugged=vid == holder,
                    home=[not (h.start.weekday() < 5 and leave <= h.start.hour < back) for h in hours],
                )
                for vid, cap, soc, power, leave, back, drive in specs
                for holder in ("b" if later else "a",)
            ]
            plan = plan_week(
                cars, hours, day_of, window=window, holder="b" if later else "a", keep=True, swap=now.hour,
                owners={tonight: "b"},
            )  # fmt: skip
            night = [index for index, key in enumerate(window) if key == tonight]
            assert sum(plan["a"].charge[index] for index in night) == 0


def test_waiting_for_the_answer_tonight_stays_with_the_car_in_the_charger_also_when_it_needs_nothing() -> None:
    """PLANREGLER.md, rule 2 (proposal fix2, the owner 29/12). The car in the charger is full and charges nothing
    tonight; the other needs the night. Until the household answers, the plan does not count on the cable being
    moved: nothing is planned for the other car tonight (the question asks for it), and it is told as short."""
    start = datetime(2026, 11, 20, 16)  # Friday
    hours, day_of = _a_week(
        start, 120, lambda m: 2.1 if 17 <= m.hour < 21 else (0.4 if m.hour < 6 or m.hour >= 21 else 1.4)
    )
    window = stretches(hours, (21, 7))
    away = lambda moment: not (moment.weekday() == 5 and 8 <= moment.hour < 20)  # noqa: E731
    first = replace(
        car("first", hours, lambda m: True, soc=0.8, power=11.0, hard=[0.0] * 5, typical=[0.0] * 5), plugged=True
    )
    second = replace(
        car("second", hours, away, soc=0.3, power=11.0, hard=[0.0, 40.0, 5.0, 5.0, 5.0], typical=[0.0, 34.0, 4.0, 4.0, 4.0]),
        plugged=False,
    )  # fmt: skip
    night = [index for index, key in enumerate(window) if key == window[5]]
    leave = next(index for index, hour in enumerate(hours) if hour.start == datetime(2026, 11, 21, 8))
    for swap in (20, None):
        waiting = plan_week(
            [first, second], hours, day_of, window=window, holder="first", keep=True, swap=swap, wait=True
        )
        assert sum(waiting["second"].charge[: night[-1] + 1]) == 0
        assert leave in waiting["second"].short
    asked = plan_week([first, second], hours, day_of, window=window, holder="first", keep=True, swap=20)
    assert sum(asked["second"].charge[index] for index in night) > 20  # what the question asks for


def test_the_car_in_the_charger_keeps_the_cable_in_the_hour_it_leaves_in() -> None:
    """PLANREGLER.md, rule 2 (the attacker 29/12). The car in the charger leaves at 07.30 (out from the hour of 07),
    the other at 08.00, and 07-08 is the cheapest hour. The cable was counted as free from 07, so the other car was
    planned 07-08 at its full share, nobody put it in, and it did not look short: no question, and it left with too
    little. The hour the car in the charger leaves in is still its own: nothing for the other car then, unless it has
    the cable."""
    start = datetime(2026, 11, 20, 16)  # Friday

    def prices(moment: datetime) -> float:
        if moment.hour == 7:
            return 0.1
        return 2.1 if 17 <= moment.hour < 21 else (0.9 if moment.hour < 6 or moment.hour >= 21 else 1.4)

    hours, day_of = _a_week(start, 120, prices)
    window = stretches(hours, (21, 7))
    first = replace(
        car("first", hours, lambda m: not (7 <= m.hour < 16), soc=0.6, power=11.0, hard=[0.0, 8.0, 8.0, 8.0, 8.0],
            typical=[0.0, 6.0, 6.0, 6.0, 6.0]),
        plugged=True,
    )  # fmt: skip
    second = replace(
        car("second", hours, lambda m: not (8 <= m.hour < 16), soc=0.3, power=11.0, hard=[0.0, 30.0, 8.0, 8.0, 8.0],
            typical=[0.0, 25.0, 6.0, 6.0, 6.0]),
        plugged=False,
    )  # fmt: skip
    morning = next(index for index, hour in enumerate(hours) if hour.start == datetime(2026, 11, 21, 7))
    for swap, wait in ((20, True), (None, True), (20, False)):
        plan = plan_week([first, second], hours, day_of, window=window, holder="first", keep=True, swap=swap, wait=wait)
        tonight = [index for index, key in enumerate(window) if key == window[morning - 1]]
        if sum(plan["second"].charge[index] for index in tonight) == 0:  # tonight is the first car's
            assert plan["second"].charge[morning] == 0, (swap, wait)
    waiting = plan_week([first, second], hours, day_of, window=window, holder="first", keep=True, swap=20, wait=True)
    saturday = next(index for index, hour in enumerate(hours) if hour.start == datetime(2026, 11, 21, 8))
    assert saturday in waiting["second"].short  # told, not hidden: the question can ask for the night
