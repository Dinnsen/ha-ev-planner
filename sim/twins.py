"""Twins: real households, built from their log packages, that every beta runs through before it reaches them.

A twin is a household as it is: its chargers and what they do (a Zaptec that pauses at 0 A and counts each command,
a charger that starts the car as it is plugged in, one that cannot say whether a car is in it), its cars and what they
do (a cloud that reports minutes late, a car held at 80 % by its own battery care whatever its limit says), its fuse
and meter, its house and its settings. The world answers what EV Planner sends, minute by minute, and the twin's
yardsticks are what went wrong for that household: commands a charger counts, changes back and forth, a car not
ready, charging at an evening price that should have waited, a fuse share kept by a car that draws nothing, a
car's limit raised and not put back.

The nights are made from the households' own logs (Frank: EVP-UXAM, CAD7, V9YY, S34N, ZLBS, 24-27 December 2026;
Christian: his own Home Assistant). The prices are the simulator's typical Danish day, the house its own shape.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from .model import wall_time
from .nights import ZONE, day_prices
from .runner import DOMAIN, PRICE

STEP = timedelta(seconds=30)


@dataclass(slots=True)
class TwinCharger:
    key: str
    name: str
    zaptec: bool = False  # its switch ends the session: a pause is 0 A on its current (rule 33); it counts commands
    current: bool = True  # EV Planner can set its current
    plug_sensor: bool = True  # it says whether a car is in it
    meter: bool = True  # it has a power meter of its own
    starts_on_plug_in: bool = True  # a car plugged in charges at once, until EV Planner says otherwise
    max_amps: float = 16.0


@dataclass(slots=True)
class TwinCar:
    key: str
    name: str
    charger: str  # where it is plugged in
    plug_in: str  # local time on the first day
    unplug: str  # local time the next day
    soc: float
    capacity: float = 77.0
    limit: float = 80.0  # its own limit, as EV Planner can read and set it
    cap: float | None = None  # where the car stops whatever its limit says (battery care)
    fixed: str | None = None  # the charger it is set to in EV Planner; None: found each time
    soc_every: int = 1  # minutes between two reports of its level (a slow cloud)
    charging_lag: int = 0  # minutes before its cloud says it charges, and that it has stopped
    phases: int = 3
    settings: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Twin:
    name: str
    day: date
    chargers: list[TwinCharger]
    cars: list[TwinCar]
    house: Callable[[datetime], float]  # amps on the busiest phase, by local time
    fuse: float | None = None  # EV Planner's limit; None: no limit
    guard: bool = False
    meter: bool = False
    share: str = "need"
    wait: int | None = None
    ready_by: str = "07:00"
    until: str = "09:00"  # the night ends at this local time the next day
    price: Callable[[datetime], float] | None = None
    house_parts: Callable[[datetime], dict[str, float]] | None = None  # the house by what draws, for the page
    household: dict[str, Any] = field(default_factory=dict)  # the household's own settings
    mode_sets: list[tuple[str, str, str]] = field(default_factory=list)  # (local time, car, mode)

    def at(self, hhmm: str, *, next_day: bool = False) -> datetime:
        day = self.day + timedelta(days=1) if next_day else self.day
        return wall_time(day, time.fromisoformat(hhmm), ZONE).astimezone(UTC)


@dataclass(slots=True)
class TwinRun:
    soc: dict[str, float]
    ready: dict[str, bool]
    energy: dict[str, float]  # kWh from the wall
    cost: dict[str, float]
    evening: dict[str, float]  # kWh charged before 21.00, at an evening price
    commands: dict[str, int]  # commands each charger got (current set, switched)
    stops: dict[str, int]  # times a charger with a car in it was set to 0 A or switched off
    most_per_hour: dict[str, int]  # changes to one entity in its busiest hour
    starts_to: dict[str, int]  # commands that start the car (a charger switched on, a current from 0)
    start_then_down: list[str]  # a car started at one current and turned down within a minute (two commands for one)
    peak_amps: dict[str, float]  # the most each car drew
    over_fuse: int  # minutes the house and the cars drew more than the limit
    limit_writes: dict[str, list[float]]  # the car's own limit as EV Planner set it, in turn
    limit_at_end: dict[str, float]
    log: list[str]
    events: list[str] = field(default_factory=list)  # EV Planner's own decisions and commands, for a failure
    trace: dict[str, Any] = field(default_factory=dict)  # the night, step by step, for the page (scripts/site)


def _entry(twin: Twin, ids: dict[str, str]) -> MockConfigEntry:
    subentries: list[ConfigSubentryDataWithId] = []
    for c in twin.chargers:
        data: dict[str, Any] = {"power": round(c.max_amps * 3 * 230 / 1000, 1), "switch_entity": ids[f"switch_{c.key}"]}
        if c.current:
            data["current_entity"] = f"input_number.{c.key}_current"
        if c.plug_sensor:
            data["connected_entity"] = f"binary_sensor.{c.key}_car"
        if c.meter:
            data["power_entity"] = f"sensor.{c.key}_power"
        subentries.append(
            ConfigSubentryDataWithId(
                data=data, subentry_id=f"charger_{c.key}", subentry_type="charger", title=c.name, unique_id=None
            )
        )
    for car in twin.cars:
        k = car.key
        subentries.append(
            ConfigSubentryDataWithId(
                data={
                    "battery_capacity": car.capacity,
                    "charge_power": round(16 * car.phases * 230 / 1000, 1),
                    "soc_entity": f"sensor.{k}_battery",
                    "target_entity": f"input_number.{k}_limit",
                    "connected_entity": f"binary_sensor.{k}_cable",
                    "charging_entity": f"binary_sensor.{k}_charging",
                    "control": "charger",
                    "control_entity": None,
                    "charger": f"charger_{car.fixed}" if car.fixed else "auto",
                },
                subentry_id=f"car_{k}",
                subentry_type="vehicle",
                title=car.name,
                unique_id=None,
            )
        )
    options: dict[str, Any] = {"currency": "DKK", "notify_services": []}
    if twin.fuse is not None:
        options |= {"supply_limit": twin.fuse, "supply_phases": "3", "supply_guard": twin.guard}
        options["supply_share"] = twin.share
        if twin.meter:
            options["supply_meter"] = ["sensor.house_current"]
        if twin.wait is not None:
            options["supply_wait"] = twin.wait
    return MockConfigEntry(
        domain=DOMAIN,
        title="EV Planner",
        unique_id=DOMAIN,
        data={"price_entity": PRICE, "country": "Denmark", "motorapi_api_key": "", "plate_provider": "motorapi_dk"},
        options=options,
        subentries_data=subentries,
        version=1,
        minor_version=1,
    )


async def run_twin(hass: HomeAssistant, freezer: FrozenDateTimeFactory, twin: Twin) -> TwinRun:
    """One night of the household: the world answers EV Planner every 30 seconds."""
    await hass.config.async_set_time_zone("Europe/Copenhagen")
    start = min(twin.at(car.plug_in) for car in twin.cars) - timedelta(minutes=30)
    end = twin.at(twin.until, next_day=True)
    prices = day_prices(twin.day, 2, price=twin.price)
    reg = er.async_get(hass)
    ids: dict[str, str] = {}
    for c in twin.chargers:
        platform = "zaptec" if c.zaptec else "ok_charger"
        ids[f"switch_{c.key}"] = reg.async_get_or_create(
            "switch", platform, f"{c.key}_charging", suggested_object_id=f"{c.key}_charging"
        ).entity_id

    chargers = {c.key: c for c in twin.chargers}
    switch_on = {c.key: True for c in twin.chargers}
    amps = {c.key: c.max_amps for c in twin.chargers}
    limit = {car.key: car.limit for car in twin.cars}
    soc = {car.key: car.soc for car in twin.cars}
    reported = dict(soc)
    drawn = {car.key: 0.0 for car in twin.cars}
    since_draw: dict[str, datetime | None] = {car.key: None for car in twin.cars}
    since_quiet: dict[str, datetime | None] = {car.key: None for car in twin.cars}
    energy = {car.key: 0.0 for car in twin.cars}
    cost = {car.key: 0.0 for car in twin.cars}
    evening = {car.key: 0.0 for car in twin.cars}
    peak = {car.key: 0.0 for car in twin.cars}
    commands = {c.key: 0 for c in twin.chargers}
    stops = {c.key: 0 for c in twin.chargers}
    starts_to = {c.key: 0 for c in twin.chargers}
    started: dict[str, tuple[datetime, float]] = {}
    start_then_down: list[str] = []
    changes: dict[str, list[datetime]] = {}
    limit_writes: dict[str, list[float]] = {car.key: [] for car in twin.cars}
    log: list[str] = []
    clock = {"now": start}
    trace: dict[str, Any] = {
        "start": start.astimezone(ZONE).isoformat(),
        "step": int(STEP.total_seconds()),
        "fuse": twin.fuse,
        "chargers": {c.key: c.name for c in twin.chargers},
        "cars": {car.key: {"name": car.name, "charger": car.charger} for car in twin.cars},
        "price": [],
        "house": [],
        "parts": {},
        "set": {c.key: [] for c in twin.chargers},
        "draw": {car.key: [] for car in twin.cars},
        "soc": {car.key: [] for car in twin.cars},
        "plugged": {car.key: [] for car in twin.cars},
    }
    over = 0

    def plugged(car: TwinCar, moment: datetime) -> bool:
        return twin.at(car.plug_in) <= moment < twin.at(car.unplug, next_day=True)

    def at_charger(key: str, moment: datetime) -> TwinCar | None:
        return next((car for car in twin.cars if car.charger == key and plugged(car, moment)), None)

    def note(entity: str, text: str) -> None:
        changes.setdefault(entity, []).append(clock["now"])
        log.append(f"{clock['now'].astimezone(ZONE):%d/%m %H:%M:%S} {text}")

    async def set_value(call: ServiceCall) -> None:
        entity, value = call.data["entity_id"], float(call.data["value"])
        for c in twin.chargers:
            if entity == f"input_number.{c.key}_current":
                if abs(value - amps[c.key]) > 0.01:
                    commands[c.key] += 1
                    note(entity, f"{c.name}: {amps[c.key]:g} -> {value:g} A")
                    if value < 0.5 and at_charger(c.key, clock["now"]) is not None:
                        stops[c.key] += 1
                    if amps[c.key] < 0.5 <= value:
                        starts_to[c.key] += 1
                        started[c.key] = (clock["now"], value)
                    elif (first := started.pop(c.key, None)) is not None and 0.5 <= value < first[1]:
                        if clock["now"] - first[0] <= timedelta(minutes=1):
                            start_then_down.append(
                                f"{clock['now'].astimezone(ZONE):%H:%M:%S} {c.name}: started at {first[1]:g} A, then {value:g} A"
                            )
                amps[c.key] = value
                hass.states.async_set(entity, str(value), {"min": 0, "max": c.max_amps})
        for car in twin.cars:
            if entity == f"input_number.{car.key}_limit":
                limit_writes[car.key].append(value)
                note(entity, f"{car.name}: limit {limit[car.key]:g} -> {value:g} %")
                limit[car.key] = value
                hass.states.async_set(entity, str(value), {"min": 50, "max": 100, "step": 10})

    async def switch(_household: Any, entity: str, on: bool, **_whose: Any) -> str | None:
        """The charger's switch (EV Planner's own switches load Home Assistant's, so the service is patched)."""
        for c in twin.chargers:
            if entity == ids[f"switch_{c.key}"]:
                commands[c.key] += 1
                if switch_on[c.key] != on:
                    note(entity, f"{c.name}: switched {'on' if on else 'off'}")
                    if not on and at_charger(c.key, clock["now"]) is not None:
                        stops[c.key] += 1
                if on:
                    starts_to[c.key] += 1
                switch_on[c.key] = on
                hass.states.async_set(entity, "on" if on else "off")
        return None

    hass.services.async_register("input_number", "set_value", set_value)

    def publish(moment: datetime) -> None:
        local = moment.astimezone(ZONE)
        today = [(s, p) for s, p in prices if s.date() == local.date()]
        tomorrow = [(s, p) for s, p in prices if s.date() == local.date() + timedelta(days=1)]
        current = next((p for s, p in today if s <= local < s + timedelta(hours=1)), None)
        hass.states.async_set(
            PRICE,
            "unknown" if current is None else str(current),
            {
                "raw_today": [{"hour": s.isoformat(), "price": p} for s, p in today],
                "raw_tomorrow": [{"hour": s.isoformat(), "price": p} for s, p in tomorrow] if local.hour >= 13 else [],
            },
        )
        minute = int(moment.timestamp() // 60)
        for car in twin.cars:
            k = car.key
            if car.soc_every <= 1 or minute % car.soc_every == 0:
                reported[k] = soc[k]
            hass.states.async_set(f"sensor.{k}_battery", str(int(reported[k])), {"unit_of_measurement": "%"})
            hass.states.async_set(f"binary_sensor.{k}_cable", "on" if plugged(car, moment) else "off")
            hass.states.async_set(f"input_number.{k}_limit", str(limit[k]), {"min": 50, "max": 100, "step": 10})
            lag = timedelta(minutes=car.charging_lag)
            began, quiet = since_draw[k], since_quiet[k]
            says = (began is not None and moment - began >= lag) or (quiet is not None and moment - quiet < lag)
            hass.states.async_set(f"binary_sensor.{k}_charging", "on" if says else "off")
        house = twin.house(local)
        for c in twin.chargers:
            car = at_charger(c.key, moment)
            if c.plug_sensor:
                hass.states.async_set(f"binary_sensor.{c.key}_car", "on" if car is not None else "off")
            if c.current and hass.states.get(f"input_number.{c.key}_current") is None:
                hass.states.async_set(f"input_number.{c.key}_current", str(amps[c.key]), {"min": 0, "max": c.max_amps})
            if hass.states.get(ids[f"switch_{c.key}"]) is None:
                hass.states.async_set(ids[f"switch_{c.key}"], "on" if switch_on[c.key] else "off")
            kw = drawn[car.key] * car.phases * 230 / 1000 if car is not None else 0.0
            if c.meter:
                hass.states.async_set(f"sensor.{c.key}_power", f"{kw:.2f}", {"unit_of_measurement": "kW"})
        if twin.meter:
            hass.states.async_set(
                "sensor.house_current", f"{house + sum(drawn.values()):.1f}", {"unit_of_measurement": "A"}
            )

    async def tick(moment: datetime) -> None:
        freezer.move_to(moment)
        async_fire_time_changed(hass, moment)
        await hass.async_block_till_done()

    freezer.move_to(start)
    publish(start)
    entry = _entry(twin, ids)
    entry.add_to_hass(hass)
    patcher = patch(f"custom_components.{DOMAIN}.household.Household._async_switch", switch)
    patcher.start()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    if twin.household:
        await household.async_update_settings(twin.household)
    for car in twin.cars:
        await household.async_set_vehicle(
            f"car_{car.key}", {"ready_by": twin.ready_by, "use_ready_by": True, **car.settings}
        )
    mode_sets = sorted((twin.at(at), key, mode) for at, key, mode in twin.mode_sets)
    moment = start
    while moment < end:
        clock["now"] = moment
        while mode_sets and mode_sets[0][0] <= moment:
            _at, key, mode = mode_sets.pop(0)
            await household.async_set_vehicle(f"car_{key}", {"mode": mode})
        local = moment.astimezone(ZONE)
        price = next((p for s, p in prices if s <= local < s + timedelta(hours=1)), 0.0)
        for car in twin.cars:
            k = car.key
            c = chargers[car.charger]
            stop_at = min(limit[k], car.cap) if car.cap is not None else limit[k]
            gets = 0.0
            if plugged(car, moment) and switch_on[c.key] and soc[k] < stop_at - 0.05:
                gets = amps[c.key] if c.current else c.max_amps
                gets = gets if gets >= 6 else 0.0
            if gets > 0 and drawn[k] <= 0:
                since_draw[k], since_quiet[k] = moment, None
            elif gets <= 0 and drawn[k] > 0:
                since_draw[k], since_quiet[k] = None, moment
            drawn[k] = gets
            peak[k] = max(peak[k], gets)
            wall = gets * car.phases * 230 / 1000 * STEP.total_seconds() / 3600
            soc[k] = min(100.0, soc[k] + wall * 0.9 / car.capacity * 100)
            energy[k] += wall
            cost[k] += wall * price
            if local.hour >= 15 and local.hour < 21:
                evening[k] += wall
        trace["price"].append(round(price, 3))
        trace["house"].append(round(twin.house(local), 1))
        if twin.house_parts is not None:
            parts = twin.house_parts(local)
            for name in set(trace["parts"]) | set(parts):
                trace["parts"].setdefault(name, [0.0] * (len(trace["house"]) - 1)).append(
                    round(parts.get(name, 0.0), 1)
                )
        for c in twin.chargers:
            trace["set"][c.key].append(round(amps[c.key] if switch_on[c.key] else 0.0, 1))
        for car in twin.cars:
            trace["draw"][car.key].append(round(drawn[car.key], 1))
            trace["soc"][car.key].append(round(soc[car.key], 1))
            trace["plugged"][car.key].append(1 if plugged(car, moment) else 0)
        if twin.fuse is not None and twin.house(local) + sum(drawn.values()) > twin.fuse + 0.5:
            over += 1
        moment += STEP
        publish(moment)
        await tick(moment)
    deadline = twin.at(twin.ready_by, next_day=True)
    ready = {
        car.key: soc[car.key] >= min(car.cap or 100, car.settings.get("target_soc", 80)) - 1 or moment < deadline
        for car in twin.cars
    }
    busiest = {
        entity: max((sum(1 for t in times if a <= t < a + timedelta(hours=1)) for a in times), default=0)
        for entity, times in changes.items()
    }
    run = TwinRun(
        soc={k: round(v, 1) for k, v in soc.items()},
        ready=ready,
        energy={k: round(v, 2) for k, v in energy.items()},
        cost={k: round(v, 2) for k, v in cost.items()},
        evening={k: round(v, 2) for k, v in evening.items()},
        commands=commands,
        stops=stops,
        most_per_hour=busiest,
        starts_to=starts_to,
        start_then_down=start_then_down,
        peak_amps=peak,
        over_fuse=over // 2,
        limit_writes=limit_writes,
        limit_at_end=dict(limit),
        log=log,
        trace=trace,
        events=[
            f"{e['at'][5:19]} {e['kind']} " + " ".join(f"{k}={v}" for k, v in e.items() if k not in ("at", "kind"))
            for e in household.events.since()
            if e["kind"] in ("decision", "command", "plan", "current")
        ],
    )
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    patcher.stop()
    return run


# ----------------------------------------------------------------------
# The households


def _frank_house(local: datetime) -> float:
    """Frank's meter (EVP-ZLBS): 2-3 A at night, the evening's cooking and a sauna-like 15 A now and then."""
    hour = local.hour + local.minute / 60
    if 17 <= hour < 19:
        return 9.0 if local.minute % 20 < 12 else 4.0
    if 19 <= hour < 23:
        return 4.0
    return 2.5


def _frank_evening_parts(local: datetime) -> dict[str, float]:
    """An ordinary weekday evening, by what draws: the house at rest (2.5 A on the busiest phase, Frank's meter at
    night), cooking from 17 (the hob and the oven, on and off), the dishwasher after dinner, the washing machine at
    nine, and the morning (kettle, coffee)."""
    hour = local.hour + local.minute / 60
    parts = {"rest": 2.5}
    if 17 <= hour < 18.5:
        parts["cooking"] = 9.5 if local.minute % 15 < 9 else 2.5
    elif 19.5 <= hour < 20.75:
        parts["dishwasher"] = 7.0 if local.minute % 10 < 7 else 0.5
    elif 21 <= hour < 22.25:
        parts["washer"] = 5.5 if local.minute < 40 or hour >= 22 else 1.0
    elif 6 <= hour < 9:
        parts["morning"] = 1.5
    return parts


def _frank_evening_house(local: datetime) -> float:
    return sum(_frank_evening_parts(local).values())


def _frank_price(local: datetime) -> float:
    """Frank's night of 26-27 December (kr/kWh): 1.0-1.8 in the evening, 0.40-0.44 at night."""
    by_hour = {17: 1.55, 18: 1.02, 19: 1.0, 20: 0.95, 21: 0.8, 22: 0.62, 23: 0.44, 0: 0.41, 1: 0.40, 2: 0.39, 3: 0.37,
               4: 0.38, 5: 0.45, 6: 0.7, 7: 0.95, 8: 1.1}  # fmt: skip
    return by_hour.get(local.hour, 1.2)


def _frank_chargers() -> list[TwinCharger]:
    return [TwinCharger("garage", "Garagelader", zaptec=True), TwinCharger("gavl", "Gavllader", zaptec=True)]


def frank_twins() -> list[Twin]:
    """Frank: an Elroq and an Epiq (Škoda's cloud a few minutes late), two Zaptec Go 2 behind 25 A with a meter
    and the guard, the fuse shared by need, places wait 15 minutes; no Insight."""
    day = date(2026, 12, 26)  # Saturday: Sunday has 90 % in his week plan
    week = {"mon": 80, "tue": 80, "wed": 90, "thu": 80, "fri": 80, "sat": 80, "sun": 90}
    low = {"low_price_charging": True, "low_price_level": 0.42}
    common: dict[str, Any] = {
        "day": day,
        "chargers": _frank_chargers(),
        "house": _frank_house,
        "fuse": 25.0,
        "guard": True,
        "meter": True,
        "share": "need",
        "wait": 15,
        "ready_by": "06:00",
        "price": _frank_price,
    }
    return [
        # 26-27 December as it was: the Epiq at the gable at 18.28, started by the Zaptec; held at 80 % by its own
        # battery care; the Elroq in the garage; Sunday at 90 % (above the Elroq's own 80 %).
        Twin(
            name="frank-26-december",
            cars=[
                TwinCar(
                    "elroq",
                    "Elroq",
                    "garage",
                    "18:17",
                    "10:59",
                    soc=77,
                    limit=80,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week, **low},
                ),
                TwinCar(
                    "epiq",
                    "Epiq",
                    "gavl",
                    "18:28",
                    "10:00",
                    soc=76,
                    limit=80,
                    cap=80,
                    capacity=55,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week, **low},
                ),
            ],
            **common,
        ),
        # An ordinary Monday: both cars home from work with a low battery, cooking, dishes and washing in the evening,
        # 80 % by 06.00 on Tuesday. The night they must share the fuse for hours (the page's night).
        Twin(
            name="frank-ordinary-evening",
            cars=[
                TwinCar(
                    "elroq",
                    "Elroq",
                    "garage",
                    "17:10",
                    "07:30",
                    soc=32,
                    limit=80,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week, **low},
                ),
                TwinCar(
                    "epiq",
                    "Epiq",
                    "gavl",
                    "17:55",
                    "07:40",
                    soc=41,
                    limit=80,
                    cap=80,
                    capacity=55,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week, **low},
                ),
            ],
            **(
                common | {"day": date(2026, 12, 28), "house": _frank_evening_house, "house_parts": _frank_evening_parts}
            ),
        ),
        # Sunday at 90 % with nothing else that raises the limit (no low price): the day target alone raises the
        # Elroq's own 80 % (2.5.2b37), and puts it back after the departure.
        Twin(
            name="frank-sunday-90",
            cars=[
                TwinCar(
                    "elroq",
                    "Elroq",
                    "garage",
                    "18:17",
                    "10:59",
                    soc=60,
                    limit=80,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week},
                ),
            ],
            **common,
        ),
        # Both at once on "Lad nu" at midnight, the Epiq held at 80 % by the car: the Elroq gets the room.
        Twin(
            name="frank-both-charge-now",
            cars=[
                TwinCar(
                    "elroq",
                    "Elroq",
                    "garage",
                    "17:30",
                    "08:00",
                    soc=40,
                    limit=90,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week},
                ),
                TwinCar(
                    "epiq",
                    "Epiq",
                    "gavl",
                    "17:40",
                    "08:00",
                    soc=80,
                    limit=90,
                    cap=80,
                    capacity=55,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week},
                ),
            ],
            mode_sets=[("23:59", "elroq", "charge_now"), ("23:59", "epiq", "charge_now")],
            **common,
        ),
        # One car, set to the garage, plugged in at the gable (before "Find selv").
        Twin(
            name="frank-one-car-found",
            cars=[
                TwinCar(
                    "elroq",
                    "Elroq",
                    "gavl",
                    "18:00",
                    "08:00",
                    soc=50,
                    limit=80,
                    soc_every=5,
                    charging_lag=3,
                    settings={"day_targets": week},
                ),
            ],
            **common,
        ),
    ]


