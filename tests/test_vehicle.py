"""Tests for a household car's state (no Home Assistant needed beyond constants)."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
import pytest

from custom_components.ev_household_planner.planner import PriceSlot
from custom_components.ev_household_planner.rules import Car, Decision, Rules, plan_vehicle
from custom_components.ev_household_planner.vehicle import (
    Period,
    Session,
    Vehicle,
    elapsed,
    is_charging_state,
    month_key,
    to_float,
)

TZ = ZoneInfo("Europe/Copenhagen")
NOW = datetime(2026, 10, 19, 20, 0, tzinfo=TZ)


def make(**config) -> Vehicle:
    return Vehicle("v1", "Tesla", {"battery_capacity": 60, "charge_power": 10, **config})


def test_defaults_and_config() -> None:
    vehicle = make()
    assert vehicle.capacity == 60
    assert vehicle.configured_power == 10
    assert vehicle.charge_speed(10) == (pytest.approx(10 * 0.9 / 60 * 100), "estimated")
    assert vehicle.basis == (60, 10)
    assert vehicle.control == "none"
    assert vehicle.charger_id is None
    assert vehicle.mode == "smart"
    assert vehicle.target == 80
    assert vehicle.current_soc == 50  # manual default
    assert vehicle.watched_entities() == []
    assert make(control="bad").control == "none"
    assert make(charger="none").charger_id is None
    assert make(charger="c1").charger_id == "c1"


def test_imported_settings_are_the_starting_point() -> None:
    vehicle = make(imported_settings={"price_ceiling": 1.4, "mode": "off"})
    assert vehicle.settings["price_ceiling"] == 1.4
    assert vehicle.mode == "off"


def test_target_from_calendar_car_or_setting() -> None:
    vehicle = make(target_entity="number.limit")
    assert vehicle.target == 80
    vehicle.target_from_car = 90
    assert vehicle.target == 90
    vehicle.calendar_target = 100
    assert vehicle.target == 100


def test_soc_from_sensor() -> None:
    vehicle = make(soc_entity="sensor.soc")
    assert vehicle.has_soc_sensor
    assert vehicle.current_soc is None
    vehicle.soc = 40
    assert vehicle.current_soc == 40


@pytest.mark.parametrize(
    ("states", "state", "expected"),
    [
        (None, "on", True),
        (None, "off", False),
        (None, "unavailable", None),
        (None, None, None),
        (["3"], "3", False),
        (["3"], "1", True),
        ("3, 4", "4", False),
    ],
)
def test_connected(states, state, expected) -> None:
    vehicle = make(**({"unplugged_states": states} if states is not None else {}))
    assert vehicle.read_connected(state) is expected


def test_home_and_charging_states() -> None:
    assert Vehicle.read_home("home") is True
    assert Vehicle.read_home("not_home") is False
    assert Vehicle.read_home("unknown") is None
    assert is_charging_state("charging") is True
    assert is_charging_state("on") is True
    assert is_charging_state("off") is False
    assert is_charging_state("7.2") is True
    assert is_charging_state("0") is False
    assert is_charging_state("unavailable") is None
    assert to_float("nan") is None
    assert to_float("x") is None
    assert month_key(NOW) == "2026-10"


def test_a_car_is_only_left_on_when_it_stops_at_the_target_by_itself() -> None:
    """Left on at a target under the car's own limit, the car would charge past the target."""
    vehicle = make()
    vehicle.settings.update({"keep_charger_on": True, "target_soc": 100})
    assert vehicle.rules().keep_on
    # A lower target, and nobody knows the car's own limit: it would go on to wherever that is.
    vehicle.settings["target_soc"] = 41
    assert not vehicle.rules().keep_on
    # The car's own limit is the target: the car stops there.
    vehicle.config["target_entity"] = "number.car_limit"
    vehicle.target_from_car = 80.0
    assert vehicle.target == 80 and vehicle.rules().keep_on


def test_rules_from_settings() -> None:
    vehicle = make()
    assert vehicle.rules() == Rules(min_soc=0, ceiling=None, low_price_level=None, low_soc_level=None)
    vehicle.settings.update(
        {
            "price_ceiling_enabled": True,
            "price_ceiling": 1.5,
            "low_price_charging": True,
            "low_price_level": 0.2,
            "low_soc_charging": True,
            "low_soc_level": 15,
            "min_soc": 30,
            "keep_charger_on": True,
            "target_soc": 100,
            "opportunistic": "lower_ceiling",
            "join_period": True,
            "join_within": 0.08,
        }
    )
    rules = vehicle.rules()
    assert rules.join_within == 0.08
    assert rules.ceiling == 1.5 and rules.low_price_level == 0.2 and rules.low_soc_level == 15
    assert rules.min_soc == 30 and rules.keep_on and rules.opportunistic == "lower_ceiling"


