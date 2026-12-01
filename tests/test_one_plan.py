"""One plan (PLANREGLER.md, rules 1-3; 2.5.0b82): with the week plan steering, the car's own plan is the week's.

Tonight's case (24/11): two cars at one charger, the night the cable is not moved in from 20 to 07. One car is
plugged in and has the night. The other is not, is under its minimum, and has a Fast day later in the week.
Before 2.5.0b82 the other car's own planner lifted its target to the minimum and planned a charge at 06.27 in the
first car's night: a plan that could not be done, shown on its page while the week plan said something else.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import WEEKDAYS
from custom_components.ev_household_planner.guard_plans import PlanView, disagreements
from custom_components.ev_household_planner.insight_model import STYLES

from .conftest import MERCEDES, TESLA, SwitchCalls, set_tesla
from .test_insight import insight_of, seed, sunny_noons

D = datetime(2026, 11, 24, 20, tzinfo=dt_util.get_default_time_zone())


def _segments(vehicle) -> list[tuple[datetime, datetime]]:
    return [(seg["start"], seg["end"]) for seg in (vehicle.plan.segments if vehicle.plan is not None else [])]


async def test_tonights_case_one_plan_and_no_charge_in_the_other_cars_night(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, switches: SwitchCalls
) -> None:
    household = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla, mercedes = household.vehicles[TESLA], household.vehicles[MERCEDES]
    await household.async_update_settings(
        {"insight": True, "insight_use": True, "insight_window": True, "insight_from": "20:00", "insight_to": "07:00"}
    )
    seed(insight, now)
    insight._styles = (dt_util.now().date(), list(STYLES))
    sunny_noons(hass, now)
    # The Tesla is plugged in at 20:00 and has the night.
    set_tesla(hass, soc=40, cable=True)
    # The Mercedes is not, is under its minimum, and is Fast at 100 % on Wednesday.
    await household.async_set_vehicle(
        MERCEDES, {"manual_soc": 19, "min_soc": 20, "day_targets": {"wed": 100.0}, "day_fixed": ["wed"]}
    )
    await hass.async_block_till_done()
    await insight._async_hold(now)
    await household.async_recalculate(force=True)
    assert tesla.connected is True
    week = insight.week["cars"]
    night_end = now.replace(hour=7) + timedelta(days=1)
    # The week plan: the Tesla has the night; the Mercedes's hours in it are taken.
    taken = [(dt_util.parse_datetime(a), dt_util.parse_datetime(b)) for a, b in week[MERCEDES]["taken"]]
    assert any(begin <= now < end for begin, end in taken)
    # Rule 1: the Mercedes's target is the week plan's, not lifted to its minimum.
    assert mercedes.week_target is not None
    assert mercedes.target == min(100.0, mercedes.week_target)
    # Rule 2: nothing for the Mercedes in the Tesla's night.
    assert all(end <= now or start >= night_end for start, end in _segments(mercedes))
    # Rule 1: whatever the Mercedes's own plan has is in the week's hours for it.
    given = [(dt_util.parse_datetime(c["start"]), dt_util.parse_datetime(c["end"])) for c in week[MERCEDES]["charges"]]
    for start, end in _segments(mercedes):
        assert any(begin <= start and end <= finish for begin, finish in given), (start, end, given)
    # The guard agrees.
    assert household.plan_guard.check(now) == []
    assert household.checks.extra(now) == [] or all(f["key"] != "plans_disagree" for f in household.checks.extra(now))
    # Without Insight steering, the old way again (rule 0): its own target, and the minimum lifts it.
    await household.async_update_settings({"insight_use": False})
    assert mercedes.week_target is None and mercedes.target == mercedes.wanted_target


def test_the_guard_finds_each_disagreement() -> None:
    now = D
    hour = timedelta(hours=1)
    week = {
        "a": {
            "charges": [{"start": (now + 7 * hour).isoformat(), "end": (now + 9 * hour).isoformat()}],
            "taken": [[now.isoformat(), (now + 6 * hour).isoformat()]],
        }
    }

    def view(segments, target=50.0, week_target=50.0, own=False) -> PlanView:
        return PlanView("a", "A", segments, target, week_target, own)

    # In the week's hours, the same target: nothing.
    assert disagreements(week, [view([(now + 7 * hour, now + 8 * hour)])], now) == []
    # In the other car's night.
    found = disagreements(week, [view([(now + 5 * hour, now + 8 * hour)])], now)
    assert {item["key"] for item in found} == {"other_car", "outside_week"}
    # Outside the week's hours, not in another car's.
    assert [item["key"] for item in disagreements(week, [view([(now + 10 * hour, now + 11 * hour)])], now)] == [
        "outside_week"
    ]
    # Another target.
    assert [item["key"] for item in disagreements(week, [view([], target=20.0)], now)] == ["target"]
    # A trip's own target may use other hours of its own, never the other car's.
    assert disagreements(week, [view([(now + 10 * hour, now + 11 * hour)], target=90.0, own=True)], now) == []
    assert [item["key"] for item in disagreements(week, [view([(now + 1 * hour, now + 2 * hour)], own=True)], now)] == [
        "other_car"
    ]
    # Not steered: never looked at (rule 0). What is over is not looked at either.
    assert disagreements(week, [view([(now + 1 * hour, now + 2 * hour)], week_target=None)], now) == []
    assert disagreements(week, [view([(now - 3 * hour, now - 2 * hour)])], now) == []


def test_the_guard_does_not_look_at_a_car_out_of_the_plug() -> None:
    """The guard (2.5.1b1): a car not plugged in charges nothing, and both plans are made again when it is.

    1/12 15.07 "Morgen" was chosen for the Tesla while it was out: its own target (100 %) was set against the week
    plan's hold for a stay it was not in yet, and Forside said the plans disagreed until it came home.
    """
    now = D
    hour = timedelta(hours=1)
    week = {"a": {"charges": [], "taken": [[now.isoformat(), (now + 6 * hour).isoformat()]]}}
    out = PlanView("a", "A", [(now + 1 * hour, now + 2 * hour)], 100.0, 20.7, False, plugged=False)
    assert disagreements(week, [out], now) == []
    # Plugged in (or a plug that is not known), the same plans disagree.
    plugged = PlanView("a", "A", [(now + 1 * hour, now + 2 * hour)], 100.0, 20.7, False)
    assert {item["key"] for item in disagreements(week, [plugged], now)} == {"other_car", "outside_week", "target"}


async def test_the_week_plans_hours_are_not_cut_again_by_the_price_ceiling(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, switches: SwitchCalls
) -> None:
    """Rule 1 (2.5.0b86): the week plan kept the ceiling already; the car's own planner does not apply it again.

    This morning (24/11, 09.47) the Tesla's own planner said "only the minimum under the price ceiling" and "only
    reaches 19 %" on Forside, for hours the week plan had given it.
    """
    household = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla = household.vehicles[TESLA]
    await household.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    insight._styles = (dt_util.now().date(), list(STYLES))
    set_tesla(hass, soc=15, cable=True)
    # A ceiling under every price: the car's own planner alone would plan only the minimum.
    # Its minimum is a requirement in the week plan, over the ceiling too (rule 4).
    await household.async_set_vehicle(TESLA, {"price_ceiling_enabled": True, "price_ceiling": 0.01, "min_soc": 40})
    await hass.async_block_till_done()
    await insight._async_hold(now)
    await household.async_recalculate(force=True)
    assert tesla.week_target is not None and tesla.week_target >= 39.5
    plan = tesla.plan
    assert plan is not None and plan.segments
    assert not plan.min_only and not plan.limited
    assert plan.end_soc >= tesla.target - 0.5
    # Without Insight steering, the ceiling is the car's own again (rule 0): only its minimum.
    await household.async_update_settings({"insight_use": False})
    await household.async_recalculate(force=True)
    assert tesla.week_target is None
    assert tesla.plan is not None and tesla.plan.min_only


async def test_no_start_for_less_than_one_percent_and_a_new_part_before_the_old_runs_out(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, switches: SwitchCalls
) -> None:
    """Rule 1 (2.5.0b89): 24/11 the Tesla at 19.9 % of the week's 20 % was started and stopped twice, and at 10.00 the
    stay's part ran out before the next was handed on, so the car stopped and started again with a message each."""
    household = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla = household.vehicles[TESLA]
    await household.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    insight._styles = (dt_util.now().date(), list(STYLES))
    set_tesla(hass, soc=15, cable=True)
    await household.async_set_vehicle(TESLA, {"min_soc": 40})
    await hass.async_block_till_done()
    await insight._async_hold(now)
    await household.async_recalculate(force=True)
    week = tesla.week_target
    assert week is not None and week >= 39.5
    assert tesla.plan is not None and tesla.plan.segments

    # Half a percent short, not charging: there.
    set_tesla(hass, soc=week - 0.5, cable=True)
    await hass.async_block_till_done()
    await household.async_recalculate(force=True)
    assert tesla.plan is None or not tesla.plan.segments
    # Three short: charged.
    set_tesla(hass, soc=week - 3, cable=True)
    await hass.async_block_till_done()
    await household.async_recalculate(force=True)
    assert tesla.plan is not None and tesla.plan.segments

    # The part has run out: the week plan hands on the next before the car is planned (or none, not the old one).
    tesla.week_deadline = dt_util.now() - timedelta(minutes=1)
    household._started = True
    await household.async_recalculate()
    assert tesla.week_deadline is None or tesla.week_deadline > dt_util.now()