def _christian_house(local: datetime) -> float:
    return 3.0


def christian_twins() -> list[Twin]:
    """Christian: a Tesla and a Mercedes EQB on one OK charger (an EVBox) that cannot set its current or say
    whether a car is in it; EV Planner switches it. No fuse limit, no meter."""
    day = date(2026, 12, 29)  # a Tuesday
    ok = [TwinCharger("carport", "Carport", current=False, plug_sensor=False, meter=False)]
    common: dict[str, Any] = {"day": day, "chargers": ok, "house": _christian_house, "ready_by": "07:00"}
    return [
        Twin(
            name="christian-tesla-night",
            cars=[
                TwinCar(
                    "tesla",
                    "Tesla Model 3",
                    "carport",
                    "17:30",
                    "07:30",
                    soc=45,
                    limit=80,
                    capacity=57.5,
                    fixed="carport",
                    settings={"target_soc": 80},
                )
            ],
            **common,
        ),
        Twin(
            name="christian-mercedes-night",
            cars=[
                TwinCar(
                    "eqb",
                    "Mercedes EQB",
                    "carport",
                    "18:00",
                    "07:45",
                    soc=30,
                    limit=80,
                    capacity=66.5,
                    fixed="carport",
                    soc_every=10,
                    charging_lag=5,
                    settings={"target_soc": 80},
                )
            ],
            **common,
        ),
    ]


def twins() -> list[Twin]:
    return [*frank_twins(), *christian_twins()]
