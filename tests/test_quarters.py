"""The week plan's charges laid out in quarters: the car's plan when Insight steers (PLANREGLER.md, rule 1; 2.5.0b92)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from custom_components.ev_household_planner.quarters import driven, lay_out, remaining

NIGHT = datetime(2026, 11, 25, 0, 0)


def price(moment: datetime) -> float:
    return {1: 2.24, 2: 2.17, 3: 2.16, 4: 2.14, 5: 2.15}.get(moment.hour, 3.0)


def test_the_week_plans_hours_in_quarters_and_nothing_chosen_again() -> None:
    """A tester's car: 26 points to Fast 80 % at 9.1 %/h of 82 kWh, three hours given by the week plan."""
    parts = [(NIGHT + timedelta(hours=h), 7.46) for h in (3, 4)] + [(NIGHT + timedelta(hours=5), 6.4)]
    plan = lay_out(parts, NIGHT - timedelta(hours=3), soc=44.3, power=8.31, rate=lambda level: 7.46, price_at=price)
    starts = [(s.hour, s.minute, e.hour, e.minute) for s, e in plan.segments]
    # Three whole hours: the last one's 6.4 kWh at 7.46 kWh an hour is 52 minutes, a whole hour in quarters.
    assert starts == [(3, 0, 6, 0)]
    assert plan.minutes == 180 and plan.battery_kwh == 7.46 * 2 + 6.4
    assert abs(plan.grid_kwh - 8.31 * 3) < 1e-6


def test_a_part_hour_begins_at_its_start_and_a_started_hour_at_now() -> None:
    parts = [(NIGHT + timedelta(hours=1), 2.0), (NIGHT + timedelta(hours=4), 9.6)]
    plan = lay_out(
        parts, NIGHT + timedelta(hours=1, minutes=10), soc=10.0, power=9.6, rate=lambda level: 9.6, price_at=price
    )
    # 2 kWh at 9.6 an hour is 12.5 minutes: from now, and to the minute in the hour under way (2.5.0b96).
    assert plan.segments[0] == (NIGHT + timedelta(hours=1, minutes=10), NIGHT + timedelta(hours=1, minutes=23))
    assert plan.segments[1] == (NIGHT + timedelta(hours=4), NIGHT + timedelta(hours=5))
    # An hour gone by is not laid out.
    assert (
        len(
            lay_out(
                parts, NIGHT + timedelta(hours=3), soc=10.0, power=9.6, rate=lambda level: 9.6, price_at=price
            ).segments
        )
        == 1
    )


def test_a_part_of_an_hour_does_not_move_on_with_the_clock() -> None:
    """2.5.0b94/b96: planned again each minute while it charges, a quarter's charge ends when it is charged."""
    parts = [(NIGHT + timedelta(hours=1), 2.0)]
    kw = {"soc": 10.0, "power": 9.6, "rate": lambda level: 9.6, "price_at": price, "running": True}
    at = NIGHT + timedelta(hours=1, minutes=10)
    # Ten minutes at 9.6 kW are 1.6 kWh: 0.4 kWh are left, three minutes.
    plan = lay_out(remaining(parts, 0.4, at), at, **kw)
    assert plan.segments == [(at, at + timedelta(minutes=3))]
    assert lay_out(remaining(parts, 0.0, at + timedelta(minutes=3)), at + timedelta(minutes=3), **kw).segments == []


def test_what_was_charged_is_taken_from_the_hour_under_way_not_from_its_start() -> None:
    """25/11 16:37: the Mercedes stopped at 22 % of 28 %. The rest of the hour was laid from the hour's start."""
    hour = datetime(2026, 11, 25, 16, 0)
    parts = [(hour, 8.0)]
    kw = {"soc": 10.0, "power": 9.6, "rate": lambda level: 9.6, "price_at": price, "running": True}
    at = hour + timedelta(minutes=30)
    plan = lay_out(remaining(parts, 4.0, at), at, **kw)
    # 4 kWh still to charge at 9.6 kWh an hour: 25 minutes from now, not from 16:07.
    assert plan.segments == [(at, at + timedelta(minutes=25))]
    assert plan.battery_kwh == 4.0


