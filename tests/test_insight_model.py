"""Insight's learning and expectations: pure functions."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pytest

from custom_components.ev_household_planner.insight_model import (
    DEFAULT_ERROR,
    DEFAULT_KWH_KM,
    CarOutlook,
    backtest,
    chance_cheaper,
    choose,
    corrected_price,
    cost_per_km,
    day_part,
    day_row,
    efficiency,
    forecast_correction,
    forecast_errors,
    forecast_made,
    forecast_pairs,
    forecast_quality,
    fresh_add,
    fresh_level,
    full_due_ahead,
    home_price,
    home_share,
    needs,
    night_price,
    quantile,
    score,
    tariff_tail,
    week_parity,
)

TODAY = date(2026, 11, 15)  # a Sunday
WEEK = [10.0, 20.0, 25.0, 15.0, 5.0, 5.0, 0.0]  # kWh from Monday
LIGHT = [4.0, 6.0, 8.0, 5.0, 3.0, 2.0, 0.0]


def history(days: int = 91, week: list[float] | None = None) -> list[tuple[date, float]]:
    start = TODAY - timedelta(days=days)
    return [(start + timedelta(days=i), (week or WEEK)[(start + timedelta(days=i)).weekday()]) for i in range(days)]


def car(name: str, soc: float, *, target: float = 48.0, days: int = 91, **extra: float) -> CarOutlook:
    return CarOutlook(name, soc, 60.0, target, history(days), TODAY, **extra)


def light(name: str, soc: float, **extra: object) -> CarOutlook:
    return CarOutlook(name, soc, 60.0, 48.0, history(91, LIGHT), TODAY, **extra)  # type: ignore[arg-type]


def test_efficiency_learns_the_mild_day_and_the_cold() -> None:
    assert efficiency({}) == (DEFAULT_KWH_KM, 0.0)
    days = {f"2026-06-{d:02d}": {"km": 100.0, "used": 15.0, "temp": 18.0} for d in range(1, 13)}
    days |= {f"2026-01-{d:02d}": {"km": 100.0, "used": 21.0, "temp": 0.0} for d in range(1, 13)}
    days["2026-03-01"] = {"km": 5.0, "used": 4.0, "temp": 3.0}  # too short to say anything
    days["2026-03-02"] = {"km": 100.0, "used": 90.0, "temp": 3.0}  # the battery fell for another reason
    base, slope = efficiency(days)
    assert base == 0.15
    assert round(slope, 3) == round(0.4 / 15, 3)
    assert cost_per_km(base, slope, 0.0) > cost_per_km(base, slope, 20.0) == cost_per_km(base, slope, None) == base
    # Too few cold days: no slope. Too few mild ones: the mean of them all.
    few = {f"2026-01-{d:02d}": {"km": 100.0, "used": 20.0, "temp": 0.0} for d in range(1, 9)}
    assert efficiency(few) == (0.2, 0.0)


def test_needs_are_km_at_the_days_temperature_or_what_the_battery_fell() -> None:
    days = {
        "2026-11-01": {"km": 100.0, "temp": 5.0},
        "2026-11-02": {"km": None, "used": 7.0},
        "2026-11-03": {"km": None, "used": None},
        "not a day": {"km": 1.0},
    }
    found = needs(days, 0.2, 0.01)
    assert [day for day, _ in found] == [date(2026, 11, 1), date(2026, 11, 2)]
    assert [round(value, 3) for _, value in found] == [22.0, 7.0]


def test_quantile_weighs_the_same_weekday_and_newer_weeks() -> None:
    assert quantile([], 0, 0.9, TODAY) is None
    past = history()
    # A weekday seen often enough is learned from its own days above all (rule 42): Wednesdays take 25 every week, so a
    # typical Wednesday is 25, and a Sunday the car stands still is 0. (Before, the same weekday was a third of the
    # weight: a typical Wednesday was 15, a Sunday 5.)
    assert quantile(past, 2, 0.5, TODAY) == 25.0
    assert quantile(past, 6, 0.5, TODAY) == 0.0
    assert quantile(past, 0, 1.0, TODAY) == 25.0
    # The other days still count for a quarter: at 90 % a Monday (10 every week) is 15, not Wednesday's 25.
    assert quantile(past, 0, 0.9, TODAY) == 15.0
    # Until a weekday has been seen PARITY_MIN times, it counts three times, as before.
    assert quantile(history(14), 1, 0.5, TODAY) == 15.0
    # A new habit counts for more than an old one.
    changed = [(day, 40.0 if (TODAY - day).days < 21 else value) for day, value in past]
    assert quantile(changed, 0, 0.9, TODAY) == 40.0


def test_a_cars_floor_and_how_long_it_can_wait() -> None:
    low = car("a", 20.0)
    assert not car("a", 20.0, days=10).ripe and low.ripe
    assert low.floor(1) == low.need(1, 0.9) + 6.0
    assert low.reach == 0
    # Monday's hard day is a Monday's (15), not Wednesday's 25 (rule 42): 46 kWh lasts two nights, then Wednesday.
    assert car("a", 46.0).reach == 2
    assert light("a", 46.0).reach == 4
    # A trip tomorrow that the pattern cannot know: the car must have it, but never more than its target.
    assert car("a", 20.0, known_need=40.0).floor(1) == 40.0
    assert car("a", 20.0, known_need=99.0).floor(1) == 48.0
    assert car("a", 20.0, known_need=40.0).floor(2) < 40.0
    assert car("a", 20.0, level=0.5).floor(1) < low.floor(1)
    assert low.as_dict()["floor_pct"] == round(low.floor(1) / 60 * 100)
    assert CarOutlook("a", 1.0, 0.0, 0.0, [], TODAY).as_dict()["floor_pct"] is None


def test_the_chance_of_a_cheaper_night() -> None:
    assert chance_cheaper(None, [1.0], []) == 0.0
    assert chance_cheaper(2.0, [None, 0.0], []) == 0.0
    assert chance_cheaper(2.0, [1.0], []) > 0.99
    assert chance_cheaper(1.0, [1.0], []) == 0.5
    assert chance_cheaper(1.0, [2.0], [0.1]) < 0.01
    # A worse forecast makes the same difference less certain.
    assert chance_cheaper(1.2, [1.0], [0.5]) < chance_cheaper(1.2, [1.0], [0.1])


def test_which_car_gets_the_charger() -> None:
    assert choose([car("a", 20.0, days=5)], 1.0, [], [])["reason"] == "learning"
    # One car is under its floor: it gets the charger. Both: the one that lacks most, and a warning.
    needed = choose([car("a", 20.0), car("b", 46.0)], 1.0, [1.0], [])
    assert (needed["pick"], needed["reason"], needed["both"]) == ("a", "needed", False)
    both = choose([car("a", 18.0), car("b", 15.0)], 1.0, [1.0], [])
    assert (both["pick"], both["both"]) == ("b", True)
    # Both are charged.
    assert choose([car("a", 48.0), car("b", 48.0)], 1.0, [1.0], [])["reason"] == "full"
    # Both can wait and a cheaper night is likely: no car tonight.
    wait = choose([light("a", 46.0), light("b", 47.0)], 2.0, [1.0, 1.0, 1.0], [])
    assert (wait["pick"], wait["wait"], wait["reason"]) == (None, True, "cheaper")
    # No cheaper night: the car that reaches its floor first, and of two alike the emptier one.
    soon = choose([light("a", 46.0), light("b", 47.0)], 1.0, [2.0, 2.0, 2.0], [])
    assert (soon["pick"], soon["wait"], soon["reason"]) == ("a", False, "soonest")
    # Both reach their floor tomorrow night: one of them is taken now.
    edge = car("a", 0.0)
    level = edge.floor(1) + 0.1
    apart = choose([car("a", level), car("b", level + 0.2)], 2.0, [1.0], [])
    assert (apart["pick"], apart["reason"]) == ("a", "apart")
    # A car alone waits as well.
    assert choose([light("a", 46.0)], 2.0, [1.0, 1.0, 1.0], [])["wait"] is True
    # Not every night: a car that has enough is not charged though no cheaper night comes.
    calm = choose([light("a", 46.0), light("b", 47.0)], 1.0, [2.0, 2.0, 2.0], [], every=False)
    assert (calm["pick"], calm["wait"], calm["reason"]) == (None, False, "enough")
    # ... and what must charge still does.
    assert choose([car("a", 20.0), car("b", 46.0)], 1.0, [1.0], [], every=False)["pick"] == "a"


def test_the_styles_go_from_bold_to_every_night() -> None:
    from custom_components.ev_household_planner.insight_model import DEFAULT_STYLE, STYLES

    assert len(STYLES) == 11 and STYLES[DEFAULT_STYLE]["every"] is False and STYLES[-1]["every"] is True
    floors = [car("a", 30.0, level=s["level"], reserve=s["reserve"]).floor(1) for s in STYLES[:10]]
    assert floors == sorted(floors), "each step keeps more"
    # Counting the days after tomorrow as typical days lets a car wait longer.
    assert car("a", 46.0, rest=0.5).reach >= car("a", 46.0).reach


def test_the_nights_price_is_its_cheapest_hours() -> None:
    prices = {"2026-11-15": [3.0] * 21 + [2.0, 2.0, 2.0], "2026-11-16": [1.0, 1.0, None] + [5.0] * 21}
    assert night_price(prices, TODAY, 21, 7) == round((1 + 1 + 2) / 3, 4)
    assert night_price(prices, TODAY, 0, 6) == 3.0
    assert night_price(prices, TODAY + timedelta(days=5), 21, 7) is None


def test_the_forecasts_error_is_learned_for_each_day_ahead() -> None:
    assert forecast_errors({}, {}) == list(DEFAULT_ERROR)
    forecasts = {
        "2026-11-10": {"start": "2026-11-11T00:00:00", "prices": [1.1, 0.9] * 30 + [None]},
        "bad": {"start": "nothing", "prices": [1.0]},
    }
    prices = {f"2026-11-{d}": [1.0] * 24 for d in (11, 12, 13)}
    prices["2026-11-13"][11] = 0.0  # a price near nothing is left out
    errors = forecast_errors(forecasts, prices)
    assert errors[0] == 0.1
    assert errors[1:] == list(DEFAULT_ERROR[1:])


def _biased(days: int, bias: float, *, noise: float = 0.0) -> tuple[dict[str, Any], dict[str, list[float | None]]]:
    """A month of prices and of forecasts made each day for the day after tomorrow, ``bias`` kr under the price."""
    first = date(2026, 11, 1)
    prices: dict[str, list[float | None]] = {}
    forecasts: dict[str, Any] = {}
    for i in range(days + 3):
        day = first + timedelta(days=i)
        prices[day.isoformat()] = [
            2.5 + (1.5 if 17 <= h <= 20 else 0.0) + noise * ((h * 7 + i) % 5 - 2) for h in range(24)
        ]
    for i in range(days):
        made = first + timedelta(days=i)
        start = datetime.combine(made + timedelta(days=2), datetime.min.time())
        target = prices[(made + timedelta(days=2)).isoformat()]
        forecasts[made.isoformat()] = {"start": start.isoformat(), "prices": [p - bias for p in target]}
    return forecasts, prices


def test_the_forecast_is_corrected_by_what_it_was_off() -> None:
    """PLANREGLER.md, rule 19: Insight corrects the forecast by what it has been off, the newest days the most."""
    assert forecast_correction([], date(2026, 12, 1))[0] == (0.0, 0.0, 0.0)
    forecasts, prices = _biased(30, 1.4, noise=0.1)
    pairs = forecast_pairs(forecasts, prices)
    assert {pair.lead for pair in pairs} == {2}
    table = forecast_correction(pairs, date(2026, 12, 4))
    # Each lead and part of the day: nearly all of the 1.4 kr (a little is held back until more days are known).
    assert all(1.2 < value <= 1.4 for row in table for value in row)
    assert corrected_price(1.0, 2, 3, table) == round(1.0 + table[1][day_part(3)], 4)
    quality = forecast_quality(forecasts, prices, date(2026, 12, 4))
    assert quality["raw"] == pytest.approx(1.4, abs=0.01)
    assert quality["fixed"] < 0.4
    lead = quality["leads"][1]
    assert lead["hours"] > 0 and lead["fixed"] < lead["raw"] / 3
    assert quality["history"] and quality["history"][-1]["fixed"] > quality["history"][-1]["raw"]
    # Only what was known the day a forecast was made corrects it: the first forecast is not corrected at all.
    first = quality["history"][0]
    assert first["fixed"] == first["raw"]
    # Two days of comparisons correct less than a month does.
    few = forecast_correction(forecast_pairs(*_biased(2, 1.4)), date(2026, 11, 6))
    assert 0 < few[1][0] < table[1][0]


def test_the_corrected_forecasts_error_counts_its_bias() -> None:
    """A forecast that is always far off is not sure: before 2.5.2b1 only its spread counted."""
    forecasts, prices = _biased(30, 1.4)
    raw = 1.4 / ((2.5 * 20 + 4.0 * 4) / 24)
    error = forecast_quality(forecasts, prices)["errors"][1]
    # The first forecasts were not corrected yet: their bias counts, and the corrected ones bring it down.
    assert 0.03 < error < raw


def test_the_ledger_is_scored_against_what_happened() -> None:
    assert score({}, {}, {}, {}, (21, 7)) == {
        "scored": 0,
        "hits": 0,
        "rate": None,
        "waits": 0,
        "saved": 0.0,
        "ripe": False,
    }
    evenings = [date(2026, 10, 1) + timedelta(days=i) for i in range(25)]
    ledger = {
        day.isoformat(): {"wait": i == 0, "cars": {"a": {"p90": 10.0, "ripe": True}, "b": {"p90": None}}}
        for i, day in enumerate(evenings)
    }
    ledger["odd"] = {}
    actual = {"a": {day + timedelta(days=1): 12.0 if i < 2 else 8.0 for i, day in enumerate(evenings)}}
    prices = {"2026-10-01": [2.0] * 24, "2026-10-02": [2.0] * 21 + [1.0] * 3, "2026-10-03": [1.0] * 24}
    days = {"a": {"2026-10-02": {"charged": 10.0}}}
    result = score(ledger, days, prices, actual, (21, 7))
    assert (result["scored"], result["hits"], result["rate"]) == (25, 23, 0.92)
    assert (result["waits"], result["saved"], result["ripe"]) == (1, 10.0, True)


def test_the_last_days_against_what_was_expected() -> None:
    assert backtest(history(10), TODAY) == ([], [])
    rows, held = backtest(history(), TODAY, days=14)
    assert len(rows) == 14 and rows[0]["p10"] <= rows[0]["p90"]
    assert [level["said"] for level in held] == [0.5, 0.6, 0.7, 0.8, 0.9]
    assert held[0]["hit"] <= held[-1]["hit"] <= 1.0


def test_the_hours_a_car_is_home_and_its_prices_by_day_too() -> None:
    """At work on weekdays from 8 to 16, home at the weekend: the sunny noon counts only on Saturday and Sunday."""
    first = TODAY - timedelta(days=28)
    trips = []
    for ago in range(28):
        day = first + timedelta(days=ago)
        if day.weekday() < 5:
            trips.append(
                (
                    datetime(day.year, day.month, day.day, 8),
                    datetime(day.year, day.month, day.day, 8, 30),
                    "home",
                    "work",
                )
            )
            trips.append(
                (
                    datetime(day.year, day.month, day.day, 16),
                    datetime(day.year, day.month, day.day, 16, 30),
                    "work",
                    "home",
                )
            )
        elif ago % 7 == 5:
            # A short trip on Saturdays that does not leave home is not away.
            trips.append(
                (datetime(day.year, day.month, day.day, 10), datetime(day.year, day.month, day.day, 11), None, None)
            )
    share = home_share(trips, first, TODAY - timedelta(days=1))
    assert share[0][12] == 0.0 and share[0][8] == 0.0 and share[0][16] == 1.0 and share[0][3] == 1.0
    assert share[5][12] == 1.0 and share[6][12] == 1.0
    # Cheap at noon, dear at night.
    day = [2.0] * 24
    day[11:15] = [0.5] * 4
    prices = {(TODAY + timedelta(days=ahead)).isoformat(): list(day) for ahead in range(4)}
    monday, saturday = datetime(2026, 11, 16, 7), datetime(2026, 11, 21, 7)
    assert home_price(prices, monday, monday + timedelta(days=1), share) == 2.0
    assert home_price(prices, saturday - timedelta(days=5), saturday - timedelta(days=4), None) == 0.5
    sunday = datetime(2026, 11, 15, 7)
    assert home_price(prices, sunday, sunday + timedelta(days=1), share) == 0.5
    assert home_price(prices, monday, monday + timedelta(hours=2), share) is None
    # The nights are alike, but the car is home on a cheap noon to come: it waits for it.
    same = choose([light("a", 46.0)], 1.0, [1.0, 1.0, 1.0], [])
    assert same["wait"] is False
    sunny = choose([light("a", 46.0, now_price=2.0, later=[0.5, 0.5, 0.5])], 1.0, [1.0, 1.0, 1.0], [])
    assert (sunny["wait"], sunny["reason"]) == (True, "cheaper")
    # Two cars wait only when each has a cheaper time of its own to come.
    mixed = [light("a", 46.0, now_price=2.0, later=[0.5, 0.5, 0.5]), light("b", 47.0, now_price=1.0, later=[2.0] * 3)]
    assert choose(mixed, 1.0, [1.0, 1.0, 1.0], [])["wait"] is False
    assert light("a", 46.0, now_price=2.0, later=[0.5]).as_dict()["later"] == [0.5]


def test_the_careful_steps_are_fitted_to_one_more_night_a_week_each() -> None:
    """Steps 0-9 are about half a night a week apart on the household's own days; every night stays last."""
    from itertools import pairwise

    from custom_components.ev_household_planner.insight_model import STYLES, fitted_styles, nights_a_week

    # Two cars, a working week with a long Friday, 90 days.
    week_a = [9.0, 9.5, 8.0, 10.0, 22.0, 3.0, 2.0]
    week_b = [4.0, 5.0, 4.5, 6.0, 5.0, 12.0, 1.0]
    cars = [
        {
            "used": [week_a[d % 7] * (1 + 0.15 * ((d * 7) % 5 - 2) / 2) for d in range(90)],
            "cap": 60.0,
            "full": 48.0,
            "weekday": 0,
        },
        {
            "used": [week_b[d % 7] * (1 + 0.2 * ((d * 3) % 5 - 2) / 2) for d in range(90)],
            "cap": 40.0,
            "full": 32.0,
            "weekday": 0,
        },
    ]
    steps = fitted_styles(cars)
    assert steps is not None and len(steps) == 11
    assert steps[-1] == STYLES[-1]
    nights = [nights_a_week(step, cars) for step in steps[:10]]
    assert all(b >= a for a, b in pairwise(nights))
    gaps = [b - a for a, b in pairwise(nights)]
    assert max(gaps) <= 1.1
    # From the boldest the household can have to half a night under every night.
    assert nights[-1] - nights[0] >= 2.5
    # Too few days: the fixed steps are used.
    assert fitted_styles([{**cars[0], "used": cars[0]["used"][:10]}]) is None


