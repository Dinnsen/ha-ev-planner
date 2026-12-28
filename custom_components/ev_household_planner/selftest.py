"""Test your setup: a handful of checks that say in ten seconds whether EV Planner can do its job.

Each check reads what EV Planner reads (the chargers, the cars' battery and limit, the prices, the
house's meter, the fuse) and says ok, warn or fail with one line. The live check starts and stops a
car that is plugged in and not charging, to see that it answers, and always puts it back.

The test runs from Admin, and by itself (without the live part) two minutes after Home Assistant
starts with a new version of EV Planner, or the first time. A failed check makes a repair issue; the
result is kept, shown in the app and put in the support file.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .catalog import STOP_ENDS_KIND, entity_lag, entity_platform, stop_kind
from .checks import (
    check_car_plug,
    check_car_plug_states,
    check_charger_plug,
    check_charger_plug_states,
    check_charger_status,
    check_fixed_charger,
)
from .const import (
    CONF_CONNECTED_ENTITY,
    CONF_CURRENT_ENTITY,
    CONF_ENERGY_ENTITY,
    CONF_POWER_ENTITY,
    CONF_SWITCH_ENTITY,
    DOMAIN,
    SET_HOLD_UNKNOWN,
)

if TYPE_CHECKING:
    from .household import Household

_LOGGER = logging.getLogger(__name__)

OK = "ok"
WARN = "warn"
FAIL = "fail"
# A recommendation (2.5.2b32): shown with an "i", never a warning, and the summary stays as it is.
INFO = "info"

STORAGE_KEY = f"{DOMAIN}.{{entry_id}}.selftest"
ISSUE_SELFTEST = "selftest_failed"
CHECK_TIMEOUT = 3.0
LIVE_WAIT = 30.0
AUTO_DELAY = 120.0
SOC_OLD = timedelta(hours=12)
CHARGER_SILENT = timedelta(hours=24)
# After this the next day's prices should be out (Nord Pool publishes about 13:00).
TOMORROW_AFTER = (13, 30)
CHECK_KEYS = ("charger", "soc", "limit", "prices", "house", "fuse", "startstop")

Check = dict[str, Any]


def check(key: str, state: str, name: str | None = None, **values: Any) -> Check:
    """One row of the result: what was checked (and for which car or charger), how it went, and its figures."""
    return {"key": key, "state": state, "name": name, "vars": {k: v for k, v in values.items() if v is not None}}


def _seen(state: State) -> datetime:
    """When the entity was last heard from: a report of the same value counts too."""
    reported = getattr(state, "last_reported", None)
    return max(state.last_updated, reported) if isinstance(reported, datetime) else state.last_updated


def _number(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        return float(state.state)
    except (TypeError, ValueError):
        return None


# A charge at another charger at home this recent is said by the setup test.
OTHER_CHARGER_DAYS = timedelta(days=7)

# The charger's entities, by what they are for (the key they are stored under).
CHARGER_ROLES = (
    ("switch", CONF_SWITCH_ENTITY),
    ("connected", CONF_CONNECTED_ENTITY),
    ("power", CONF_POWER_ENTITY),
    ("energy", CONF_ENERGY_ENTITY),
    ("current", CONF_CURRENT_ENTITY),
)


def _name(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    if state is not None and state.name:
        return str(state.name)
    entry = er.async_get(hass).async_get(entity_id)
    found = (entry.name or entry.original_name) if entry is not None else None
    return str(found or entity_id)


def replacements(hass: HomeAssistant, entity_id: str, used: set[str]) -> list[dict[str, str]]:
    """The entities that may have taken the place of one that is gone or does not answer: on the same device, of the
    same kind, answering, and not used already (2.5.0b84)."""
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id)
    if entry is None or entry.device_id is None:
        return []
    domain = entity_id.split(".", 1)[0]
    out = []
    for other in er.async_entries_for_device(registry, entry.device_id):
        if other.entity_id == entity_id or other.entity_id in used or other.disabled_by is not None:
            continue
        if other.domain != domain:
            continue
        state = hass.states.get(other.entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            continue
        out.append({"entity": other.entity_id, "name": _name(hass, other.entity_id)})
    return out[:4]


METER_STILL_DAYS = timedelta(days=2)


def check_chargers(household: Household, now: datetime) -> list[Check]:
    """Every charger: the entities it was set up with exist, answer, and have been heard from lately."""
    hass = household.hass
    out = []
    for charger_id, charger in household.chargers.items():
        roles = [(role, str(charger.config.get(key))) for role, key in CHARGER_ROLES if charger.config.get(key)]
        entities = [entity for _role, entity in roles]
        if not entities:
            out.append(check("charger", WARN, charger.name, missing=0, why="none"))
            continue
        states = [hass.states.get(entity) for entity in entities]
        missing = sum(1 for state in states if state is None)
        # Zaptec 0.8 makes its "Charging" switch unavailable while no car is in the charger: a charger that says
        # no car, and only its switch silent, answers once a car is plugged in (2.5.0b89, a tester).
        waits = {
            entity
            for (role, entity), state in zip(roles, states, strict=True)
            if role == "switch"
            and state is not None
            and state.state == STATE_UNAVAILABLE
            and charger.connected is False
        }
        silent = sum(
            1
            for (_role, entity), state in zip(roles, states, strict=True)
            if state is not None and state.state == STATE_UNAVAILABLE and entity not in waits
        )
        if missing or silent:
            # Which one, and what may have taken its place (2.5.0b84: "1 svarer ikke" did not say which).
            used = set(entities)
            bad = [
                {
                    "role": role,
                    "entity": entity,
                    "name": _name(hass, entity),
                    "state": "missing" if state is None else "unavailable",
                    "choices": replacements(hass, entity, used),
                }
                for (role, entity), state in zip(roles, states, strict=True)
                if (state is None or state.state == STATE_UNAVAILABLE) and entity not in waits
            ]
            out.append(
                check(
                    "charger",
                    FAIL,
                    charger.name,
                    missing=missing,
                    silent=silent,
                    count=len(entities),
                    charger=charger_id,
                    bad=bad,
                )
            )
            continue
        if waits:
            out.append(check("charger", WARN, charger.name, why="no_car"))
            continue
        newest = max(_seen(state) for state in states if state is not None)
        hours = (now - newest).total_seconds() / 3600
        out.append(
            check(
                "charger",
                WARN if hours > CHARGER_SILENT.total_seconds() / 3600 else OK,
                charger.name,
                hours=round(hours),
            )
        )
    # A car that has charged at home while its charger said no car: at a charger EV Planner does not have (a
    # Clever box), started and stopped through the car (2.5.0b89).
    # An OCPP charger read by the charge point's status, not the connector's (2.5.0b114, #44): the car then only seems
    # to charge elsewhere, so that is not said. "Brug …" sets the connector's, as the yellow card on Forside does.
    misread = {item["subject"]: item for item in check_charger_status(household, now)}
    for charger_id, item in misread.items():
        values = item["vars"]
        out.append(
            check(
                "charger_status",
                WARN,
                values.get("charger"),
                now=values.get("now"),
                better=values.get("better"),
                charger=charger_id,
                entity=item["fix"]["changes"][CONF_CONNECTED_ENTITY],
            )
        )
    # A charger with no sensor for a car in the cable, while its device has one (2.5.2b25, support #10): EV Planner
    # cannot see it stand empty. The card on Forside sets it with one tap.
    for item in check_charger_plug(household, now):
        values = item["vars"]
        out.append(check("charger_plug", WARN, values.get("charger"), better=values.get("better")))
    # A plug sensor with a state EV Planner does not know (2.5.2b30): not known is never a car, so the car or the charger
    # may not be seen. "Ret" puts each state on its list, as the card on Forside does.
    for item in check_charger_plug_states(household, now):
        values = item["vars"]
        out.append(
            check("charger_plug_states", FAIL, values.get("charger"), states=values.get("states"), finding=item["id"])
        )
    for vehicle in household.vehicles.values():
        for item in check_car_plug_states(household, vehicle, now):
            out.append(
                check("car_plug_states", FAIL, vehicle.name, states=item["vars"].get("states"), finding=item["id"])
            )
        # A car with no plug sensor whose device has one (the Mercedes' AC coupler): "Brug …" sets it.
        for item in check_car_plug(household, vehicle, now):
            out.append(check("car_plug", WARN, vehicle.name, better=item["vars"].get("better"), finding=item["id"]))
        # Plugged in at another charger than the one it is set to (2.5.2b35): "Find selv" sets it, as on Forside.
        for item in check_fixed_charger(household, vehicle, now):
            values = item["vars"]
            out.append(
                check(
                    "fixed_charger",
                    WARN,
                    vehicle.name,
                    charger=values.get("charger"),
                    other=values.get("other"),
                    finding=item["id"],
                )
            )
    # A meter that stood still while a car charged (2.5.1b7, support #7): the charge was counted by the power.
    for charger in household.chargers.values():
        still = charger.meter_still_at
        if still is not None and now - still <= METER_STILL_DAYS:
            out.append(check("meter_still", WARN, charger.name, charger=charger.charger_id))
    for vehicle in household.vehicles.values():
        seen = vehicle.other_charger_at
        if seen is not None and now - seen <= OTHER_CHARGER_DAYS and vehicle.charger_id not in misread:
            out.append(check("other_charger", OK, vehicle.name))
    return out


def check_soc(household: Household, now: datetime) -> list[Check]:
    """Every car: its battery level is a number, and not old."""
    out = []
    for vehicle in household.vehicles.values():
        if not vehicle.soc_entity:
            out.append(check("soc", WARN, vehicle.name, why="manual"))
            continue
        state = household.hass.states.get(vehicle.soc_entity)
        value = _number(state)
        if state is None or value is None:
            out.append(check("soc", FAIL, vehicle.name, why="missing" if state is None else "not_number"))
            continue
        hours = (now - _seen(state)).total_seconds() / 3600
        out.append(
            check(
                "soc",
                WARN if hours > SOC_OLD.total_seconds() / 3600 else OK,
                vehicle.name,
                soc=round(value),
                hours=round(hours),
            )
        )
    return out


def check_limit(household: Household, now: datetime) -> list[Check]:
    """Every car with a charge limit: EV Planner can set it (a number), or only read it."""
    out = []
    for vehicle in household.vehicles.values():
        entity = vehicle.target_entity
        if not entity:
            continue
        state = household.hass.states.get(entity)
        if state is None or state.state == STATE_UNAVAILABLE:
            out.append(check("limit", FAIL, vehicle.name, why="missing" if state is None else "unavailable"))
        elif entity.split(".", 1)[0] in ("number", "input_number"):
            out.append(check("limit", OK, vehicle.name, limit=_number(state)))
        else:
            out.append(check("limit", WARN, vehicle.name, why="read_only"))
    return out


def check_prices(household: Household, now: datetime) -> list[Check]:
    """There are prices for today, and after 13:30 for tomorrow too."""
    local = dt_util.as_local(now)
    slots = household.price_slots(now)
    today = [slot for slot in slots if dt_util.as_local(slot.start).date() == local.date() and not slot.forecast]
    tomorrow = local.date() + timedelta(days=1)
    has_tomorrow = any(dt_util.as_local(slot.start).date() == tomorrow and not slot.forecast for slot in slots)
    if household.hass.states.get(household.price_entity) is None:
        return [check("prices", FAIL, why="missing")]
    if not today:
        return [check("prices", FAIL, why="no_today")]
    if (local.hour, local.minute) >= TOMORROW_AFTER and not has_tomorrow:
        return [check("prices", WARN, why="no_tomorrow", hours=len(today))]
    return [check("prices", OK, hours=len(today) + (24 if has_tomorrow else 0), tomorrow=has_tomorrow)]


def check_house(household: Household, now: datetime) -> list[Check]:
    """The house's meter gives a number (only when one is set up: the supply's meters, the Energy dashboard's grid)."""
    entities: list[str] = []
    for supply in household.supplies.values():
        entities.extend(supply.meters)
    grid = household.home.grid_power_entity
    if grid:
        entities.append(grid)
    entities = list(dict.fromkeys(entities))
    if not entities:
        return []
    bad = [entity for entity in entities if _number(household.hass.states.get(entity)) is None]
    if bad:
        return [check("house", FAIL, count=len(bad), of=len(entities))]
    return [check("house", OK, count=len(entities))]