def test_the_low_price_steps_and_their_ceilings() -> None:
    """PLANREGLER.md, rule 18 (2.5.0b110): the steps for the car's own control, under a Fast target and the car's limit.

    Off, the steps stay stored and do nothing; while the week plan steers they are in it, not here.
    """
    vehicle = make()
    steps = [[1.5, 70], [0.75, 100]]
    vehicle.settings.update({"low_price_level": 2.0, "low_price_soc": 60, "low_price_steps": steps, "target_soc": 40})
    assert vehicle.rules() == Rules(min_soc=0, ceiling=None, low_price_level=None, low_soc_level=None)
    assert vehicle.low_price_step(0.5) is None
    vehicle.settings["low_price_charging"] = True
    rules = vehicle.rules()
    assert rules.low_price_soc == 60 and rules.low_price_steps == ((1.5, 70.0), (0.75, 100.0))
    assert rules.low_price_top is None
    assert vehicle.low_price_step(1.0) == (1.5, 70.0)
    assert vehicle.low_price_step(0.5) == (0.75, 100.0)
    # The car's own limit is a ceiling when EV Planner cannot set it …
    vehicle.config["target_entity"] = "sensor.car_limit"
    vehicle.target_from_car = 90.0
    vehicle.settings["target_step"] = "5"
    assert not vehicle.limit_settable and vehicle.low_price_step(0.5) == (0.75, 90.0)
    # … and not when it can: it is raised for the step, as for a trip (rules 11 and 18; the owner 28/11).
    vehicle.config["target_entity"] = "number.car_limit"
    assert vehicle.limit_settable and vehicle.low_price_step(0.5) == (0.75, 100.0)
    vehicle.config["target_entity"] = "sensor.car_limit"
    # A Fast target at the next ready-by time is a ceiling too.
    vehicle.deadline = datetime(2026, 10, 21, 7, 0, tzinfo=TZ)  # a Wednesday
    vehicle.settings.update({"day_targets": {"wed": 85.0}, "day_fixed": ["wed"]})
    assert vehicle.target == 85 and vehicle.low_price_step(0.5) == (0.75, 85.0)
    # Auto on that day: only the car's limit.
    vehicle.settings["day_fixed"] = []
    assert vehicle.low_price_step(0.5) == (0.75, 90.0)
    # While the week plan steers: the low price is in it and not here (rule 1; 2.5.2b24). Before, the first step's
    # price charged to the week plan's target on top of it.
    vehicle.week_target = 55.0
    assert vehicle.rules().low_price_steps == () and vehicle.rules().low_price_level is None
    assert vehicle.low_price_step(0.5) is None
    vehicle.week_target = None
    # Turned off: the steps are kept.
    vehicle.settings["low_price_charging"] = False
    assert vehicle.low_price_step(0.5) is None and vehicle.settings["low_price_steps"] == steps


def test_a_low_battery_charge_goes_on_by_its_margin() -> None:
    """GitHub #38 (2.5.0b91): one charge to the level and the margin, not a minute for each per cent it drops."""
    vehicle = make()
    vehicle.settings.update({"low_soc_charging": True, "low_soc_level": 10, "low_soc_margin": 5})
    # Not charging for a low battery: it starts under the level.
    assert vehicle.rules().low_soc_level == 10
    # Charging for a low battery: on to the level and the margin.
    vehicle.decision = Decision("charge", "low_soc")
    assert vehicle.rules().low_soc_level == 15
    # No margin set: as before.
    vehicle.settings["low_soc_margin"] = 0
    assert vehicle.rules().low_soc_level == 10


def test_deadline_and_earliest_start() -> None:
    vehicle = make()
    assert vehicle.next_deadline(NOW) == NOW.replace(hour=7) + timedelta(days=1)
    vehicle.settings["use_ready_by"] = False
    assert vehicle.next_deadline(NOW) is None
    assert vehicle.earliest_start is None
    vehicle.settings.update({"use_earliest_start": True, "earliest_start": "22:00"})
    assert vehicle.earliest_start is not None


def _plan(vehicle: Vehicle):
    prices = [PriceSlot(NOW + timedelta(hours=i), NOW + timedelta(hours=i + 1), 1.0) for i in range(11)]
    car = Car(soc=50, target=80, capacity=60, power=10)
    return plan_vehicle(prices, car, Rules(), NOW, deadline=NOW + timedelta(hours=11))


@pytest.mark.parametrize(
    ("reason", "status"),
    [
        ("off", "off"),
        ("unplugged", "unplugged"),
        ("away", "unplugged"),
        ("paused", "paused"),
        ("full", "completed"),
        ("charge_now", "charging_now"),
        ("low_soc", "charging_low_soc"),
        ("low_price", "charging_low_price"),
        ("planned", "charging"),
        ("keep_on", "keeping_on"),
        ("charger_busy", "charger_busy"),
    ],
)
def test_status_from_reason(reason, status) -> None:
    vehicle = make()
    vehicle.decision = Decision("pause", reason)
    assert vehicle.status() == status