def test_even_and_odd_weeks_are_learned_apart_once_seen() -> None:
    """A car at work on Mondays 8-16 in even weeks only, home on Mondays of the odd weeks; it drives 30 kWh on an even
    Monday and 2 kWh on an odd one. With its even and odd weeks apart, each Monday is learned for its kind of week;
    without, both are one Monday. Until a weekday of a kind of week has been seen 3 times, the weekday counts
    (PLANREGLER.md rule 20; GitHub #48)."""

    def trips(first: date, days: int) -> list[tuple[datetime, datetime, str, str]]:
        out = []
        for ago in range(days):
            day = first + timedelta(days=ago)
            if day.weekday() == 0 and week_parity(day) == 0:
                out.append(
                    (
                        datetime(day.year, day.month, day.day, 8),
                        datetime(day.year, day.month, day.day, 8, 30),
                        "home",
                        "work",
                    )
                )
                out.append(
                    (
                        datetime(day.year, day.month, day.day, 16),
                        datetime(day.year, day.month, day.day, 16, 30),
                        "work",
                        "home",
                    )
                )
        return out

    first = TODAY - timedelta(days=56)
    plain = home_share(trips(first, 56), first, TODAY - timedelta(days=1))
    apart = home_share(trips(first, 56), first, TODAY - timedelta(days=1), parity=True)
    assert len(plain) == 7 and plain[0][12] == 0.5
    assert len(apart) == 14 and apart[0][12] == 0.0 and apart[7][12] == 1.0
    even_monday, odd_monday = datetime(2026, 11, 23, 12), datetime(2026, 11, 16, 12)
    assert week_parity(even_monday.date()) == 0 and week_parity(odd_monday.date()) == 1
    assert day_row(apart, even_monday)[12] == 0.0 and day_row(apart, odd_monday)[12] == 1.0
    assert day_row(plain, even_monday)[12] == day_row(plain, odd_monday)[12] == 0.5
    # Two weeks: each Monday seen once in its kind of week, so the Monday counts, both kinds together.
    short = TODAY - timedelta(days=14)
    early = home_share(trips(short, 14), short, TODAY - timedelta(days=1), parity=True)
    assert early[0] == early[7] == home_share(trips(short, 14), short, TODAY - timedelta(days=1))[0]

    history = []
    for ago in range(1, 57):
        day = TODAY - timedelta(days=ago)
        history.append((day, (30.0 if week_parity(day) == 0 else 2.0) if day.weekday() == 0 else 5.0))
    history.sort()
    both = CarOutlook("a", 40.0, 75.0, 60.0, history, TODAY)
    split = CarOutlook("a", 40.0, 75.0, 60.0, history, TODAY, parity=True)
    # Tomorrow is an odd Monday (a short one), the Monday after an even one (a long one). Together, every Monday is
    # counted as the long one.
    assert split.need(1, 0.9) == 5.0 and split.need(8, 0.9) == 30.0
    assert both.need(1, 0.9) == both.need(8, 0.9) == 30.0
    assert quantile(history[-14:], 0, 0.5, TODAY, parity=1) == quantile(history[-14:], 0, 0.5, TODAY)


