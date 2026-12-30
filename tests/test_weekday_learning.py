"""Fix 3: a weekday's own days decide its hard day (proposed rule, handoff/PROPOSAL-fix3.md).

A car that drives 80 km on weekdays and 200 km every Saturday: before the fix the same weekday weighed three times
another day, so Saturdays were a third of the weight whatever was seen. At a level under about two thirds (the level the
fitted steps mostly choose) Saturday was planned as a weekday, and the car left with 27 % for a trip of 57 %; at 90 %
the Saturday was every weekday's hard day.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from custom_components.ev_household_planner.insight_model import (
    OWN_SHARE,
    PARITY_MIN,
    CarOutlook,
    quantile,
    week_parity,
)
from custom_components.ev_household_planner.weekplan import Hour, WeekCar, plan_week

TODAY = date(2026, 10, 23)  # a Friday
KWH_KM = 0.17
WEEKDAY, SATURDAY, SUNDAY = 80 * KWH_KM, 200 * KWH_KM, 30 * KWH_KM


def days(count: int, saturday: float = SATURDAY, *, every: int = 1) -> list[tuple[date, float]]:
    """The probe's driving, ``count`` days back: a long Saturday every ``every`` weeks (by the ISO week)."""
    out = []
    for ago in range(count, 0, -1):
        day = TODAY - timedelta(days=ago)
        if day.weekday() == 5:
            value = saturday if day.isocalendar().week % every == 0 else WEEKDAY
        else:
            value = SUNDAY if day.weekday() == 6 else WEEKDAY
        out.append((day, value))
    return out


@pytest.mark.parametrize("count", [40, 90, 365])
@pytest.mark.parametrize("level", [0.6, 0.65, 0.7, 0.8, 0.9, 0.95])
def test_a_long_weekday_every_week_is_that_weekdays_hard_day(count: int, level: float) -> None:
    history = days(count)
    # Saturday is the long day at every level the steps use; the other days stay their own.
    assert quantile(history, 5, level, TODAY) == SATURDAY
    assert quantile(history, 5, 0.5, TODAY) == SATURDAY  # a typical Saturday too
    if level <= 0.9:
        assert quantile(history, 0, level, TODAY) == WEEKDAY  # Monday is not lifted to the Saturday


def test_the_week_plan_has_the_car_ready_for_its_long_saturday() -> None:
    """The probe's Friday evening: 4.1 kWh in the car. Before the fix the plan asked 13.6 + 3 kWh for Saturday."""
    now = datetime(2026, 10, 23, 17)
    history = days(90)
    outlook = CarOutlook("car", 4.1, 60.0, 60.0, history, TODAY)
    level, reserve = 0.6, 0.05 * 60
    hours = [Hour(now + timedelta(hours=h), 1.0 + (0.5 if 17 <= (17 + h) % 24 < 21 else 0.0)) for h in range(168)]
    day_of = [((now + timedelta(hours=h)).date() - TODAY).days for h in range(168)]
    hard = [0.0, *(outlook.need(d, level) for d in range(1, 9))]
    typical = [0.0, *(outlook.need(d, 0.5) for d in range(1, 9))]
    ready = [hour.start.hour == 7 for hour in hours]
    car = WeekCar(
        vehicle_id="car",
        capacity=60.0,
        soc=4.1,
        power=11.0,
        minimum=0.0,
        preferred=[48.0] * 168,
        hard=hard,
        typical=typical,
        reserve=reserve,
        home=[not 7 <= hour.start.hour < 16 for hour in hours],
        gone=list(ready),
        ready=ready,
        top=48.0,
        ripe=True,
        plugged=True,
        required=[0.0] * 9,
        required_at=[0.0] * 168,
        off_days=[False] * 9,
    )
    week = plan_week([car], hours, day_of, keep=True, holder="car")["car"]
    saturday = next(hour for hour, day, _need in week.leaves if day == 1)
    assert hard[1] == SATURDAY
    assert week.soc_typical[saturday - 1] >= SATURDAY + reserve - 0.05
    assert not week.short


def test_a_trip_now_and_then_is_not_asked_of_every_week() -> None:
    """A long Saturday one week in four: not a typical Saturday, nor a hard one at the bold and middle levels."""
    history = days(90, 250 * KWH_KM, every=4)
    assert quantile(history, 5, 0.5, TODAY) == WEEKDAY
    assert quantile(history, 5, 0.7, TODAY) == WEEKDAY
    # At the careful levels it is: a Saturday takes it a quarter of the time, more than 10 % (the level's promise).
    assert quantile(history, 5, 0.9, TODAY) == 250 * KWH_KM


def test_until_a_weekday_is_seen_often_enough_it_counts_three_times() -> None:
    """Before PARITY_MIN Saturdays, the weekday counts three times another day, as before the fix."""
    history = days(14)  # two Saturdays
    assert sum(day.weekday() == 5 for day, _ in history) < PARITY_MIN
    assert quantile(history, 5, 0.6, TODAY) == WEEKDAY
    assert quantile(history, 5, 0.9, TODAY) == SATURDAY
    assert 0.5 < OWN_SHARE < 1.0


def test_alternate_weeks_are_still_learned_apart() -> None:
    """Rule 20: with "lige og ulige uger" each kind of Saturday is its own, once seen PARITY_MIN times."""
    history = days(90, every=2)
    even = next(TODAY + timedelta(days=d) for d in range(1, 15) if (TODAY + timedelta(days=d)).weekday() == 5)
    if week_parity(even) != 0:
        even += timedelta(days=7)
    odd = even + timedelta(days=7)
    split = CarOutlook("car", 40.0, 60.0, 60.0, history, TODAY, parity=True)
    assert split.need((even - TODAY).days, 0.6) == SATURDAY
    assert split.need((odd - TODAY).days, 0.6) == WEEKDAY
    # Together (the default), half the Saturdays are long: a hard Saturday is the long one, a typical one is not.
    both = CarOutlook("car", 40.0, 60.0, 60.0, history, TODAY)
    assert both.need((odd - TODAY).days, 0.7) == SATURDAY


def test_one_long_day_is_a_hard_day_only_at_the_careful_levels_and_not_for_long() -> None:
    """A single 250 km Tuesday (the household did not put it in as a trip): known trade-off of rule 42.

    With 90 days logged it is never a hard day at the bold and middle levels, at 90 % only the week after, and at
    95 % for as long as it is in the log (one Tuesday of 13 is more than 5 %). With only 28 days logged one Tuesday is a
    quarter of the Tuesdays: from 80 % the week after, and at 90 % for weeks.
    """
    long_day = 250 * KWH_KM

    def log(count: int, ago: int) -> list[tuple[date, float]]:
        return [(TODAY - timedelta(days=a), long_day if a == ago else WEEKDAY) for a in range(count, 0, -1)]

    tuesday = 1
    assert [quantile(log(90, 3), tuesday, p, TODAY) for p in (0.6, 0.7, 0.8, 0.9, 0.95)] == [
        WEEKDAY,
        WEEKDAY,
        WEEKDAY,
        long_day,
        long_day,
    ]
    assert quantile(log(90, 10), tuesday, 0.9, TODAY) == WEEKDAY
    assert quantile(log(90, 45), tuesday, 0.95, TODAY) == long_day
    assert quantile(log(28, 3), tuesday, 0.8, TODAY) == long_day
    assert quantile(log(28, 10), tuesday, 0.8, TODAY) == WEEKDAY
    assert quantile(log(28, 24), tuesday, 0.9, TODAY) == long_day