def test_status_while_waiting() -> None:
    vehicle = make(soc_entity="sensor.soc")
    vehicle.decision = Decision("pause", "waiting")
    assert vehicle.status() == "no_soc"
    vehicle.soc = 50
    assert vehicle.status() == "no_plan"
    vehicle.plan_error = "not_enough_prices"
    assert vehicle.status() == "not_enough_prices"
    vehicle.plan_error = "limit_not_above_soc"
    assert vehicle.status() == "completed"
    vehicle.plan_error = None
    vehicle.plan = _plan(vehicle)
    assert vehicle.status() == "planned"
    # Charging anyway, e.g. started from the charger's app.
    vehicle.charging = True
    assert vehicle.status() == "charging"
    vehicle.connected = False
    assert vehicle.status() == "planned"


def test_summary() -> None:
    vehicle = make()
    vehicle.decision = Decision("pause", "waiting")
    vehicle.plan = _plan(vehicle)
    text = vehicle.summary(NOW, lambda moment: moment.strftime("%H:%M"), lambda value: f"{value:.2f}")
    assert text.startswith("20:00-") and "·" in text
    vehicle.decision = Decision("released", "off")
    assert vehicle.summary(NOW, str, str) == "off"
    vehicle.decision = Decision("pause", "waiting")
    vehicle.plan = None
    assert vehicle.summary(NOW, str, str) == "no_plan"


def test_charge_now_falls_back_to_smart() -> None:
    vehicle = make(soc_entity="sensor.soc")
    assert vehicle.mode_after_charge_now() is None
    vehicle.settings["mode"] = "charge_now"
    vehicle.soc = 50
    assert vehicle.mode_after_charge_now() is None
    vehicle.soc = 80
    assert vehicle.mode_after_charge_now() == "smart"
    vehicle.soc = 50
    vehicle.connected = False
    assert vehicle.mode_after_charge_now() == "smart"
    assert vehicle.controls_charging is False
    assert make(control="car").controls_charging is True
    vehicle.settings["mode"] = "pause"
    assert vehicle.paused_by_user


def test_energy_sessions_months_and_store() -> None:
    vehicle = make()
    assert vehicle.soc_energy(None, 50, 15, 9) == 0
    assert vehicle.soc_energy(50, 49, 15, 9) == 0
    assert vehicle.soc_energy(10, 90, 15, 9) == 0  # a jump, not charging
    # 10 % at 15 %/h is 40 minutes of charging at 9 kW.
    assert vehicle.soc_energy(50, 60, 15, 9) == pytest.approx(6)
    assert vehicle.soc_energy(50, 60, 0, 9) == 0
    vehicle.add_energy(NOW, 0, 1.0)
    assert vehicle.month(NOW)["energy"] == 0
    vehicle.start_session(NOW, "planned")
    vehicle.add_energy(NOW, 5, 2.0)
    vehicle.add_energy(NOW, 1, None)
    assert vehicle.month(NOW)["energy"] == pytest.approx(6)
    assert vehicle.month(NOW)["cost"] == pytest.approx(10)
    entry = vehicle.end_session(NOW + timedelta(hours=1))
    assert entry is not None and entry["energy"] == 6 and entry["reason"] == "planned"
    assert vehicle.month(NOW)["sessions"] == 1
    assert vehicle.end_session(NOW) is None
    vehicle.start_session(NOW, "planned")
    assert vehicle.end_session(NOW) is None  # nothing charged

    vehicle.start_session(NOW, "low_soc")
    vehicle.last_sent = "charge"
    vehicle.reminded_on = "2026-10-19"
    stored = vehicle.to_store()
    again = make()
    again.load(stored)
    assert again.history == vehicle.history
    assert again.months == vehicle.months
    assert again.session is not None and again.session.reason == "low_soc"
    assert again.last_sent == "charge"
    assert again.reminded_on == "2026-10-19"
    again.load(None)
    again.load({"session": {"start": "bad"}, "last_sent": "nonsense", "months": {"x": 1}})
    assert again.session is None and again.last_sent is None