def test_the_newest_day_lifts_the_forecast_at_once() -> None:
    """PLANREGLER.md, rule 19 B (the owner 7/12, 2.5.2b17): the newest day with the morning's forecast and its prices
    says at once how far off the corrected forecast is now; the days after it get it, 30 % less for each day on."""
    none = ((0.0, 0.0, 0.0),) * 6
    morning = {
        "made": "2026-12-06",
        "start": "2026-12-07T00:00:00+01:00",
        "prices": [0.9 if hour < 6 or hour >= 21 else 2.2 if hour < 17 else 3.0 for hour in range(24)] + [1.0] * 48,
    }
    published = [2.5 if hour < 6 or hour >= 21 else 3.2 if hour < 17 else 4.6 for hour in range(24)]
    # Not yet published: nothing to go by.
    assert fresh_level({"2026-12-06e": morning}, {}, none) is None
    # An evening forecast (no "e") is not the morning's.
    assert fresh_level({"2026-12-06": morning}, {"2026-12-07": published}, none) is None
    level = fresh_level({"2026-12-06e": morning}, {"2026-12-07": published}, none)
    assert level is not None and level[0] == date(2026, 12, 7)
    assert level[1] == pytest.approx((1.6, 1.0, 1.6))
    # The learned correction is taken off first: only what is left is added.
    learned = ((0.5, 0.2, 0.3),) * 6
    assert fresh_level({"2026-12-06e": morning}, {"2026-12-07": published}, learned)[1] == pytest.approx(
        (1.1, 0.8, 1.3)
    )
    # The days after it: all of it the next day, 30 % less each day after; nothing on the day itself or before.
    assert fresh_add(level, date(2026, 12, 8), 3) == pytest.approx(1.6)
    assert fresh_add(level, date(2026, 12, 9), 3) == pytest.approx(1.12)
    assert fresh_add(level, date(2026, 12, 10), 12) == pytest.approx(0.49)
    assert fresh_add(level, date(2026, 12, 7), 3) == 0.0
    assert fresh_add(None, date(2026, 12, 8), 3) == 0.0
    # A newer day wins over an older one; too few hours known is no day.
    older = {**morning, "made": "2026-12-05", "start": "2026-12-06T00:00:00+01:00"}
    both = fresh_level(
        {"2026-12-05e": older, "2026-12-06e": morning}, {"2026-12-06": published, "2026-12-07": published}, none
    )
    assert both is not None and both[0] == date(2026, 12, 7)
    assert fresh_level({"2026-12-06e": morning}, {"2026-12-07": published[:12]}, none) is None


