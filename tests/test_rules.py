"""Tests for the household car rules (pure, without Home Assistant)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.ev_household_planner.planner import PlanError, PriceSlot
from custom_components.ev_household_planner.rules import (
    Car,
    Rules,
    current_price,
    cut_slots,
    decide,
    effective_ceiling,
    in_segments,
    low_price_step,
    low_price_steps,
    next_deadline,
    no_deadline_end,
    parse_hhmm,
    plan_vehicle,
    segments_cost,
    window_start,
)

TZ = ZoneInfo("Europe/Copenhagen")
# Monday 19 October 2026, 20:00.
NOW = datetime(2026, 10, 19, 20, 0, tzinfo=TZ)
# Hourly prices from 20:00 to 07:00 next morning, cheapest 01-04.
NIGHT = [1.8, 1.5, 1.2, 1.0, 0.9, 0.4, 0.3, 0.35, 0.8, 1.1, 1.6]
CAR = Car(soc=50, target=80, capacity=60, power=10)  # 1.8 h, planned as 2 h (whole quarters)


def slots(prices: list[float], start: datetime = NOW, minutes: int = 60) -> list[PriceSlot]:
    step = timedelta(minutes=minutes)
    return [PriceSlot(start + step * i, start + step * (i + 1), price) for i, price in enumerate(prices)]


def hhmm(segments) -> list[tuple[str, str]]:
    return [(seg["start"].strftime("%H:%M"), seg["end"].strftime("%H:%M")) for seg in segments]


DEADLINE = NOW.replace(hour=7) + timedelta(days=1)


# ----------------------------------------------------------------------
# Time


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("07:00", time(7)),
        ("22:15:30", time(22, 15)),
        (time(6), time(6)),
        ("25:00", None),
        ("x", None),
        (None, None),
        ("7", None),
        ("a:b", None),
    ],
)
def test_parse_hhmm(value, expected) -> None:
    assert parse_hhmm(value) == expected


def test_next_deadline_uses_the_default_time() -> None:
    assert next_deadline(NOW, default=time(7), use_default=True) == DEADLINE
    assert next_deadline(NOW, default=time(22), use_default=True) == NOW.replace(hour=22)


def test_next_deadline_skips_days_without_a_deadline_and_uses_day_times() -> None:
    schedule = {"tue": "none", "wed": "08:30"}
    assert next_deadline(NOW, default=time(7), use_default=True, schedule=schedule) == (
        NOW.replace(hour=8, minute=30) + timedelta(days=2)
    )


def test_next_deadline_off_and_bad_schedule_entries() -> None:
    assert next_deadline(NOW, default=time(7), use_default=False) is None
    everything_off = dict.fromkeys(("mon", "tue", "wed", "thu", "fri", "sat", "sun"), "none")
    assert next_deadline(NOW, default=time(7), use_default=True, schedule=everything_off) is None
    assert next_deadline(NOW, default=time(7), use_default=True, schedule={"tue": "bad"}) == DEADLINE + timedelta(
        days=1
    )


def test_next_deadline_calendar_event_wins_when_earlier() -> None:
    trip = NOW + timedelta(hours=5)
    assert next_deadline(NOW, default=time(7), use_default=True, event=trip) == trip
    later = DEADLINE + timedelta(hours=3)
    assert next_deadline(NOW, default=time(7), use_default=True, event=later) == DEADLINE
    assert next_deadline(NOW, default=time(7), use_default=False, event=later) == later
    assert next_deadline(NOW, default=time(7), use_default=False, event=NOW - timedelta(hours=1)) is None


def test_window_start() -> None:
    assert window_start(NOW, None, DEADLINE) == NOW
    assert window_start(NOW, time(22), None) == NOW
    # Before the window opens: wait for 22:00.
    assert window_start(NOW, time(22), DEADLINE) == NOW.replace(hour=22)
    # Inside the window that opened at 18:00.
    assert window_start(NOW, time(18), DEADLINE) == NOW
    # A start after the deadline never delays.
    assert window_start(NOW, time(10), NOW + timedelta(hours=5)) == NOW


# ----------------------------------------------------------------------
# Prices


def test_effective_ceiling() -> None:
    prices = slots([1.0, 2.0, 0.3])
    assert effective_ceiling(Rules(), prices) == (None, False)
    assert effective_ceiling(Rules(ceiling=1.5), []) == (1.5, False)
    assert effective_ceiling(Rules(ceiling=1.5), prices) == (1.5, False)
    lowered = effective_ceiling(Rules(ceiling=1.0, opportunistic="lower_ceiling", opportunistic_level=50), prices)
    assert lowered == (0.5, True)
    expensive_end = slots([1.0, 2.0, 0.9])
    assert effective_ceiling(Rules(ceiling=1.0, opportunistic="lower_ceiling"), expensive_end) == (1.0, False)
    follow = effective_ceiling(Rules(opportunistic="follow_end_price", follow_level=90), prices)
    assert follow[0] == pytest.approx(0.27) and follow[1]
    negative = effective_ceiling(Rules(opportunistic="follow_end_price", follow_level=90), slots([1.0, -0.5]))
    assert negative[0] == pytest.approx(-0.55)
    capped = effective_ceiling(Rules(ceiling=0.1, opportunistic="follow_end_price"), prices)
    assert capped == (0.1, False)


def test_cut_slots_removes_blocked_periods() -> None:
    base = slots([1.0, 2.0])
    blocked = [{"start": NOW + timedelta(minutes=15), "end": NOW + timedelta(minutes=75)}]
    pieces = cut_slots(base, blocked)
    assert [(p.start.minute, p.end.minute, p.price) for p in pieces] == [(0, 15, 1.0), (15, 0, 2.0)]
    assert cut_slots(base, []) == base
    assert cut_slots(base, [{"start": NOW - timedelta(hours=5), "end": NOW + timedelta(hours=5)}]) == []


def test_segments_cost_and_current_price() -> None:
    base = slots([1.0, 2.0])
    segment = [{"start": NOW + timedelta(minutes=30), "end": NOW + timedelta(minutes=90)}]
    assert segments_cost(base, segment, 10) == pytest.approx(0.5 * 10 * 1.0 + 0.5 * 10 * 2.0)
    assert current_price(base, NOW + timedelta(minutes=70)) == 2.0
    assert in_segments(segment, NOW + timedelta(minutes=45))
    assert not in_segments(segment, NOW)


# ----------------------------------------------------------------------
# Planning


def test_plan_picks_the_cheapest_hours_before_the_deadline() -> None:
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(), NOW, deadline=DEADLINE)
    assert hhmm(plan.segments) == [("02:00", "04:00")]
    assert plan.mode == "split"
    assert plan.energy == pytest.approx(20)
    assert plan.end_soc == pytest.approx(80)
    assert plan.savings is not None and plan.savings > 0
    assert plan.average_price is not None
    assert plan.start == plan.segments[0]["start"] and plan.end == plan.segments[-1]["end"]
    assert not (plan.limited or plan.min_only or plan.short)


def test_plan_one_period() -> None:
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(), NOW, deadline=DEADLINE, continuous=True)
    assert plan.mode == "continuous"
    assert len(plan.segments) == 1


def test_plan_joins_a_split_plan_when_one_period_costs_little_more() -> None:
    """Last night: 02-06 cheapest, the last hour cheapest tomorrow evening.

    With "finish in one period" the car charges in one go when that costs at
    most the set amount more per kWh, and splits as before when it costs more.
    """
    night = datetime(2026, 10, 24, 0, 0, tzinfo=TZ)
    # 00-24 on Saturday: 02-06 cheapest, then 23:00 just below the hours around the night.
    day = [0.47, 0.47, 0.41, 0.42, 0.41, 0.42, 0.53, 0.66, *[0.7] * 13, 0.6, 0.58, 0.45]
    car = Car(soc=13, target=100, capacity=50, power=10)  # 4.35 h, planned as 4.5 h
    prices = slots(day, night)

    split = plan_vehicle(prices, car, Rules(), night, deadline=None)
    assert split.mode == "split" and len(split.segments) == 2
    assert not split.joined and split.joined_extra == 0

    joined = plan_vehicle(prices, car, Rules(join_within=0.05), night, deadline=None)
    assert joined.mode == "continuous" and len(joined.segments) == 1
    assert joined.joined
    assert joined.joined_extra == pytest.approx(joined.cost - split.cost)
    assert 0 < joined.joined_extra / joined.energy <= 0.05
    assert joined.end_soc == pytest.approx(100)

    # A difference above the setting keeps the split plan.
    strict = plan_vehicle(prices, car, Rules(join_within=0.001), night, deadline=None)
    assert strict.mode == "split" and not strict.joined


def test_join_goes_on_charging_when_now_costs_little_more() -> None:
    """06:00, the car not full yet: 06-07 costs 0.53, tonight's 23:00 0.45.

    Within 0.10 per kWh the car goes on charging now; within 0.05 it waits.
    """
    six = datetime(2026, 10, 24, 6, 0, tzinfo=TZ)
    rest = [0.53, 0.66, *[0.7] * 14, 0.58, 0.45]  # 06:00-23:59
    car = Car(soc=81, target=100, capacity=50, power=10)  # 0.95 h, planned as 1 h
    prices = slots(rest, six)
    wait = plan_vehicle(prices, car, Rules(join_within=0.05), six, deadline=None)
    assert hhmm(wait.segments)[0][0] == "23:00" and not wait.joined
    go_on = plan_vehicle(prices, car, Rules(join_within=0.1), six, deadline=None)
    assert hhmm(go_on.segments) == [("06:00", "07:00")]
    assert go_on.joined and go_on.mode == "continuous"
    assert go_on.joined_extra == pytest.approx(go_on.cost - wait.cost)


def test_join_leaves_the_other_cars_cheap_hours() -> None:
    """The other car on the charger has 06:00-07:00 planned: no going on charging into it."""
    six = datetime(2026, 10, 24, 6, 0, tzinfo=TZ)
    rest = [0.53, 0.66, *[0.7] * 14, 0.58, 0.45]
    car = Car(soc=81, target=100, capacity=50, power=10)
    other = [{"start": six + timedelta(minutes=30), "end": six + timedelta(hours=1)}]
    plan = plan_vehicle(slots(rest, six), car, Rules(join_within=0.5), six, deadline=None, reserved=other)
    assert not any(seg["start"] < other[0]["end"] and other[0]["start"] < seg["end"] for seg in plan.segments)
    assert hhmm(plan.segments) != [("06:00", "07:00")]


def test_join_leaves_plans_that_are_one_period_already() -> None:
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(join_within=0.5), NOW, deadline=DEADLINE)
    assert hhmm(plan.segments) == [("02:00", "04:00")]
    assert plan.mode == "split" and not plan.joined
    # "One period" chosen by the user is not "joined".
    chosen = plan_vehicle(slots(NIGHT), CAR, Rules(join_within=0.5), NOW, deadline=DEADLINE, continuous=True)
    assert chosen.mode == "continuous" and not chosen.joined


def test_plan_without_deadline_uses_all_known_prices() -> None:
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(), NOW, deadline=None)
    assert hhmm(plan.segments) == [("02:00", "04:00")]


def test_plan_without_deadline_looks_one_day_ahead() -> None:
    """A week of forecast prices must not move the plan to next Sunday."""
    week = [*[1.0] * 30, *[0.1] * 4, *[1.0] * 100]
    plan = plan_vehicle(slots(week), CAR, Rules(), NOW, deadline=None)
    assert plan.segments[0]["start"] < NOW + timedelta(hours=24)
    assert plan.segments[-1]["end"] <= NOW + timedelta(hours=24)


def test_plan_without_deadline_does_not_wait_for_a_forecast() -> None:
    """Last night: published prices to midnight, a cheaper forecast after it.

    The plan must charge in tonight's cheapest published hours, and not move
    a little further into tomorrow's forecast every few minutes.
    """
    midnight = datetime(2026, 10, 21, 0, 0, tzinfo=TZ)
    tonight = slots(
        [
            1.77,
            1.75,
            1.67,
            1.74,
            1.75,
            1.77,
            2.14,
            2.43,
            2.57,
            2.59,
            2.46,
            2.3,
            2.17,
            2.09,
            2.08,
            2.24,
            2.48,
            3.02,
            2.92,
            2.98,
            2.75,
            2.16,
            2.05,
            1.85,
        ],
        midnight,
    )
    tomorrow = [
        PriceSlot(s.start + timedelta(days=1), s.end + timedelta(days=1), price, True)
        for s, price in zip(tonight, [1.1, 1.03, 0.97, 0.92, 0.86, 0.8, 0.92, 1.04, *[1.2] * 16], strict=True)
    ]
    prices = [*tonight, *tomorrow]
    car = Car(soc=46, target=100, capacity=52.5, power=11, speed=11 * 0.9 / 52.5 * 100)
    plans = [
        plan_vehicle(prices, car, Rules(), midnight + timedelta(minutes=minutes), deadline=None)
        for minutes in (0, 3, 6, 61, 173)
    ]
    for plan in plans:
        assert plan.segments[-1]["end"] <= midnight + timedelta(days=1)
    assert plans[0].segments == plans[1].segments == plans[2].segments
    # Tonight's cheap hours (02-04 is the cheapest), never tomorrow's forecast.
    assert midnight + timedelta(hours=1) <= plans[0].segments[0]["start"] < midnight + timedelta(hours=2)
    assert plans[0].segments[-1]["end"] <= midnight + timedelta(hours=5)
    # Half-way through the night it still charges tonight.
    assert plans[4].segments[0]["start"] < midnight + timedelta(hours=4)
    assert plans[4].segments[-1]["end"] <= midnight + timedelta(hours=6)


def test_no_deadline_end() -> None:
    week = slots([1.0] * 48)
    # A whole slot, never part of one.
    assert no_deadline_end(week, NOW + timedelta(minutes=20)) == NOW + timedelta(hours=24)
    # Only forecasts: they are all there is.
    forecast = [PriceSlot(s.start, s.end, s.price, True) for s in slots([1.0] * 3)]
    assert no_deadline_end(forecast, NOW) == NOW + timedelta(hours=3)


def test_opportunistic_ignores_forecast() -> None:
    published = slots([1.0, 1.0])
    forecast = [PriceSlot(s.start + timedelta(hours=2), s.end + timedelta(hours=2), 0.0, True) for s in published]
    rules = Rules(ceiling=2.0, opportunistic="lower_ceiling", opportunistic_level=50)
    assert effective_ceiling(rules, [*published, *forecast]) == (2.0, False)
    assert effective_ceiling(rules, forecast) == (2.0, False)


def test_plan_errors() -> None:
    with pytest.raises(PlanError, match="no_price_data"):
        plan_vehicle([], CAR, Rules(), NOW, deadline=DEADLINE)
    with pytest.raises(PlanError, match="not_enough_prices"):
        plan_vehicle(slots(NIGHT[:3]), CAR, Rules(), NOW, deadline=DEADLINE)
    full = Car(soc=80, target=80, capacity=60, power=10)
    with pytest.raises(PlanError, match="limit_not_above_soc"):
        plan_vehicle(slots(NIGHT), full, Rules(), NOW, deadline=DEADLINE)
    everything = [{"start": NOW - timedelta(hours=1), "end": DEADLINE}]
    with pytest.raises(PlanError, match="no_window"):
        plan_vehicle(slots(NIGHT), CAR, Rules(), NOW, deadline=DEADLINE, blocked=everything)


def test_plan_short_of_time_charges_all_it_can() -> None:
    soon = NOW + timedelta(hours=1)
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(), NOW, deadline=soon)
    assert plan.short and not plan.limited
    assert hhmm(plan.segments) == [("20:00", "21:00")]
    assert plan.energy == pytest.approx(10)


def test_ceiling_that_still_allows_the_whole_charge() -> None:
    # Only the 0.30 and 0.35 hours are at or below the ceiling: 2 h is enough, so the target is reached.
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(ceiling=0.35), NOW, deadline=DEADLINE)
    assert not plan.limited
    assert plan.ceiling == 0.35
    assert hhmm(plan.segments) == [("02:00", "04:00")]
    assert plan.energy == pytest.approx(20)


def test_ceiling_too_low_for_the_whole_charge() -> None:
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(ceiling=0.3), NOW, deadline=DEADLINE)
    assert plan.limited and not plan.min_only
    assert hhmm(plan.segments) == [("02:00", "03:00")]
    assert plan.energy == pytest.approx(10)
    assert plan.end_soc == pytest.approx(50 + 10 / 60 * 100)


def test_minimum_level_is_reached_whatever_the_price() -> None:
    car = Car(soc=20, target=80, capacity=60, power=10)
    plan = plan_vehicle(slots(NIGHT), car, Rules(ceiling=0.3, min_soc=50), NOW, deadline=DEADLINE)
    assert plan.min_only
    # 30 % of 60 kWh: 1.8 h, planned as 2 h at the cheapest prices, ignoring the ceiling.
    assert plan.energy == pytest.approx(20)


def test_minimum_level_without_enough_time() -> None:
    car = Car(soc=10, target=80, capacity=60, power=10)
    soon = NOW + timedelta(hours=1)
    plan = plan_vehicle(slots(NIGHT), car, Rules(ceiling=0.1, min_soc=50), NOW, deadline=soon)
    assert plan.min_only and plan.short
    assert hhmm(plan.segments) == [("20:00", "21:00")]


def test_blocked_periods_are_left_to_others() -> None:
    taken = [{"start": NOW.replace(hour=1) + timedelta(days=1), "end": NOW.replace(hour=3) + timedelta(days=1)}]
    plan = plan_vehicle(slots(NIGHT), CAR, Rules(), NOW, deadline=DEADLINE, blocked=taken)
    for segment in plan.segments:
        assert segment["end"] <= taken[0]["start"] or segment["start"] >= taken[0]["end"]


def test_earliest_start_delays_the_plan() -> None:
    prices = [0.1, 1.0, 1.0, 1.0, 1.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
    early = plan_vehicle(slots(prices), CAR, Rules(), NOW, deadline=DEADLINE)
    assert hhmm(early.segments)[0][0] == "20:00"
    late = plan_vehicle(slots(prices), CAR, Rules(), NOW, deadline=DEADLINE, earliest=time(23))
    assert all(seg["start"] >= NOW.replace(hour=23) for seg in late.segments)


def test_charge_now_cost_needs_a_price_now() -> None:
    later = slots(NIGHT, start=NOW + timedelta(hours=1))
    plan = plan_vehicle(later, CAR, Rules(), NOW, deadline=DEADLINE)
    assert plan.charge_now_cost is None and plan.savings is None


# ----------------------------------------------------------------------
# Deciding


SEGMENT = [{"start": NOW, "end": NOW + timedelta(hours=1)}]


def _decide(**kwargs):
    base = {
        "mode": "smart",
        "connected": True,
        "home": True,
        "soc": 50.0,
        "target": 80.0,
        "segments": [],
        "rules": Rules(),
        "price_now": 1.0,
    }
    base.update(kwargs)
    return decide(NOW, **base)


@pytest.mark.parametrize(
    ("kwargs", "control", "reason"),
    [
        ({"mode": "off"}, "released", "off"),
        ({"connected": False}, "released", "unplugged"),
        ({"home": False}, "released", "away"),
        ({"mode": "pause"}, "pause", "paused"),
        ({"mode": "charge_now"}, "charge", "charge_now"),
        ({"mode": "charge_now", "soc": 80.0}, "pause", "full"),
        ({"mode": "charge_now", "soc": 80.0, "rules": Rules(keep_on=True)}, "charge", "keep_on"),
        ({"charger_free": False}, "pause", "charger_busy"),
        ({"soc": 85.0}, "pause", "full"),
        ({"soc": 85.0, "rules": Rules(keep_on=True)}, "charge", "keep_on"),
        ({"soc": 10.0, "rules": Rules(low_soc_level=20)}, "charge", "low_soc"),
        ({"price_now": 0.2, "rules": Rules(low_price_level=0.3)}, "charge", "low_price"),
        ({"segments": SEGMENT}, "charge", "planned"),
        ({"plan_done": True, "rules": Rules(keep_on=True)}, "charge", "keep_on"),
        ({}, "pause", "waiting"),
        ({"connected": None, "home": None, "segments": SEGMENT}, "charge", "planned"),
        ({"soc": None, "segments": SEGMENT}, "charge", "planned"),
    ],
)
def test_decide(kwargs, control, reason) -> None:
    decision = _decide(**kwargs)
    assert (decision.control, decision.reason) == (control, reason)


def test_low_price_steps_without_insight() -> None:
    """ "Lad ved lav pris" in steps (PLANREGLER.md, rule 18; 2.5.0b110, bands in 2.5.2b24), in the car's own control.

    The highest level among the steps the price is at or under (in any order), 0 is the target, and a Fast target or
    the car's own limit is the ceiling. A step charges only to its own level, also under the target.
    """
    steps = Rules(low_price_level=2.0, low_price_soc=60, low_price_steps=((0.75, 100.0), (1.5, 70.0)))

    def at(price: float, soc: float, rules: Rules = steps, target: float = 40.0, **kwargs):
        decision = _decide(price_now=price, soc=soc, target=target, rules=rules, **kwargs)
        return decision.control, decision.reason

    # Over every step: the car's own planning, as before.
    assert at(2.1, 45) == ("pause", "full")
    assert low_price_step(steps, 2.1, 40) is None
    # Under the first step only: to 60 %.
    assert low_price_step(steps, 1.8, 40) == (2.0, 60)
    assert at(1.8, 45) == ("charge", "low_price")
    assert at(1.8, 60) == ("pause", "full")
    # Under two steps: the higher level wins, whichever step comes first.
    assert low_price_step(steps, 1.0, 40) == (1.5, 70)
    assert at(1.0, 65) == ("charge", "low_price")
    assert at(1.0, 70) == ("pause", "full")
    # Under all three: 100 %; at the step's own price it counts.
    assert low_price_step(steps, 0.72, 40) == (0.75, 100)
    assert low_price_step(steps, 0.75, 40) == (0.75, 100)
    assert at(0.72, 95) == ("charge", "low_price")
    # "Til" over the target with one step: on to it (it stopped at the target before; the owner agreed 28/11).
    one = Rules(low_price_level=0.3, low_price_soc=100)
    assert at(0.2, 85, rules=one, target=80) == ("charge", "low_price")
    assert at(0.2, 100, rules=one, target=80) == ("pause", "full")
    # A level of 0 is the target.
    zero = Rules(low_price_level=0.3, low_price_steps=((0.2, 0.0),))
    assert low_price_step(zero, 0.1, 80) == (0.2, 80)
    assert at(0.1, 70, rules=zero, target=80) == ("charge", "low_price")
    assert at(0.1, 80, rules=zero, target=80) == ("pause", "full")
    # A step under the target charges to its own level only (2.5.2b24); over it, the car's own plan.
    low = Rules(low_price_level=0.3, low_price_soc=50)
    assert low_price_step(low, 0.2, 80) == (0.3, 50)
    assert at(0.2, 40, rules=low, target=80) == ("charge", "low_price")
    assert at(0.2, 60, rules=low, target=80) == ("pause", "waiting")
    assert at(0.2, 60, rules=low, target=80, segments=[{"start": NOW, "end": NOW + timedelta(hours=1)}]) == (
        "charge",
        "planned",
    )
    # The ceilings: a Fast target or the car's own limit (rule 11), never over it.
    capped = Rules(low_price_level=0.3, low_price_soc=100, low_price_top=90)
    assert low_price_step(capped, 0.2, 80) == (0.3, 90)
    assert at(0.2, 89, rules=capped, target=80) == ("charge", "low_price")
    assert at(0.2, 90, rules=capped, target=80) == ("pause", "full")
    assert low_price_step(Rules(low_price_level=0.3, low_price_soc=100, low_price_top=70), 0.2, 80) == (0.3, 70)
    # Keep on, Lad nu, Pause, Off and a busy charger as before.
    keep = replace(one, keep_on=True)
    assert at(0.2, 85, rules=keep, target=80) == ("charge", "low_price")
    assert at(0.2, 100, rules=keep, target=80) == ("charge", "keep_on")
    assert at(0.2, 85, rules=one, target=80, mode="charge_now") == ("pause", "full")
    assert at(0.2, 50, rules=one, target=80, mode="charge_now") == ("charge", "charge_now")
    assert at(0.2, 85, rules=one, target=80, mode="pause") == ("pause", "paused")
    assert at(0.2, 85, rules=one, target=80, mode="off") == ("released", "off")
    assert at(0.2, 85, rules=one, target=80, charger_free=False) == ("pause", "charger_busy")
    # The rule off: no step, whatever is stored.
    assert low_price_step(Rules(low_price_steps=((5.0, 100.0),)), 0.1, 80) is None
    # The stored steps as they can be read: at most four, the level within 0-100.
    assert low_price_steps([[1, 70], ["0.5", 120], [1], "x", None, [2, -5], [3, 50], [4, 60]]) == (
        (1.0, 70.0),
        (0.5, 100.0),
        (2.0, 0.0),
        (3.0, 50.0),
    )
    assert low_price_steps(None) == ()


def test_low_price_steps_are_bands_of_the_cars_level() -> None:
    """The owner's three steps (12/12, PLANREGLER.md rule 18): 0-20 % at 2 kr., 20-50 % at 1.2 kr., 50-100 % at 0.75 kr.

    At 41 % and 1.99 kr. the car is over the 2 kr. step's 20 %: it waits for its plan (it charged to the target of
    100 % before). Each step charges only to its own level; the plan takes the car on to the target.
    """
    steps = Rules(low_price_level=2.0, low_price_soc=20, low_price_steps=((1.2, 50.0), (0.75, 100.0)))

    def at(price: float, soc: float) -> tuple[str, str]:
        decision = _decide(price_now=price, soc=soc, target=100.0, rules=steps)
        return decision.control, decision.reason

    assert at(1.99, 41) == ("pause", "waiting")
    assert at(1.99, 15) == ("charge", "low_price")
    assert at(1.99, 20) == ("pause", "waiting")
    assert at(1.1, 41) == ("charge", "low_price")
    assert at(1.1, 15) == ("charge", "low_price")
    assert at(1.1, 50) == ("pause", "waiting")
    assert at(0.7, 60) == ("charge", "low_price")
    assert at(0.7, 99.95) == ("pause", "full")
    assert at(2.1, 5) == ("pause", "waiting")
    assert low_price_step(steps, 1.99, 100) == (2.0, 20)
    assert low_price_step(steps, 1.1, 100) == (1.2, 50)
    assert low_price_step(steps, 0.7, 100) == (0.75, 100)
    # The level unknown: the step charges, as before.
    assert at(1.99, None) == ("charge", "low_price")


def test_the_night_of_28_october_charges_in_whole_blocks_without_creeping() -> None:
    """Almost the same price all night: the plan is in whole quarters, and a period that has begun stays put."""
    midnight = datetime(2026, 10, 29, 0, 0, tzinfo=TZ)
    prices = slots([2.25, 2.252, 2.239, 2.263, 2.3, 2.4], midnight)
    car = Car(soc=38, target=60, capacity=60, power=10, speed=16.9)  # 78 minutes
    deadline = midnight + timedelta(hours=6)

    plan = plan_vehicle(prices, car, Rules(), midnight - timedelta(hours=1), deadline=deadline)
    assert plan.minutes == 90
    assert plan.segments == [
        {"start": midnight, "end": midnight + timedelta(minutes=30)},
        {"start": midnight + timedelta(hours=2), "end": midnight + timedelta(hours=3)},
    ]

    # Planned again in the middle of a minute, when charging now is the cheapest: from that minute.
    cheap_now = slots([2.2, 2.252, 2.239, 2.263, 2.3, 2.4], midnight)
    now = midnight + timedelta(minutes=20, seconds=40)
    car = Car(soc=43.6, target=60, capacity=60, power=10, speed=16.9)
    again = plan_vehicle(cheap_now, car, Rules(), now, deadline=deadline)
    first = again.segments[0]
    assert first["start"] == midnight + timedelta(minutes=20)
    assert first["start"] <= now < first["end"]
    later = plan_vehicle(cheap_now, car, Rules(), now + timedelta(seconds=10), deadline=deadline)
    assert later.segments[0]["start"] == first["start"]

    # A minute short after the first period: a whole quarter, at the cheapest price, not a minute now.
    short = plan_vehicle(
        prices,
        Car(soc=59.8, target=60, capacity=60, power=10, speed=16.9),
        Rules(),
        midnight + timedelta(minutes=30, seconds=5),
        deadline=deadline,
    )
    assert short.minutes == 15
    assert short.segments == [
        {"start": midnight + timedelta(hours=2), "end": midnight + timedelta(hours=2, minutes=15)}
    ]


def test_the_curve_gives_the_slow_top_its_time() -> None:
    from custom_components.ev_household_planner.planner import charge_need, charging_hours

    # 60 % to 100 %: 20 %/h up to 80 %, then 10 %/h from 80 % to 90 % and 5 %/h above.
    curve = ((80.0, 90.0, 10.0), (90.0, 100.0, 5.0))
    assert charging_hours(60, 100, 20, curve) == pytest.approx(1 + 1 + 2)
    assert charging_hours(60, 80, 20, curve) == pytest.approx(1)
    assert charging_hours(85, 95, 20, curve) == pytest.approx(0.5 + 1)
    need = charge_need(60, 100, 60, 10, speed=20, curve=curve)
    assert need.hours == 4
    assert need.speed_pct_per_hour == pytest.approx(10)
    # Without a curve, as before.
    assert charge_need(60, 100, 60, 10, speed=20).hours == 2


# ----------------------------------------------------------------------
# Charging early, topping up before departure, keeping a plan

# The night gets a tenth of an øre cheaper every hour: the cheapest plan is the last hours.
CREEPING = [1.006, 1.005, 1.004, 1.003, 1.002, 1.001, 1.0, 0.999, 0.998, 0.997, 0.996]


def test_almost_the_same_price_charges_early_when_asked() -> None:
    car = Car(soc=50, target=80, capacity=60, power=10, speed=15)  # 2 hours
    late = plan_vehicle(slots(CREEPING), car, Rules(), NOW, deadline=DEADLINE)
    assert hhmm(late.segments) == [("05:00", "07:00")]
    early = plan_vehicle(slots(CREEPING), car, Rules(early_within=0.02), NOW, deadline=DEADLINE)
    assert hhmm(early.segments) == [("20:00", "22:00")]
    assert early.early and early.cost == pytest.approx(10 * (1.006 + 1.005))
    # One period: the same.
    early_one = plan_vehicle(slots(CREEPING), car, Rules(early_within=0.02), NOW, deadline=DEADLINE, continuous=True)
    assert hhmm(early_one.segments) == [("20:00", "22:00")] and early_one.early
    # A real difference is not given up.
    night = plan_vehicle(slots(NIGHT), car, Rules(early_within=0.02), NOW, deadline=DEADLINE)
    assert hhmm(night.segments) == hhmm(plan_vehicle(slots(NIGHT), car, Rules(), NOW, deadline=DEADLINE).segments)
    assert night.early is False
    # Up to the allowance per kWh: 0.2 kr/kWh more makes 01-03 good enough instead of 02-04.
    allowed = plan_vehicle(slots(NIGHT), car, Rules(early_within=0.2), NOW, deadline=DEADLINE)
    assert hhmm(allowed.segments) == [("01:00", "03:00")]


def test_topping_up_just_before_departure() -> None:
    # 20 %/h; to 80 % at the cheapest (01-02), the last 20 % in the hours before 07:00.
    car = Car(soc=60, target=100, capacity=60, power=10, speed=20)
    prices = slots([1.0, 1.0, 1.0, 1.0, 0.5, 0.1, 0.2, 0.3, 0.9, 0.8, 0.7])
    usual = plan_vehicle(prices, car, Rules(), NOW, deadline=DEADLINE)
    assert hhmm(usual.segments) == [("01:00", "03:00")]
    topped = plan_vehicle(prices, car, Rules(topup_level=80), NOW, deadline=DEADLINE)
    assert topped.topup
    # The top-up looks at most three hours back (one hour plus two): 04-07, the cheapest is 06.
    assert hhmm(topped.segments) == [("01:00", "02:00"), ("06:00", "07:00")]
    assert topped.minutes == 120
    # Already above the level: only the late part.
    high = plan_vehicle(
        prices, Car(soc=90, target=100, capacity=60, power=10, speed=20), Rules(topup_level=80), NOW, deadline=DEADLINE
    )
    assert hhmm(high.segments) == [("06:00", "06:30")]
    # No deadline, or a target at the level: the usual plan.
    assert not plan_vehicle(prices, car, Rules(topup_level=80), NOW, deadline=None).topup
    assert not plan_vehicle(
        prices, Car(soc=60, target=80, capacity=60, power=10, speed=20), Rules(topup_level=80), NOW, deadline=DEADLINE
    ).topup
    # The hours before the deadline are over the ceiling: the usual plan.
    dear_morning = slots([1.0, 1.0, 1.0, 1.0, 0.5, 0.1, 0.2, 0.3, 5.0, 5.0, 5.0])
    capped = plan_vehicle(dear_morning, car, Rules(topup_level=80, ceiling=2.0), NOW, deadline=DEADLINE)
    assert not capped.topup and hhmm(capped.segments) == [("01:00", "03:00")]


def test_topping_up_with_the_first_part_early() -> None:
    car = Car(soc=60, target=100, capacity=60, power=10, speed=20)
    topped = plan_vehicle(slots(CREEPING), car, Rules(topup_level=80, early_within=0.02), NOW, deadline=DEADLINE)
    assert topped.topup and topped.early
    assert hhmm(topped.segments) == [("20:00", "21:00"), ("06:00", "07:00")]


def test_a_plan_is_kept_when_a_new_one_is_hardly_cheaper() -> None:
    from custom_components.ev_household_planner.rules import keep_previous

    car = Car(soc=50, target=80, capacity=60, power=10, speed=15)
    old = plan_vehicle(slots(NIGHT), car, Rules(), NOW, deadline=DEADLINE)
    assert hhmm(old.segments) == [("02:00", "04:00")]
    # 01 gets a little cheaper than 03: a new plan would move for 0.3 kr.
    cheaper = list(NIGHT)
    cheaper[5] = 0.32
    new = plan_vehicle(slots(cheaper), car, Rules(), NOW, deadline=DEADLINE)
    assert hhmm(new.segments) == [("01:00", "03:00")]
    kept = keep_previous(old, new, slots(cheaper), NOW, power=10, deadline=DEADLINE)
    assert kept.kept and hhmm(kept.segments) == [("02:00", "04:00")]
    assert kept.cost == pytest.approx(10 * (0.3 + 0.35))
    # Much cheaper: the new plan.
    cheaper[5] = 0.05
    much = plan_vehicle(slots(cheaper), car, Rules(), NOW, deadline=DEADLINE)
    assert keep_previous(old, much, slots(cheaper), NOW, power=10, deadline=DEADLINE) is much
    # Not when the old one no longer fits: more to charge, a deadline before it, taken, or no prices for it.
    more = plan_vehicle(
        slots(cheaper), Car(soc=40, target=80, capacity=60, power=10, speed=15), Rules(), NOW, deadline=DEADLINE
    )
    assert keep_previous(old, more, slots(cheaper), NOW, power=10, deadline=DEADLINE) is more
    new = plan_vehicle(slots([*NIGHT[:5], 0.32, *NIGHT[6:]]), car, Rules(), NOW, deadline=DEADLINE)
    early_deadline = NOW.replace(hour=3) + timedelta(days=1)
    assert keep_previous(old, new, slots(NIGHT), NOW, power=10, deadline=early_deadline) is new
    blocked = [{"start": old.segments[0]["start"], "end": old.segments[0]["start"] + timedelta(minutes=15)}]
    assert keep_previous(old, new, slots(NIGHT), NOW, power=10, deadline=DEADLINE, blocked=blocked) is new
    assert keep_previous(old, new, slots(NIGHT[:6]), NOW, power=10, deadline=DEADLINE) is new
    assert keep_previous(None, new, slots(NIGHT), NOW, power=10, deadline=DEADLINE) is new
    # Over the ceiling of the new plan.
    capped = plan_vehicle(slots([*NIGHT[:5], 0.32, *NIGHT[6:]]), car, Rules(ceiling=0.33), NOW, deadline=DEADLINE)
    assert keep_previous(old, capped, slots(NIGHT), NOW, power=10, deadline=DEADLINE) is capped
    # Half way through the old plan, what is left of it is compared.
    later = NOW.replace(hour=3) + timedelta(days=1)
    rest = plan_vehicle(
        slots(NIGHT), Car(soc=65, target=80, capacity=60, power=10, speed=15), Rules(), later, deadline=DEADLINE
    )
    kept = keep_previous(old, rest, slots(NIGHT), later, power=10, deadline=DEADLINE)
    assert hhmm(kept.segments) == [("03:00", "04:00")]


def test_new_plan_fields_are_stored() -> None:
    from custom_components.ev_household_planner.rules import VehiclePlan

    plan = plan_vehicle(slots(CREEPING), CAR, Rules(early_within=0.02), NOW, deadline=DEADLINE)
    again = VehiclePlan.from_dict(plan.to_dict())
    assert again is not None and again.early is True and again.topup is False and again.fallback is False


def test_without_prices_the_car_charges_just_in_time() -> None:
    from custom_components.ev_household_planner.rules import fallback_plan

    plan = fallback_plan(CAR, NOW, DEADLINE)
    assert plan is not None and plan.fallback
    # Two hours (in quarters), ending half an hour before seven.
    assert hhmm(plan.segments) == [("04:30", "06:30")]
    assert plan.cost == 0 and plan.end_soc == 80
    # Too late for the margin: from now.
    soon = fallback_plan(CAR, NOW, NOW + timedelta(hours=1))
    assert soon is not None and soon.segments[0]["start"] == NOW
    assert fallback_plan(CAR, NOW, None) is None
    assert fallback_plan(Car(soc=80, target=80, capacity=60, power=10), NOW, DEADLINE) is None
    assert fallback_plan(Car(soc=50, target=80, capacity=0, power=10), NOW, DEADLINE) is None


def test_a_running_plan_without_prices_holds_still() -> None:
    """The end of a charge without prices does not move with every percent the car gains."""
    from custom_components.ev_household_planner.rules import fallback_plan, keep_fallback

    old = fallback_plan(CAR, NOW, DEADLINE)
    assert old is not None
    running = old.segments[0]["start"] + timedelta(minutes=3)
    # Three minutes in, the car has gained a percent: planned afresh, the charge would wait for 04:45.
    later = fallback_plan(Car(soc=51, target=80, capacity=60, power=10), running, DEADLINE)
    assert later is not None and later.segments[0]["start"] > running
    assert keep_fallback(old, later, running) is old
    # Before it starts, or when it ends far apart, the new one counts; and a real plan always does.
    assert keep_fallback(old, later, NOW) is later
    far = fallback_plan(Car(soc=30, target=80, capacity=60, power=10), running, DEADLINE + timedelta(hours=1))
    assert keep_fallback(old, far, running) is far
    real = plan_vehicle(slots(NIGHT), CAR, Rules(), NOW, deadline=DEADLINE)
    assert keep_fallback(old, real, running) is real
    assert keep_fallback(None, later, running) is later


def test_a_ceiling_that_follows_the_prices() -> None:
    """The ceiling as the average price up to the ready-by time plus a share of it."""
    from custom_components.ev_household_planner.rules import average_ceiling

    window = slots([1.0, 2.0, 3.0])
    assert average_ceiling(window, 10) == pytest.approx(2.2)
    assert average_ceiling(slots([-1.0, -1.0]), 10) == pytest.approx(-0.9)
    assert average_ceiling([], 10) is None
    # A dear night: a fixed ceiling of 1 kr leaves the car empty, one that follows the prices does not.
    dear = slots([3.0, 2.0, 2.5, 3.5, 4.0, 3.0, 2.2, 2.4, 3.0, 3.0, 3.0])
    with pytest.raises(PlanError):
        plan_vehicle(dear, CAR, Rules(ceiling=1.0), NOW, deadline=DEADLINE)
    following = plan_vehicle(dear, CAR, Rules(ceiling_above=10), NOW, deadline=DEADLINE)
    assert following.ceiling == pytest.approx(average_ceiling(dear, 10))
    assert following.minutes > 0 and all(
        slot.price <= following.ceiling
        for slot in dear
        if any(s["start"] <= slot.start < s["end"] for s in following.segments)
    )


def test_a_ceiling_under_every_price_says_so() -> None:
    with pytest.raises(PlanError, match="ceiling_too_low"):
        plan_vehicle(slots(NIGHT), CAR, Rules(ceiling=-10.0), NOW, deadline=DEADLINE)


def test_a_car_a_tenth_from_its_target_is_full() -> None:
    def at(soc: float) -> str:
        return decide(
            NOW, mode="smart", connected=True, soc=soc, target=100, segments=[], rules=Rules(), price_now=1.0, late=True
        ).reason

    assert at(99.9) == "full" and at(100) == "full"
    assert at(99.8) == "late"


def test_preconditioning_turns_the_charger_on_where_it_would_pause() -> None:
    """PLANREGLER.md, rule 26 (2.5.2b28): warmth from the grid where the charger would be paused, nowhere else."""

    def at(**kwargs):
        decision = _decide(preheat=True, **kwargs)
        return decision.control, decision.reason

    # At the target, and waiting for the plan: on for the warmth.
    assert at(soc=80.0) == ("charge", "preheat")
    assert at() == ("charge", "preheat")
    assert at(mode="charge_now", soc=80.0) == ("charge", "preheat")
    # Charging anyway: its own reason.
    assert at(segments=SEGMENT) == ("charge", "planned")
    assert at(mode="charge_now") == ("charge", "charge_now")
    assert at(soc=10.0, rules=Rules(low_soc_level=20)) == ("charge", "low_soc")
    assert at(soc=85.0, rules=Rules(keep_on=True)) == ("charge", "keep_on")
    # Never at Off, Pause, out of the plug, away or at a busy charger.
    assert at(mode="off") == ("released", "off")
    assert at(mode="pause") == ("pause", "paused")
    assert at(connected=False) == ("released", "unplugged")
    assert at(home=False) == ("released", "away")
    assert at(charger_free=False) == ("pause", "charger_busy")
    # Without it, as before.
    assert _decide(soc=80.0).reason == "full"
    assert _decide().reason == "waiting"
    # Warmed on its battery: the few percent under the target do not start it while it does; more, as before.
    assert (_decide(soc=78.0, warming=True).control, _decide(soc=78.0, warming=True).reason) == ("pause", "full")
    assert _decide(soc=78.0, warming=True, segments=SEGMENT).reason == "full"
    assert _decide(soc=70.0, warming=True, segments=SEGMENT).reason == "planned"
    assert _decide(soc=78.0, warming=True, mode="charge_now").reason == "charge_now"
    assert _decide(soc=78.0, warming=True, preheat=True).reason == "preheat"