def check_fuse(household: Household, now: datetime) -> list[Check]:
    """A place with a fuse set: its phases are set, and no charger can draw more than the fuse."""
    out = []
    for supply in household.supplies.values():
        if not supply.active:
            continue
        name = supply.site.name if supply.site is not None else None
        over = []
        for vehicle in supply.cars():
            entity = supply.current_entity(vehicle)
            state = household.hass.states.get(entity) if entity else None
            top = state.attributes.get("max") if state is not None else None
            if isinstance(top, int | float) and top > supply.limit:
                over.append(round(float(top)))
        if over:
            out.append(check("fuse", WARN, name, fuse=round(supply.limit), amps=max(over)))
        else:
            out.append(check("fuse", OK, name, fuse=round(supply.limit), phases=supply.phases))
    return out


# What a car or a charger reports, and how fast (2.5.2b32, the plan's §4.1): what is missing for EV Planner to tell
# which car is where, and what is recommended. A car's sensors slower than this, without a refresh, is said.
CAR_SLOW_S = 300.0
CHARGER_LATE_S = 90.0

# Integrations whose location entity follows a person's phone, not the car.
PHONE_PLATFORMS = frozenset({"mobile_app", "life360", "icloud", "owntracks", "gpslogger"})


def check_sensors(household: Household, now: datetime) -> list[Check]:
    """What the cars and chargers report, and what EV Planner would need to tell which car is where by itself."""
    hass = household.hass
    out: list[Check] = []
    car_plug_offered = {
        item["subject"] for v in household.vehicles.values() for item in check_car_plug(household, v, now)
    }
    charger_plug_offered = {item["subject"] for item in check_charger_plug(household, now)}
    for vehicle in household.vehicles.values():
        name = vehicle.name
        plug = vehicle.connected_entity or vehicle.charging_entity
        if not plug and vehicle.vehicle_id not in car_plug_offered:
            out.append(check("car_no_plug", WARN, name, car=vehicle.vehicle_id))
        place = vehicle.home_entity
        if not place:
            out.append(check("car_no_location", WARN, name, car=vehicle.vehicle_id))
        elif place.startswith("person.") or entity_platform(hass, place) in PHONE_PLATFORMS:
            out.append(check("car_location_proxy", WARN, name, car=vehicle.vehicle_id))
        elif place.startswith("binary_sensor."):
            out.append(check("car_location_home_only", INFO, name, car=vehicle.vehicle_id))
        if plug:
            lag, _push, slower = entity_lag(hass, plug)
            if slower is not None:
                out.append(check("car_lag_modes", WARN, name, minutes=round(slower / 60)))
            if lag > CAR_SLOW_S and not vehicle.refresh_entity:
                out.append(check("car_slow", INFO, name, minutes=round(lag / 60)))
        if plug and not vehicle.power_entity:
            out.append(check("car_no_power", INFO, name, car=vehicle.vehicle_id))
        if vehicle.soc_entity:
            # A late level is estimated from what the charger gives (rule 40, GitHub #52, 2.5.2b33): that needs an
            # energy or power sensor.
            late = vehicle.soc_guess.late(
                entity_lag(hass, vehicle.soc_entity)[0], entity_platform(hass, vehicle.soc_entity)
            )
            charger = household.chargers.get(vehicle.charger_id or "")
            counted = vehicle.power_entity or (charger is not None and (charger.energy_entity or charger.power_entity))
            if late and not counted:
                out.append(check("soc_no_meter", INFO, name, car=vehicle.vehicle_id))
    for charger in household.chargers.values():
        name = charger.name
        switch = charger.switch_entity
        ends = stop_kind(hass, switch) == STOP_ENDS_KIND
        has_current = bool(charger.config.get(CONF_CURRENT_ENTITY))
        if ends and not has_current:
            out.append(check("charger_stop_ends", WARN, name, charger=charger.charger_id))
        held = charger.charger_id in (household.settings.get(SET_HOLD_UNKNOWN) or [])
        if held and (not switch or (ends and not has_current)):
            out.append(check("hold_without_lever", WARN, name, charger=charger.charger_id))
        if not charger.connected_entity:
            if charger.charger_id not in charger_plug_offered:
                out.append(check("charger_no_plug", INFO, name, charger=charger.charger_id))
            blind = [
                v.name
                for v in household.vehicles.values()
                if v.charger_id == charger.charger_id and not (v.connected_entity or v.charging_entity)
            ]
            if blind:
                out.append(check("relay_manual_car", INFO, name, cars=", ".join(blind)))
        else:
            lag, _push, _slower = entity_lag(hass, charger.connected_entity)
            if lag >= CHARGER_LATE_S:
                out.append(check("charger_late", INFO, name, minutes=round(lag / 60)))
        if not charger.power_entity:
            out.append(check("charger_no_power", INFO, name, charger=charger.charger_id))
    out.extend(household.recognition_checks(now))
    return out