def test_a_forecast_is_as_old_after_midnight_as_it_was_before() -> None:
    """PLANREGLER.md, rule 19 (12/12, 2.5.2b22): the correction goes by how many days a forecast reaches from the day it
    was made. After midnight the forecast in hand is yesterday's, until the morning's comes: the same hour costs the
    same at 23.00 as at 02.00 (it moved the Tesla's night charge to Sunday, 0.37 kr. cheaper at 00.00)."""
    table = (
        (0.2704, 0.1781, 0.0697),
        (0.6411, 0.5833, 0.2906),
        (0.7338, 0.5619, 0.5538),
        (0.8262, 0.6716, 0.5954),
        (0.9538, 0.831, 0.8149),
        (1.0275, 0.9912, 1.0756),
    )
    kept = {"2026-12-11": {"made": "2026-12-11"}, "2026-12-11e": {"made": "2026-12-11"}}
    friday, saturday, sunday = date(2026, 12, 11), date(2026, 12, 12), date(2026, 12, 13)
    for day in (sunday, date(2026, 12, 15)):
        evening = corrected_price(1.5, (day - forecast_made(kept, friday)).days, 2, table)
        night = corrected_price(1.5, (day - forecast_made(kept, saturday)).days, 2, table)
        assert night == evening
    assert corrected_price(1.5, (sunday - forecast_made(kept, saturday)).days, 2, table) == pytest.approx(2.1411)
    # The morning's forecast has come: from today.
    kept["2026-12-12e"] = {"made": "2026-12-12"}
    assert forecast_made(kept, saturday) == saturday
    # None kept from yesterday or today (Insight just turned on): today, as before.
    assert forecast_made({}, saturday) == saturday
    assert forecast_made({"2026-12-08": {"made": "2026-12-08"}}, saturday) == saturday
    # A forecast kept for a day after today (a clock that went back) is not taken.
    assert forecast_made({"2026-12-13": {"made": "2026-12-13"}}, saturday) == saturday


