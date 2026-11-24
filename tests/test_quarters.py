"""The week plan's charges laid out in quarters: the car's plan when Insight steers (PLANREGLER.md, rule 1; 2.5.0b92)."""

from __future__ import annotations

from datetime import datetime, timedelta

from custom_components.ev_household_planner.quarters import lay_out

NIGHT = datetime(2026, 11, 25, 0, 0)


def price(moment: datetime) -> float:
    return {1: 2.24, 2: 2.17, 3: 2.16, 4: 2.14, 5: 2.15}.get(moment.hour, 3.0)


def test_the_week_plans_hours_in_quarters_and_nothing_chosen_again() -> None:
    """Franks Elroq: 26 points to Fast 80 % at 9.1 %/h of 82 kWh, three hours given by the week plan."""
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
    # 2 kWh at 9.6 an hour is 12.5 minutes: a quarter, from now.
    assert plan.segments[0] == (NIGHT + timedelta(hours=1, minutes=10), NIGHT + timedelta(hours=1, minutes=25))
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
    """2.5.0b94: planned again each minute while it charges, a quarter's charge still ends after its quarter."""
    parts = [(NIGHT + timedelta(hours=1), 2.0)]
    made = NIGHT + timedelta(hours=1)
    kw = {"soc": 10.0, "power": 9.6, "rate": lambda level: 9.6, "price_at": price, "made": made}
    plan = lay_out(parts, NIGHT + timedelta(hours=1, minutes=10), **kw)
    assert plan.segments == [(NIGHT + timedelta(hours=1), NIGHT + timedelta(hours=1, minutes=15))]
    assert lay_out(parts, NIGHT + timedelta(hours=1, minutes=20), **kw).segments == []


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