def test_only_a_plugged_in_car_keeps_its_hours_from_finishing_in_one_go() -> None:
    """One charger, one cable: the car that is plugged in charges in its own plan."""
    from types import SimpleNamespace

    from custom_components.ev_household_planner.household import Household

    tesla = Vehicle("v1", "Tesla", {"charger": "c1"})
    mercedes = Vehicle("v2", "Mercedes", {"charger": "c1"})
    elsewhere = Vehicle("v3", "Other", {"charger": "c2"})
    hours = [{"start": NOW, "end": NOW + timedelta(hours=1)}]
    for car in (mercedes, elsewhere):
        car.plan = plan_vehicle(
            [PriceSlot(NOW, NOW + timedelta(hours=3), 1.0)], Car(50, 60, 60, 10), Rules(), NOW, deadline=None
        )
    household = SimpleNamespace(vehicles={"v1": tesla, "v2": mercedes, "v3": elsewhere})

    mercedes.connected, elsewhere.connected = False, True
    assert Household.reserved_for(household, tesla) == []  # at home without a cable: nothing reserved
    mercedes.connected = True
    assert Household.reserved_for(household, tesla) == mercedes.plan.segments
    assert hours[0]["start"] == mercedes.plan.segments[0]["start"]
    assert Household.reserved_for(household, Vehicle("v4", "No charger", {})) == []


def test_the_speed_to_plan_with() -> None:
    vehicle = make()
    assert vehicle.charge_speed(9.6) == (pytest.approx(14.4), "estimated")
    imported = make(imported_speed=15.6)
    assert imported.charge_speed(9.6) == (15.6, "imported")
    imported.learned.speed, imported.learned.speed_count = 17.1, 1
    assert imported.charge_speed(9.6) == (17.1, "learned")
    # A charge that has risen enough is followed while it goes on.
    for minute in range(1, 151):
        imported.meter.tick(60, True, 9.6)
        if minute % 5 == 0:
            imported.meter.reading(20 + 20 * minute / 60)
    speed, source = imported.charge_speed(9.6)
    assert source == "measuring" and speed == pytest.approx(20, rel=0.01)


def test_a_charge_teaches_the_car_once_it_rose_enough() -> None:
    vehicle = make()
    for minute in range(1, 61):
        vehicle.meter.tick(60, True, 9.6)
        if minute % 5 == 0:
            vehicle.meter.reading(20 + 17 * minute / 60)
    assert vehicle.finish_measurement() is False  # 17 % so far: measured on
    assert vehicle.meter.rise > 0
    for minute in range(61, 151):
        vehicle.meter.tick(60, True, 9.6)
        if minute % 5 == 0:
            vehicle.meter.reading(20 + 17 * minute / 60)
    assert vehicle.finish_measurement() is True
    assert vehicle.learned.speed == pytest.approx(17, rel=0.01)
    assert vehicle.learned.power == pytest.approx(9.6)
    assert vehicle.meter.rise == 0

    # Unplugged after a charge of 12 points (from the 50s to 80 %, Frank's Elroq): its speed is learned too (2.5.0b93).
    for minute in range(1, 46):
        vehicle.meter.tick(60, True, 9.6)
        if minute % 5 == 0:
            vehicle.meter.reading(60 + 17 * minute / 60)
    assert vehicle.finish_measurement(unplugged=True) is True
    assert vehicle.learned.speed_count == 2
    # Unplugged after a short charge: the power is learned, the speed is not.
    for minute in range(1, 21):
        vehicle.meter.tick(60, True, 10.0)
        if minute % 5 == 0:
            vehicle.meter.reading(60 + 17 * minute / 60)
    assert vehicle.finish_measurement(unplugged=True) is True
    assert vehicle.learned.speed_count == 2 and vehicle.learned.power_count == 3
    assert vehicle.finish_measurement(unplugged=True) is False


def test_learning_is_stored_and_dropped_when_the_setup_changes() -> None:
    vehicle = make()
    vehicle.learned.speed, vehicle.learned.speed_count = 17.0, 2
    vehicle.meter.tick(60, True)
    vehicle.meter.reading(40)
    stored = vehicle.to_store()

    again = make()
    again.load(stored)
    assert again.learned.speed == 17 and again.learned.speed_count == 2
    assert again.meter.first_soc == 40

    changed = make(charge_power=9.6)
    changed.load(stored)
    assert changed.learned.speed is None and changed.learned.basis == (60, 9.6)
    assert changed.meter.first_soc is None


def test_the_retired_efficiency_setting_is_dropped() -> None:
    vehicle = make(imported_settings={"charging_efficiency": 85})
    assert "charging_efficiency" not in vehicle.settings
    vehicle.load({"settings": {"charging_efficiency": 90, "target_soc": 70}})
    assert "charging_efficiency" not in vehicle.settings
    assert vehicle.settings["target_soc"] == 70


def test_power_entity_and_imported_speed_from_the_setup() -> None:
    vehicle = make(power_entity="sensor.model3_charger_power", imported_speed="bad")
    assert vehicle.power_entity == "sensor.model3_charger_power"
    assert vehicle.imported_speed is None
    assert make(imported_speed=0).imported_speed is None
    assert make().power_entity is None