async def test_a_trip_without_its_own_target_is_a_requirement_in_the_week_plan(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, switches: SwitchCalls
) -> None:
    """Rule 4 (2.5.0b115): "Morgen" chosen with the week plan steering. The trip has no target of its own, so it aims
    for the day's target, as the car does. On 29/11 the week plan gave it only the day's need (20 %), the car aimed
    for its target (32 %), found no hours in the week plan, and said it could not finish before the deadline."""
    household = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla = household.vehicles[TESLA]
    await household.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    insight._styles = (dt_util.now().date(), list(STYLES))
    sunny_noons(hass, now)
    set_tesla(hass, soc=40, cable=True)
    tomorrow = WEEKDAYS[(now + timedelta(days=1)).weekday()]
    await household.async_set_vehicle(TESLA, {"day_targets": {tomorrow: 80.0}})
    await hass.async_block_till_done()
    at = await household.async_set_trip(TESLA, "morning")
    await hass.async_block_till_done()
    await insight._async_hold(now)
    await household.async_recalculate(force=True)
    assert tesla.trip is not None and tesla.trip["at"] == at
    # The week plan aims for the day's 80 % at the trip, as the car does: one plan.
    assert tesla.week_target is not None and abs(tesla.week_target - 80.0) < 0.5
    assert abs(tesla.target - 80.0) < 0.5
    # And it charges before the trip, not "cannot finish before the deadline".
    assert tesla.plan is not None and tesla.plan_error is None
    assert tesla.plan.segments and all(seg["end"] <= at for seg in tesla.plan.segments)
