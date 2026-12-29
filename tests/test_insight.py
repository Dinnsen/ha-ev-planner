"""Insight in Home Assistant: the log, what is read the first time, the evening's choice and the hold."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohttp import ClientResponseError
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.ev_household_planner.insight import (
    Insight,
    days_from_statistics,
    hourly,
    number,
    price_factor,
    share_from_states,
    spot_hours,
    tariff_hours,
)
from custom_components.ev_household_planner.insight_model import STYLES
from custom_components.ev_household_planner.planner import PriceSlot
from custom_components.ev_household_planner.vehicle import Vehicle
from custom_components.ev_household_planner.weekplan import Hour

from .conftest import MERCEDES, PRICE_ENTITY, SOC, TESLA, NotifyCalls, set_tesla

ODOMETER = "sensor.tesla_odometer"
TRACKER = "device_tracker.tesla_location"
OUTSIDE = "sensor.tesla_outside_temperature"
ENERGY = "sensor.tesla_charge_energy_added"


def rows(start: datetime, hours: int, price: float) -> list[dict[str, Any]]:
    return [{"hour": (start + timedelta(hours=h)).isoformat(), "price": price} for h in range(hours)]


def car_device(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The Tesla's device with what Insight looks for on it, and things it must pass by."""
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("test", "tesla")})
    registry = er.async_get(hass)

    def add(entity: str, device_class: str | None = None, state_class: str | None = None, **extra: Any) -> None:
        domain, name = entity.split(".")
        registry.async_get_or_create(
            domain,
            "test",
            name,
            suggested_object_id=name,
            device_id=device.id,
            original_device_class=device_class,
            capabilities={"state_class": state_class} if state_class else None,
            **extra,
        )

    # The battery sensor has a state already; its place in the registry needs the name free for a moment.
    state = hass.states.get(SOC)
    hass.states.async_remove(SOC)
    add(SOC, "battery", "measurement")
    if state is not None:
        hass.states.async_set(SOC, state.state, state.attributes)
    add("sensor.tesla_a_trip_meter", "distance", "total_increasing")
    add(ODOMETER, "distance", "total_increasing")
    add("sensor.tesla_range", "distance", "measurement")
    add("device_tracker.tesla_a_route")
    add(TRACKER)
    add("sensor.tesla_inside_temperature", "temperature", "measurement")
    add(OUTSIDE, "temperature", "measurement")
    add(ENERGY, "energy", "total")
    add("sensor.tesla_energy_used", "energy", "total")
    add("binary_sensor.tesla_door")
    add("sensor.tesla_gone_odometer", "distance", "total_increasing", disabled_by=er.RegistryEntryDisabler.USER)


def insight_of(entry: MockConfigEntry) -> Insight:
    result: Insight = entry.runtime_data.insight
    return result


def learning_from_now(insight: Insight) -> None:
    """Insight as in a household that had learning off until now: nothing logged or read yet.

    A new household learns from its first start (2.5.0b112), before these tests have put the car's sensors there.
    """
    insight.data = Insight._empty()
    insight._sources.clear()
    insight._home_hist = {}
    insight._home_read = None


def at(now: datetime, **change: int) -> datetime:
    return now.replace(**change)


def test_the_small_readers() -> None:
    assert number("1.5") == 1.5
    assert number("unknown") is None and number(None) is None and number("nan") is None and number("inf") is None
    assert tariff_hours({}) == [0.0] * 24
    hours = tariff_hours({"tariffs": {"additional_tariffs": {"a": 0.1, "b": "x"}, "tariffs": {"17": 0.5}}})
    assert hours[17] == 0.6 and hours[3] == 0.1
    assert tariff_hours({"tariffs": {"additional_tariffs": 1, "tariffs": 2}}) == [0.0] * 24
    spot = spot_hours(
        [
            {"HourDK": "2025-09-30T23:00:00", "SpotPriceDKK": 500.0},
            {"TimeDK": "2025-10-01T00:00:00", "DayAheadPriceDKK": 1000.0},
            {"TimeDK": "2025-10-01T00:15:00", "DayAheadPriceDKK": 2000.0},
            {"TimeDK": "2025-10-01T0x:15:00", "DayAheadPriceDKK": 2000.0},
            {"TimeDK": "short", "DayAheadPriceDKK": 1.0},
            {"TimeDK": "2025-10-01T01:00:00", "DayAheadPriceDKK": None},
        ]
    )
    assert spot["2025-09-30"][23] == 0.5 and spot["2025-10-01"][0] == 1.5 and spot["2025-10-01"][1] is None
    # The household's price over spot plus tariffs, from a day known both ways; else VAT.
    known = {"2026-01-01": [2.5] * 24, "2026-01-02": [None] * 24}
    assert price_factor(known, {"2026-01-01": [1.0] * 24}, [1.0] * 24) == 1.25
    assert price_factor(known, {"2026-01-01": [1.5] * 24}, [1.0] * 24) == 1.0
    assert price_factor({}, {}, [0.0] * 24) == 1.25
    assert price_factor({"2026-01-01": [9.0] * 24}, {"2026-01-01": [1.0] * 24}, [0.0] * 24) == 1.25


def test_days_from_statistics() -> None:
    day = datetime(2026, 11, 3, tzinfo=dt_util.get_default_time_zone())
    hour = 3600

    def rows(values: list[tuple[int, float | None]], key: str) -> list[dict[str, Any]]:
        return [{"start": day.timestamp() + offset * hour, key: value} for offset, value in values]

    found = days_from_statistics(
        {
            "odo": [*rows([(7, 0.4), (8, 30.0), (17, 30.0), (30, 5.0), (31, 9000.0), (32, None)], "change")],
            "energy": rows([(20, 12.0), (21, -3.0), (22, 500.0)], "change"),
            "temp": [
                {"start": day + timedelta(hours=1), "mean": 4.0},
                {"start": day + timedelta(hours=2), "mean": 6.0},
            ],
            "soc": rows([(6, 80.0), (8, 70.0), (17, 60.0), (20, 90.0)], "mean"),
        },
        {"odometer": "odo", "energy": "energy", "temperature": "temp", "soc": "soc", "tracker": "x"},
        60.0,
    )
    first = dt_util.as_local(day).date().isoformat()
    assert found[first] == {
        "km": 60.4,
        "out": float(dt_util.as_local(day + timedelta(hours=8)).hour),
        "charged": 12.0,
        "temp": 5.0,
        "used": 12.0,
    }
    assert len(found) == 2
    assert days_from_statistics({}, {"odometer": None}, None) == {}