def test_the_plan_is_stored_so_it_survives_a_restart() -> None:
    vehicle = make()
    vehicle.plan = _plan(vehicle)
    vehicle.plan.joined, vehicle.plan.joined_extra, vehicle.plan.ceiling = True, 0.4, 2.5
    vehicle.pause_notice = True
    again = make()
    again.load(vehicle.to_store())
    assert again.plan is not None
    assert again.plan.to_dict() == vehicle.plan.to_dict()
    assert again.plan.start == vehicle.plan.start
    assert again.plan_restored is True
    assert again.pause_notice is True

    nothing = make()
    nothing.load({"plan": None})
    assert nothing.plan is None and nothing.plan_restored is False


@pytest.mark.parametrize(
    "stored",
    [
        "x",
        {"segments": [{"start": "bad", "end": "bad"}]},
        {"segments": [{"start": "2026-10-19T20:00:00", "end": "2026-10-19T21:00:00"}]},  # no time zone
        {"segments": [{"start": "2026-10-19T21:00:00+01:00", "end": "2026-10-19T20:00:00+01:00"}]},
        {"segments": [], "cost": "x"},
    ],
)
def test_an_unreadable_stored_plan_is_dropped(stored) -> None:
    from custom_components.ev_household_planner.rules import VehiclePlan

    assert VehiclePlan.from_dict(stored) is None


def test_a_session_runs_in_periods_until_the_car_is_unplugged() -> None:
    """With a plug sensor, a plan in two periods is one session with two periods."""
    vehicle = make(connected_entity="binary_sensor.cable", soc_entity="sensor.soc")
    assert vehicle.plug_sessions
    vehicle.soc = 50
    assert vehicle.start_session(NOW, "planned") is False  # the first period
    vehicle.add_energy(NOW, 5, 0.5, "power")
    assert vehicle.session is not None and vehicle.session.charging
    assert vehicle.session.open_since == NOW
    assert vehicle.stop_charging(NOW + timedelta(hours=1)) is True
    assert vehicle.stop_charging(NOW + timedelta(hours=1)) is False
    session = vehicle.session
    assert session.open_since is None
    assert session.last_period_energy == 5
    # A charging sensor that flickers off and on: the same period goes on.
    assert vehicle.start_session(NOW + timedelta(hours=1, minutes=1), "planned") is False
    assert len(session.periods) == 1 and session.charging
    vehicle.stop_charging(NOW + timedelta(hours=1, minutes=2))
    # After a real pause: a new period, and it says the car took up charging again.
    assert vehicle.start_session(NOW + timedelta(hours=3), "planned") is True
    vehicle.add_energy(NOW + timedelta(hours=3), 3, 0.6, "soc")
    assert session.last_period_energy == 3
    vehicle.soc = 70
    entry = vehicle.end_session(NOW + timedelta(hours=4))
    assert entry is not None
    assert entry["energy"] == 8 and entry["cost"] == pytest.approx(4.3)
    assert entry["start_soc"] == 50 and entry["end_soc"] == 70
    assert [period["start"] for period in entry["periods"]] == [
        NOW.isoformat(),
        (NOW + timedelta(hours=3)).isoformat(),
    ]
    assert entry["periods"][1]["end"] == (NOW + timedelta(hours=4)).isoformat()
    assert entry["charging_minutes"] == 62 + 60
    assert entry["plugged"] is True
    assert entry["source"] == "power"
    assert vehicle.month(NOW)["sessions"] == 1


def test_a_session_survives_a_restart_with_its_periods() -> None:
    vehicle = make(connected_entity="binary_sensor.cable")
    vehicle.start_session(NOW, "planned")
    vehicle.add_energy(NOW, 2, 1.0, "time")
    vehicle.stop_charging(NOW + timedelta(minutes=30))
    vehicle.start_session(NOW + timedelta(hours=2), "planned")
    again = make(connected_entity="binary_sensor.cable")
    again.load(vehicle.to_store())
    assert again.session is not None
    assert [(p.start, p.end) for p in again.session.periods] == [
        (NOW, NOW + timedelta(minutes=30)),
        (NOW + timedelta(hours=2), None),
    ]
    assert again.session.sources == {"time": 2}
    assert again.session.period_energy == 2
    # Unreadable periods are left out.
    again.load({"session": {"start": NOW.isoformat(), "periods": [{"start": "bad"}, None], "sources": "x"}})
    assert again.session is not None and again.session.periods == [] and again.session.sources == {}


def test_many_periods_are_joined() -> None:
    vehicle = make()
    for hour in range(40):
        vehicle.start_session(NOW + timedelta(hours=hour), "planned")
        vehicle.stop_charging(NOW + timedelta(hours=hour, minutes=10))
    assert vehicle.session is not None
    periods = vehicle.session.periods
    assert len(periods) == 30
    assert periods[0].start == NOW and periods[0].end == NOW + timedelta(hours=10, minutes=10)
    assert periods[0].minutes(NOW) == pytest.approx(610)