def test_the_hours_to_come_keep_theirs() -> None:
    """The Tesla's night: 5 kWh charged in the first hour leaves the later hours as the week plan had them."""
    parts = [(NIGHT, 7.98), (NIGHT + timedelta(hours=2), 9.37), (NIGHT + timedelta(hours=3), 9.37)]
    left = remaining(parts, 7.98 + 9.37 + 9.37 - 5.0, NIGHT + timedelta(minutes=32))
    assert [(start.hour, round(kwh, 2)) for start, kwh in left] == [(0, 2.98), (2, 9.37), (3, 9.37)]
    # An hour that has passed is not charged later: the week plan gives its energy a new hour.
    late = remaining(parts, 7.98 + 9.37 + 9.37, NIGHT + timedelta(hours=1, minutes=5))
    assert [(start.hour, round(kwh, 2)) for start, kwh in late] == [(2, 9.37), (3, 9.37)]
    # More is needed than the plan has: the plan as it is.
    assert remaining(parts, 99.0, NIGHT) == sorted(parts)


def test_three_minutes_at_the_end_of_an_hour_are_not_started() -> None:
    """25/11 16:57: the Mercedes was started for three minutes and stopped at 17:00."""
    hour = datetime(2026, 11, 25, 16, 0)
    at = hour + timedelta(minutes=57)
    kw = {"soc": 10.0, "power": 9.6, "rate": lambda level: 9.6, "price_at": price}
    assert lay_out([(hour, 2.0)], at, **kw).segments == []
    # A car charging keeps its last minutes, and minutes that run on into the next hour are a start like any other.
    assert lay_out([(hour, 2.0)], at, running=True, **kw).segments == [(at, hour + timedelta(hours=1))]
    on = lay_out([(hour, 2.0), (hour + timedelta(hours=1), 9.6)], at, **kw)
    assert on.segments == [(at, hour + timedelta(hours=2))]
    # Early in the hour a short charge is started: only the end of an hour is left alone.
    assert lay_out([(hour, 2.0)], hour + timedelta(minutes=5), **kw).segments == [
        (hour + timedelta(minutes=5), hour + timedelta(minutes=18))
    ]


def test_one_period_when_the_car_is_set_to_it() -> None:
    """GitHub #33: "Sammenhængende" is one period, also when Insight steers."""
    parts = [(NIGHT + timedelta(hours=h), 9.6) for h in (2, 4)]
    plan = lay_out(
        parts,
        NIGHT,
        soc=10.0,
        power=9.6,
        rate=lambda level: 9.6,
        price_at=price,
        continuous=True,
        latest=NIGHT + timedelta(hours=6),
    )
    assert len(plan.segments) == 1
    start, end = plan.segments[0]
    assert end - start == timedelta(hours=2) and start >= NIGHT + timedelta(hours=2)
    # Clear of the other car's hours.
    plan = lay_out(
        parts,
        NIGHT,
        soc=10.0,
        power=9.6,
        rate=lambda level: 9.6,
        price_at=price,
        continuous=True,
        latest=NIGHT + timedelta(hours=6),
        avoid=[(NIGHT + timedelta(hours=3), NIGHT + timedelta(hours=4))],
    )
    assert all(not (s < NIGHT + timedelta(hours=4) and NIGHT + timedelta(hours=3) < e) for s, e in plan.segments)


def test_the_driving_within_a_stay_is_charged_for_and_not_taken_from_the_first_hours() -> None:
    """PLANREGLER.md, rule 1 (2.5.0b102). 27/11: the Tesla at 14.8 % of 60 kWh, to be full on Sunday at 10, with
    Saturday's driving (6.35 kWh) inside the stay. The car's plan left out Saturday noon and a part of the evening."""
    saturday = datetime(2026, 11, 28, 12)
    parts = [(saturday, 3.384), (saturday + timedelta(hours=11), 9.058)] + [
        (saturday + timedelta(hours=14 + h), kwh) for h, kwh in enumerate((7.936, 9.058, 9.058, 9.058, 9.913))
    ]
    at = datetime(2026, 11, 27, 14, 34)
    want = (100 - 14.8) / 100 * 60
    # As it was: what the hours hold over the battery's gain was taken for charged, from the first hours.
    assert remaining(parts, want, at)[0][0] == saturday + timedelta(hours=11)
    extra = driven(parts, want)
    assert extra == pytest.approx(6.345, abs=0.01)
    assert remaining(parts, want + extra, at) == parts
    # What the car has charged since the plan was made is still taken from the first hours (2.5.0b96).
    charged = 2.0
    left = remaining(parts, want - charged + extra, at)
    assert left[0] == (saturday, pytest.approx(1.384)) and left[1:] == parts[1:]
    # A stay with no driving in it: nothing more than the battery's gain.
    assert driven(parts[:2], 12.442) == 0.0