async def test_on_in_a_new_household_and_off_until_it_is_turned_on(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    # A new household learns from the start (2.5.0b112); the week plan does not steer.
    assert planner.settings["insight"] is True and insight.enabled
    assert planner.settings["insight_use"] is False
    switch = next(
        s.entity_id for s in hass.states.async_all("switch") if s.entity_id.endswith("_insight_log_and_learn")
    )
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    assert not insight.enabled
    live, prices = dict(insight.data["live"]), dict(insight.data["prices"])
    await insight.async_tick(dt_util.now())
    assert insight.data["live"] == live and insight.data["prices"] == prices
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert insight.enabled
    assert planner.vehicles[TESLA].week_target is None


async def test_the_cars_sensors_are_found_on_its_device(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    insight = insight_of(init_integration)
    planner = init_integration.runtime_data
    # Before the battery sensor is in a device: nothing but the battery.
    assert insight.sources(planner.vehicles[TESLA])["odometer"] is None
    insight._sources.clear()
    car_device(hass, init_integration)
    found = insight.sources(planner.vehicles[TESLA])
    assert found == {"soc": SOC, "odometer": ODOMETER, "tracker": TRACKER, "temperature": OUTSIDE, "energy": ENERGY}
    assert insight.sources(planner.vehicles[TESLA]) is found
    assert insight.sources(planner.vehicles[MERCEDES])["soc"] is None


async def test_a_trip_and_the_day_are_written_down(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    car_device(hass, init_integration)
    learning_from_now(insight)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    with patch.object(insight, "_wants_backfill", return_value=False):
        hass.states.async_set(ODOMETER, "1000")
        hass.states.async_set(ENERGY, "5")
        hass.states.async_set(OUTSIDE, "4")
        hass.states.async_set(TRACKER, "home")
        set_tesla(hass, soc=80, cable=False)
        await hass.async_block_till_done()
        await insight.async_tick(now)
        live = insight.data["live"][TESLA]
        assert live["place"] == "home" and live["odo"] == 1000
        # An unknown position is the last one; the same place is no trip.
        hass.states.async_set(TRACKER, "unavailable")
        await insight.async_tick(now + timedelta(minutes=1))
        assert live["place"] == "home" and live.get("trip") is None
        # The position wanders: off and home again with nothing driven is not a trip.
        hass.states.async_set(TRACKER, "not_home")
        await insight.async_tick(now + timedelta(minutes=2))
        assert live["trip"]["from"] == "home" and live["out"] == 20.03
        hass.states.async_set(TRACKER, "home")
        hass.states.async_set(ODOMETER, "1000.2")
        await insight.async_tick(now + timedelta(minutes=3))
        assert insight.data["trips"] == []
        # A real trip: to work, 12 km and 5 % later. The odometer jumping far is another sensor.
        hass.states.async_set(TRACKER, "not_home")
        await insight.async_tick(now + timedelta(minutes=10))
        hass.states.async_set(ODOMETER, "1012.2")
        hass.states.async_set(ENERGY, "9")
        set_tesla(hass, soc=75, cable=False)
        hass.states.async_set(TRACKER, "work")
        await hass.async_block_till_done()
        await insight.async_tick(now + timedelta(minutes=30))
        trip = insight.data["trips"][0]
        assert (trip["from"], trip["to"], trip["km"], trip["kwh"], trip["temp"]) == ("home", "work", 12.0, 3.0, 4.0)
        assert (trip["soc_start"], trip["soc_end"], trip["vehicle"]) == (80.0, 75.0, TESLA)
        hass.states.async_set(ODOMETER, "99999")
        hass.states.async_set(ENERGY, "999")
        await insight.async_tick(now + timedelta(minutes=31))
        assert round(live["km"], 1) == 12.2 and live["charged"] == 4.0
        # From one zone straight to the next between two readings.
        hass.states.async_set(ODOMETER, "100003")
        hass.states.async_set(TRACKER, "school")
        await insight.async_tick(now + timedelta(minutes=40))
        assert [t["to"] for t in insight.data["trips"]] == ["work", "school"]
        # The next day: yesterday's line. The Mercedes has nothing to read from, and gets none.
        await insight.async_tick(now + timedelta(days=1))
        day = insight.data["days"][TESLA][dt_util.as_local(now).date().isoformat()]
        assert day == {"km": 16.2, "used": 3.0, "charged": 4.0, "temp": 4.0, "out": 20.03}
        assert MERCEDES not in insight.data["days"]
        # Old trips and days go, and so do those of a car that is gone.
        insight.data["trips"].append({"end": "2020-01-01T00:00:00+00:00"})
        insight.data["days"]["gone"] = {"2026-10-18": {}}
        insight.data["days"][TESLA]["2020-01-01"] = {}
        insight.data["forecasts"]["2020-01-01"] = {}
        insight.data["ledger"]["2020-01-01"] = {}
        insight._prune(now + timedelta(days=1))
        assert len(insight.data["trips"]) == 2 and list(insight.data["days"]) == [TESLA]
        assert "2020-01-01" not in insight.data["days"][TESLA]
        assert "2020-01-01" not in insight.data["forecasts"] and "2020-01-01" not in insight.data["ledger"]


async def test_a_car_that_only_reports_where_it_stopped_gets_a_trip_for_each_stop(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    """Its position and odometer come only when it is parked: each new stop ends a trip, timed back from the stop."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    car_device(hass, init_integration)
    learning_from_now(insight)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    with patch.object(insight, "_wants_backfill", return_value=False):
        hass.states.async_set(ODOMETER, "1000")
        hass.states.async_set(TRACKER, "home", {"latitude": 55.49, "longitude": 9.47})
        set_tesla(hass, soc=80, cable=False)
        await hass.async_block_till_done()
        await insight.async_tick(now)
        # Parked at a customer's 20 km away: the odometer and the position come together.
        hass.states.async_set(ODOMETER, "1020")
        hass.states.async_set(TRACKER, "not_home", {"latitude": 55.60, "longitude": 9.60})
        await insight.async_tick(now + timedelta(hours=1))
        # On to the next, 8 km further.
        hass.states.async_set(ODOMETER, "1028")
        hass.states.async_set(TRACKER, "not_home", {"latitude": 55.65, "longitude": 9.70})
        await insight.async_tick(now + timedelta(hours=3))
        # Home again.
        hass.states.async_set(ODOMETER, "1050")
        hass.states.async_set(TRACKER, "home", {"latitude": 55.49, "longitude": 9.47})
        await insight.async_tick(now + timedelta(hours=5))
        trips = insight.data["trips"]
        assert [(t["from"], t["to"], t["km"]) for t in trips] == [
            ("home", "not_home", 20.0),
            ("not_home", "not_home", 8.0),
            ("not_home", "home", 22.0),
        ]
        # Each trip ends at its stop and began about as long before as 40 km/h takes.
        first = trips[0]
        assert dt_util.parse_datetime(first["end"]) - dt_util.parse_datetime(first["start"]) == timedelta(minutes=30)


async def test_trips_without_a_tracker_or_an_odometer(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla, mercedes = planner.vehicles[TESLA], planner.vehicles[MERCEDES]
    # No home entity: the car is taken to be at home, and no trips are found.
    assert insight._place(mercedes, None, None) == "home"
    tesla.config = {**tesla.config, "home_entity": "binary_sensor.tesla_home"}
    tesla.home = None
    assert insight._place(tesla, None, "work") == "work"
    tesla.home = False
    assert insight._place(tesla, None, "home") is None
    tesla.home = True
    assert insight._place(tesla, None, None) == "home"
    # A home entity that is a tracker is the tracker.
    tesla.config = {**tesla.config, "home_entity": TRACKER}
    assert insight.sources(tesla)["tracker"] == TRACKER
    # Without an odometer: a trip counts when the battery fell or it took a while.
    start = {"start": now.isoformat(), "from": "home", "odo": None, "soc": 80.0, "temp": None}
    insight._end_trip(tesla, dict(start), "work", now + timedelta(minutes=1), None, 80.0)
    assert insight.data["trips"] == []
    insight._end_trip(tesla, dict(start), "work", now + timedelta(minutes=1), None, 78.0)
    insight._end_trip(tesla, {**start, "soc": None}, "work", now + timedelta(minutes=9), None, None)
    assert [(t["km"], t["kwh"]) for t in insight.data["trips"]] == [(None, 1.2), (None, None)]
    # A day with nothing read is not written.
    insight._close_day(TESLA, {"day": "2026-10-19", "seen": False})
    insight._close_day(TESLA, {})
    assert insight.data["days"] == {}


async def test_prices_and_the_forecast_are_kept(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    midnight = dt_util.start_of_local_day(now)
    hass.states.async_set(
        PRICE_ENTITY,
        "1",
        {
            "raw_today": rows(midnight, 24, 1.0),
            "raw_tomorrow": rows(midnight + timedelta(days=1), 24, 2.0),
            "forecast": rows(midnight + timedelta(days=2), 30, 3.0),
        },
    )
    await hass.async_block_till_done()
    with patch.object(insight, "_wants_backfill", return_value=False):
        await insight.async_tick(now)
    today = dt_util.as_local(now).date()
    assert insight.data["prices"][today.isoformat()] == [1.0] * 24
    assert insight.data["prices"][(today + timedelta(days=1)).isoformat()] == [2.0] * 24
    forecast = insight.data["forecasts"][today.isoformat()]
    assert forecast["prices"] == [3.0] * 30 and forecast["start"] == (midnight + timedelta(days=2)).isoformat()
    slots = [
        PriceSlot(midnight, midnight + timedelta(minutes=30), 1.0, False),
        PriceSlot(midnight + timedelta(minutes=30), midnight + timedelta(hours=1), 2.0, False),
    ]
    assert hourly(slots, today)[0] == 1.5 and hourly(slots, today, forecast=True)[0] is None
    # A broken tick never stops the planning.
    with patch.object(insight, "_sample", side_effect=RuntimeError("no")):
        await insight.async_tick(now + timedelta(hours=1))


async def test_the_first_time_reads_what_is_already_there(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, aioclient_mock: AiohttpClientMocker
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    car_device(hass, init_integration)
    learning_from_now(insight)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    yesterday = dt_util.start_of_local_day(now) - timedelta(days=1)
    stats = {
        ODOMETER: [{"start": yesterday.timestamp() + 8 * 3600, "change": 42.0}],
        SOC: [{"start": yesterday.timestamp(), "mean": 80.0}],
    }
    recorder = SimpleNamespace(async_add_executor_job=AsyncMock(return_value=stats))
    today = dt_util.as_local(now).date()
    hass.states.async_set(
        PRICE_ENTITY,
        "1",
        {
            "region_code": "DK1",
            "tariffs": {"additional_tariffs": {"a": 0.5}, "tariffs": {}},
            "raw_today": [
                {"hour": (dt_util.start_of_local_day(now) + timedelta(hours=h)).isoformat(), "price": 2.5}
                for h in range(24)
            ],
        },
    )
    await hass.async_block_till_done()
    old = {"records": [{"HourDK": "2025-09-01T10:00:00", "SpotPriceDKK": 1000.0}]}
    new = {
        "records": [{"TimeDK": f"{today.isoformat()}T{h:02d}:00:00", "DayAheadPriceDKK": 1500.0} for h in range(24)]
        + ["odd"]
    }
    aioclient_mock.get("https://api.energidataservice.dk/dataset/Elspotprices", json=old)
    aioclient_mock.get("https://api.energidataservice.dk/dataset/DayAheadPrices", json=new)
    pause = AsyncMock()
    with (
        patch("homeassistant.components.recorder.get_instance", return_value=recorder),
        patch("custom_components.ev_household_planner.insight.asyncio.sleep", pause),
    ):
        await insight.async_tick(now)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert pause.await_count >= 2
    assert insight.data["days"][TESLA][yesterday.date().isoformat()] == {
        "km": 42.0,
        "used": None,
        "charged": None,
        "temp": None,
        "out": 8.0,
    }
    done = insight.data["done"]
    assert done["cars"][TESLA]["days"] == 1 and MERCEDES in done["cars"]
    # The household's price is 2.5 where spot is 1.5 and the tariff 0.5: a factor of 1.25 on the older days.
    assert done["prices"]["factor"] == 1.25 and done["prices"]["area"] == "DK1"
    assert insight.data["spot"]["2025-09-01"][10] == 1.875 and today.isoformat() not in insight.data["spot"]
    assert not insight._wants_backfill() and insight._task is None
    kinds = [event["kind"] for event in planner.events.items]
    assert "insight_backfill" in kinds and "insight_prices" in kinds
    # A sensor that does not say where it is: no prices are fetched, and it is not asked again.
    del done["prices"]
    hass.states.async_set(PRICE_ENTITY, "1", {})
    await insight._async_backfill(now)
    assert done["prices"]["area"] is None
    # The recorder failing is written down and tried again another day.
    del done["cars"][TESLA]
    recorder.async_add_executor_job.side_effect = RuntimeError("busy")
    with patch("homeassistant.components.recorder.get_instance", return_value=recorder):
        await insight._async_backfill(now)
    assert TESLA not in done["cars"]
    assert any(event.get("error") == "busy" for event in planner.events.items)
    # An answer that is not what was asked for is no prices.
    aioclient_mock.clear_requests()
    aioclient_mock.get("https://api.energidataservice.dk/dataset/DayAheadPrices", json=["odd"])
    with patch("custom_components.ev_household_planner.insight.asyncio.sleep", pause):
        assert await insight._async_spot("DK1", today, today + timedelta(days=1)) == []
        # Asked too often: it waits longer each time, and gives up after four.
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            "https://api.energidataservice.dk/dataset/DayAheadPrices",
            status=429,
            text="Rate limit is exceeded. Try again in 7 seconds.",
        )
        pause.reset_mock()
        with pytest.raises(ClientResponseError):
            await insight._async_spot("DK1", today, today + timedelta(days=1))
        assert [call.args[0] for call in pause.await_args_list] == [3.0, 9.0, 3.0, 9.0, 3.0, 9.0, 3.0]
        # Told to wait very long, or not told how long: it stops at once, or waits a minute.
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            "https://api.energidataservice.dk/dataset/DayAheadPrices", status=429, text="Try again in 9000 seconds."
        )
        pause.reset_mock()
        with pytest.raises(ClientResponseError):
            await insight._async_spot("DK1", today, today + timedelta(days=1))
        assert pause.await_count == 1
        aioclient_mock.clear_requests()
        aioclient_mock.get("https://api.energidataservice.dk/dataset/DayAheadPrices", status=429, text="No.")
        pause.reset_mock()
        with pytest.raises(ClientResponseError):
            await insight._async_spot("DK1", today, today + timedelta(days=1))
        assert pause.await_args_list[1].args[0] == 62.0
        # A fetch that was stopped goes on from where it was, with what it had.
        aioclient_mock.clear_requests()
        aioclient_mock.get("https://api.energidataservice.dk/dataset/DayAheadPrices", json=new)
        hass.states.async_set(
            PRICE_ENTITY, "1", {"region_code": "DK1", "tariffs": {"additional_tariffs": {"a": 0.5}, "tariffs": {}}}
        )
        del done["prices"]
        done["spot_next"] = (today - timedelta(days=1)).isoformat()
        insight.data["spot_raw"] = {"2025-01-01": [1.0] * 24}
        insight.data["spot"] = {}
        await insight._async_import_prices(now)
    assert "spot_next" not in done and insight.data["spot_raw"] == {}
    assert insight.data["spot"]["2025-01-01"][0] == 1.875 and done["prices"]["days"] == 2
    assert len(aioclient_mock.mock_calls) == 1


def seed(insight: Insight, now: datetime, kwh: float = 3.0) -> None:
    """Forty days of light driving for both cars."""
    today = dt_util.as_local(now).date()
    for vehicle_id in (TESLA, MERCEDES):
        insight.data["days"][vehicle_id] = {
            (today - timedelta(days=ago)).isoformat(): {
                "km": None,
                "used": kwh,
                "charged": 5.0,
                "temp": None,
                "out": None,
            }
            for ago in range(1, 41)
        }


def night_prices(hass: HomeAssistant, now: datetime, tonight: float, later: float) -> None:
    midnight = dt_util.start_of_local_day(now)
    hass.states.async_set(
        PRICE_ENTITY,
        "1",
        {
            "raw_today": rows(midnight, 24, tonight),
            "raw_tomorrow": rows(midnight + timedelta(days=1), 24, tonight),
            # A forecast moves from hour to hour (one that does not, far under the prices, is only the tariffs).
            "forecast": [
                {**row, "price": later + (i % 24) / 200}
                for i, row in enumerate(rows(midnight + timedelta(days=2), 96, later))
            ],
        },
    )


async def test_the_evening_which_car_and_the_hold(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla, mercedes = planner.vehicles[TESLA], planner.vehicles[MERCEDES]
    await planner.async_update_settings(
        {"insight": True, "insight_notify": True, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 70})
    assert insight.window == (21, 7) and not insight.in_window(now) and insight.in_window(at(now, hour=23))
    assert [len(group) for group in insight.groups()] == [2]
    # Still learning: nobody is told anything.
    night_prices(hass, now, 3.0, 1.0)
    await hass.async_block_till_done()
    await insight._async_decide(now, tell=True)
    assert insight.tonight["groups"][0]["reason"] == "learning" and not notify.calls
    # Both can wait and the coming nights are cheaper: no car tonight, and the plan holds the cars at their floor.
    seed(insight, now)
    set_tesla(hass, soc=50, cable=False)
    await hass.async_block_till_done()
    await insight._async_decide(now, tell=True)
    group = insight.tonight["groups"][0]
    assert (group["pick"], group["wait"], group["reason"]) == (None, True, "cheaper")
    assert not notify.calls  # nothing to do: no message (2.5.2b42; it said "Ingen bil behøver laderen")
    # The week plan steers: the car's stay gets the plan's target, and only that (PLANREGLER.md, rule 1; 2.5.0b82).
    week = insight.week["cars"][TESLA]
    assert week["steer"] and tesla.week_target == week["target"]
    assert tesla.target == week["target"]
    assert insight.data["ledger"][dt_util.as_local(now).date().isoformat()]["wait"] is True
    # The car's lowest level is a requirement in the week plan itself, not lifted on top of it afterwards.
    tesla.settings["min_soc"] = 60
    await insight.async_week(now)
    assert tesla.week_target is not None and tesla.week_target >= 60 - 0.1
    assert tesla.target == tesla.week_target
    # A trip's or a calendar's own target is never held back.
    tesla.calendar_target = 90.0
    assert tesla.target == 90
    tesla.calendar_target = None
    # The departure's day's own target is only a wish (Auto) until it is Fast: then the week plan must have it.
    assert tesla.deadline is not None
    day = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")[tesla.deadline.weekday()]
    tesla.settings["day_targets"] = {day: 77}
    await insight.async_week(now)
    assert tesla.target == tesla.week_target
    tesla.settings["day_fixed"] = [day]
    await insight.async_week(now)
    assert tesla.day_fixed and tesla.week_target is not None and tesla.week_target >= 77 - 0.1
    assert tesla.target == tesla.week_target
    # A Fast day over the car's own limit (80 %), which EV Planner can set: planned as a trip's target, before the
    # limit is raised (it is raised when the stay for that departure starts; the review of 2.5.2b39).
    tesla.settings["day_targets"] = {day: 90}
    await insight.async_week(now)
    assert tesla.target_from_car == 80
    assert tesla.week_target is not None and tesla.week_target >= 90 - 0.1
    tesla.settings["day_targets"], tesla.settings["day_fixed"] = {}, []
    tesla.settings["min_soc"] = 20
    await insight.async_week(now)
    # No cheaper night, and both have enough for tomorrow: no car charges, and the plan holds them at their floor.
    night_prices(hass, now, 1.0, 3.0)
    await hass.async_block_till_done()
    await insight._async_decide(now)
    group = insight.tonight["groups"][0]
    assert (group["pick"], group["wait"], group["reason"]) == (None, False, "enough")
    assert tesla.week_target == insight.week["cars"][TESLA]["target"]
    # Every night, as it chose before: the emptier car should have the charger, and it is not plugged in.
    planner.settings["insight_style"] = 10
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    group = insight.tonight["groups"][0]
    assert (group["pick"], group["wait"]) == (TESLA, False)
    # Every night: the week plan fills every stay as before.
    assert tesla.week_target == insight.week["cars"][TESLA]["target"] >= tesla.current_soc
    # It says why: the week plan's own reason, its target and when (2.5.2b42; before, a busy day's need).
    assert tesla.week_target is not None and tesla.week_deadline is not None
    assert notify.messages()[-1] == planner.text(
        "insight_plug_week",
        car="Tesla",
        target=round(tesla.week_target),
        time=planner.time_text(tesla.week_deadline, now),
    )
    # Plugged in already: nothing to say. (The Mercedes has what it aims for: with the nights in turn, a Mercedes
    # at 70 % for 80 % would get tonight, the Tesla charging 20-21 at the same price; proposal fix2, rule 2.)
    set_tesla(hass, soc=50, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 80})
    await hass.async_block_till_done()
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    assert not notify.calls
    # Nor about the other car when the plan's car is the one plugged in: the night is its (second review of 2.5.2b42).
    with patch.object(insight, "week_pick", return_value=TESLA):
        await insight._async_decide(now, tell=True)
    assert not notify.calls
    assert not planner.plug_needed(planner.vehicles[MERCEDES], now)  # its charger is taken by the Tesla
    # Both under their floor: the one that lacks most, and the other in the daytime.
    seed(insight, now, kwh=30.0)
    set_tesla(hass, soc=20, cable=False)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 30})
    await hass.async_block_till_done()
    await insight._async_decide(now, tell=True)
    assert insight.tonight["groups"][0]["both"] is True
    # The week plan never gives both the same hour: the car it charges the most in the coming hours is named.
    assert tesla.week_target is not None and tesla.week_deadline is not None
    assert notify.messages()[-1] == planner.text(
        "insight_plug_week",
        car="Tesla",
        target=round(tesla.week_target),
        time=planner.time_text(tesla.week_deadline, now),
    )
    # In the window the evening's choice stands.
    inside = at(now, hour=23)
    kept = insight.data["ledger"][dt_util.as_local(now).date().isoformat()]
    set_tesla(hass, soc=80, cable=False)
    await hass.async_block_till_done()
    await insight._async_decide(inside)
    assert insight.data["ledger"][dt_util.as_local(now).date().isoformat()] is kept
    # After midnight the night still belongs to the evening before; in the morning a new day is not kept before noon.
    await insight._async_decide(inside + timedelta(hours=3))
    assert len(insight.data["ledger"]) == 1
    await insight._async_decide(at(now, hour=9) + timedelta(days=1))
    assert len(insight.data["ledger"]) == 1
    # A car without a charge level has no outlook; a ready-by time with its own target must be met.
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": None})
    assert insight.outlook(mercedes, now) is None
    tesla.calendar_target = 90.0
    tesla.deadline = now + timedelta(hours=10)
    assert insight._known_need(tesla, now) == 54.0
    tesla.calendar_target = None
    assert insight._known_need(tesla, now) == 0.0


async def test_the_evening_asks_about_the_swap_when_the_week_plan_gives_the_night_to_the_other_car(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    """PLANREGLER.md, rules 2 and 7 (proposal fix2). The week plan gives tonight's night to the car that is not in the
    shared charger: the evening asks about the swap, with its two answers. Since 2.5.2b42 a car whose charger is taken
    was never asked for (``plug_needed``), so the night went unused and the other car left without it."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings(
        {"insight": True, "insight_notify": True, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    seed(insight, now, kwh=20.0)
    night_prices(hass, now, 1.0, 3.0)
    # The Tesla is in the charger with what it needs; the Mercedes, home without the cable, is nearly empty.
    set_tesla(hass, soc=80, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 10})
    await hass.async_block_till_done()
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    # Waiting for the answer (the owner 29/12): the night is not planned for the Mercedes yet, but it is asked about.
    assert insight.week_pick([TESLA, MERCEDES], now) != MERCEDES
    assert insight._night_kwh(MERCEDES, now) <= 0.5
    assert notify.calls
    call = notify.calls[-1]
    assert "Mercedes" in call["message"]
    actions = [action["action"] for action in call["data"]["actions"]]
    assert actions == [f"EV_PLANNER_SWAP_NIGHT_{MERCEDES}", f"EV_PLANNER_KEEP_NIGHT_{TESLA}"]
    assert not planner.plug_needed(planner.vehicles[MERCEDES], now)  # the reminder still leaves a taken charger alone
    # Answered "keep the Tesla": the night is the Tesla's, and nothing more is said about it.
    await insight.async_keep_night(TESLA, now)
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    assert insight._night_kwh(MERCEDES, now) <= 0.5
    assert not notify.calls
    # Without the week plan steering, nothing is asked (rule 0).
    await planner.async_update_settings({"insight_use": False})
    insight.data.pop("keep", None)
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    assert not any("actions" in (call.get("data") or {}) for call in notify.calls)


async def test_the_swap_question_goes_also_with_the_evening_message_off_and_the_plan_waits_for_the_answer(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    """PLANREGLER.md, rules 2 and 7 (proposal fix2, the owner 29/12). At a shared charger the question about moving
    the cable is sent whenever the week plan steers, also with the evening message off, never in the night. Until it
    is answered, the car in the charger keeps it, the night too, and the other car gets no hour outside the night;
    answered "I'll plug it in", the night is the other car's."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings(
        {"insight": True, "insight_notify": False, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    seed(insight, now, kwh=8.0)
    night_prices(hass, now, 1.0, 3.0)
    # The Tesla in the charger has what it needs and would like a little more; the Mercedes, nearly empty, leaves at
    # 07.00.
    set_tesla(hass, soc=75, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 10, "ready_by": "07:00", "use_ready_by": True})
    await hass.async_block_till_done()
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    # Asked, with its two answers, though the evening message is off.
    assert [call for call in notify.calls if (call.get("data") or {}).get("actions")]
    call = notify.calls[-1]
    assert [action["action"] for action in call["data"]["actions"]] == [
        f"EV_PLANNER_SWAP_NIGHT_{MERCEDES}",
        f"EV_PLANNER_KEEP_NIGHT_{TESLA}",
    ]
    assert len(notify.calls) == 1  # only the question
    # Not answered yet: the Tesla keeps the night, and the Mercedes is not planned before it.
    night = insight.week["cars"]
    assert insight._night_kwh(MERCEDES, now) <= 0.5
    assert not any(
        dt_util.parse_datetime(str(charge["start"])) < at(now, hour=21)
        for charge in night[MERCEDES].get("charges") or []
    )
    # Answered "I'll plug the Mercedes in": the night is the Mercedes', and nothing more is asked tonight.
    await insight.async_swap_night(MERCEDES, now)
    assert insight._night_kwh(MERCEDES, now) > 0.5
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    assert not notify.calls
    # Never in the night.
    insight.data.pop("swap", None)
    await insight.async_week(now)
    notify.calls.clear()
    await insight._async_decide(at(now, hour=23), tell=True)
    assert not any((call.get("data") or {}).get("actions") for call in notify.calls)


async def test_the_window_the_time_of_the_message_and_the_ripe_message(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings(
        {
            "insight": True,
            "insight_use": True,
            "insight_notify": True,
            "insight_window": True,
            "insight_from": "22:00",
            "insight_to": "06:00",
            "insight_notify_at": "20:01",
            "phones": ["notify.mobile_app_phone"],
        }
    )
    assert insight.window == (22, 6)
    planner.settings["insight_from"] = "odd"
    assert insight.window == (21, 6)
    planner.settings.update(insight_from="01:00", insight_to="05:00")
    assert insight.in_window(at(now, hour=2)) and not insight.in_window(at(now, hour=6))
    planner.settings.update(insight_from="22:00", insight_to="06:00")
    # The ledger has held for a month: the household is told once.
    today = dt_util.as_local(now).date()
    seed(insight, now)
    insight.data["ledger"] = {
        (today - timedelta(days=ago)).isoformat(): {"wait": False, "cars": {TESLA: {"p90": 5.0, "ripe": True}}}
        for ago in range(2, 30)
    }
    assert insight.scored()["ripe"]
    with patch.object(insight, "_wants_backfill", return_value=False):
        await insight.async_tick(now)  # the hour's work
        notify.calls.clear()
        await insight.async_tick(now + timedelta(minutes=1))  # the minute of the message
    assert any("%" in message for message in notify.messages())
    assert "ripe" in insight.data["done"]
    notify.calls.clear()
    await insight._async_tell(now)
    assert not any("%" in message for message in notify.messages())


async def test_what_the_panel_and_the_export_get_and_what_is_kept(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, hass_ws_client: WebSocketGenerator
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    await insight._async_decide(now)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "ev_household_planner/insight"})
    result = (await client.receive_json())["result"]
    assert result["enabled"] is True and result["cars"][TESLA]["days"] == 40
    assert len(result["detail"][TESLA]["week"]) == 7 and result["detail"][TESLA]["week"][0]["p90"] == 3.0
    assert result["window"] == [21, 7] and result["tonight"]["groups"]
    assert len(result["detail"][TESLA]["needs"]) == 40 and len(result["errors"]) == 6
    insight.data["prices"] = {"2026-10-18": [2.0] * 24, "2026-10-19": [1.0] * 23 + [None]}
    insight.data["spot"] = {"2026-10-17": [None] * 24}
    shown = insight.detail()["price_days"]
    assert shown["2026-10-18"] == {"night": 1.0, "mean": 2.0, "own": True}
    assert shown["2026-10-17"] == {"night": 2.0, "mean": None, "own": False}
    assert insight.detail()["price_hours"]["2026-10-18"] == [2.0] * 24
    assert insight.detail()["rhythm"][6][0] == 2.0 and insight.detail()["rhythm"][2][0] is None
    assert len(result["detail"][TESLA]["backtest"]) == 12
    assert result["detail"][TESLA]["calibration"][0] == {"said": 0.5, "hit": 1.0}
    await client.send_json({"id": 2, "type": "ev_household_planner/state"})
    assert (await client.receive_json())["result"]["insight"]["groups"]
    await client.send_json(
        {
            "id": 3,
            "type": "ev_household_planner/settings",
            "settings": {"insight_to": "06:30", "insight_style": 1},
        }
    )
    assert (await client.receive_json())["success"]
    assert "insight_level" not in planner.settings
    assert planner.settings["insight_style"] == 1
    # A trip made often can be given a name; the prices from now on are sent with the rest.
    names = {TESLA: [{"km": 24.3, "name": "Work", "lat": 56.2, "lon": 10.1}]}
    await client.send_json({"id": 4, "type": "ev_household_planner/settings", "settings": {"insight_names": names}})
    assert (await client.receive_json())["success"]
    assert planner.settings["insight_names"] == names
    assert all(set(slot) == {"start", "price", "forecast", "raw"} for slot in insight.detail()["ahead"])
    # Saved and read again; a damaged file starts empty.
    await insight.async_save()
    again = Insight(planner)
    await again.async_load()
    assert again.data["days"][TESLA] == insight.data["days"][TESLA]
    with patch.object(again._store, "async_load", side_effect=ValueError("bad")):
        again.data = again._empty()
        await again.async_load()
    assert again.data["days"] == {}
    with patch.object(again._store, "async_load", return_value={"days": [], "done": {}}):
        await again.async_load()
    assert again.data["days"] == {} and again.data["done"] == {"cars": {}}
    await again.async_remove()


async def test_tonight_is_kept_over_a_restart_in_the_window_and_follows_a_new_choice(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    night_prices(hass, now, 1.0, 3.0)
    await hass.async_block_till_done()
    evening = now.replace(hour=20)
    await insight._async_decide(evening)
    kept = insight.tonight
    assert kept["groups"]
    # Home Assistant starts again at 23: tonight is what was kept in the evening, not nothing.
    insight.tonight = {}
    late = at(now, hour=23)
    await insight._async_decide(late)
    assert insight.tonight == kept
    # A new choice of how careful is looked at again at once, in the window too.
    with patch.object(insight, "_async_decide", wraps=insight._async_decide) as decide:
        await planner.async_update_settings({"insight_style": 10})
    assert decide.call_args.kwargs.get("again") is True


def sunny_noons(hass: HomeAssistant, now: datetime) -> None:
    """Dear all night, cheap at noon from tomorrow on."""
    midnight = dt_util.start_of_local_day(now)
    days = [rows(midnight + timedelta(days=ahead), 24, 2.0) for ahead in range(6)]
    for ahead, day in enumerate(days):
        for row in day[11:15]:
            row["price"] = 0.5 if ahead else 2.0
    hass.states.async_set(
        PRICE_ENTITY,
        "1",
        {"raw_today": days[0], "raw_tomorrow": days[1], "forecast": [row for day in days[2:] for row in day]},
    )


def trips_out(insight: Insight, now: datetime, vehicle_id: str, leave: int, back: int) -> None:
    """Four weeks of the car leaving home at ``leave`` and coming back at ``back`` every day."""
    today = dt_util.start_of_local_day(now)
    for ago in range(28, 0, -1):
        day = today - timedelta(days=ago)
        for start, end, origin, place in (
            (day + timedelta(hours=leave), day + timedelta(hours=leave, minutes=30), "home", None),
            (day + timedelta(hours=back), day + timedelta(hours=back, minutes=30), None, "home"),
        ):
            insight.data["trips"].append(
                {"vehicle": vehicle_id, "start": start.isoformat(), "end": end.isoformat(), "from": origin, "to": place}
            )


async def test_the_cable_decides_who_charges_now_and_every_screen_has_the_cars_own_periods(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, hass_ws_client: WebSocketGenerator
) -> None:
    """PLANREGLER.md, rules 1 and 2 (2.5.0b101). 27/11: the front page had the Tesla charging in an hour it had
    no cable in, the car's page another time, and the Mercedes, plugged in under its minimum, never charged."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla, mercedes = planner.vehicles[TESLA], planner.vehicles[MERCEDES]
    await planner.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    insight._styles = (dt_util.now().date(), list(STYLES))
    # "Lad ved lavt batteri" is on for both (the household's own choice, rule 14): each would charge at once.
    await planner.async_set_vehicle(TESLA, {"low_soc_charging": True, "low_soc_level": 20})
    await planner.async_set_vehicle(MERCEDES, {"low_soc_charging": True, "low_soc_level": 20, "manual_soc": 13})
    set_tesla(hass, soc=15, cable=False)
    await hass.async_block_till_done()
    assert tesla.connected is False
    mercedes.connected = True
    await insight._async_hold(now)
    cars = insight.week["cars"]
    # No cable in the Tesla: the hour that is now is not its. The Mercedes is in the charger, and charges.
    assert cars[TESLA]["kwh"][0] == 0
    assert cars[MERCEDES]["kwh"][0] > 0
    assert not any(a > 0 and b > 0 for a, b in zip(cars[TESLA]["kwh"], cars[MERCEDES]["kwh"], strict=True))
    # The hour of a car without a cable comes: the plan is made again around it, not left standing.
    assert insight._due(now) is False
    cars[TESLA]["kwh"][0] = 1.0
    assert insight._due(now) is True
    cars[TESLA]["kwh"][0] = 0
    # One plan (2.5.0b104): the stay is laid out in quarters once, when the plan is made, and the charger and every
    # screen follow those periods.
    laid = cars[MERCEDES]["laid"]
    assert laid and laid["segments"]
    assert [(c["start"], c["end"]) for c in cars[MERCEDES]["charges"][: len(laid["segments"])]] == [
        tuple(seg) for seg in laid["segments"]
    ]
    mercedes.week_target = cars[MERCEDES]["target"]
    mercedes.week_deadline = dt_util.parse_datetime(cars[MERCEDES]["deadline"])
    power = planner.vehicle_power(mercedes)
    followed = insight.lay_out(mercedes, now, power, [], want=5.0)
    assert [(seg["start"].isoformat(), seg["end"].isoformat()) for seg in followed.segments] == [
        tuple(seg) for seg in laid["segments"]
    ]
    # What the car charges after that changes nothing in its periods: it stops when it has its target.
    mercedes.settings["manual_soc"] = 17
    assert insight.lay_out(mercedes, now, power, [], want=1.0).segments == followed.segments
    # Its periods used, short of its target, the plan is made again once (it charged slower than planned).
    end = dt_util.parse_datetime(laid["segments"][-1][1])
    assert end is not None
    assert insight.ran_out(end - timedelta(minutes=1)) is False
    mercedes.week_deadline = end + timedelta(hours=1)
    assert insight.ran_out(end) is True
    assert insight.ran_out(end) is False
    # A later stay's hours are laid out in quarters the same way, for the screens.
    start = dt_util.parse_datetime(insight.week["start"])
    assert start is not None
    first = start + timedelta(minutes=20)
    week_car = {
        "steer": True,
        "soc": 13.0,
        "deadline": (start + timedelta(hours=5)).isoformat(),
        "laid": {
            "segments": [[first.isoformat(), (first + timedelta(minutes=45)).isoformat()]],
            "battery_kwh": 7.2,
            "grid_kwh": 8.0,
            "cost": 9.0,
            "soc": 13.0,
            "end_soc": 24.0,
            "power": 11.0,
        },
        "kwh": [5.0, 2.2] + [0.0] * 28 + [9.9, 2.0] + [0.0] * 136,
        "typical": [20.0] * 168,
        "charges": [
            {"start": "", "end": "", "from": 0, "to": 2, "kwh": 7.2, "cost": 9.0, "why": "need", "level": 24.0},
            {"start": "", "end": "", "from": 30, "to": 32, "kwh": 11.9, "cost": 6.0, "why": "cheap", "level": 38.0},
        ],
    }
    prices = insight.week["prices"]
    periods = insight._periods(mercedes, week_car, start, start + timedelta(minutes=5), prices)
    assert [(item["start"], item["end"]) for item in periods[:1]] == [
        (first.isoformat(), (first + timedelta(minutes=45)).isoformat())
    ]
    assert (periods[0]["from"], periods[0]["to"], periods[0]["kwh"], periods[0]["level"]) == (0, 2, 7.2, 24.0)
    later = periods[1:]
    assert later[0]["start"] == (start + timedelta(hours=30)).isoformat()
    ends = dt_util.parse_datetime(later[-1]["end"])
    assert ends is not None and start + timedelta(hours=31) < ends < start + timedelta(hours=32)
    assert ends.minute % 15 == 0 and later[-1]["level"] == 38.0
    assert sum(item["kwh"] for item in later) == pytest.approx(11.9, abs=0.11)
    # The panel and the home screen get those periods.
    insight.week["cars"][MERCEDES].update(week_car, charges=periods)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "ev_household_planner/state"})
    brief = (await client.receive_json())["result"]["week"]["cars"][MERCEDES]["charges"]
    assert brief[0]["start"] == first.isoformat()
    await client.send_json({"id": 2, "type": "ev_household_planner/insight"})
    assert (await client.receive_json())["result"]["week"]["cars"][MERCEDES]["charges"][0]["start"] == first.isoformat()
    # The periods of one charge are one run within a night; far apart, each its own (2.5.2b2: a stay's Sunday
    # 07.00-07.45 and Monday 04.00-04.30 were told as one charge "07.00-04.30").
    apart = {
        **week_car,
        "laid": {
            **week_car["laid"],
            "segments": [
                [first.isoformat(), (first + timedelta(minutes=45)).isoformat()],
                [(first + timedelta(hours=1)).isoformat(), (first + timedelta(hours=1, minutes=30)).isoformat()],
                [(first + timedelta(hours=21)).isoformat(), (first + timedelta(hours=21, minutes=30)).isoformat()],
            ],
        },
        "deadline": (start + timedelta(hours=23)).isoformat(),
    }
    runs = [item["run"] for item in insight._periods(mercedes, apart, start, start + timedelta(minutes=5), prices)[:3]]
    assert runs[0] == runs[1] != runs[2]
    # Nothing laid for the stay (it is charged, or waits): the week plan's own hours stand.
    whole = insight._periods(mercedes, {**week_car, "laid": None}, start, start + timedelta(minutes=5), prices)
    assert (whole[0]["from"], whole[0]["to"], whole[0]["level"]) == (0, 2, 24.0)
    assert whole[0]["end"] == (start + timedelta(hours=2)).isoformat()
    # The driving the week plan counts on within a stay is charged for too (2.5.0b102): the stay's first hour is
    # not taken for charged already, and the car's plan has the hours the week plan has.
    hour = start + timedelta(hours=3)
    gain = (65.0 - 15.0) / 100 * tesla.capacity
    insight.week["cars"][TESLA].update(
        soc=15.0,
        target=65.0,
        taken=[],
        laid=None,  # a week plan from before 2.5.0b104: the stay is laid out from its hours
        parts=[[hour.isoformat(), 3.0], [(hour + timedelta(hours=5)).isoformat(), gain]],
    )
    assert insight.lay_out(tesla, now, 11.0, [], want=gain).segments[0]["start"] == hour
    # Without Insight steering the week plan is shown as it was (rule 0).
    await planner.async_update_settings({"insight_use": False})
    assert insight.week_live() is insight.week


async def test_the_days_prices_count_at_the_hours_the_car_is_home(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    # The fixed steps, not the ones fitted to the seeded days: this is about the hours the car is home.
    insight._styles = (dt_util.now().date(), list(STYLES))
    set_tesla(hass, soc=50, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 100})
    sunny_noons(hass, now)
    await hass.async_block_till_done()
    # Not known yet when the car is home: the nights alike, so no waiting.
    await insight._async_decide(now)
    assert insight.tonight["cars"][TESLA]["later"] is None
    assert insight.tonight["groups"][0]["wait"] is False
    # At work from 8 to 16 every day: the cheap noons are no use to it.
    trips_out(insight, now, TESLA, 8, 16)
    share = insight.home_hours(TESLA, now)
    assert share is not None and share[0][12] == 0.0
    await insight._async_decide(now)
    car = insight.tonight["cars"][TESLA]
    assert car["now_price"] == 2.0 and car["later"] == [2.0, 2.0, 2.0]
    assert insight.tonight["groups"][0]["wait"] is False
    # Home at noon, out in the evening: it waits for tomorrow's noon instead of the dear night.
    insight.data["trips"] = []
    trips_out(insight, now, TESLA, 17, 18)
    await insight._async_decide(now)
    car = insight.tonight["cars"][TESLA]
    assert car["now_price"] == 2.0 and car["later"] == [0.5, 0.5, 0.5]
    group = insight.tonight["groups"][0]
    assert (group["wait"], group["reason"]) == (True, "cheaper")
    assert planner.vehicles[TESLA].week_target == insight.week["cars"][TESLA]["target"]
    # The other car has no trips: it goes by the nights.
    assert insight.tonight["cars"][MERCEDES]["later"] is None


async def test_the_week_plan_hour_by_hour_and_what_it_hands_on(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, hass_ws_client: WebSocketGenerator
) -> None:
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla, mercedes = planner.vehicles[TESLA], planner.vehicles[MERCEDES]
    # A new household lands in Classic without the week plan steering (2.5.0b111); it is switched on here.
    assert planner.settings["insight_use"] is False
    learning_from_now(insight)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    assert planner.settings["insight_use"] is True
    seed(insight, now)
    insight._styles = (dt_util.now().date(), list(STYLES))
    set_tesla(hass, soc=40, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 90})
    sunny_noons(hass, now)
    await hass.async_block_till_done()
    # The Mercedes is out only from 7 to 8: home at the cheap noons. The Tesla is not known yet: the nights.
    trips_out(insight, now, MERCEDES, 7, 8)
    await insight._async_hold(now)
    week = insight.week
    assert len(week["prices"]) == len(week["kinds"]) == 168
    assert week["step"] == 6 and len(week["steps"]) == 11
    assert all(len(step[TESLA]) == len(step[MERCEDES]) == 7 for step in week["steps"])
    # Published prices, the forecast, and after that nothing known (no years of prices kept yet).
    assert {"known", "forecast", "none"} <= set(week["kinds"])
    for vid, vehicle in ((TESLA, tesla), (MERCEDES, mercedes)):
        car = week["cars"][vid]
        assert len(car["kwh"]) == len(car["home"]) == 168 and car["steer"]
        assert all(car["home"][h] for h, kwh in enumerate(car["kwh"]) if kwh > 0)
        assert vehicle.week_target == car["target"]
        deadline = dt_util.parse_datetime(car["deadline"]) if car["deadline"] else None
        assert vehicle.week_deadline == deadline
    # Two cars at one charger never charge in the same hour.
    assert not any(
        a > 0 and b > 0 for a, b in zip(week["cars"][TESLA]["kwh"], week["cars"][MERCEDES]["kwh"], strict=True)
    )
    # The years' prices fill the hours after the forecast, lifted to this week's level.
    today = dt_util.as_local(now).date()
    insight.data["spot"] = {(today - timedelta(days=ago)).isoformat(): [1.0] * 24 for ago in range(1, 15)}
    insight._rhythm = (None, insight._rhythm[1])
    await insight._async_hold(now)
    assert "pattern" in insight.week["kinds"] and "none" not in insight.week["kinds"]
    assert insight.rhythm() is insight.rhythm()
    # The panel gets all of it, the home screen the short of it.
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "ev_household_planner/insight"})
    assert (await client.receive_json())["result"]["week"]["cars"][TESLA]["kwh"]
    await client.send_json({"id": 2, "type": "ev_household_planner/state"})
    brief = (await client.receive_json())["result"]["week"]
    assert set(brief["cars"][MERCEDES]) >= {"charges", "target", "deadline", "stay", "short"}
    # A full charge once a week: planned before a departure, and seen when the car is full.
    await planner.async_set_vehicle(MERCEDES, {"full_charge": True, "full_level": 100, "full_days": 7})
    assert insight.week["cars"][MERCEDES]["full_at"] is not None
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 100})
    assert insight.data["done"]["full"][MERCEDES] == today.isoformat()
    insight.data["done"]["full"][MERCEDES] = "odd"
    await insight.async_week(now)
    # Low prices to their own level, and filling every stay instead of the cheapest hours.
    await planner.async_set_vehicle(
        TESLA, {"low_price_charging": True, "low_price_level": 0.6, "low_price_soc": 100, "charge_amount": "fill"}
    )
    assert insight.week["cars"][TESLA]["learning"] is False
    # While it steers, topping up cheaply and lowering the ceiling rest, and a reminder follows the plan.
    tesla.settings.update(topup=True, opportunistic="lower_ceiling")
    assert tesla.rules().topup_level is None and tesla.rules().opportunistic == "off"
    set_tesla(hass, soc=40, cable=False)
    await hass.async_block_till_done()
    tesla.settings.update(
        reminder=True, reminder_time="00:00", reminder_days=["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    )
    tesla.reminded_on = None
    assert planner._reminder_due(tesla, now) == (tesla.week_deadline is not None)
    # Not steering: the cars go by their own targets again.
    await planner.async_update_settings({"insight_use": False})
    assert tesla.week_target is None and tesla.week_deadline is None
    await planner.async_update_settings({"insight_use": True})
    assert tesla.week_target is not None
    # A car that comes or goes: the week plan again within the minute.
    insight._seen = ("someone else",)
    local = dt_util.as_local(now)
    insight._price_hour = (local.date(), local.hour)
    insight.week = {}
    with patch.object(insight, "_wants_backfill", return_value=False):
        await insight.async_tick(now)
    assert insight.week
    # The hour turns and nothing has happened: the week plan is kept (rule 6; 2.5.0b98). New prices, or a plan six
    # hours old, make it again.
    insight.week["kept"] = True
    assert insight._due(now) is False
    await insight._async_decide(now, hourly=True)
    assert insight.week.get("kept") is True
    insight.week["known_to"] = "an earlier hour"
    assert insight._due(now) is True
    await insight._async_decide(now, hourly=True)
    assert "kept" not in insight.week
    assert insight._due(now) is False
    insight.week["at"] = (now - timedelta(hours=7)).isoformat()
    assert insight._due(now) is True
    insight.week["at"] = now.isoformat()
    # Rule 15: a period under way is kept. The plan the Tesla charges on had 6 kWh in this hour and 4 in the next;
    # two points are charged since, so that much less is left of this hour. The car's own choice sets it free.
    span, _days = insight.week_hours(now)
    first = span[0].start
    was = tesla.charging
    insight._before = {
        "cars": {
            TESLA: {
                "soc": tesla.current_soc - 2,
                "parts": [[first.isoformat(), 6.0], [(first + timedelta(hours=1)).isoformat(), 4.0]],
            }
        }
    }
    tesla.charging = True
    held = insight._under_way(tesla, now, span)
    assert [round(kwh, 2) for kwh in held] == [round(6.0 - 0.02 * tesla.capacity, 2), 4.0]
    insight._free = {TESLA}
    assert insight._under_way(tesla, now, span) == ()
    insight._free = set()
    tesla.charging = False
    assert insight._under_way(tesla, now, span) == ()
    tesla.charging = was
    insight._before = {}
    # Rule 15 over a restart (2.5.0b105): each stay as laid out is kept with the log, and a plan made with none in
    # memory takes it as the plan the cars charge on. Older than six hours, or without Insight steering, it is not.
    stay = {"soc": 50.0, "parts": [[first.isoformat(), 6.0]], "laid": {"segments": []}}
    insight.week = {"cars": {TESLA: {**stay, "target": 60.0}, MERCEDES: {"parts": []}}}
    insight._keep_running(now, True)
    assert insight.data["running"] == {"at": now.isoformat(), "cars": {TESLA: stay}}
    seen: list[dict[str, Any]] = []
    make = insight.make_week

    def watched(moment: datetime) -> dict[str, Any]:
        seen.append(insight._before)
        return make(moment)

    insight.week = {}
    with patch.object(insight, "make_week", side_effect=watched):
        await insight._async_hold(now)
    assert seen[0] == {"cars": {TESLA: stay}}
    insight.data["running"] = {"at": (now - timedelta(hours=7)).isoformat(), "cars": {TESLA: stay}}
    assert insight._restored(now) == {}
    insight.data["running"] = {"at": now.isoformat(), "cars": {TESLA: stay}}
    planner.settings["insight_use"] = False
    insight.week = {}
    with patch.object(insight, "make_week", side_effect=watched):
        await insight._async_hold(now)
    assert seen[-1] == {} and insight.data["running"] == {}
    planner.settings["insight_use"] = True
    await insight._async_hold(now)
    # Before its trips are enough, a car's hours at home come from Home Assistant's history of its tracker.
    assert insight.home_hours(TESLA, now) is None
    begin = dt_util.start_of_local_day(now) - timedelta(days=10)
    rows = [
        [(begin + timedelta(hours=h)).isoformat(), "home" if h % 24 >= 16 else "not_home"] for h in range(0, 240, 8)
    ]
    with (
        patch.object(insight, "sources", return_value={"tracker": "device_tracker.car"}),
        patch(
            "custom_components.ev_household_planner.insight.async_history", return_value={"device_tracker.car": rows}
        ),
    ):
        await insight._async_home_history(now)
        await insight._async_home_history(now)  # once a day
    share = insight.home_hours(TESLA, now)
    assert share is not None and share[0][18] == 1.0 and share[0][10] == 0.0
    # Learning's chart of the cars' day has them too, the week's days together; the support file's summary does not.
    home = insight.detail()["cars"][TESLA]["home"]
    assert len(home) == 24 and home[18] == 1.0 and home[10] == 0.0
    assert "home" not in insight.summary()["cars"][TESLA]
    # «Have enough for»: the week plan over the days gone by at every step, once a day in the background.
    await insight._async_runs(now)
    runs = insight.detail()["runs"]
    assert len(runs) == 11 and {"per_week", "short", "morning", "charged"} <= set(runs[0])
    await insight._async_runs(now)
    assert insight.detail()["runs"] is runs
    insight._runs = (None, [])
    insight.data["days"][TESLA] = {}
    await insight._async_runs(now)
    assert insight.detail()["runs"] == []
    # A week plan that fails never stops the charging: nothing is steered.
    with patch.object(insight, "make_week", side_effect=RuntimeError("broken")):
        await insight._async_hold(now)
    assert insight.week == {} and insight.week_brief() == {} and tesla.week_target is None
    planner.settings["insight_style"] = "odd"
    assert insight.style_index() == 6
    # Insight off: nothing is steered by it.
    await insight._async_hold(now)
    await planner.async_update_settings({"insight": False})
    assert insight.week == {} and tesla.week_target is None and mercedes.week_target is None


async def test_the_low_price_steps_go_into_the_week_plan(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    """PLANREGLER.md, rule 18 (2.5.0b110): the week plan gets every low-price step, each like the first (0: target)."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    tesla = planner.vehicles[TESLA]
    await planner.async_update_settings({"insight": True, "insight_use": True})
    seed(insight, now)
    insight._styles = (dt_util.now().date(), list(STYLES))
    set_tesla(hass, soc=40, cable=True)
    await hass.async_block_till_done()
    hours, day_of = insight.week_hours(now)
    style = insight.styles()[insight.style_index()]
    steps = [[1.5, 70], [0.75, 0]]
    await planner.async_set_vehicle(
        TESLA, {"low_price_charging": True, "low_price_level": 2.0, "low_price_soc": 60, "low_price_steps": steps}
    )
    car = insight._week_car(tesla, now, style, hours, day_of)
    assert car is not None
    capacity = tesla.capacity
    assert car.low_price == 2.0 and car.low_level == pytest.approx(0.6 * capacity)
    # The Tesla's own limit (80 %) is its target: a step at 0 % goes to it.
    assert [(price, round(level / capacity, 3)) for price, level in car.low_steps] == [(1.5, 0.7), (0.75, 0.8)]
    # EV Planner can set the Tesla's limit: a step's hours may go over it, as it is raised for them (rule 18).
    assert car.low_over_top is True
    # Off: none in the plan, and the steps are kept.
    await planner.async_set_vehicle(TESLA, {"low_price_charging": False})
    car = insight._week_car(tesla, now, style, hours, day_of)
    assert car is not None and car.low_price is None and list(car.low_steps) == []
    assert tesla.settings["low_price_steps"] == steps


def test_home_hours_from_a_trackers_history() -> None:
    start = datetime(2026, 11, 2, tzinfo=dt_util.DEFAULT_TIME_ZONE)  # a Monday
    rows = []
    for day in range(7):
        base = start + timedelta(days=day)
        rows += [(base + timedelta(hours=7), "not_home"), (base + timedelta(hours=15), "home")]
    rows.insert(0, (start - timedelta(hours=1), "home"))
    share = share_from_states(rows, start, start + timedelta(days=7))
    assert share is not None and share[0][12] == 0.0 and share[0][20] == 1.0 and share[6][3] == 1.0
    # Not every weekday seen yet, or nothing at all: not known.
    assert share_from_states(rows, start, start + timedelta(days=3)) is None
    assert share_from_states([], start, start + timedelta(days=7)) is None
    assert share_from_states([(start, "unavailable")], start, start + timedelta(days=7)) is None


def test_a_cars_own_limits_for_the_week_plan() -> None:
    monday = datetime(2026, 11, 16, tzinfo=dt_util.DEFAULT_TIME_ZONE)
    hours = [Hour(monday + timedelta(hours=h), 1.0 + (h % 24) / 10) for h in range(72)]
    # Its ready-by times are departures it knows of: 07 on Monday, none on Tuesday, 08:30 on Wednesday.
    car = SimpleNamespace(settings={"ready_by": "07:00", "schedule": {"tue": "none", "wed": "08:30"}})
    assert Insight._ready_hours(car, hours) == [7, 56]
    assert Insight._ready_hours(SimpleNamespace(settings={"use_ready_by": False}), hours) == []
    # The departure's own time, not the hour it falls in (2.5.0b84).
    assert Insight._ready_times(car, hours)[56] == monday + timedelta(days=2, hours=8, minutes=30)
    # Not before its earliest start: from it to its ready-by time.
    late = SimpleNamespace(earliest_start=time(22), ready_by=time(6))
    blocked = Insight._blocked(late, hours)
    assert blocked is not None and blocked[12] and not blocked[23] and not blocked[3]
    assert Insight._blocked(SimpleNamespace(earliest_start=None, ready_by=None), hours) is None
    assert Insight._blocked(SimpleNamespace(earliest_start=time(1), ready_by=None), hours)[8]
    # The ceiling: its own, or the coming day's mean and the share above it.
    rules = lambda ceiling, above: SimpleNamespace(rules=lambda: SimpleNamespace(ceiling=ceiling, ceiling_above=above))  # noqa: E731
    assert Insight._ceiling(rules(2.0, None), hours) == 2.0
    assert Insight._ceiling(rules(None, 10.0), hours) == pytest.approx(sum(h.price for h in hours[:24]) / 24 * 1.1)
    assert Insight._ceiling(rules(None, 10.0), [Hour(monday, None)]) is None


def test_a_car_that_is_out_is_not_home_before_it_is_usually_back() -> None:
    """PLANREGLER.md, rule 8: where the car is now goes before the weekday's pattern (2.5.0b84)."""
    now = datetime(2026, 11, 24, 8, 16, tzinfo=dt_util.DEFAULT_TIME_ZONE)  # a Tuesday
    hours = [Hour(now.replace(minute=0) + timedelta(hours=h), 1.0) for h in range(24)]
    car = SimpleNamespace(
        vehicle_id="car", home=False, home_entity="device_tracker.car", settings={"use_ready_by": False}
    )
    always = [[1.0] * 24 for _ in range(7)]  # the pattern: home all day

    def home(back: datetime | None) -> list[bool]:
        fake = SimpleNamespace(
            home_hours=lambda vid, at: always,
            window=(20, 7),
            _ready_hours=Insight._ready_hours,
            _back=lambda v, at: back,
            household=SimpleNamespace(settings={}),
        )
        return Insight._home(fake, car, hours, now, 0.5)  # type: ignore[arg-type]

    # Usually back at 15.10: out until then, home from the hour it is back in.
    found = home(now.replace(hour=15, minute=10))
    assert not any(found[:7]) and all(found[7:])
    # Not known when it is back: the pattern from the next hour, as before.
    assert home(None) == [False] + [True] * 23
    # Later than usual: home from the next hour.
    assert home(now - timedelta(hours=1)) == [False] + [True] * 23


def test_when_a_car_is_usually_back() -> None:
    left = datetime(2026, 11, 24, 7, 28, tzinfo=dt_util.DEFAULT_TIME_ZONE)
    trips = []
    for day in range(1, 6):
        go = left - timedelta(days=day * 7)
        trips += [
            (go, go + timedelta(minutes=30), "home", "school"),
            (go + timedelta(minutes=31), go + timedelta(minutes=50), "school", "home"),
        ]
    state = SimpleNamespace(last_changed=left)
    fake = SimpleNamespace(
        hass=SimpleNamespace(states=SimpleNamespace(get=lambda entity: state)), _trips_of=lambda vid, since: trips
    )
    car = SimpleNamespace(vehicle_id="car", home_entity="device_tracker.car")
    assert Insight._back(fake, car, left + timedelta(minutes=10)) == left + timedelta(minutes=50)  # type: ignore[arg-type]
    assert Insight._back(fake, SimpleNamespace(vehicle_id="car", home_entity=None), left) is None  # type: ignore[arg-type]


def test_todays_driving_is_counted_once() -> None:
    """PLANREGLER.md, rule 9: what the car has driven today is not needed again for a trip later today."""
    today = date(2026, 11, 24)
    assert Insight._left_today([17.9, 17.8], {"day": "2026-11-24", "used": 6.4}, today) == pytest.approx([11.5, 17.8])
    assert Insight._left_today([5.0, 3.0], {"day": "2026-11-24", "used": 9.0}, today) == [0.0, 3.0]
    # Yesterday's use, or none: the day's whole need.
    assert Insight._left_today([17.9], {"day": "2026-11-23", "used": 6.4}, today) == [17.9]
    assert Insight._left_today([], {}, today) == []


def test_a_car_home_now_stays_until_it_is_known_to_leave() -> None:
    """PLANREGLER.md, rule 10 (2.5.0b91): a tester's car plugged in at 18.24 got a departure at 19 it never had."""
    now = datetime(2026, 11, 24, 18, 24, tzinfo=dt_util.DEFAULT_TIME_ZONE)  # a Tuesday
    hours = [Hour(now.replace(minute=0) + timedelta(hours=h), 1.0) for h in range(24)]
    car = SimpleNamespace(
        vehicle_id="elroq", home=True, home_entity="device_tracker.elroq", settings={"ready_by": "06:30"}
    )

    def fake_of(use: bool, half: list[list[float]] | None = None) -> SimpleNamespace:
        return SimpleNamespace(
            home_hours=lambda vid, at: half,
            window=(21, 7),
            _ready_hours=Insight._ready_hours,
            household=SimpleNamespace(settings={"insight_use": use}),
        )

    fake = fake_of(False)
    gone: list[bool] = []
    home = Insight._home(fake, car, hours, now, 0.9, gone)  # type: ignore[arg-type]
    # Not learned: the night's hours, but home now it stays home until its ready-by time at 06.30.
    assert all(home[:12]) and not home[12]
    assert gone.index(True) == 12, "the ready-by time is the first departure"
    # Steered, 06.30 leaves in the hour after: home until then, its 06 hour cut at 06.30 by the buffer (2.5.0b105).
    gone = []
    home = Insight._home(fake_of(True), car, hours, now, 0.9, gone)  # type: ignore[arg-type]
    assert all(home[:13]) and not home[13] and gone.index(True) == 13
    # Learned: an hour it is out in half the weeks is no departure; one it is out in 90 % of them is.
    half = [[1.0] * 24 for _ in range(7)]
    half[1][19] = 0.5
    half[1][22] = 0.05
    learned = fake_of(False, half)
    gone = []
    Insight._home(learned, car, hours, now, 0.9, gone)  # type: ignore[arg-type]
    assert not gone[1] and gone[4]
    # Asked without departures, as before (the curator and the screens).
    assert Insight._home(fake, car, hours, now, 0.9)[1] is False  # type: ignore[arg-type]


def test_a_car_home_when_it_is_usually_out_is_not_said_to_leave_in_the_next_hour() -> None:
    """PLANREGLER.md, rule 10 (2.5.0b101). 27/11: the Tesla stood at home on a day it is usually out, and got a
    departure "in the next hour" at 10, 11, 12, 13 and 14; each time it took the charger from the Mercedes."""
    now = datetime(2026, 11, 27, 9, 20, tzinfo=dt_util.DEFAULT_TIME_ZONE)  # a Friday
    hours = [Hour(now.replace(minute=0) + timedelta(hours=h), 1.0) for h in range(48)]
    out = [[0.0 if 8 <= hour < 16 else 1.0 for hour in range(24)] for _ in range(7)]
    car = SimpleNamespace(vehicle_id="tesla", home=True, home_entity="device_tracker.tesla", settings={})

    def insight(use: bool, ready: tuple[int, ...] = ()) -> SimpleNamespace:
        return SimpleNamespace(
            home_hours=lambda vid, at: out,
            window=(21, 7),
            _ready_hours=lambda vehicle, span, now=None: list(ready),
            _back=lambda vehicle, at: None,
            household=SimpleNamespace(settings={"insight_use": use}),
        )

    gone: list[bool] = []
    home = Insight._home(insight(True), car, hours, now, 0.9, gone)  # type: ignore[arg-type]
    # Home now, in the hours it is usually out in: no departure before tomorrow's at 8, and home until then.
    assert gone.index(True) == 23
    assert all(home[:23]) and not home[23]
    # A time of the household's own in those hours is still a departure.
    gone = []
    Insight._home(insight(True, ready=(3,)), car, hours, now, 0.9, gone)  # type: ignore[arg-type]
    assert gone.index(True) == 3
    # Without Insight steering it is as it was (rule 0).
    gone = []
    Insight._home(insight(False), car, hours, now, 0.9, gone)  # type: ignore[arg-type]
    assert gone.index(True) == 1
    # Out now: it has left, and does not leave again "in the next hour" (2.5.0b104).
    away = SimpleNamespace(vehicle_id="tesla", home=False, home_entity="device_tracker.tesla", settings={})
    gone = []
    Insight._home(insight(True), away, hours, now, 0.9, gone)  # type: ignore[arg-type]
    assert gone[0] is True and not (gone[1] and not gone[0])


def test_the_buffer_is_taken_off_the_hours_before_a_departure() -> None:
    """PLANREGLER.md, rule 11 (2.5.0b91): the week plan knows the car's learned buffer, as its own planner does."""
    start = datetime(2026, 11, 25, 0, 0, tzinfo=dt_util.DEFAULT_TIME_ZONE)
    hours = [Hour(start + timedelta(hours=h), 1.0) for h in range(10)]
    gone = [False] * 10
    gone[6] = True
    ready = {6: start + timedelta(hours=6, minutes=30)}
    part = Insight._part(hours, gone, ready, 60)
    assert part[5] == pytest.approx(0.5) and part[4] == 1.0 and part[6] == 1.0
    assert Insight._part(hours, gone, ready, 0)[5] == 1.0


def test_a_time_in_the_hour_that_is_now_and_at_half_past_is_kept() -> None:
    """PLANREGLER.md, rule 9 (2.5.0b105): a plan made at 07.10 keeps today's 07.30, and 07.30 leaves the hour before
    it at home until 07.30 less the buffer, not the whole hour away."""
    now = datetime(2026, 11, 30, 7, 10, tzinfo=dt_util.DEFAULT_TIME_ZONE)  # a Monday
    hours = [Hour(now.replace(minute=0) + timedelta(hours=h), 1.0, share=5 / 6 if h == 0 else 1.0) for h in range(30)]
    car = SimpleNamespace(settings={"ready_by": "07:30"})
    seven = now.replace(minute=30)
    # Without Insight steering, as before: today's is lost, and tomorrow's is its own hour (rule 0).
    assert Insight._ready_times(car, hours) == {24: seven + timedelta(days=1)}
    # Steered: today's is kept, in the hour after, and so is tomorrow's.
    ready = Insight._ready_times(car, hours, now)
    assert ready == {1: seven, 25: seven + timedelta(days=1)}
    gone = [index in ready for index in range(len(hours))]
    # 07.10 to 07.30 less a 10 minute buffer: half of what is left of the hour.
    part = Insight._part(hours, gone, ready, 10, now)
    assert part[0] == pytest.approx(0.2) and part[1] == 1.0
    assert Insight._part(hours, gone, ready, 10, now)[24] == pytest.approx(20 / 60)
    # A time on the hour leaves in its own hour; one that has gone by is not kept.
    on_the_hour = SimpleNamespace(settings={"ready_by": "08:00"})
    assert Insight._ready_times(on_the_hour, hours, now)[1] == now.replace(hour=8, minute=0)
    early = SimpleNamespace(settings={"ready_by": "07:05"})
    assert 0 not in Insight._ready_times(early, hours, now) and 1 not in Insight._ready_times(early, hours, now)
    # A trip later in the hour that is now is kept too.
    trip = SimpleNamespace(settings={"use_ready_by": True, "schedule": {}}, trip={"at": now.replace(minute=50)})
    assert Insight._ready_times(trip, hours, now)[1] == now.replace(minute=50)


def test_a_dates_own_choice_is_that_dates_only() -> None:
    """PLANREGLER.md, rule 16 (2.5.0b105): a choice for today is not next week's same weekday as well."""
    now = datetime(2026, 11, 30, 10, 10, tzinfo=dt_util.DEFAULT_TIME_ZONE)  # a Monday
    hours = [Hour(now.replace(minute=0) + timedelta(hours=h), 1.0) for h in range(168)]
    settings = {"ready_by": "07:00", "day_once": {"2026-11-30": {"time": "18:00", "target": 90}}}
    car = SimpleNamespace(settings=settings)
    car.week_days = lambda at=None, dated=True: Vehicle.week_days(car, at, dated=dated)  # type: ignore[arg-type]
    monday = now.replace(hour=7, minute=0) + timedelta(days=7)
    # Without Insight steering, as before: next Monday took today's 18.00, and its 07.00 was lost.
    assert monday not in Insight._ready_times(car, hours).values()
    ready = Insight._ready_times(car, hours, now)
    assert ready[8] == now.replace(hour=18, minute=0) and ready[165] == monday


def test_the_level_a_stay_is_filled_to_is_its_departures() -> None:
    """PLANREGLER.md, rule 11 (2.5.0b105): Saturday Fast 100 % is not asked of Saturday evening, for Sunday."""
    start = datetime(2026, 12, 4, 20, tzinfo=dt_util.DEFAULT_TIME_ZONE)  # a Friday
    hours = [Hour(start + timedelta(hours=h), 1.0) for h in range(48)]
    today = start.date()
    targets = {"sat": 100.0, "sun": 60.0}
    fixed = ["sat"]
    ready = {13: start + timedelta(hours=13), 37: start + timedelta(hours=37)}  # Saturday and Sunday 09

    def level(leave: int | None, index: int, trips: dict[int, float | None] | None = None) -> float:
        return Insight._preferred(hours, ready, trips or {}, lambda ahead: (targets, fixed), today, leave, index, 80.0)

    assert level(13, 5) == 1.0, "up to Saturday's ready-by time, its Fast target"
    assert level(37, 20) == 0.6, "after it, Sunday's"
    # A learned departure on Saturday, or a trip, is not held to Saturday's Fast target; no departure: the day's own.
    assert level(17, 15) == 0.8 and level(13, 5, {13: 90.0}) == 0.8
    assert level(None, 40) == 0.6 and level(None, 15) == 0.8
    # A Fast target below the usual level is still a ceiling away from its time (2.5.0b106): Saturday Fast 30 %.
    low = Insight._preferred(hours, ready, {}, lambda ahead: ({"sat": 30.0}, ["sat"]), today, 17, 15, 100.0)
    assert low == 0.3


def test_a_car_on_pause_is_not_in_the_week_plan() -> None:
    """PLANREGLER.md, rule 13 (2.5.0b91): on Pause or off it charges nothing, and takes no night from the other car."""
    for mode in ("pause", "off"):
        car = SimpleNamespace(current_soc=40.0, capacity=60.0, mode=mode)
        assert Insight._week_car(SimpleNamespace(), car, dt_util.now(), {}, [], []) is None  # type: ignore[arg-type]


def test_no_departure_is_a_weekday_or_a_date_and_a_date_of_its_own_goes_by_the_date() -> None:
    """PLANREGLER.md, rule 16 (2.5.0b99): "Ingen afgang" every Thursday, or on one date."""
    first = date(2026, 11, 26)  # a Thursday
    car = SimpleNamespace(settings={"day_off": ["thu", "2026-11-28"], "day_once": {"2026-12-03": {"time": "none"}}})
    # Thursday 3 December has a choice of its own (Insight's day again): the weekday's is not its.
    assert Insight._off(car, first, 9) == {date(2026, 11, 26), date(2026, 11, 28)}
    assert Insight._off(SimpleNamespace(settings={}), first, 9) == set()


def test_without_insight_the_forecast_is_energi_data_services() -> None:
    """PLANREGLER.md, rules 0 and 19: the forecast is corrected only while Insight is on (2.5.2b1)."""
    now = datetime(2026, 12, 4, 17, tzinfo=dt_util.UTC)
    slots = [
        PriceSlot(now, now + timedelta(hours=1), 2.0, False),
        PriceSlot(now + timedelta(days=2), now + timedelta(days=2, hours=1), 1.0, True),
    ]
    assert Insight.corrected(SimpleNamespace(enabled=False), slots, now) == slots
    table = [[0.5, 0.5, 0.5]] * 6
    on = SimpleNamespace(
        enabled=True,
        data={"forecasts": {}},
        kept_forecasts=dict,
        forecast_quality=lambda _now: {"correction": table},
        fresh=lambda _now: None,
    )
    fixed = Insight.corrected(on, slots, now)
    assert fixed[0] == slots[0] and fixed[1].price == 1.5 and fixed[1].forecast


async def test_the_forecast_is_learned_from_the_price_sensor_it_came_from(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime
) -> None:
    """PLANREGLER.md, rule 19 D (the owner 13/12, 2.5.2b27): each kept forecast says which price sensor it came from,
    and Insight learns only from the household's sensor now. Another's are kept, not learned from. One kept before
    says none: the sensor's now, but not with Strømligning's (it may have come after another; 13/12 Energi Data
    Service's +1 kr. at night was laid on Strømligning's forecast)."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    today = dt_util.as_local(now).date()

    # Only the sensor's own.
    fake = SimpleNamespace(
        forecast_source="sensor.b",
        data={"forecasts": {"1": {"source": "sensor.a"}, "2": {"source": "sensor.b"}, "3": {}}},
    )
    assert Insight.kept_forecasts(fake) == {"2": {"source": "sensor.b"}}

    # Kept before, without a source.
    fake = SimpleNamespace(hass=hass, forecast_source=PRICE_ENTITY, data={"forecasts": {"1": {}, "2": {"source": "x"}}})
    Insight._tag_forecasts(fake)
    assert fake.data["forecasts"] == {"1": {"source": PRICE_ENTITY}, "2": {"source": "x"}}
    strom = MockConfigEntry(domain="stromligning")
    strom.add_to_hass(hass)
    daily = (
        er.async_get(hass)
        .async_get_or_create(
            "sensor", "stromligning", "home_daily_prices", config_entry=strom, translation_key="daily_prices"
        )
        .entity_id
    )
    fake = SimpleNamespace(hass=hass, forecast_source=daily, data={"forecasts": {"1": {}}})
    Insight._tag_forecasts(fake)
    assert fake.data["forecasts"] == {"1": {"source": ""}}

    # Another sensor's forecast missed by 1 kr. for five days: no correction. The sensor's own: a correction.
    insight.data["forecasts"], insight.data["prices"] = {}, {}
    for back in range(1, 6):
        day = today - timedelta(days=back)
        start = dt_util.start_of_local_day(datetime.combine(day, time(), tzinfo=dt_util.DEFAULT_TIME_ZONE))
        made = (day - timedelta(days=2)).isoformat()
        insight.data["forecasts"][made] = {
            "made": made,
            "source": "sensor.other",
            "start": start.isoformat(),
            "prices": [1.0] * 24,
        }
        insight.data["prices"][day.isoformat()] = [2.0] * 24
    assert all(value == 0.0 for row in insight.forecast_quality(now)["correction"] for value in row)
    for forecast in insight.data["forecasts"].values():
        forecast["source"] = PRICE_ENTITY
    assert all(value > 0.5 for row in insight.forecast_quality(now)["correction"] for value in row)

    # Today's forecast from another sensor is made again with the sensor's own.
    midnight = dt_util.start_of_local_day(now)
    insight.data["forecasts"][today.isoformat()] = {"made": today.isoformat(), "source": "sensor.other", "prices": []}
    hass.states.async_set(
        PRICE_ENTITY,
        "1",
        {
            "raw_today": rows(midnight, 24, 1.0),
            "raw_tomorrow": rows(midnight + timedelta(days=1), 24, 2.0),
            "forecast": rows(midnight + timedelta(days=2), 30, 3.0),
        },
    )
    await hass.async_block_till_done()
    with patch.object(insight, "_wants_backfill", return_value=False):
        await insight.async_tick(now)
    forecast = insight.data["forecasts"][today.isoformat()]
    assert forecast["source"] == PRICE_ENTITY and forecast["prices"] == [3.0] * 30


async def test_the_nights_are_shared_in_turn_only_when_the_question_can_be_asked(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    """PLANREGLER.md, rule 2 (proposal fix2). The nights in turn count on the evening question: the cable is counted
    as moved from its time (19.30: from 20, not 19), and only where it can be asked. With no phones, the message
    turned off, its time in the night, or the cars' days still being learned, nobody would be asked: the car in the
    charger keeps it, and the other car gets nothing tonight."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings(
        {"insight": True, "insight_notify": True, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    seed(insight, now, kwh=20.0)
    night_prices(hass, now, 1.0, 3.0)
    set_tesla(hass, soc=80, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 10})
    await hass.async_block_till_done()
    await insight._async_decide(now)
    ids = [TESLA, MERCEDES]
    assert insight._handover_hour(ids) == 20
    assert [item["vehicle"] for item in insight.week.get("proposals") or []] == [MERCEDES]
    assert insight._night_kwh(MERCEDES, now) <= 0.5  # waiting for the answer

    services = list(planner.notifier.services)
    planner.notifier.services = []
    await insight._async_decide(now)
    assert insight._handover_hour(ids) is None and not insight.week.get("proposals")
    assert insight._night_kwh(MERCEDES, now) <= 0.5
    planner.notifier.services = services

    await planner.async_update_settings({"insight_notify_at": "22:15"})
    await insight._async_decide(now)
    assert insight._handover_hour(ids) is None and not insight.week.get("proposals")
    assert insight._night_kwh(MERCEDES, now) <= 0.5
    await planner.async_update_settings({"insight_notify_at": "19:30"})

    insight.data["days"] = {}  # the cars' days are not known yet
    await insight._async_decide(now)
    assert insight._handover_hour(ids) is None and not insight.week.get("proposals")
    assert insight._night_kwh(MERCEDES, now) <= 0.5


async def test_the_swap_question_is_asked_when_a_car_comes_home_after_its_time_once_an_evening(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    """PLANREGLER.md, rule 7 (proposal fix2). The question goes at 19.30; a car that comes home or is plugged in after
    it (or EV Planner started again) was never asked about. It is asked then, if the plan needs it, once an evening
    for a charger, never in the night."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings(
        {"insight": True, "insight_notify": False, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    seed(insight, now, kwh=20.0)
    night_prices(hass, now, 1.0, 3.0)
    set_tesla(hass, soc=80, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 10})
    await hass.async_block_till_done()
    await insight._async_decide(now)  # 20.00: the evening's question time has gone by
    notify.calls.clear()
    await insight._async_ask_late(now)
    asked = [call for call in notify.calls if (call.get("data") or {}).get("actions")]
    assert len(asked) == 1 and "Mercedes" in asked[0]["message"]
    # Once an evening: not again at the next change, nor at 19.30's own question.
    notify.calls.clear()
    await insight._async_ask_late(at(now, minute=40))
    await insight._async_tell(at(now, minute=45), swap_only=True)
    assert not notify.calls
    # Never in the night, nor before the evening's own question.
    insight.data.pop("asked", None)
    await insight._async_ask_late(at(now, hour=22))
    await insight._async_ask_late(at(now, hour=19, minute=0))
    assert not notify.calls


async def test_the_swap_question_is_asked_after_a_restart_in_the_evening(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    """PLANREGLER.md, rule 7 (the attacker 29/12): EV Planner started again between 19.30 and 21. The first week plan
    is made at the start, before tonight's groups are known, so it had no question in it; the next hour's tick made no
    new plan (rule 6), and from 21 the night had begun: the question was never sent, and the car without the cable
    left at 0 %. Tonight's groups are looked at first, then the plan is made, and the question goes, once an evening."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings(
        {"insight": True, "insight_notify": False, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    seed(insight, now, kwh=20.0)
    night_prices(hass, now, 1.0, 3.0)
    set_tesla(hass, soc=80, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 10})
    await hass.async_block_till_done()
    # Started again at 20.00: nothing known of tonight yet.
    insight.tonight, insight.week, insight._seen, insight._price_hour = {}, {}, None, None
    await insight.async_start(now)
    assert [item["vehicle"] for item in insight.week.get("proposals") or []] == [MERCEDES]
    notify.calls.clear()
    with patch.object(insight, "_wants_backfill", return_value=False):
        await insight.async_tick(now + timedelta(minutes=1))
        asked = [call for call in notify.calls if (call.get("data") or {}).get("actions")]
        assert len(asked) == 1 and "Mercedes" in asked[0]["message"]
        # Once an evening, and only once after the start: the next hour makes no new plan for it.
        made = insight.week.get("at")
        notify.calls.clear()
        await insight.async_tick(now + timedelta(minutes=40))
        assert not notify.calls and insight.week.get("at") == made
        # Started again in the night: no question.
        insight.tonight, insight.week, insight._seen, insight._price_hour = {}, {}, None, None
        insight.data.pop("asked", None)
        await insight.async_start(at(now, hour=21, minute=30))
        await insight.async_tick(at(now, hour=21, minute=31))
        assert not [call for call in notify.calls if (call.get("data") or {}).get("actions")]


async def test_a_late_answer_to_the_swap_question_is_not_the_next_nights(
    hass: HomeAssistant, init_integration: MockConfigEntry, now: datetime, notify: NotifyCalls
) -> None:
    """PLANREGLER.md, rule 2 (the attacker 29/12). Monday evening's question was answered "I'll plug the Mercedes in"
    on Tuesday at 08.30: that gave Tuesday's night to the Mercedes, nobody plugged it in, and the car in the charger
    got nothing that night. An answer belongs to the night it was asked for: in that night it counts, after it is
    ignored. So is a late "Keep"."""
    planner = init_integration.runtime_data
    insight = insight_of(init_integration)
    await planner.async_update_settings(
        {"insight": True, "insight_notify": False, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    seed(insight, now, kwh=20.0)
    night_prices(hass, now, 1.0, 3.0)
    set_tesla(hass, soc=80, cable=True)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 10})
    await hass.async_block_till_done()
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    assert [call for call in notify.calls if (call.get("data") or {}).get("actions")]
    tuesday = now + timedelta(hours=12, minutes=30)  # 08.30 the next morning
    await insight.async_swap_night(MERCEDES, tuesday)
    await insight.async_keep_night(TESLA, tuesday)
    assert "swap" not in insight.data and "keep" not in insight.data
    # In the night it was asked for, the answer counts.
    await insight.async_swap_night(MERCEDES, now + timedelta(hours=6))  # 02.00
    assert insight.data["swap"]["vehicle"] == MERCEDES
    assert dt_util.parse_datetime(insight.data["swap"]["until"]) == now + timedelta(hours=11)  # 07.00