def test_a_blip_is_not_a_charge_of_its_own() -> None:
    vehicle = make(soc_entity="sensor.soc")
    assert vehicle.session_is_blip() is False  # no session
    vehicle.soc = 50
    vehicle.start_session(NOW, "waiting")
    vehicle.add_energy(NOW, 0.3, 1.0)
    assert vehicle.session_is_blip() is True
    vehicle.soc = 51
    assert vehicle.session_is_blip() is False  # the level rose
    vehicle.soc = 50
    vehicle.add_energy(NOW, 0.3, 1.0)
    assert vehicle.session_is_blip() is False  # enough energy
    assert vehicle.end_session(NOW, min_energy=1.0) is None


def test_commands_per_hour_are_limited() -> None:
    vehicle = make()
    for minute in range(11):
        assert vehicle.count_command(NOW + timedelta(minutes=minute)) is True
    # The last one of the hour is kept for a stop.
    assert vehicle.count_command(NOW + timedelta(minutes=30)) is False
    assert vehicle.count_command(NOW + timedelta(minutes=31), stop=True) is True
    assert vehicle.count_command(NOW + timedelta(minutes=32), stop=True) is True
    # An hour after the last ones, there is room again.
    assert vehicle.count_command(NOW + timedelta(minutes=93)) is True


def test_a_car_that_does_not_charge_after_a_pause_plans_in_one_go() -> None:
    vehicle = make()
    assert vehicle.plan_continuous is False
    vehicle.learned.resumes = False
    assert vehicle.plan_continuous is True
    vehicle.learned.forget_resume()
    vehicle.settings["continuous"] = True
    assert vehicle.plan_continuous is True


def test_a_target_per_weekday() -> None:
    vehicle = make()
    vehicle.settings["target_soc"] = 80
    vehicle.settings["day_targets"] = {"fri": 100}
    assert vehicle.target == 80  # no ready-by time known yet
    friday = datetime(2026, 10, 23, 7, 0, tzinfo=TZ)
    vehicle.deadline = friday
    assert vehicle.day_target == 100 and vehicle.target == 100
    vehicle.deadline = friday + timedelta(days=1)
    assert vehicle.target == 80
    # A calendar trip wins.
    vehicle.deadline = friday
    vehicle.calendar_event, vehicle.calendar_target = friday, 90
    assert vehicle.day_target is None and vehicle.target == 90
    # Each car has its own copy of the setting.
    other = make()
    other.settings["day_targets"]["mon"] = 50
    assert make().settings["day_targets"] == {}
    rules = make().rules()
    assert rules.early_within is None and rules.topup_level is None
    vehicle.settings.update({"prefer_early": True, "early_within": 0.03, "topup": True, "topup_level": 85})
    assert vehicle.rules().early_within == 0.03 and vehicle.rules().topup_level == 85


def test_the_night_the_clocks_go_back_has_25_hours() -> None:
    """Charging from 02:46 summer time to 02:58 winter time is 72 minutes, not 12."""
    start = datetime(2026, 10, 25, 2, 46, tzinfo=TZ)  # summer time (fold 0)
    end = datetime(2026, 10, 25, 2, 58, fold=1, tzinfo=TZ)  # winter time, the second 02:58
    assert elapsed(end, start) == timedelta(minutes=72)
    assert Period(start, end).minutes(end) == 72
    session = Session(start=start, start_soc=60)
    assert session.open_period(start) is False
    # A pause from 02:50 summer time to 02:20 winter time is 30 minutes: a new period.
    session.periods[-1].end = datetime(2026, 10, 25, 2, 50, tzinfo=TZ)
    again = datetime(2026, 10, 25, 2, 20, fold=1, tzinfo=TZ)
    assert session.open_period(again) is True and len(session.periods) == 2
    # The night the clocks go forward has 23 hours.
    before = datetime(2026, 3, 29, 1, 50, tzinfo=TZ)
    after = datetime(2026, 3, 29, 3, 10, tzinfo=TZ)
    assert elapsed(after, before) == timedelta(minutes=20)


def test_own_steps_keep_the_target_and_leave_the_car_its_limit_above() -> None:
    """Steps of 1 %: EV Planner's target, not the car's limit (a Skoda's, in tens), and it stops the car itself."""
    vehicle = make(target_entity="number.car_limit")
    vehicle.target_from_car = 80.0
    vehicle.settings["target_soc"] = 75.0
    assert vehicle.target == 80  # as before: the car's own limit
    vehicle.settings["target_step"] = "1"
    assert vehicle.own_step == 1.0
    assert vehicle.target == 75
    assert not vehicle.stops_itself  # the car's limit is above: EV Planner pauses it at 75
    assert Vehicle.step_of("auto") is None and Vehicle.step_of("10") == 10.0