CHECKS: tuple[Callable[[Household, datetime], list[Check]], ...] = (
    check_chargers,
    check_soc,
    check_limit,
    check_prices,
    check_house,
    check_fuse,
    check_sensors,
)


async def _async_one(run: Callable[[], Awaitable[list[Check]]], key: str, timeout: float) -> list[Check]:
    try:
        async with asyncio.timeout(timeout):
            return await run()
    except TimeoutError:
        return [check(key, FAIL, why="timeout")]
    except Exception as err:  # a check must never stop the others
        _LOGGER.debug("Self-test %s failed: %s", key, err, exc_info=True)
        return [check(key, FAIL, why="error", error=type(err).__name__)]


def _drawing(household: Household, vehicle: Any) -> bool:
    """The car's charger shows power: the car charges, whatever the car itself says yet."""
    charger = household.chargers.get(vehicle.charger_id) if vehicle.charger_id else None
    entity = charger.power_entity if charger is not None else None
    value = _number(household.hass.states.get(entity)) if entity else None
    return value is not None and value > 0.2


async def async_start_stop(
    household: Household,
    now: datetime,
    wait: float = LIVE_WAIT,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> list[Check]:
    """A car that is plugged in and not charging: started, watched until it charges, and stopped again.

    What EV Planner decided for the car is always sent again afterwards, also when the test fails.
    """
    out = []
    for vehicle in household.vehicles.values():
        if vehicle.connected is not True or vehicle.charging:
            continue
        sources = household.control_sources(vehicle)
        if not sources:
            continue
        _kind, entity = sources[0]
        household.events.add(now, "selftest", vehicle=vehicle.name, result="start/stop")
        try:
            error = await household._async_switch(entity, True, name=vehicle.name, soc=vehicle.current_soc)
            if error is not None:
                out.append(check("startstop", FAIL, vehicle.name, why="command", error=error))
                continue
            started = False
            for _second in range(max(1, round(wait))):
                await sleep(1)
                if vehicle.charging or _drawing(household, vehicle):
                    started = True
                    break
            out.append(
                check(
                    "startstop",
                    OK if started else FAIL,
                    vehicle.name,
                    why=None if started else "no_charge",
                    seconds=round(wait),
                )
            )
        finally:
            await household._async_switch(entity, False, name=vehicle.name, soc=vehicle.current_soc)
            await household.async_recalculate(force=True)
        break  # one car is enough
    if not out:
        out.append(check("startstop", WARN, why="no_car"))
    return out


async def async_run(household: Household, *, live: bool = False, now: datetime | None = None) -> list[Check]:
    """All checks at once, each with its own time limit; the live start/stop only with ``live``."""
    now = now or dt_util.now()

    def plain(fn: Callable[[Household, datetime], list[Check]]) -> Callable[[], Awaitable[list[Check]]]:
        async def run() -> list[Check]:
            return fn(household, now)

        return run

    keys = ("charger", "soc", "limit", "prices", "house", "fuse", "sensors")
    jobs = [_async_one(plain(fn), key, CHECK_TIMEOUT) for fn, key in zip(CHECKS, keys, strict=True)]
    if live:
        jobs.append(_async_one(lambda: async_start_stop(household, now), "startstop", LIVE_WAIT + 15))
    results = await asyncio.gather(*jobs)
    return [row for rows in results for row in rows]


def summary(checks: list[Check]) -> str:
    """The worst of the result: fail, warn or ok."""
    states = {row["state"] for row in checks}
    return FAIL if FAIL in states else WARN if WARN in states else OK


class SelfTest:
    """The last result, kept on disk, and the test that runs by itself after an update."""

    def __init__(self, household: Household) -> None:
        self.household = household
        self.hass: HomeAssistant = household.hass
        entry_id = household.config_entry.entry_id
        self._store: Store[dict[str, Any]] = Store(self.hass, 1, STORAGE_KEY.format(entry_id=entry_id))
        self.last: dict[str, Any] | None = None
        self.version: str | None = None
        self.running = False
        self._timer: CALLBACK_TYPE | None = None
        # EV Planner is stopping: a test that is still running writes nothing.
        self._closed = False

    async def async_load(self) -> None:
        try:
            stored = await self._store.async_load()
        except Exception:
            stored = None
        if isinstance(stored, dict):
            self.last = stored.get("last") if isinstance(stored.get("last"), dict) else None
            self.version = stored.get("version")

    async def async_remove(self) -> None:
        await self._store.async_remove()

    @callback
    def async_schedule_auto(self) -> None:
        """After an update (or the first time): the test without its live part, two minutes after the start."""
        self.hass.async_create_task(self._async_maybe_schedule(), f"{DOMAIN} self-test")

    async def _async_maybe_schedule(self) -> None:
        version = await self._async_version()
        if self._closed:
            return
        if version is not None and version == self.version and self.last is not None:
            return

        @callback
        def later(_now: datetime) -> None:
            self._timer = None
            self.hass.async_create_task(self.async_run(live=False, auto=True), f"{DOMAIN} self-test")

        self._timer = async_call_later(self.hass, AUTO_DELAY, later)

    def stopping(self) -> bool:
        """EV Planner is stopping (it can start to while a test runs)."""
        return self._closed

    @callback
    def async_stop(self) -> None:
        self._closed = True
        if self._timer is not None:
            self._timer()
            self._timer = None

    async def _async_version(self) -> str | None:
        try:
            return str((await async_get_integration(self.hass, DOMAIN)).version)
        except Exception:
            return None

    async def async_run(self, *, live: bool = False, auto: bool = False) -> dict[str, Any]:
        """Run the test, keep the result, and make (or clear) the repair issue."""
        if self.running or self._closed:
            return self.last or {}
        self.running = True
        self.household.async_update_listeners()
        try:
            now = dt_util.now()
            checks = await async_run(self.household, live=live, now=now)
        finally:
            self.running = False
        if self.stopping():
            return self.last or {}
        result = {
            "at": dt_util.now().isoformat(),
            "live": live,
            "auto": auto,
            "state": summary(checks),
            "checks": checks,
        }
        self.last = result
        self.version = await self._async_version()
        if self.stopping():
            return result
        await self._store.async_save({"last": result, "version": self.version})
        self.household.events.add(
            now,
            "selftest",
            result=f"{result['state']} ({sum(1 for row in checks if row['state'] == OK)}/{len(checks)})",
        )
        self._issue(checks)
        self.household.async_update_listeners()
        return result

    def _issue(self, checks: list[Check]) -> None:
        issue_id = f"{ISSUE_SELFTEST}_{self.household.config_entry.entry_id}"
        failed = [row for row in checks if row["state"] == FAIL]
        if failed:
            names = ", ".join(
                sorted({f"{row['key']}{f' ({row["name"]})' if row.get('name') else ''}" for row in failed})
            )
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_SELFTEST,
                translation_placeholders={"checks": names},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    def state(self) -> dict[str, Any] | None:
        """What the panel shows: the last result, and whether a test runs now."""
        if self.last is None and not self.running:
            return None
        return {**(self.last or {}), "running": self.running}