def test_a_forecasts_tail_of_the_tariffs_alone_is_no_price() -> None:
    """PLANREGLER.md, rule 19c (the owner 7/12, 2.5.2b17): where Carnot's forecast ends, Energi Data Service fills the
    rest with the tariffs alone. That tail is no price; cheap power, which varies and ends, is never taken for it."""
    tariffs = [0.251 if hour < 6 or hour >= 21 else 0.68 if 17 <= hour <= 20 else 0.359 for hour in range(24)]
    market = [1.2 + 0.03 * ((hour * 7) % 11) for hour in range(60)]
    # The owner's sensor 7/12: a real forecast, then a day and a half of the tariffs' three steps to the end.
    forecast = market + tariffs[21:] + tariffs + tariffs[:9]
    assert tariff_tail(forecast, 2.4) == 60
    # A real forecast to the end: no tail.
    assert tariff_tail(market, 2.4) == len(market)
    # Cheap power at night (spot 0 for six hours), then a real price again: not a tail.
    assert tariff_tail(market + tariffs[:6] + market[:12], 2.4) == 78
    # Shorter than 12 hours at the end: not taken for it.
    assert tariff_tail(market + tariffs[:9], 2.4) == 69
    # A negative or varying price at the end is never cut.
    assert tariff_tail(market + [-0.05 - 0.01 * hour for hour in range(20)], 2.4) == 80
    assert tariff_tail([], 2.4) == 0
    # A flat price at or above the mean of the prices known is no spot price of nothing; without them, nothing is cut.
    assert tariff_tail(market + [2.4] * 24, 2.4) == 84
    assert tariff_tail(forecast) == len(forecast)


def test_a_full_charge_is_due_from_the_day_before() -> None:
    """PLANREGLER.md, rule 21 (the owner 7/12, 2.5.2b18): a full charge every 7 days is due from the day before the
    7th, so 100 % the night before counts and the week plan does not fill to 100 % two nights in a row."""
    monday = date(2026, 12, 7)
    # Full on Wednesday 2/12, every 7 days: due on Wednesday 9/12, so from Tuesday 8/12: Monday night counts.
    assert full_due_ahead("2026-12-02", 7, monday) == 1
    # Never seen, or not readable: due today.
    assert full_due_ahead(None, 7, monday) == 0
    assert full_due_ahead("odd", 7, monday) == 0
    # Every day: due today again; long overdue: in the past (the plan takes it at once).
    assert full_due_ahead("2026-12-06", 1, monday) == -1
    assert full_due_ahead("2026-11-20", 7, monday) < 0
    assert full_due_ahead("2026-12-06", 14, monday) == 12