def test_a_car_that_cannot_be_paused_low_charges_there_at_once() -> None:
    """A Mercedes pauses by its charge limit, which goes no lower than 50 %: below that it charges, so plan so."""
    vehicle = make()
    vehicle.settings["target_soc"] = 80.0
    assert vehicle.rules().low_soc_level is None
    vehicle.pause_floor = 50.0
    assert vehicle.rules().low_soc_level == 50.0
    vehicle.settings.update({"low_soc_charging": True, "low_soc_level": 60.0})
    assert vehicle.rules().low_soc_level == 60.0
    vehicle.settings["target_soc"] = 40.0
    vehicle.settings["low_soc_charging"] = False
    assert vehicle.rules().low_soc_level == 40.0


def test_a_charge_elsewhere_is_kept_but_not_counted_in_the_month() -> None:
    """Frank: the Epiq charged at the Clever box, away from the household's chargers. It is kept, for what is
    learned, with the rise in level and about the energy that is; without a price, and not in the month."""
    vehicle = make()
    vehicle.settings["manual_soc"] = 60
    vehicle.start_session(NOW, "away")
    assert vehicle.session is not None
    vehicle.session.elsewhere = True
    vehicle.settings["manual_soc"] = 80
    entry = vehicle.end_session(NOW + timedelta(hours=1))
    assert entry is not None and entry["elsewhere"] is True and entry["cost"] is None
    assert entry["energy"] == pytest.approx(12)  # 20 % of 60 kWh
    month = vehicle.month(NOW)
    # Not in the home's figures; in the month's figures for away (kontering, 2.5.2b8).
    assert (month["energy"], month["cost"], month["sessions"]) == (0.0, 0.0, 0.0)
    assert month["out_energy"] == pytest.approx(12) and month["out_sessions"] == 1 and month["out_cost"] == 0
    # No rise in level: nothing to keep.
    vehicle.start_session(NOW, "away")
    assert vehicle.session is not None
    vehicle.session.elsewhere = True
    assert vehicle.end_session(NOW + timedelta(hours=2)) is None
    # It survives a restart as charged elsewhere.
    vehicle.start_session(NOW, "away")
    assert vehicle.session is not None
    vehicle.session.elsewhere = True
    stored = vehicle.to_store()
    again = make()
    again.load(stored)
    assert again.session is not None and again.session.elsewhere


def test_charges_kept_away_before_are_taken_out_of_the_month() -> None:
    """A charge kept while the car was away (before 2.5.0b30) counted in the month: it no longer does."""
    vehicle = make()
    month = NOW.strftime("%Y-%m")
    vehicle.load(
        {
            "months": {month: {"energy": 30.16, "cost": 60.26, "sessions": 3.0}},
            "history": [
                {"id": "a", "start": NOW.isoformat(), "energy": 0.16, "cost": 0.26, "reason": "away", "charger": "x"},
                {"id": "b", "start": NOW.isoformat(), "energy": 30.0, "cost": 60.0, "reason": "planned"},
            ],
        }
    )
    assert vehicle.history[0]["elsewhere"] is True and vehicle.history[0]["cost"] is None
    assert "elsewhere" not in vehicle.history[1]
    assert vehicle.months[month] == {"energy": 30.0, "cost": 60.0, "sessions": 2.0}
    # Loaded again: taken out once only.
    vehicle.load(vehicle.to_store())
    assert vehicle.months[month] == {"energy": 30.0, "cost": 60.0, "sessions": 2.0}


def test_a_learned_speed_is_never_faster_than_the_charger() -> None:
    """GitHub #39 (2.5.0b93): 17.4 %/h of 80 kWh on an 11 kW charger planned 56 kWh in 4 h 15 min."""
    vehicle = make()
    vehicle.config["battery_capacity"] = 80.0
    vehicle.learned.speed = 11.1
    vehicle.learned.curve = {"0-50": 17.4, "50-80": 12.0}
    assert vehicle.charge_speed(11.0) == (11.1, "learned")
    assert {(low, high): s for low, high, s in vehicle.speeds(11.0)} == {
        (0.0, 50.0): pytest.approx(11.0 / 80 * 100 * 1.15),
        (50.0, 80.0): 12.0,
    }
    # A speed that no charger of 11 kW could give is planned at the most it could, with room for a smaller battery.
    vehicle.learned.speed = 40.0
    assert vehicle.charge_speed(11.0)[0] == pytest.approx(11.0 / 80 * 100 * 1.25)


def test_a_charge_away_gets_its_price_and_kind_and_counts_for_away() -> None:
    """Kontering (2.5.2b8): a charge away gets the price the household gives it, in the month's figures for away;
    free and the employer's count their kWh, not their price; a new price replaces the old; one written in by hand
    counts the same; deleting it takes it out again."""
    vehicle = make()
    vehicle.settings["manual_soc"] = 30
    vehicle.start_session(NOW, "away")
    assert vehicle.session is not None
    vehicle.session.elsewhere = True
    vehicle.settings["manual_soc"] = 80
    entry = vehicle.end_session(NOW + timedelta(hours=1), place="Clever Kolding")
    assert entry is not None and entry["place"] == "Clever Kolding" and entry["kind"] is None
    assert vehicle.price_outside(entry["id"], 189.0, "paid") is entry
    assert entry["cost"] == 189.0 and entry["kind"] == "paid"
    month = vehicle.month(NOW)
    assert month["out_cost"] == 189.0 and month["out_energy"] == pytest.approx(30) and month["out_sessions"] == 1
    # Another price: replaces, not adds.
    vehicle.price_outside(entry["id"], 150.0, "paid")
    assert vehicle.month(NOW)["out_cost"] == 150.0
    # Paid by the employer: its kWh, not its price.
    vehicle.price_outside(entry["id"], 150.0, "work")
    month = vehicle.month(NOW)
    assert month["out_cost"] == 0 and month["out_free"] == pytest.approx(30)
    assert vehicle.outside_paid(entry) == 0.0
    # Not a charge away, or not one of this car's: nothing.
    assert vehicle.price_outside("nope", 10.0, "paid") is None
    # Written in by hand.
    added = vehicle.add_outside(NOW - timedelta(days=1), 20.0, cost=100.0, kind="paid", place="Ionity")
    assert added["elsewhere"] and added["source"] == "manual"
    month = vehicle.month(NOW)
    assert month["out_cost"] == 100.0 and month["out_energy"] == pytest.approx(50) and month["out_sessions"] == 2
    # Deleted: out of the month again.
    vehicle.forget(added["id"])
    month = vehicle.month(NOW)
    assert month["out_cost"] == 0 and month["out_energy"] == pytest.approx(30) and month["out_sessions"] == 1
    assert all(e["id"] != added["id"] for e in vehicle.history)


def test_a_charge_keeps_what_it_had_cost_at_the_days_mean() -> None:
    """The receipt in History (2.5.2b13): each home charge keeps what the same kWh had cost at the day's mean price."""
    vehicle = make()
    vehicle.start_session(NOW, "planned")
    vehicle.add_energy(NOW, 10, 1.0, mean=1.5)  # charged cheap: 10 kr., 15 kr. at the day's mean
    vehicle.add_energy(NOW, 2, 2.0, mean=None)  # the day's mean not known: as it cost, nothing saved
    vehicle.add_energy(NOW, 4, 1.0, solar=4, solar_price=0.5, mean=1.5)  # the sun: as it cost either way
    assert vehicle.session is not None and vehicle.session.mean_cost == pytest.approx(15 + 4 + 2)
    again = make()
    again.load(vehicle.to_store())
    assert again.session is not None and again.session.mean_cost == pytest.approx(21)
    entry = vehicle.end_session(NOW + timedelta(hours=1))
    assert entry is not None and entry["cost"] == pytest.approx(16) and entry["mean_cost"] == pytest.approx(21)
    # A session stored before 2.5.2b13: as if it cost what it cost.
    old = make()
    old.load({"session": {"start": NOW.isoformat(), "energy": 5, "cost": 7.5}})
    assert old.session is not None and old.session.mean_cost == pytest.approx(7.5)


def test_one_saved_the_month_counts_as_the_receipt(freezer: FrozenDateTimeFactory) -> None:
    """2.5.2b41 (Anders, #62): one "Sparet", the History's receipt's: what the kWh had cost at the day's mean price
    against what they cost. The car's "Saved this month" sensor shows the month's; a month from before is counted
    from its charges once."""
    freezer.move_to(NOW)
    vehicle = make()
    vehicle.start_session(NOW, "planned")
    vehicle.add_energy(NOW, 10, 1.0, mean=1.5)  # 5 kr. saved
    vehicle.add_energy(NOW, 2, 2.0, mean=None)  # the day's mean not known: nothing
    vehicle.add_energy(NOW, 4, 1.0, solar=4, solar_price=0.5, mean=1.5)  # the sun: the same either way
    assert vehicle.month_saved == pytest.approx(5)
    vehicle.end_session(NOW + timedelta(hours=1))
    stored = vehicle.to_store()
    for month in stored["months"].values():
        month.pop("saved", None)  # as stored before 2.5.2b41
    # A charge from before 2.5.2b13 has no mean price of its own: Insight's mean of its day, as the History counts it.
    stored["history"].append(
        {"id": "old", "start": NOW.replace(hour=1).isoformat(), "energy": 10.0, "cost": 10.0, "kind": "planned"}
    )
    again = make()
    again.load(stored)
    assert again.month_saved == pytest.approx(0)  # not seeded before Insight's prices are there
    assert again.seed_saved(lambda day: 1.6 if day == NOW.date().isoformat() else None)
    assert again.month_saved == pytest.approx(5 + 10 * 1.6 - 10)
    assert not again.seed_saved(lambda day: 1.6)  # once
