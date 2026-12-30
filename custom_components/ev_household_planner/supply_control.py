"""The shared supply in Home Assistant: the meter, the house forecast, the joint plan and the current.

Off until a limit is set in the options. Then the cars that are plugged in
are planned together under the limit (``supply.plan_supply``), each car's
plan becomes its share, and a car or charger with a current setting is told
how many amps to take in each slot. A charger that can only be switched on
and off takes its turn instead.

EV Planner plans under the limit; it does not protect the fuse. A charger's
own load balancing (an Easee Equalizer, say) does that, and when it turns a
car down, the car's measured speed falls and the next plan follows.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    COMMAND_TIMEOUT,
    CONF_CURRENT_ENTITY,
    CONF_HEAT_PUMP_BLOCK,
    CONF_HEAT_PUMP_POWER,
    CONF_SUPPLY_GUARD,
    CONF_SUPPLY_LIMIT,
    CONF_SUPPLY_MARGIN,
    CONF_SUPPLY_METER,
    CONF_SUPPLY_PHASES,
    CONF_SUPPLY_RESERVE,
    CONF_SUPPLY_SHARE,
    CONF_SUPPLY_WAIT,
    CONF_WEATHER_ENTITY,
    CONTROL_CHARGE,
    CONTROL_PAUSE,
    DEFAULT_SUPPLY_MARGIN,
    DEFAULT_SUPPLY_RESERVE,
    MAX_SUPPLY_MARGIN,
    PRIORITY_FIRST,
    REASON_NO_ROOM,
    REASON_SOLAR,
    SET_JOIN_ENABLED,
    SET_KNOWN_PRICES,
    SET_MUST_SOC,
    SET_PHASES,
    SET_PRIORITY,
    SHARE_NEED,
    SHARE_QUEUE,
)
from .planner import PlanError, PriceSlot, charge_need, price_at
from .rules import window_start
from .supply import (
    BUFFER,
    MIN_AMPS,
    HouseForecast,
    SharedCar,
    SupplyPlan,
    amps_for,
    cheap_hours,
    kw,
    phase_shape,
    plan_supply,
    share_room,
)
from .vehicle import elapsed, to_float

if TYPE_CHECKING:
    from .household import Household
    from .pairing import Charger, Site
    from .vehicle import Vehicle

_LOGGER = logging.getLogger(__name__)

MAX_AMPS = 32.0
# A charger's current goes up at most this often (down it goes at once, when the house needs it).
CURRENT_EVERY = timedelta(minutes=5)
# Zaptec asks that its current is not changed more often than every 15 minutes.
CURRENT_EVERY_BY = {"zaptec": timedelta(minutes=15)}
# Easee: a current set through its cloud falls back by itself after this long, so a car is
# not left at a low current if Home Assistant stops; it is sent again before that.
EASEE_TTL_MINUTES = 30
EASEE_RENEW = timedelta(minutes=15)
# A meter that has not reported for this long has stopped: its last value is no reading.
METER_STALE = timedelta(minutes=5)
# A meter seen silent counts as gone for the joint plan this long after (a meter that reports every quarter is silent
# most of each one): the plan does not go back and forth with each reading (2.5.2bNN).
METER_GONE_HOLD = timedelta(minutes=30)
# A cut the guard has sent counts as done for this long, while the charger and the meter catch up.
GUARD_SETTLE = timedelta(seconds=60)
# A small overload (up to this share above the limit) must last this long before the guard cuts:
# an oven's element or a kettle that peaks for a few seconds is not worth turning a car down for.
# A fuse carries a little more than its rating for many minutes; a large overload is cut at once.
GUARD_CONFIRM = timedelta(seconds=30)
GUARD_SMALL = 0.2
# A current set back to what it was, or to full (the guard's limit lifted): the new car recognition is told "lifted".
GUARD_LIFTS = frozenset({"rest", "release"})
# A charger whose cloud shows the current it had a moment ago (a Zaptec's does for up to a minute):
# what EV Planner set counts for this long, whatever the charger shows. Shown differently after
# that, and for that long, someone else has set it (its app, a person), and that is what it is.
ECHO = timedelta(minutes=2)
# A car the guard had to stop waits at least this long, then until the meter shows room for it.
GUARD_PAUSE = timedelta(minutes=5)
# A car told to charge that has drawn nothing this long gives its share of the supply to the others until it draws
# (2.5.2b38, a tester: one car held at 80 % by the car itself kept half the fuse all night, the other got 11 A).
IDLE_AFTER = timedelta(minutes=10)
# ... and gets it back once it has drawn this long in one go.
IDLE_BACK = timedelta(minutes=10)
# A charger held at 0 A that shows 0 A is sent 0 A again this seldom (an Easee every EASEE_RENEW: its limit runs out).
HOLD_RENEW = timedelta(hours=1)
# A charger that draws more than this (kW) charges a car.
STRAY_KW = 1.0
# A charger that draws less than it did a moment ago (stopped, paused, turned down): until the meter has reported
# after that, and at most this long, what the house seems to draw is not kept among its peaks. The two meters do
# not report at the same moment, and the house is not to be remembered as drawing what the charger drew.
FADE_SETTLE = timedelta(seconds=60)
# The meter's report must come this long after the fall to be taken to show it.
FADE_GRACE = timedelta(seconds=3)
# A fall of less than this (A) is a charger's ordinary wobble, not a change.
FADE_MIN = 1.0
# A charger whose own meter shows this much (kW) or more charges; less is a car asleep at it, or none.
CHARGES_KW = 0.5
# What the joint plan leaves free under the limit with the guard, at the least (the margin, if more).
PLAN_MARGIN = 2.0
# A car waiting for room makes the household decide again at most this often, when the meter shows the room.
WAKE_EVERY = timedelta(seconds=10)
# A car's phases from the place's three meters (GitHub #49, 2.5.2b10): looked at between this long and ...
PHASE_LOOK_FROM = timedelta(seconds=60)
PHASE_LOOK_UNTIL = timedelta(minutes=10)
# ... after it starts, against the meters at most this long before; and believed when seen alike this many times.
PHASE_BEFORE = timedelta(minutes=5)
# Three starts alike, each one the charger's own (rule 32, GitHub #60, 2.5.2b31): one step in the house at midnight,
# while the car charged on, was taken for a start, and a car on three phases was planned at a third of its power.
PHASES_SEEN_ENOUGH = 3
# What a start was seen by: the charger's own meter going from nothing to what it gives (rule 32). What was seen
# before 2.5.2b31 (by any step on the meters while the car said it charged) is kept, and not believed.
PHASES_BY = "charger"
# A charger that gives less than three phases at the least current (3 x 6 A = 4.1 kW) has one phase (rule 32): a car
# there charges on one, whatever it does at another charger.
CHARGER_ONE_PHASE_BELOW = 4.0
# After the guard stops a car, the meters are read again this long after: what fell is what the car drew on its
# phase, and what there must be room for before it is started again (GitHub #49).
STOP_MEASURE = timedelta(seconds=30)
# The house's peaks are kept this long: a charger goes up only into what has been free all the time
# since it last changed (at least the place's window), so a dishwasher or a dryer that heats in bursts
# every ten minutes is not given to a car in the gap between two of them.
HEADROOM_WINDOW = timedelta(minutes=15)
PEAKS_KEPT = timedelta(minutes=30)
# The weather forecast is fetched again after this long.
WEATHER_EVERY = timedelta(minutes=55)
# A plan is made again when the forecast moves this much (°C) in the hours ahead.
WEATHER_REPLAN = 2.0
# The heat pump is held back for at most this long at a time, and this many times a night.
HOLD_HEAT_PUMP = timedelta(minutes=15)
HOLDS_PER_NIGHT = 2
# Without a power reading, holding the heat pump back is counted as freeing this much (A per phase).
HEAT_PUMP_AMPS = 3.0
# A charger's own setting EV Planner no longer turns (it turns the installation's), set back to full
# when it was left lower: not more often than this.
UNCLAMP_EVERY = timedelta(minutes=15)
# What turns a charger's current is looked up again after this long.
KNOB_KEPT = timedelta(minutes=10)

WHO_CAR = "car"
WHO_GUEST = "guest"
WHO_STRAY = "stray"


@dataclass(slots=True)
class Channel:
    """A charger that draws now, as the guard and the raises see it: what turns it, and what it may have."""

    entity: str | None  # what sets its current (None: a car that can only be switched)
    who: str  # WHO_CAR, WHO_GUEST or WHO_STRAY
    name: str
    vehicle: Vehicle | None
    charger: Charger | None
    draw: float  # amps per phase it draws now
    value: float  # what it is set to (a car that can only be switched: what it draws)
    low: float
    high: float
    want: float | None  # the most it is to be given (None: not raised by the supply)
    known: bool = True  # what it is set to is known (from EV Planner or the charger)
    tier: int = 1  # 0: a car set to come first gets the room before the others
    planned: float | None = None  # its share in the joint plan now (used only without a meter)


class SupplyControl:
    """The shared supply of one place of a household: the home, or another place with chargers."""

    def __init__(self, household: Household, site: Site | None = None) -> None:
        self.household = household
        self.site = site
        self.forecast = HouseForecast()
        self.plan: SupplyPlan | None = None
        # Each car's own plan's periods, before the joint plan laid its share over them (rule 25): the joint plan's
        # periods are not the car's, and a car in one period whose share had a gap was taken to be split ever after.
        self._own_segments: dict[str, list[dict[str, datetime]]] = {}
        self._laid: dict[str, Any] = {}
        self._hour: datetime | None = None
        self._readings: list[float] = []
        # What EV Planner set each charger's current to, and when (by what turns it: a number, or an
        # Easee charger's limit). One memory for the plan, the guard and the raises alike.
        self._sent: dict[str, tuple[float, datetime]] = {}
        # What a charger drew when the guard cut it: counted as its draw until the cut has settled.
        self._cut_draw: dict[str, tuple[float, datetime]] = {}
        self._cuts: list[tuple[datetime, float]] = []
        self._paused: dict[str, datetime] = {}
        # Since when each car told to charge has drawn nothing (see IDLE_AFTER); the cars idle now; since when an
        # idle car has drawn again (IDLE_BACK).
        self._idle_from: dict[str, datetime] = {}
        self._idle: set[str] = set()
        self._draws_from: dict[str, datetime] = {}
        # The house's busiest phase without the chargers, the most in each minute, for the raises.
        self._house_peaks: dict[datetime, float] = {}
        self._unsub: CALLBACK_TYPE | None = None
        self.guard_events = 0
        self._temps: list[float] = []
        self._weather: dict[datetime, float] = {}
        self._weather_at: datetime | None = None
        self._held_until: datetime | None = None
        self._held_amps = 0.0
        self._holds: list[datetime] = []
        # One run of the guard at a time; a reading that comes meanwhile gives one more run.
        self._guard_running = False
        self._guard_again = False
        # The heat pump was held back when Home Assistant stopped: it is let go at the start.
        self._release_at_start = False
        # When the meter first showed a small overload that is still there (the guard waits GUARD_CONFIRM).
        self._over_since: datetime | None = None
        self._confirm_unsub: CALLBACK_TYPE | None = None
        # The meter had no reading at the guard's last check, and when it last had none.
        self._blind = False
        self._blind_at: datetime | None = None
        # When the meter was last seen silent for METER_STALE or more (meter_gone).
        self._gone_at: datetime | None = None
        # A Zaptec charger's own current setting, set back to full once EV Planner turns its installation's.
        self._unclamped: dict[str, datetime] = {}
        # The cars that wait for room on the supply before they are started.
        self._waiting: set[str] = set()
        # What turns each charger's current, as last found (a Zaptec's installation, or the setting itself).
        self._knobs: dict[str, tuple[str, datetime]] = {}
        # What each charger drew when last looked at, and those that draw less now than a moment ago: what they
        # drew, and since when they draw less (the meter may not have shown it yet).
        self._drawn: dict[str, float] = {}
        # When a car waiting for room was last found to have it (the household is asked to decide again).
        self._woken_at: datetime | None = None
        # The guest waits for room on the supply before it is started.
        self._guest_waiting = False
        self._fading: dict[str, tuple[float, datetime]] = {}
        # The phases' readings while a car did not charge, when a car began to charge, and the cars already looked at
        # this time (for the car's phases, GitHub #49).
        self._probe: dict[str, tuple[list[float], datetime]] = {}
        self._charging_since: dict[str, datetime] = {}
        self._probed: set[str] = set()
        # The meters when the guard stopped a car, and what the car was found to draw on its busiest phase then.
        self._stop_seen: dict[str, tuple[list[float], datetime, float | None]] = {}
        self._stop_need: dict[str, float] = {}

    @property
    def hass(self) -> HomeAssistant:
        return self.household.hass

    # ------------------------------------------------------------------
    # Settings

    @property
    def config(self) -> Mapping[str, Any]:
        """The place's settings."""
        if self.site is None:
            return self.household.config
        return {**self.site.data, **self.household.place_settings(self.site.site_id)}

    def cars(self) -> list[Vehicle]:
        """The cars at this place."""
        if self.site is None:
            return list(self.household.vehicles.values())
        pairing = self.household.pairing
        return [vehicle for vehicle in self.household.vehicles.values() if pairing.vehicle_site(vehicle) is self.site]

    @property
    def share(self) -> str:
        value = self.config.get(CONF_SUPPLY_SHARE)
        return SHARE_NEED if value == SHARE_NEED else SHARE_QUEUE

    @property
    def limit(self) -> float:
        return to_float(self.config.get(CONF_SUPPLY_LIMIT)) or 0.0

    @property
    def active(self) -> bool:
        return self.limit > 0

    @property
    def phases(self) -> int:
        return 1 if str(self.config.get(CONF_SUPPLY_PHASES) or "3") == "1" else 3

    @property
    def meters(self) -> list[str]:
        value = self.config.get(CONF_SUPPLY_METER) or []
        return [str(entity) for entity in (value if isinstance(value, list) else [value]) if entity]

    @property
    def headroom_window(self) -> timedelta:
        """How long the guard looks back for the house's peaks before it turns the cars up (10-30 min; 5, set before, counts as 10)."""
        minutes = to_float(self.config.get(CONF_SUPPLY_WAIT))
        if minutes is None:
            return HEADROOM_WINDOW
        return timedelta(minutes=max(10.0, min(30.0, minutes)))

    @property
    def guard(self) -> bool:
        """The guard is on, and has a meter to watch."""
        return self.active and bool(self.config.get(CONF_SUPPLY_GUARD)) and bool(self.meters)

    @property
    def margin(self) -> float:
        """What is kept free under the limit on the busiest phase (A, 0-3): the place's setting, else 1 A."""
        value = to_float(self.config.get(CONF_SUPPLY_MARGIN))
        return DEFAULT_SUPPLY_MARGIN if value is None else max(0.0, min(MAX_SUPPLY_MARGIN, value))

    @property
    def reserve(self) -> float:
        value = to_float(self.config.get(CONF_SUPPLY_RESERVE))
        return DEFAULT_SUPPLY_RESERVE if value is None else max(0.0, value)

    def current_entity(self, vehicle: Vehicle) -> str | None:
        """The number that sets the car's charging current: on the car, else on its charger."""
        entity = vehicle.config.get(CONF_CURRENT_ENTITY)
        if entity and any(
            charger.config.get(CONF_CURRENT_ENTITY) == entity and charger.charger_id != vehicle.charger_id
            for charger in self.household.chargers.values()
        ):
            # The car's setting is the current of a charger it is not at (it was set up at one, and
            # now finds its charger): the charger it is at sets it, not the one it was set up with.
            entity = None
        if not entity and vehicle.charger_id and (charger := self.household.chargers.get(vehicle.charger_id)):
            entity = charger.config.get(CONF_CURRENT_ENTITY)
        return str(entity) if entity else None

    # ------------------------------------------------------------------
    # The house

    def car_kw(self, vehicle: Vehicle) -> float | None:
        """What the car draws now (kW): its charger's power sensor when the car is the one at it, else the car's.

        A charger's sensor reports often (a Shelly every few seconds); a car's own reading comes from its
        cloud and can be minutes old, which is too old for the guard.
        """
        charger = self.household.chargers.get(vehicle.charger_id or "")
        if (
            charger is not None
            and charger.power_entity
            and self.household.pairing.occupant(charger) == vehicle.vehicle_id
        ):
            reading = self.household.charger_power(charger)
            if reading is not None:
                return reading
        return self.household.power_reading(vehicle)

    def idle(self, vehicle: Vehicle, now: datetime) -> bool:
        """Told to charge, plugged in, and drawing nothing for IDLE_AFTER: by its charger's meter where there is
        one, else by what the car says (not on a car whose state is unknown; twice as long, its cloud can be
        behind). It gives its share to the others until it has drawn for IDLE_BACK in one go: a car that tops up
        now and then is not given its share and cut again each time (the independent review of 2.5.2b38)."""
        vid = vehicle.vehicle_id
        told = vehicle.decision.control == CONTROL_CHARGE and vehicle.connected is True
        if not told:
            self._idle_from.pop(vid, None)
            self._draws_from.pop(vid, None)
            self._idle.discard(vid)
            return False
        kw = self._charger_kw(vehicle)
        quiet = not self._charges(vehicle) and (kw <= STRAY_KW if kw is not None else vehicle.charging is False)
        if vid in self._idle:
            if quiet:
                self._draws_from.pop(vid, None)
                return True
            since = self._draws_from.setdefault(vid, now)
            if elapsed(now, since) < IDLE_BACK:
                return True
            self._idle.discard(vid)
            self._draws_from.pop(vid, None)
            self._idle_from.pop(vid, None)
            return False
        if not quiet:
            self._idle_from.pop(vid, None)
            return False
        since = self._idle_from.setdefault(vid, now)
        if elapsed(now, since) >= (IDLE_AFTER if kw is not None else 2 * IDLE_AFTER):
            self._idle.add(vid)
            return True
        return False

    def _forget_idle(self) -> None:
        """A car that is no longer plugged in, or no longer told to charge, starts afresh."""
        for vid in set(self._idle_from) | set(self._draws_from) | self._idle:
            vehicle = self.household.vehicles.get(vid)
            if vehicle is None or vehicle.connected is not True or vehicle.decision.control != CONTROL_CHARGE:
                self._idle_from.pop(vid, None)
                self._draws_from.pop(vid, None)
                self._idle.discard(vid)

    def _charger_kw(self, vehicle: Vehicle) -> float | None:
        """What the car's charger measures, when the car is the one at it (None without a meter there)."""
        charger = self.household.chargers.get(vehicle.charger_id or "")
        if (
            charger is None
            or not charger.power_entity
            or self.household.pairing.occupant(charger) != vehicle.vehicle_id
        ):
            return None
        return self.household.charger_power(charger)

    def _charges(self, vehicle: Vehicle) -> bool:
        """The car charges now: by its charger's own meter when the charger has one, else by what the car says.

        A car's cloud says it charges for a minute or two after the charger has stopped (and the other way round):
        the charger's meter is what the supply sees.
        """
        measured = self._charger_kw(vehicle)
        if measured is not None:
            return measured >= CHARGES_KW
        return self.household.is_charging(vehicle)

    def full_amps(self, vehicle: Vehicle, entity: str | None = None) -> float:
        """The most the car takes at its charger (A per phase): its setup and the charger's, within the setting's range.

        Not what it has been measured at: a car that was turned down for the house would otherwise be
        planned at that from then on, and never be given its full current again.
        """
        charger = self.household.chargers.get(vehicle.charger_id or "")
        power = vehicle.configured_power if charger is None else min(vehicle.configured_power, charger.power)
        amps = min(MAX_AMPS, amps_for(power, self.car_phases(vehicle)))
        if (limit := self.household.car_current_limit(vehicle)) is not None:
            # The car's own limit (GitHub #59, 2.5.2b33): a car set to 10 A draws no more, and is not counted at 16.
            amps = min(amps, limit)
        entity = entity or self.current_entity(vehicle)
        if entity:
            low, high = self.bounds(entity)
            amps = max(low, min(high, amps))
        return amps

    def throttled(self, vehicle: Vehicle) -> bool:
        """The car charges at less than its full current, because EV Planner turned it down."""
        if not self.active or (entity := self.current_entity(vehicle)) is None:
            return False
        value = self.setting(self.knob(entity), self._now())
        return value is not None and value < self.full_amps(vehicle, entity) - 1

    def held_kw(self, vehicle: Vehicle) -> float | None:
        """What the car charges at while the guard holds it below its full current (kW), else None: the plan
        then works out when it is done at that."""
        if not self.active or not self.guard or (raw := self.current_entity(vehicle)) is None:
            return None
        if not self.household.is_charging(vehicle):
            return None
        value = self.setting(self.knob(raw), self._now())
        if value is None or value >= round(self.full_amps(vehicle, raw)) - 0.5:
            return None
        # On the phases the car charges on, not the place's (2.5.2b33): 10 A on one phase is 2.3 kW, not 6.9.
        return kw(value, self.car_phases(vehicle))

    # ------------------------------------------------------------------
    # The chargers that draw now

    def _started(self, vehicle: Vehicle) -> bool:
        return vehicle.decision is not None and vehicle.decision.control == CONTROL_CHARGE

    def _power_amps(self, kw_value: float | None, phases: int | None = None) -> float | None:
        return None if kw_value is None else max(0.0, amps_for(kw_value, phases or self.phases))

    # ------------------------------------------------------------------
    # The car's phases (GitHub #49, 2.5.2b10)

    def car_phases(self, vehicle: Vehicle) -> int:
        """The phases the car charges on: as set for the car, else as its charger's starts have shown it on the place's
        three meters (three alike, rule 32), else one for a car that charges at under 4 kW (rule 38), else the place's;
        never more than its charger has. A plug-in hybrid often charges on one: its 16 A are all on that phase, not a
        third on each."""
        if self.phases == 1:
            return 1
        setting = str(vehicle.settings.get(SET_PHASES) or "auto")
        if setting in ("1", "3"):
            phases = int(setting)
        elif (seen := self.seen_phases(vehicle)) is not None:
            phases = int(seen["phases"])
        elif vehicle.own_power < CHARGER_ONE_PHASE_BELOW:
            # A car that charges at less than three phases can give at the least current is on one (GitHub #55,
            # 2.5.2b33): a 3.6 kW plug-in hybrid whose charger's meter never shows a start is not the place's three.
            phases = 1
        else:
            phases = self.phases
        return min(phases, self.charger_phases(vehicle))

    def charger_phases(self, vehicle: Vehicle) -> int:
        """The phases the car's charger has (rule 32): one for a charger too small for three, else the place's."""
        charger = self.household.chargers.get(vehicle.charger_id or "")
        if charger is not None and charger.power < CHARGER_ONE_PHASE_BELOW:
            return 1
        return self.phases

    @staticmethod
    def seen_phases(vehicle: Vehicle) -> dict[str, Any] | None:
        """The phases the car's charger's own starts have shown alike at least three times (rule 32), else None."""
        seen = vehicle.phases_seen or {}
        if (
            seen.get("by") == PHASES_BY
            and int(seen.get("count") or 0) >= PHASES_SEEN_ENOUGH
            and seen.get("phases") in (1, 3)
        ):
            return seen
        return None

    def car_phase(self, vehicle: Vehicle) -> int | None:
        """The phase (0-2) a car charging on one charges on, when its charger's starts have shown it."""
        seen = self.seen_phases(vehicle) or {}
        phase = seen.get("phase")
        if self.car_phases(vehicle) == 1 and seen.get("phases") == 1 and isinstance(phase, int) and 0 <= phase <= 2:
            return phase
        return None

    def start_need(self, vehicle: Vehicle) -> float:
        """The amps there must be room for before a car the guard stopped is started again: the least a charger gives
        when its current can be set, else all the car draws (a charger that can only be switched cannot turn it
        down, so with less the fuse would be over again a minute later)."""
        if self.current_entity(vehicle):
            return MIN_AMPS
        return max(self.full_amps(vehicle), self._stop_need.get(vehicle.vehicle_id, 0.0))

    def _measure_stops(self, now: datetime) -> None:
        """A car the guard stopped: what fell on the meters is what it drew (on its phase, with a meter on each), and
        what there must be room for before it starts again. The phases are learned only at a start (rule 32)."""
        for vid, (before, at, _power) in list(self._stop_seen.items()):
            if elapsed(now, at) < STOP_MEASURE:
                continue
            del self._stop_seen[vid]
            after = self._phase_readings() if len(before) == 3 else None
            if after is None:
                reading = self._meter_reading()
                after = [reading] if reading is not None and len(before) == 1 else None
            if after is None:
                continue
            drop = max(b - a for a, b in zip(after, before, strict=True))
            if drop > 0.5:
                self._stop_need[vid] = round(drop, 1)

    def _note_phases(self, vehicle: Vehicle, shape: tuple[int, int | None], now: datetime) -> None:
        """One start the charger showed (rule 32). Alike the one before, it counts one more; else it starts over. Said
        in the timeline when it is believed (the third alike)."""
        phases, phase = shape
        seen = vehicle.phases_seen or {}
        same = seen.get("by") == PHASES_BY and seen.get("phases") == phases and seen.get("phase") == phase
        count = (int(seen.get("count") or 0) + 1) if same else 1
        vehicle.phases_seen = {"phases": phases, "phase": phase, "count": count, "by": PHASES_BY}
        if count == PHASES_SEEN_ENOUGH:
            self.household.events.add(now, "phases_seen", vehicle=vehicle.name, phases=phases, phase=phase)
        self.household.async_save()

    def _phase_readings(self) -> list[float] | None:
        """The three phases as the meters show them, cars included (None without a meter on each phase)."""
        if len(self.meters) != 3:
            return None
        values = [self._amps(entity) for entity in self.meters]
        return (
            None if any(value is None for value in values) else [float(value) for value in values if value is not None]
        )

    def _on_phases(self, channel: Channel, readings: list[float]) -> list[int]:
        """The phases a charger draws its amps on: all three, or the one a car on one phase charges on (the busiest
        one when the meters have not shown which)."""
        vehicle = channel.vehicle
        if vehicle is None or self.car_phases(vehicle) != 1:
            return [0, 1, 2]
        phase = self.car_phase(vehicle)
        return [phase if phase is not None else max(range(3), key=lambda i: readings[i])]

    def _house_phases(self, channels: list[Channel]) -> tuple[list[float], list[float]] | None:
        """The house on each phase without the chargers, and what the chargers draw on each (None without a meter on
        each phase)."""
        readings = self._phase_readings()
        if readings is None:
            return None
        drawn = [0.0, 0.0, 0.0]
        for channel in channels:
            for i in self._on_phases(channel, readings):
                drawn[i] += channel.draw
        return [max(0.0, readings[i] - drawn[i]) for i in range(3)], drawn

    def _learn_phases(self, now: datetime) -> None:
        """Watch a car start on the place's three meters: one phase up by all it draws, or all three by a third.

        Only a start its charger's own meter shows, from nothing to what it gives, and by that (rule 32, GitHub #60):
        not what the car's cloud says, and not a step in the house while the car charged on. At a charger with one
        phase nothing is learned about the car (it may have three at another).
        """
        readings = self._phase_readings()
        if readings is None or self.phases == 1:
            return
        cars = self.cars()
        for vehicle in cars:
            vid = vehicle.vehicle_id
            power = self._charger_kw(vehicle)
            if power is None or self.charger_phases(vehicle) == 1:
                # No charger meter for this car (or a charger with one phase): no start can be told.
                self._probe.pop(vid, None)
                self._charging_since.pop(vid, None)
                self._probed.discard(vid)
                continue
            if power < CHARGES_KW:
                self._probe[vid] = (list(readings), now)
                self._charging_since.pop(vid, None)
                self._probed.discard(vid)
                continue
            since = self._charging_since.setdefault(vid, now)
            if vid in self._probed or elapsed(now, since) < PHASE_LOOK_FROM:
                continue
            self._probed.add(vid)
            before = self._probe.get(vid)
            if before is None or elapsed(since, before[1]) > PHASE_BEFORE or elapsed(now, since) > PHASE_LOOK_UNTIL:
                continue
            # Another car that began at the same time would be counted as this one's.
            if any(
                other is not vehicle
                and (t := self._charging_since.get(other.vehicle_id))
                and elapsed(now, t) < PHASE_LOOK_UNTIL
                for other in cars
            ):
                continue
            shape = phase_shape(before[0], readings, float(power))
            if shape is None:
                continue
            self._note_phases(vehicle, shape, now)

    def channels(self, now: datetime) -> list[Channel]:
        """Every charger at this place that charges now, or is about to: the household's cars, the guest's, and
        any other that draws (a car EV Planner took for another, or does not know). The one to be turned
        down first comes first: another's or a guest's charger last.
        """
        out: list[Channel] = []
        held: set[str] = set()
        cars = sorted(
            (
                vehicle
                for vehicle in self.cars()
                if (self._charges(vehicle) or self._started(vehicle)) and vehicle.vehicle_id not in self._paused
            ),
            key=lambda vehicle: (
                not self._started(vehicle),
                vehicle.settings.get(SET_PRIORITY) == PRIORITY_FIRST,
                -(vehicle.deadline.timestamp() if vehicle.deadline else 0),
            ),
        )
        # A car the guard stopped: its charger is still the car's, also while it winds down.
        held.update(
            vehicle.charger_id for vehicle in self.cars() if vehicle.vehicle_id in self._paused and vehicle.charger_id
        )
        for vehicle in cars:
            if vehicle.charger_id:
                held.add(vehicle.charger_id)
            raw = self.current_entity(vehicle)
            entity = self.knob(raw) if raw else None
            if entity is not None and self._easee_device(entity) is None and self.hass.states.get(entity) is None:
                entity = None
            charging = self.household.is_charging(vehicle)
            # Its charger's meter counts whether or not the car says it charges yet (a car that has just started
            # draws all the same, and its current is not the house's); the car's own reading, from its cloud,
            # only while it charges.
            measured = self._power_amps(
                self.car_kw(vehicle) if charging else self._charger_kw(vehicle), self.car_phases(vehicle)
            )
            if entity is not None:
                low, high = self.bounds(entity)
                high = max(low, min(high, float(round(self.full_amps(vehicle, raw)))))
                setting = self.setting(entity, now)
                value = high if setting is None else setting
                # With the meter, a charger gets the room there is, whatever started the car (the plan, charge now,
                # its app): the plan only starts and stops it. Without one, the joint plan's share is all there is.
                want: float | None = None
                decision = vehicle.decision
                if decision is not None and decision.reason == REASON_SOLAR:
                    want = None  # the sun sets it
                elif decision is None or decision.control != CONTROL_PAUSE:
                    want = high
                planned = self.plan_amps(vehicle, now)
                share = max(low, min(high, float(round(planned)))) if planned else None
                if want is not None and self.idle(vehicle, now):
                    want, share = low, None  # draws nothing: no room kept for it (2.5.2b38)
                draw = measured if measured is not None else value
                first = 0 if vehicle.settings.get(SET_PRIORITY) == PRIORITY_FIRST else 1
                out.append(
                    Channel(
                        entity,
                        WHO_CAR,
                        vehicle.name,
                        vehicle,
                        None,
                        draw,
                        value,
                        low,
                        high,
                        want,
                        setting is not None,
                        first,
                        share,
                    )
                )
            else:
                power = self.household.vehicle_power(vehicle)
                full = min(MAX_AMPS, amps_for(power, self.car_phases(vehicle)))
                draw = measured if measured is not None else (full if charging else 0.0)
                if draw >= 0.5:  # it can only be stopped, and is only worth stopping when it draws
                    out.append(Channel(None, WHO_CAR, vehicle.name, vehicle, None, draw, draw, draw, draw, None))
        guest = self._guest_charger(now)
        others: list[tuple[Charger, str]] = []
        if guest is not None:
            others.append((guest, WHO_GUEST))
        for charger in self.household.chargers.values():
            if (
                charger.charger_id in held
                or self.household.hold_live(charger)  # held at 0 A for a pause: what it draws is the car winding down
                or charger is guest
                or self.household.pairing.site_of(charger) is not self.site
            ):
                continue
            if (drawing := self.household.charger_power(charger)) is not None and drawing > STRAY_KW:
                others.append((charger, WHO_STRAY))
        for charger, who in others:
            raw = charger.config.get(CONF_CURRENT_ENTITY)
            entity = self.knob(str(raw)) if raw else None
            if entity is not None and self._easee_device(entity) is None and self.hass.states.get(entity) is None:
                entity = None
            measured = self._power_amps(self.household.charger_power(charger))
            full = min(MAX_AMPS, float(round(amps_for(charger.power, self.phases))))
            if entity is None:
                draw = measured if measured is not None else (full if who == WHO_GUEST else 0.0)
                if draw >= 0.5:
                    out.append(Channel(None, who, charger.name, None, charger, draw, draw, draw, draw, None))
                continue
            low, high = self.bounds(entity)
            high = max(low, min(high, full))
            setting = self.setting(entity, now)
            value = high if setting is None else setting
            draw = measured if measured is not None else value
            out.append(
                Channel(entity, who, charger.name, None, charger, draw, value, low, high, high, setting is not None)
            )
        # A cut that has not settled yet: the charger is counted at what it drew, as the meter is.
        for channel in out:
            cut = self._cut_draw.get(channel.entity) if channel.entity else None
            if cut is not None and elapsed(now, cut[1]) < GUARD_SETTLE:
                channel.draw = cut[0]
        return out

    def cars_amps(self) -> float:
        """What the chargers that charge now draw per phase: measured where they can be, else as they are set."""
        return sum(channel.draw for channel in self.channels(self._now()))

    def _amps(self, entity: str) -> float | None:
        """A meter's reading in amps: None when it has none, or has not reported for a while."""
        state = self.hass.states.get(entity)
        value = to_float(state.state) if state is not None else None
        if state is None or value is None:
            return None
        if elapsed(dt_util.utcnow(), state.last_reported) > METER_STALE:
            return None
        return value / 1000 if state.attributes.get("unit_of_measurement") == "mA" else value

    def house_now(self, channels: list[Channel] | None = None) -> float | None:
        """The house's current on its busiest phase, without the chargers (None without a meter)."""
        reading = self._meter_reading()
        if reading is None:
            return None
        if channels is None:
            channels = self.channels(self._now())
        if (per := self._house_phases(channels)) is not None:
            return max(per[0])
        return max(0.0, reading - sum(channel.draw for channel in channels))

    @staticmethod
    def _channel_key(channel: Channel) -> str:
        if channel.charger is not None:
            return channel.charger.charger_id
        if channel.vehicle is not None:
            return channel.vehicle.charger_id or channel.vehicle.vehicle_id
        return channel.entity or channel.name

    def _fading_now(self, channels: list[Channel], now: datetime) -> bool:
        """A charger draws less than a moment ago, and the meter may not show it yet."""
        seen: dict[str, float] = {}
        for channel in channels:
            key = self._channel_key(channel)
            seen[key] = seen.get(key, 0.0) + channel.draw
        for key, amps in self._drawn.items():
            if seen.get(key, 0.0) < amps - FADE_MIN:
                before = self._fading.get(key)
                if before is None or before[0] < amps:
                    self._fading[key] = (amps, now)
        self._drawn = {key: amps for key, amps in seen.items() if amps >= 0.5}
        for key, (amps, since) in list(self._fading.items()):
            left = amps - seen.get(key, 0.0)
            if left < FADE_MIN or elapsed(now, since) >= FADE_SETTLE or self._meter_reported_since(since + FADE_GRACE):
                del self._fading[key]
        return bool(self._fading)

    def _meter_reported_since(self, moment: datetime) -> bool:
        """Every phase of the meter has reported at or after ``moment``."""
        states = [self.hass.states.get(entity) for entity in self.meters]
        return bool(states) and all(state is not None and state.last_reported >= moment for state in states)

    def note_house(self, now: datetime, channels: list[Channel] | None = None) -> float | None:
        """Keep the house's current now for the window the raises look back over."""
        if channels is None:
            channels = self.channels(now)
        house = self.house_now(channels)
        if house is None:
            return None
        if self._fading_now(channels, now):
            return house  # the meter may still show a charger that has just gone down: not a peak of the house
        minute = now.replace(second=0, microsecond=0)
        self._house_peaks[minute] = max(house, self._house_peaks.get(minute, 0.0))
        cutoff = minute - max(PEAKS_KEPT, self.headroom_window)
        for old in [moment for moment in self._house_peaks if moment < cutoff]:
            del self._house_peaks[old]
        return house

    def house_peak(self, now: datetime) -> float | None:
        """The most the house has drawn on its busiest phase in the window, now included."""
        return self.house_peak_within(now, self.headroom_window)

    def house_peak_within(
        self, now: datetime, window: timedelta, channels: list[Channel] | None = None
    ) -> float | None:
        """The most the house has drawn in the last ``window``."""
        house = self.note_house(now, channels)
        if house is None:
            return None
        cutoff = now - window
        return max([house, *(amps for moment, amps in self._house_peaks.items() if moment >= cutoff)])

    def room_for_cars(self, now: datetime) -> float | None:
        """Amps per phase the cars may have in all: the limit less what the house has needed of late."""
        peak = self.house_peak(now)
        if peak is None:
            return None
        held = self._held_amps if self._held_until is not None else 0.0
        return self.limit - peak - held - self.margin

    def sample(self, now: datetime) -> bool:
        """A minute of the house; at the end of each hour, the hour goes into the forecast. True when saved."""
        if not self.active:
            return False
        hour = now.replace(minute=0, second=0, microsecond=0)
        saved = False
        if self._hour is not None and hour != self._hour and self._readings:
            slots = self.household.price_slots(self._hour, self.site.site_id if self.site else None)
            cheap = any(start == self._hour for start in cheap_hours(slots))
            temperature = sum(self._temps) / len(self._temps) if self._temps else None
            self.forecast.add(self._hour.hour, cheap, sum(self._readings) / len(self._readings), temperature)
            self._readings = []
            self._temps = []
            saved = True
        self._hour = hour
        if (amps := self.note_house(now)) is not None:
            self._readings.append(amps)
            if (temperature := self.temperature_now()) is not None:
                self._temps.append(temperature)
        return saved

    def house_at(self, slot: PriceSlot, cheap: set[datetime], fallback: float | None = None) -> float:
        return self.forecast.predict(
            slot.start.hour,
            slot.start in cheap,
            self.reserve if fallback is None else fallback,
            self.temperature_at(slot.start),
        )

    def house_fallback(self, now: datetime) -> float:
        """What the house is planned with in an hour the forecast does not know yet.

        The reserve, the first days. With the guard and a meter, what the house has drawn of late
        instead, when that is less: the guard turns the cars down if the house takes more after all.
        """
        if self.guard and (peak := self.house_peak(now)) is not None:
            return min(self.reserve, max(1.0, peak))
        return self.reserve

    # ------------------------------------------------------------------
    # The weather

    @property
    def weather_entity(self) -> str | None:
        value = self.config.get(CONF_WEATHER_ENTITY)
        return str(value) if value else None

    @staticmethod
    def _celsius(value: Any, unit: Any) -> float | None:
        number = to_float(value)
        if number is None:
            return None
        return (number - 32) * 5 / 9 if unit in ("°F", "F") else number

    def temperature_now(self) -> float | None:
        """Outside now, from the weather entity (°C)."""
        if not self.weather_entity or (state := self.hass.states.get(self.weather_entity)) is None:
            return None
        return self._celsius(state.attributes.get("temperature"), state.attributes.get("temperature_unit"))

    def temperature_at(self, moment: datetime) -> float | None:
        """The temperature expected in the hour from ``moment``: the forecast, else now for the hour ahead."""
        if not self.weather_entity:
            return None
        hour = dt_util.as_utc(moment).replace(minute=0, second=0, microsecond=0)
        if (value := self._weather.get(hour)) is not None:
            return value
        if abs(elapsed(moment, self._now())) < timedelta(hours=1):
            return self.temperature_now()
        return None

    async def async_refresh_weather(self, now: datetime, force: bool = False) -> bool:
        """Fetch the hourly forecast; True when it moved enough to plan again."""
        entity = self.weather_entity
        if not self.active or not entity:
            return False
        if not force and self._weather_at is not None and elapsed(now, self._weather_at) < WEATHER_EVERY:
            return False
        self._weather_at = now
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": entity, "type": "hourly"},
                blocking=True,
                return_response=True,
            )
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.debug("No weather forecast from %s: %s", entity, err)
            return False
        state = self.hass.states.get(entity)
        unit = state.attributes.get("temperature_unit") if state else None
        forecast = (response or {}).get(entity) if isinstance(response, dict) else None
        items = forecast.get("forecast") if isinstance(forecast, dict) else None
        hours: dict[datetime, float] = {}
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            when = dt_util.parse_datetime(str(item.get("datetime") or ""))
            value = self._celsius(item.get("temperature"), unit)
            if when is not None and value is not None:
                hours[dt_util.as_utc(when).replace(minute=0, second=0, microsecond=0)] = value
        if not hours:
            return False
        before, self._weather = self._weather, hours
        moved = [abs(value - before[hour]) for hour, value in hours.items() if hour in before]
        return not before or (bool(moved) and max(moved) >= WEATHER_REPLAN)

    # ------------------------------------------------------------------
    # The plan

    def shared_car(self, vehicle: Vehicle, now: datetime) -> SharedCar | None:
        soc = vehicle.current_soc
        if vehicle.connected is not True or vehicle.at_home is False or soc is None or vehicle.plan is None:
            return None
        if self.idle(vehicle, now):
            return None  # draws nothing though told to charge: its share goes to the others (2.5.2b38)
        power = self.household.vehicle_power(vehicle)
        speed = vehicle.charge_speed(power)[0]
        curve = vehicle.speeds(power)

        # Steered by the week plan: the energy itself, not rounded up to whole quarters at the car's full power. The
        # rounding (up to a quarter at 11 kW, 2.75 kWh) was more than the week's hours for the car hold, and the joint
        # plan put it at 6 A in an hour the week gave the other car; as the car charged, the rounding fell away and the
        # hour went back: a stop, a start and a current each time (2.5.2bNN; a charger that counts its commands).
        exact = self.household.insight.steers(vehicle)

        def grid_kwh(level: float) -> float:
            """Energy from the wall to ``level`` (0 when the car is there already)."""
            if level <= soc:
                return 0.0
            try:
                need = charge_need(soc, level, vehicle.capacity, power, speed=speed, curve=curve)
            except PlanError:
                return 0.0
            if exact and need.speed_pct_per_hour > 0:
                return min(need.grid_kwh, (level - soc) / need.speed_pct_per_hour * power)
            return need.grid_kwh

        want = grid_kwh(vehicle.target)
        if want <= 0:
            return None
        must_soc = to_float(vehicle.settings.get(SET_MUST_SOC)) or 0.0
        must = want if must_soc <= 0 else grid_kwh(min(must_soc, vehicle.target))
        if must_soc <= 0 and vehicle.trip_cap is not None:
            # A departure at the cheapest prices only: nothing of it must come at any price.
            must = 0.0
        deadline = vehicle.deadline
        # Steered, the week plan's hours run to the ready-by time and are the plan: the joint plan does not aim an hour
        # before it, or the week's last hours went to an hour the week did not give the car (an extra start and stop,
        # often at the evening's prices; 2.5.2bNN).
        if deadline is not None and not exact and elapsed(deadline - BUFFER, now) > timedelta(0):
            deadline -= BUFFER
        # One period (GitHub #33; 2.5.1b2): the car's own period is its hours in the joint plan, as far as the limit
        # allows. The joint plan took the cheapest quarters before the ready-by time and cut the car's one period in
        # two (a user, 30/11: 02.45-03.00 and 03.15-05.00 with "Én periode" on).
        # "Lad færdig i ét stræk" that made the car's own plan one period is one period here too, laid in one stretch
        # (rule 25, 2.5.2b27). The car's own periods, not the joint plan's share laid over them.
        laid_over = vehicle.plan
        if laid_over is not self._laid.get(vehicle.vehicle_id):
            self._own_segments[vehicle.vehicle_id] = list(laid_over.segments)
        own_segments = self._own_segments.get(vehicle.vehicle_id, laid_over.segments)
        one_go = len(own_segments) == 1 and (vehicle.plan_continuous or bool(vehicle.settings.get(SET_JOIN_ENABLED)))
        own = own_segments[0] if one_go else None
        if own is not None and deadline is not None and own["end"] > deadline:
            deadline = own["end"]
        # The car's own rules, for the joint plan: its price ceiling (as its own plan worked it out),
        # its earliest start and published prices only. They hold as far as the target allows.
        ceiling = laid_over.ceiling
        begin = window_start(now, vehicle.earliest_start, vehicle.deadline)
        known_only = bool(vehicle.settings.get(SET_KNOWN_PRICES))
        # When Insight's week plan steers: its hours for the car, as far as the limit allows (2.5.0b92). Without it
        # there are none, and the joint plan is as before (PLANREGLER.md, rule 0).
        week_off = [(span["start"], span["end"]) for span in self.household.insight.not_for(vehicle, now, deadline)]

        def avoid(slot: PriceSlot) -> bool:
            return (
                (ceiling is not None and slot.price > ceiling + 1e-9)
                or slot.end <= begin
                or (known_only and slot.forecast)
                or any(slot.start < end and start < slot.end for start, end in week_off)
                or (own is not None and not (slot.start < own["end"] and own["start"] < slot.end))
            )

        never: Callable[[PriceSlot], bool] | None = None
        if (cap := vehicle.trip_cap) is not None:
            top = cap

            def never(slot: PriceSlot) -> bool:
                return slot.price > top + 1e-9

        # Charging now in its plan: it keeps what the last joint plan gave it of this period, and is not stopped to
        # move what is left to a later slot (GitHub #55, #56).
        running: tuple[tuple[datetime, datetime, float], ...] = ()
        if vehicle.decision.control == CONTROL_CHARGE and vehicle.plan is not None and self.plan is not None:
            until = next((seg["end"] for seg in vehicle.plan.segments if seg["start"] <= now < seg["end"]), None)
            mine = [
                (start, end, amps)
                for start, end, amps in self.plan.amps.get(vehicle.vehicle_id, [])
                if start <= now < end and amps > 0
            ]
            # Steered, the car's own plan is the week's hours: a slot the joint plan gave it besides them, right before
            # more of its time (its own or the joint plan's next slot), is its slot too while it charges in it, or it
            # was stopped there and started again in the next hour (2.5.2bNN). Not a slot apart from the rest: that
            # is given again as before (the cheapest).
            ahead = [seg["start"] for seg in vehicle.plan.segments] + [
                start for start, _end, amps in self.plan.amps.get(vehicle.vehicle_id, []) if amps > 0
            ]
            continues = exact and any(
                end in ahead or any(seg["start"] <= end < seg["end"] for seg in vehicle.plan.segments)
                for _start, end, _amps in mine
            )
            if until is not None or continues:
                # The slot it charges in now: from there on the joint plan shares as before.
                running = tuple(mine)
        # The phases the car charges on, not the place's (2.5.2b26): a plug-in hybrid's 16 A on one phase are a third
        # of the kWh they are on three, so the joint plan gave it too little time.
        phases = self.car_phases(vehicle)
        max_amps = self.full_amps(vehicle) if self.current_entity(vehicle) else min(MAX_AMPS, amps_for(power, phases))
        # Steered, with the guard and a meter that has gone silent: the guard holds the charger at its least current
        # until the meter is back (_async_blind), so the joint plan counts the car at that, and its hours are long
        # enough. The week's exact need has no hour's slack: a meter gone the night before a long trip left the car
        # short (2.5.2bNN). Without Insight nothing changes (rule 0).
        if exact and (raw := self.current_entity(vehicle)) and self.meter_gone(now):
            max_amps = min(max_amps, self.bounds(self.knob(raw))[0])
        # In one stretch and charging now: with a little left it finishes before the other car takes the room (rule
        # 29; 2.5.2b28), as far as no car ends shorter for it. How little is the joint plan's to say (this slot and a
        # short while). A split plan stops for a cheaper hour, as chosen.
        # What the car says counts only once its own period has begun (2.5.2b36, EVP-V9YY): a charger that started
        # it on plug-in, hours before its period, does not make it "charging now" (PLANREGLER regel 29).
        begun = (own is not None and own["start"] <= now) or any(
            seg["start"] <= now < seg["end"] for seg in laid_over.segments
        )  # its own period has begun, or it is in the slot the joint plan gave it
        finishing = one_go and (vehicle.decision.control == CONTROL_CHARGE or (vehicle.charging is True and begun))
        return SharedCar(
            vehicle.vehicle_id,
            must_kwh=must,
            want_kwh=max(must, want),
            # A car whose current is set gets its full current (not what it was last measured at, which
            # may be what the guard turned it down to); one that is only switched takes what it takes.
            max_amps=max_amps,
            deadline=deadline,
            priority=0 if vehicle.settings.get(SET_PRIORITY) == PRIORITY_FIRST else 1,
            phases=phases,
            adjustable=self.current_entity(vehicle) is not None,
            avoid=avoid,
            never=never,
            running=running,
            one_go=one_go,
            finishing=finishing,
            steady=exact,
            week=self.household.insight.week_grid(vehicle) if exact else None,
            whole=not self.guard,
        )

    def replan(self, now: datetime) -> None:
        """Plan the plugged-in cars together, and give each its share as its plan."""
        if not self.active:
            self.plan = None
            return
        self._forget_idle()
        cars = [car for vehicle in self.cars() if (car := self.shared_car(vehicle, now))]
        if not cars:
            self.plan = None
            return
        deadlines = [car.deadline for car in cars if car.deadline is not None]
        horizon = max(deadlines) if len(deadlines) == len(cars) else now + timedelta(hours=24)
        slots = [
            slot
            for slot in self.household.price_slots(now, self.site.site_id if self.site else None)
            if slot.start < horizon
        ]
        cheap = cheap_hours(slots)
        # With the guard, the cars never get its margin: the plan leaves it out, so it is long enough. The plan
        # leaves at least 2 A whatever the margin: the house is a forecast, and a plan with no slack ends short.
        limit = self.limit - (max(self.margin, PLAN_MARGIN) if self.guard else 0.0)
        fallback = self.house_fallback(now)
        self.plan = plan_supply(
            slots, cars, now, limit=limit, house=lambda slot: self.house_at(slot, cheap, fallback), share=self.share
        )
        for car in cars:
            vehicle = self.household.vehicles[car.vehicle_id]
            if vehicle.plan is None:
                continue
            shares = self.plan.amps.get(car.vehicle_id, [])
            energy = sum(
                kw(amps, car.phases) * elapsed(end, max(start, now)).total_seconds() / 3600
                for start, end, amps in shares
            )
            cost = sum(
                kw(amps, car.phases)
                * elapsed(end, max(start, now)).total_seconds()
                / 3600
                * (price_at(slots, start) or 0.0)
                for start, end, amps in shares
            )
            # Short only when what is missing is worth saying: a percent of the battery, at least half a kWh
            # (not the rounding between the plan's slots and the car's own estimate).
            missing = self.plan.short_kwh.get(car.vehicle_id, 0.0)
            # The joint plan aims an hour before the ready-by time (BUFFER): what it leaves for that hour
            # still comes in time, at the car's full current, and is not "short".
            real = vehicle.deadline
            if real is not None and car.deadline is not None and real > car.deadline:
                missing -= kw(car.max_amps, car.phases) * elapsed(real, car.deadline).total_seconds() / 3600
            short = missing > max(0.5, vehicle.capacity / 100)
            # The joint plan reaches the target also where the car's own plan stopped at its price ceiling.
            held_back = vehicle.plan.limited or vehicle.plan.min_only
            end_soc = vehicle.target if held_back else vehicle.plan.end_soc
            if short:
                end_soc = min(end_soc, vehicle.target - missing / max(1.0, vehicle.capacity) * 100)
            vehicle.plan = replace(
                vehicle.plan,
                segments=self.plan.segments(car.vehicle_id),
                energy=round(energy, 3),
                cost=round(cost, 2),
                minutes=round(sum(elapsed(end, max(start, now)).total_seconds() for start, end, _amps in shares) / 60),
                short=short,
                end_soc=end_soc,
                limited=False,
                min_only=False,
            )
            self._laid[car.vehicle_id] = vehicle.plan

    # ------------------------------------------------------------------
    # The current

    def meter_gone(self, now: datetime) -> bool:
        """The guard's meter has been silent for METER_STALE or more, now or within METER_GONE_HOLD: the guard holds
        the chargers at their least current while it has no reading. Not a meter that is only starting up."""
        if not self.guard or not self.meters:
            return False
        if self._meter_reading() is None:
            states = [self.hass.states.get(entity) for entity in self.meters]
            # A meter with no state yet (Home Assistant starting) is not counted: the plan is as before.
            if all(state is not None and elapsed(now, state.last_reported) > METER_STALE for state in states):
                self._gone_at = now
        return self._gone_at is not None and elapsed(now, self._gone_at) < METER_GONE_HOLD

    def _meter_reading(self) -> float | None:
        """The busiest phase as the meter shows it, the cars included (None without a reading)."""
        readings = [value for entity in self.meters if (value := self._amps(entity)) is not None]
        return max(readings) if readings else None

    # ------------------------------------------------------------------
    # The heat pump

    @property
    def heat_pump_power(self) -> str | None:
        value = self.config.get(CONF_HEAT_PUMP_POWER)
        return str(value) if value else None

    @property
    def heat_pump_block(self) -> str | None:
        value = self.config.get(CONF_HEAT_PUMP_BLOCK)
        return str(value) if value else None

    def heat_pump_kw(self) -> float | None:
        from .household import power_value

        if not self.heat_pump_power:
            return None
        return power_value(self.hass.states.get(self.heat_pump_power))

    def _holds_tonight(self, now: datetime) -> int:
        """Times the heat pump was held back since noon."""
        noon = dt_util.as_local(now).replace(hour=12, minute=0, second=0, microsecond=0)
        if dt_util.as_local(now) < noon:
            noon -= timedelta(days=1)
        self._holds = [at for at in self._holds if at >= noon]
        return len(self._holds)

    async def _async_hold_heat_pump(self, now: datetime) -> float:
        """Hold the heat pump back, when allowed; the amps that frees (0 when it was not held)."""
        entity = self.heat_pump_block
        if not entity or self._held_until is not None or self._holds_tonight(now) >= HOLDS_PER_NIGHT:
            return 0.0
        power = self.heat_pump_kw()
        if power is not None and power < 0.2:
            return 0.0  # it is not running: nothing to free
        if await self.household._async_switch(entity, True) is not None:
            return 0.0
        amps = amps_for(power, self.phases) if power is not None else HEAT_PUMP_AMPS
        self._held_until = now + HOLD_HEAT_PUMP
        self._held_amps = amps
        self._holds.append(now)
        self.guard_events += 1
        self.household.async_save()
        self.household.events.add(now, "heat_pump_held", entity=entity, kw=power, amps=amps, until=self._held_until)
        return amps

    async def async_release_heat_pump(self, now: datetime, force: bool = False) -> None:
        """Let the heat pump run again after its time, or at once with ``force``."""
        if self._held_until is None or (not force and now < self._held_until):
            return
        self._held_until = None
        self._held_amps = 0.0
        self.household.async_save()
        self.household.events.add(now, "heat_pump_released", forced=force)
        if self.heat_pump_block:
            await self.household._async_switch(self.heat_pump_block, False)

    def heat_pump_state(self, now: datetime) -> dict[str, Any] | None:
        if not self.heat_pump_power and not self.heat_pump_block:
            return None
        power = self.heat_pump_kw()
        return {
            "kw": None if power is None else round(power, 2),
            "held": self._held_until is not None,
            "held_until": self._held_until.isoformat() if self._held_until else None,
            "holds_tonight": self._holds_tonight(now),
        }

    def holds_off(self, vehicle: Vehicle, now: datetime) -> bool:
        """The guard stopped this car, or there is no room on the supply to start it: it waits for room."""
        until = self._paused.get(vehicle.vehicle_id)
        if until is not None:
            free = self.free_to_start(vehicle, now)
            if not self.guard or (now >= until and (free is None or free >= self.start_need(vehicle))):
                del self._paused[vehicle.vehicle_id]
                self._stop_need.pop(vehicle.vehicle_id, None)
                return False
            return True
        waits = self.no_room_to_start(vehicle, now)
        if waits != (vehicle.vehicle_id in self._waiting):
            if waits:
                self._waiting.add(vehicle.vehicle_id)
            else:
                self._waiting.discard(vehicle.vehicle_id)
            self.household.events.add(now, "start_waits", vehicle=vehicle.name, waits=waits)
        return waits

    def _wake_waiting(self, now: datetime) -> None:
        """A car that waits for room is looked at again as soon as the meter shows the room: the household then
        decides again, and starts it."""
        if not (self._waiting or self._paused or self._guest_waiting) or (
            self._woken_at is not None and elapsed(now, self._woken_at) < WAKE_EVERY
        ):
            return
        guest = self.household.guest.charger
        if (
            self._guest_waiting
            and guest is not None
            and (free := self.free_now(now, without=guest)) is not None
            and free >= MIN_AMPS
        ):
            self._woken_at = now
            self.household.schedule_recalculate()
            return
        for vehicle in self.cars():
            if vehicle.decision is None or vehicle.decision.reason != REASON_NO_ROOM:
                continue
            until = self._paused.get(vehicle.vehicle_id)
            if until is not None:
                free = self.free_to_start(vehicle, now)
                ready = now >= until and (free is None or free >= self.start_need(vehicle))
            else:
                ready = vehicle.vehicle_id in self._waiting and not self.no_room_to_start(vehicle, now)
            if ready:
                self._woken_at = now
                self.household.schedule_recalculate()
                return

    def guest_waits(self, charger: Charger, now: datetime) -> bool:
        """The guest is about to be started, and the meter does not show the least a charger gives (6 A) free now:
        it waits, as a car of the household does, and starts when the meter shows the room."""
        if not self.guard or self.household.pairing.site_of(charger) is not self.site:
            return False
        free = self.free_now(now, without=charger)
        # A charger that has just gone down, not shown by the meter yet: the start waits for its next reading.
        waits = (free is not None and free < MIN_AMPS) or self._fading_now(self.channels(now), now)
        if waits != self._guest_waiting:
            self._guest_waiting = waits
            self.household.events.add(now, "start_waits", vehicle="guest", waits=waits)
        return waits

    def free_now(self, now: datetime, without: Charger | None = None) -> float | None:
        """What the meter shows free for one more car now: the limit, less the house now, less the chargers that
        charge (but ``without``, the one to start), less the margin (None without a reading)."""
        channels = [channel for channel in self.channels(now) if without is None or channel.charger is not without]
        house = self.note_house(now, channels)
        if house is None:
            return None
        held = self._held_amps if self._held_until is not None else 0.0
        if (per := self._house_phases(channels)) is not None:
            loads, drawn = per
            return min(self.limit - loads[i] - held - self.margin - drawn[i] for i in range(3))
        return self.limit - house - held - self.margin - sum(channel.draw for channel in channels)

    def free_for(self, vehicle: Vehicle, now: datetime) -> float | None:
        """What the meters show free on the phases this car charges on: its one phase when the meters have shown
        which, else the least free of all."""
        phase = self.car_phase(vehicle) if self.car_phases(vehicle) == 1 else None
        if phase is None:
            return self.free_now(now)
        channels = [channel for channel in self.channels(now) if channel.vehicle is not vehicle]
        if self.note_house(now, channels) is None or (per := self._house_phases(channels)) is None:
            return self.free_now(now)
        loads, drawn = per
        held = self._held_amps if self._held_until is not None else 0.0
        return self.limit - loads[phase] - held - self.margin - drawn[phase]

    def free_to_start(self, vehicle: Vehicle, now: datetime) -> float | None:
        """What the meters show free for this car (``free_for``), less what the cars decided before it to start this
        minute take: the least of one whose current is set, all of one that is only switched (the review of 2.5.2b40:
        a car only switched started into the room a car with a current had been given a moment before)."""
        free = self.free_for(vehicle, now)
        if free is None:
            return None
        channels = [channel for channel in self.channels(now) if channel.vehicle is not vehicle]
        return free - sum(channel.low for channel in self._coming(vehicle, channels, now))

    def no_room_to_start(self, vehicle: Vehicle, now: datetime) -> bool:
        """A car about to start for which the meter does not show room: the least a charger gives (6 A) for a car
        whose current is set, with the others at their share; all it draws for one that is only switched (and not
        while the guard has just stopped another car). It is not started yet."""
        if not self.guard or self._charges(vehicle) or self._started(vehicle):
            return False
        if self._fading_now(self.channels(now), now):
            return True  # a charger has just gone down and the meter does not show it yet: its next reading does
        if self.current_entity(vehicle) is None:
            # A car that is only switched on starts at all it draws (2.5.2b28): not while the guard has just stopped
            # another car for the house, and only when the meters show room for all of it. Before, it could start
            # into the peak the other car was stopped for, and the fuse was over until the guard stopped it too.
            if any(vid != vehicle.vehicle_id and now < until for vid, until in self._paused.items()):
                return True
            free = self.free_to_start(vehicle, now)
            return free is not None and free < self.start_need(vehicle)
        found = self._start_shares(vehicle, now)
        return found is not None and found[1][-1] <= 0

    def room_to_start(self, vehicle: Vehicle, now: datetime) -> float | None:
        """What the car would start at, with the room shared evenly with the chargers that charge now."""
        found = self._start_shares(vehicle, now)
        return None if found is None else found[1][-1]

    def _start_shares(self, vehicle: Vehicle, now: datetime) -> tuple[list[Channel], list[float]] | None:
        """The chargers that charge now and the car about to start (last), with the share of each when it does."""
        if (raw := self.current_entity(vehicle)) is None:
            return None
        entity = self.knob(raw)
        channels = [channel for channel in self.channels(now) if channel.vehicle is not vehicle]
        # A start goes by the house now: the guard turns it down if the house then needs more.
        peak = self.note_house(now, channels)
        if peak is not None and self.household.insight.steers(vehicle):
            # Steered, two cars start in the same minute at the week's hour: one just started draws nothing on the
            # meter yet, so its current is not taken off the reading as the house's; the house is the reading less the
            # chargers that draw (29/12: the second car started at 14 A beside the first's 10 A, 26 A on 25 A).
            # Without Insight nothing changes (rule 0).
            drawing = [c for c in channels if c.vehicle is None or self._charges(c.vehicle)]
            if len(drawing) < len(channels) and (house := self.house_now(drawing)) is not None:
                peak = max(peak, house)
        if peak is None:
            return None
        held = self._held_amps if self._held_until is not None else 0.0
        low, high = self.bounds(entity)
        high = max(low, min(high, float(round(self.full_amps(vehicle, raw)))))
        tier = 0 if vehicle.settings.get(SET_PRIORITY) == PRIORITY_FIRST else 1
        new = Channel(entity, WHO_CAR, vehicle.name, vehicle, None, 0.0, high, low, high, high, True, tier)
        # The others that start in the same minute count as well (2.5.2b39, the twin of a tester's household: two cars
        # at midnight, the first was started at 16 A and turned down to 10 A a moment later, when the second started).
        coming = self._coming(vehicle, channels, now)
        order = [*reversed(channels), *coming, new]  # the one to keep its current longest first, the new car last
        # A car about to start wants its full current, whatever its charger is set to now (a pause at 0 A).
        wants = [
            (channel.low, max(channel.low, channel.high if channel in coming else channel.value)) for channel in order
        ]
        shares = share_room(wants, self.limit - peak - held - self.margin, [channel.tier for channel in order])
        return order, shares

    def _coming(self, vehicle: Vehicle, channels: list[Channel], now: datetime) -> list[Channel]:
        """The other cars here that start now as well: plugged in, not charging yet, and told to charge now (by the
        joint plan or their own decision). Not one that drew nothing when told before (idle), nor one the guard
        stopped. Their current is not set here (it is set as each of them starts), only their room is kept."""
        out: list[Channel] = []
        known = {channel.vehicle.vehicle_id for channel in channels if channel.vehicle is not None}
        for other in self.cars():
            if other is vehicle or other.vehicle_id in known or other.vehicle_id in self._paused:
                continue
            if other.connected is not True or self._charges(other) or self.idle(other, now):
                continue
            # This minute's decision, made for every car before any is carried out (household.coming).
            decision = getattr(self.household, "coming", {}).get(other.vehicle_id, other.decision)
            if decision.control != CONTROL_CHARGE:
                continue
            raw = self.current_entity(other)
            tier = 0 if other.settings.get(SET_PRIORITY) == PRIORITY_FIRST else 1
            if raw is None:
                if other.vehicle_id in getattr(self.household, "told_before", set()):
                    continue  # told before this minute and draws nothing yet: not one that starts now (as before)
                # Only switched: it starts at all it draws, so all of it is kept (the review of 2.5.2b40).
                need = self.start_need(other)
                out.append(Channel(None, WHO_CAR, other.name, other, None, 0.0, need, need, need, need, True, tier))
                continue
            knob: str | None = self.knob(raw)
            if knob is not None and self._easee_device(knob) is None and self.hass.states.get(knob) is None:
                knob = None  # its room is kept, but nothing is sent to a current that is not there (the review)
            full = float(round(self.full_amps(other, raw)))
            low, high = self.bounds(knob) if knob is not None else (6.0, full)
            high = max(low, min(high, full))
            setting = self.setting(knob, now) if knob is not None else None
            value = high if setting is None else setting
            out.append(Channel(knob, WHO_CAR, other.name, other, None, 0.0, value, low, high, high, True, tier))
        return out

    async def async_before_start(self, vehicle: Vehicle, now: datetime) -> None:
        """Set the car's current to its share of the room before it is started (with the guard); the chargers
        that charge already go down to theirs first, so the room is shared evenly."""
        if not self.active or not self.guard or self.current_entity(vehicle) is None:
            return
        if self._charges(vehicle):
            return  # it charges already: the guard and the raises have it
        if self.idle(vehicle, now):
            # Asked again while it draws nothing (2.5.2b38): the others keep their room; it starts at its least.
            raw = self.current_entity(vehicle)
            entity = self.knob(raw) if raw else None
            if entity is not None and (self._easee_device(entity) is not None or self.hass.states.get(entity)):
                low, _high = self.bounds(entity)
                value = self.setting(entity, now)
                if value is None or value > low + 0.5:
                    await self._async_set(entity, low, now, "idle", vehicle.name, WHO_CAR)
            return
        await self._async_unclamp(now, force=True)
        found = self._start_shares(vehicle, now)
        if found is None:
            return
        order, shares = found
        new = order[-1]
        assert new.entity is not None
        if self._easee_device(new.entity) is None and self.hass.states.get(new.entity) is None:
            return
        for channel, share in zip(order[:-1], shares[:-1], strict=True):
            if channel.entity is not None and 0 < share < channel.value - 0.5:
                await self._async_set(channel.entity, share, now, "share", channel.name, channel.who)
        target = max(new.low, shares[-1])
        value = self.setting(new.entity, now)
        if value is not None and abs(value - target) < 0.5:
            return
        await self._async_set(new.entity, target, now, "start", vehicle.name, WHO_CAR)

    async def async_before_guest_start(self, charger: Charger, now: datetime) -> None:
        """Set the guest's charger to what there is room for before it is switched on (with the guard)."""
        raw = charger.config.get(CONF_CURRENT_ENTITY)
        if not self.active or not self.guard or not raw:
            return
        entity = self.knob(str(raw))
        if self._easee_device(entity) is None and self.hass.states.get(entity) is None:
            return
        channels = self.channels(now)
        peak = self.note_house(now, channels)  # by the house now, as a car of the household
        if peak is None:
            return
        held = self._held_amps if self._held_until is not None else 0.0
        others = sum(channel.draw for channel in channels if channel.charger is not charger)
        low, high = self.bounds(entity)
        high = max(low, min(high, float(round(amps_for(charger.power, self.phases)))))
        target = max(low, min(high, float(int(self.limit - peak - held - self.margin - others))))
        value = self.setting(entity, now)
        if value is None or abs(value - target) >= 0.5:
            await self._async_set(entity, target, now, "start", charger.name, WHO_GUEST)

    def _raise_every(self, entity: str) -> timedelta:
        """How often the current behind ``entity`` may be raised."""
        entry = er.async_get(self.hass).async_get(entity)
        return CURRENT_EVERY_BY.get(entry.platform, CURRENT_EVERY) if entry is not None else CURRENT_EVERY

    def _easee_device(self, entity: str) -> str | None:
        """The Easee charger behind ``entity``, when it belongs to the Easee integration."""
        entry = er.async_get(self.hass).async_get(entity)
        if entry is None or entry.platform != "easee":
            return None
        return entry.device_id

    def knob(self, entity: str) -> str:
        """What turns the current set up as ``entity``.

        A Zaptec charger's own "Charger max current" is a setting kept in the charger; Zaptec asks that the
        current is turned on its installation ("Available current"). When the charger is the only one of
        its installation, that is turned instead.
        """
        cached = self._knobs.get(entity)
        if cached is not None and elapsed(dt_util.utcnow(), cached[1]) < KNOB_KEPT:
            return cached[0]
        knob = self._find_knob(entity)
        self._knobs[entity] = (knob, dt_util.utcnow())
        return knob

    def _find_knob(self, entity: str) -> str:
        registry = er.async_get(self.hass)
        entry = registry.async_get(entity)
        if (
            entry is None
            or entry.platform != "zaptec"
            or not str(entry.unique_id).endswith("_charger_max_current")
            or entry.device_id is None
        ):
            return entity
        devices = dr.async_get(self.hass)
        device = devices.async_get(entry.device_id)
        installation = getattr(device, "via_device_id", None)
        if installation is None:
            return entity
        items: Any = devices.devices
        entries = list(items.values()) if hasattr(items, "values") else list(items)
        if sum(1 for other in entries if getattr(other, "via_device_id", None) == installation) != 1:
            return entity  # its installation has more chargers: it is turned on its own
        for item in er.async_entries_for_device(registry, installation):
            if (
                item.domain == "number"
                and item.platform == "zaptec"
                and str(item.unique_id).endswith("_available_current")
                and item.disabled_by is None
                and self.hass.states.get(item.entity_id) is not None
            ):
                return item.entity_id
        return entity

    def bounds(self, entity: str) -> tuple[float, float]:
        """The least and the most a car's current is set to.

        Never under 6 A, whatever the number allows (a Zaptec Go 2 goes down to 0): below that a car
        does not charge at all, so the guard pauses it instead.
        """
        state = self.hass.states.get(entity)
        low = to_float(state.attributes.get("min")) if state is not None else None
        high = to_float(state.attributes.get("max")) if state is not None else None
        return max(MIN_AMPS, low or 0.0), (MAX_AMPS if high is None else max(MIN_AMPS, high))

    def setting(self, entity: str, now: datetime) -> float | None:
        """What the current behind ``entity`` is set to: what EV Planner set, while the charger catches up.

        A charger's cloud shows the value it had for a while after a change. One that shows another value
        for longer, and steadily, was set by someone else: that is what it is from then on.
        """
        shown = to_float(self.household.state_of(entity))
        mine = self._sent.get(entity)
        if mine is None:
            return shown
        value, at = mine
        if shown is None or abs(shown - value) < 0.5 or elapsed(now, at) < ECHO:
            return value
        state = self.hass.states.get(entity)
        if state is not None and elapsed(now, state.last_changed) < ECHO:
            return value
        self._sent[entity] = (shown, now)
        self.household.events.add(now, "current_outside", entity=entity, amps=shown, before=value)
        return shown

    async def _async_set(
        self,
        entity: str,
        value: float,
        now: datetime,
        why: str,
        name: str | None = None,
        who: str | None = None,
        *,
        own: bool = False,
    ) -> bool:
        """Set a charger's current: through Easee's own action, or the number's ``set_value``.

        The new car recognition is told (2.5.2b33): its own pause (``own``) it knows; every other current EV Planner
        sets (the guard's steps, its 0 A, the sun's) is EVP's own lever to it, not someone else's (A6)."""
        if (device := self._easee_device(entity)) is not None:
            service = ("easee", "set_charger_dynamic_limit")
            data: dict[str, Any] = {"device_id": device, "current": value, "time_to_live": EASEE_TTL_MINUTES}
        else:
            service = (entity.split(".", 1)[0], "set_value")
            data = {"entity_id": entity, "value": value}
        before = self._sent.get(entity)
        error: str | None = None
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                await self.hass.services.async_call(*service, data, blocking=True)
        except TimeoutError:
            error = "timeout"
        except Exception as err:  # whatever the charger's or car's integration raises
            error = str(err) or type(err).__name__
        if error is None:
            self._sent[entity] = (value, now)
            if who == WHO_CAR:
                # The plan works out again when the car is done at what it gets now.
                self.household.schedule_recalculate()
        else:
            _LOGGER.warning("Could not set %s to %s A: %s", entity, value, error)
        if error is None and (recognition := getattr(self.household, "recognition", None)) is not None:
            recognition.guard(entity, None if why in GUARD_LIFTS else value, own=own)
        self.household.events.add(
            now,
            "current",
            vehicle=name,
            who=who,
            site=self.site.site_id if self.site else None,
            entity=entity,
            amps=value,
            before=before[0] if before else to_float(self.household.state_of(entity)),
            why=why,
            reading=self._meter_reading(),
            error=error,
        )
        return error is None

    async def async_set_current(self, vehicle: Vehicle, entity: str, value: float, now: datetime) -> bool:
        """Set the car's current (the sun's share, or its full current after the sun)."""
        return await self._async_set(self.knob(entity), value, now, "set", vehicle.name, WHO_CAR)

    async def async_keep_current(self, vehicle: Vehicle, entity: str, value: float, now: datetime) -> bool:
        """Set the car's current only when it is not there already (an Easee limit is renewed before it runs out)."""
        knob = self.knob(entity)
        last = self._sent.get(knob)
        if self._easee_device(knob) is not None:
            if last is not None and abs(last[0] - value) < 0.5 and elapsed(now, last[1]) < EASEE_RENEW:
                return True
        elif (shown := self.setting(knob, now)) is not None and abs(shown - value) < 0.5:
            if last is None or abs(last[0] - value) >= 0.5:
                self._sent[knob] = (value, now)
            return True
        return await self._async_set(knob, value, now, "set", vehicle.name, WHO_CAR)

    # ------------------------------------------------------------------
    # A pause by an Easee charger's current (2.5.0b109, GitHub #43): 0 A instead of its switch

    def easee(self, entity: str) -> bool:
        """``entity`` belongs to an Easee charger: its current is set through Easee's own action."""
        return self._easee_device(entity) is not None

    async def async_hold(self, entity: str, now: datetime, name: str | None, *, own: bool = False) -> bool:
        """Hold the charger at 0 A, and renew that before Easee's time limit lets it go (as the supply's own).
        ``own``: the new car recognition's own pause (it knows it)."""
        last = self._sent.get(entity)
        if last is not None and last[0] < 0.5 and elapsed(now, last[1]) < EASEE_RENEW:
            return True
        if (
            last is not None
            and last[0] < 0.5
            and self._easee_device(entity) is None
            and (shown := self.setting(entity, now)) is not None
            and shown < 0.5
            and elapsed(now, last[1]) < HOLD_RENEW
        ):
            # At 0 A, as shown: sent again only once an hour, in case the charger lost it without showing it (2.5.2b38,
            # a tester: a Zaptec counts each command; only an Easee limit runs out and is renewed every 15 minutes).
            return True
        return await self._async_set(entity, 0.0, now, "pause", name, None, own=own)

    def resume_amps(self, vehicle: Vehicle, entity: str, before: float | None, now: datetime) -> float | None:
        """What a car paused by its charger's current starts at again; None when its current is set already.

        The supply sets the car's share before a start (with the guard): that is kept, not overwritten. Else what
        the charger had before the pause (its full current when that is not known), never above what the supply
        would give the car now: its share in the joint plan, and the room there is.
        """
        value = self.setting(entity, now)
        if value is not None and value >= MIN_AMPS - 0.5:
            return None
        low, high = self.bounds(entity)
        full = max(low, min(high, float(round(self.full_amps(vehicle, entity)))))
        target = max(low, min(high, before)) if before is not None and before >= low - 0.5 else full
        if self.active:
            planned = self.plan_amps(vehicle, now)
            if planned:
                target = min(target, max(low, float(round(planned))))
            room = self.room_to_start(vehicle, now) if self.guard else None
            if room is not None:
                target = min(target, max(low, float(int(room))))
        return target

    async def async_resume(self, vehicle: Vehicle, entity: str, before: float | None, now: datetime) -> bool:
        """The car's current back after a pause by it (see ``resume_amps``)."""
        amps = self.resume_amps(vehicle, entity, before, now)
        if amps is None:
            return True
        return await self._async_set(entity, amps, now, "resume", vehicle.name, WHO_CAR)

    async def async_release(
        self, charger: Charger, entity: str, before: float | None, now: datetime, *, own: bool = False
    ) -> bool:
        """A charger held at 0 A that no car of the household is paused at any more (unplugged, let go of, the
        option turned off): back to what it had before, or its full current."""
        value = self.setting(entity, now)
        if value is not None and value >= MIN_AMPS - 0.5:
            return True
        low, high = self.bounds(entity)
        full = max(low, min(high, float(round(amps_for(charger.power, self.phases)))))
        amps = max(low, min(high, before)) if before is not None and before >= low - 0.5 else full
        return await self._async_set(entity, amps, now, "release", charger.name, None, own=own)

    def plan_amps(self, vehicle: Vehicle, now: datetime) -> float | None:
        """The car's share in the joint plan now (None without a plan or a share)."""
        return self.plan.amps_at(vehicle.vehicle_id, now) if self.plan is not None else None

    async def async_apply(self, now: datetime) -> None:
        """Give each charger the current it is to have: the plan's share, or its full current, as far as there
        is room. Up only as often as the charger allows, and only into what has been free all that time;
        down at once when the plan wants less. The guard turns them down when the house needs more."""
        if not self.active:
            return
        self._forget_idle()
        channels = self.channels(now)
        await self._async_idle(channels, now)
        if not self.guard:
            for channel in channels:
                if channel.entity is None or channel.who != WHO_CAR or channel.planned is None:
                    continue
                await self._async_toward(channel, channel.planned, now)
            await self._async_rest(channels, now)
            return
        reading = self._meter_reading()
        if reading is None:
            await self._async_blind(channels, now)
            return
        await self._async_rest(channels, now)
        if reading > self.limit or self._over_since is not None:
            return  # the guard is on it
        await self._async_adjust(channels, now)

    async def _async_idle(self, channels: list[Channel], now: datetime) -> None:
        """A car told to charge that draws nothing (IDLE_AFTER) is set to its least current, once: its share goes
        to the others, and should it start after all, it draws little until the room is shared again."""
        for channel in channels:
            vehicle = channel.vehicle
            if (
                channel.who != WHO_CAR
                or channel.entity is None
                or vehicle is None
                or channel.want is None
                or channel.want > channel.low + 0.5
                or channel.value <= channel.low + 0.5
                or not self.idle(vehicle, now)
            ):
                continue
            await self._async_set(channel.entity, channel.low, now, "idle", channel.name, channel.who)
            channel.value = channel.low

    async def _async_toward(self, channel: Channel, target: float, now: datetime) -> None:
        """Without a meter to go by: down at once, up as often as the charger allows."""
        assert channel.entity is not None
        last = self._sent.get(channel.entity)
        if not channel.known or target < channel.value - 0.5:
            await self._async_set(channel.entity, target, now, "plan", channel.name, channel.who)
        elif target > channel.value + 0.5:
            if last is None or elapsed(now, last[1]) >= self._raise_every(channel.entity):
                await self._async_set(channel.entity, target, now, "plan", channel.name, channel.who)
        elif self._easee_device(channel.entity) is not None and (last is None or elapsed(now, last[1]) >= EASEE_RENEW):
            await self._async_set(channel.entity, target, now, "renew", channel.name, channel.who)

    def _changed_at(self, entity: str) -> datetime | None:
        """When the current behind ``entity`` last changed: set by EV Planner, or seen to change (its app)."""
        last = self._sent.get(entity)
        state = self.hass.states.get(entity)
        moments = [moment for moment in (last[1] if last else None, state.last_changed if state else None) if moment]
        return max(moments) if moments else None

    async def _async_adjust(self, channels: list[Channel], now: datetime) -> None:
        """With the meter and no overload: the chargers up into the room there has been all the time since each
        last changed.

        Up at most as often as the charger allows (a Zaptec every 15 minutes), and only when the house has left
        the room all the place's wait after a peak. A car that would not be ready in time otherwise waits only
        the charger's own time. Straight to its share, not a step at a time: the room is shared evenly, a car set
        to come first before the others.
        """
        held = self._held_amps if self._held_until is not None else 0.0
        windows: dict[str, timedelta] = {}
        for channel in channels:
            if channel.entity is None or channel.want is None:
                continue
            last = self._sent.get(channel.entity)
            every = self._raise_every(channel.entity)
            changed = self._changed_at(channel.entity)
            if channel.want > channel.value + 0.5:
                if changed is None or elapsed(now, changed) >= every:
                    windows[channel.entity] = every if self._behind(channel) else max(every, self.headroom_window)
            elif self._easee_device(channel.entity) is not None and (
                last is None or elapsed(now, last[1]) >= EASEE_RENEW
            ):
                await self._async_set(channel.entity, channel.value, now, "renew", channel.name, channel.who)
        order = list(reversed(channels))
        for window in sorted(set(windows.values())):
            peak = self.house_peak_within(now, window, channels)
            if peak is None:
                return
            room = self.limit - peak - held - self.margin
            wants = [
                (
                    channel.low,
                    max(
                        channel.low,
                        channel.want
                        if channel.entity and windows.get(channel.entity) == window and channel.want
                        # A car that draws nothing keeps no room (2.5.2b38): what it is to have, not what it is set to.
                        else min(channel.value, channel.want)
                        if channel.want is not None
                        else channel.value,
                    ),
                )
                for channel in order
            ]
            shares = share_room(wants, room, [channel.tier for channel in order])
            for channel, share in zip(order, shares, strict=True):
                if channel.entity and windows.get(channel.entity) == window and share >= channel.value + 1:
                    await self._async_set(channel.entity, share, now, "raise", channel.name, channel.who)
                    channel.value = share

    def _settings_here(self) -> list[tuple[str, float, Charger | None, Vehicle | None]]:
        """The chargers' current settings at this place: each charger's, and a car's that is a charger's
        (a Zaptec's) rather than the car's own (which would wake the car). With what the charger gives (kW)."""
        out: list[tuple[str, float, Charger | None, Vehicle | None]] = []
        seen: set[str] = set()
        for charger in self.household.chargers.values():
            raw = charger.config.get(CONF_CURRENT_ENTITY)
            if raw and self.household.pairing.site_of(charger) is self.site and str(raw) not in seen:
                seen.add(str(raw))
                out.append((str(raw), charger.power, charger, None))
        for vehicle in self.cars():
            raw = vehicle.config.get(CONF_CURRENT_ENTITY)
            if not raw or str(raw) in seen:
                continue
            entry = er.async_get(self.hass).async_get(str(raw))
            if entry is None or entry.platform != "zaptec":
                continue
            seen.add(str(raw))
            at = self.household.chargers.get(vehicle.charger_id or "")
            rated = vehicle.configured_power if at is None else min(vehicle.configured_power, at.power)
            out.append((str(raw), rated, at, vehicle))
        return out

    async def _async_rest(self, channels: list[Channel], now: datetime) -> None:
        """A charger nothing charges at (unplugged, or done) is set to its full current, once: a car plugged in
        while Home Assistant is away charges at all the charger gives, not at what it was left at. Not one the
        guard has stopped for a while: that starts again at what there is room for."""
        active = {channel.entity for channel in channels if channel.entity}
        held = self._held_knobs()
        waiting = {vehicle.charger_id for vehicle in self.cars() if vehicle.vehicle_id in self._paused}
        guest = self.household.guest
        if guest.house_hold is not None and now < guest.house_hold and guest.charger is not None:
            waiting.add(guest.charger.charger_id)
        for raw, rated, charger, vehicle in self._settings_here():
            if charger is not None and charger.charger_id in waiting:
                continue
            if vehicle is not None and (vehicle.vehicle_id in self._paused or vehicle.charger_id in waiting):
                continue
            entity = self.knob(raw)
            if entity in held:
                continue  # a pause at 0 A stands until EV Planner gives the current back itself (PLANREGLER regel 33)
            if entity in active or self._easee_device(entity) is not None or self.hass.states.get(entity) is None:
                continue  # an Easee limit runs out by itself
            power = self.household.charger_power(charger) if charger is not None else None
            if power is not None and power > 0.5:
                continue
            low, high = self.bounds(entity)
            full = max(low, min(high, float(round(amps_for(rated, self.phases)))))
            value = self.setting(entity, now)
            if value is not None and value >= full - 0.5:
                continue
            last = self._sent.get(entity)
            if last is not None and abs(last[0] - full) < 0.5:
                continue  # sent already: the charger has not caught up
            name = charger.name if charger is not None else vehicle.name if vehicle is not None else None
            await self._async_set(entity, full, now, "rest", name, None)

    def _held_knobs(self) -> set[str]:
        """What sets the chargers held at 0 A for a pause at this place (2.5.2b35, EVP-UXAM): nothing else
        sets them until the pause is over; the supply's rest put them back at 16 A every few seconds."""
        out: set[str] = set()
        for charger in self.household.chargers.values():
            if not self.household.hold_live(charger) or self.household.pairing.site_of(charger) is not self.site:
                continue  # a hold no pause stands behind any more: the rest is its safety net, as before
            household = self.household
            for entity in (
                household.zero_amp_entity(charger),
                household.pause_current_entity(charger),
                household.ends_current_entity(charger),
            ):
                if entity:
                    out.add(self.knob(entity))
        return out

    def _behind(self, channel: Channel) -> bool:
        """The car would not be ready in time at what it gets now: it is short in the plan."""
        vehicle = channel.vehicle
        return vehicle is not None and vehicle.plan is not None and bool(vehicle.plan.short)

    async def _async_blind(self, channels: list[Channel], now: datetime) -> None:
        """No meter reading: every charger at the least it gives, until the meter is back."""
        self._blind_at = now
        for channel in channels:
            if channel.entity is not None and channel.value > channel.low + 0.5:
                await self._async_set(channel.entity, channel.low, now, "blind", channel.name, channel.who)

    async def _async_unclamp(self, now: datetime, force: bool = False) -> None:
        """A Zaptec charger whose installation EV Planner turns: its own setting back to full, when it was
        left lower (by EV Planner before, or by hand) and nothing charges there."""
        for raw, rated, charger, _vehicle in self._settings_here():
            if self.knob(raw) == raw:
                continue
            power = self.household.charger_power(charger) if charger is not None else None
            if power is not None and power > 0.5 and not force:
                continue
            last = self._unclamped.get(raw)
            if last is not None and elapsed(now, last) < UNCLAMP_EVERY:
                continue
            low, high = self.bounds(raw)
            full = max(low, min(high, float(round(amps_for(rated, self.phases)))))
            shown = to_float(self.household.state_of(raw))
            if shown is None or shown >= full - 0.5:
                continue
            self._unclamped[raw] = now
            try:
                async with asyncio.timeout(COMMAND_TIMEOUT):
                    await self.hass.services.async_call(
                        raw.split(".", 1)[0], "set_value", {"entity_id": raw, "value": full}, blocking=True
                    )
            except Exception as err:  # a timeout, or whatever the charger's integration raises
                _LOGGER.debug("Could not set %s back to %s A: %s", raw, full, err)
                continue
            self.household.events.add(now, "current_unclamp", entity=raw, amps=full, before=shown)

    async def async_idle(self, now: datetime) -> None:
        """A charger with nothing charging at it goes to its full current (once); the next start sets what there
        is room for then. A Zaptec charger's own setting, now that its installation is turned, is full too."""
        if self.active:
            await self._async_rest(self.channels(now), now)
            await self._async_unclamp(now)

    # ------------------------------------------------------------------
    # The guard: the house first, now

    @callback
    def async_start(self) -> None:
        """Watch the meter, for the guard. A heat pump left held back by a restart is let go."""
        if self._release_at_start:
            self._release_at_start = False
            if self.heat_pump_block:
                self.hass.async_create_task(self.household._async_switch(self.heat_pump_block, False))
        if self.guard and self._unsub is None:
            self._unsub = async_track_state_change_event(self.hass, self.meters, self._handle_meter)

    @callback
    def async_stop(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        if self._confirm_unsub is not None:
            self._confirm_unsub()
            self._confirm_unsub = None
        if self._held_until is not None and self.heat_pump_block:
            # Never leave the heat pump held back.
            self.hass.async_create_task(self.household._async_switch(self.heat_pump_block, False))
            self._held_until = None

    @callback
    def async_check(self) -> None:
        """Look at the meter again. A meter that stays on the same number sends nothing new to act on."""
        if self.guard:
            self._handle_meter(None)

    @callback
    def _handle_meter(self, _event: Event[EventStateChangedData] | None) -> None:
        # Every reading counts for the window the raises look back over, also a short burst.
        self.note_house(self._now())
        self._learn_phases(self._now())
        self._measure_stops(self._now())
        if self._guard_running:
            # One run at a time: two at once would both cut for the same amps.
            self._guard_again = True
            return
        self._guard_running = True
        self.household.config_entry.async_create_task(self.hass, self._async_guard_runs(), "ev planner guard")

    def _confirm_later(self) -> None:
        """Look at the meter again when a small overload has had its time to pass."""
        if self._confirm_unsub is not None:
            self._confirm_unsub()

        @callback
        def _again(_now: datetime) -> None:
            self._confirm_unsub = None
            self._handle_meter(None)

        self._confirm_unsub = async_call_later(self.hass, GUARD_CONFIRM.total_seconds() + 1, _again)

    async def _async_guard_runs(self) -> None:
        try:
            while True:
                self._guard_again = False
                await self.async_guard(dt_util.now())
                if not self._guard_again:
                    return
        finally:
            self._guard_running = False

    async def async_guard(self, now: datetime) -> None:
        """When the house and the chargers draw more than the limit, turn the chargers down at once.

        Each to what there is room for now: the limit, less what the house draws without the chargers
        (the meter less what the chargers measure, or are set to), less a margin; shared so the one to keep
        its current longest keeps the most (another's or a guest's charger, then a car of the household that
        comes first or has the earliest ready-by time). None under the least a charger gives (6 A): a
        charger there is no room for at all is stopped, after the heat pump is held back. Without a meter
        reading, every charger goes to the least. The raises come later (``async_apply``).
        """
        if not self.guard:
            return
        reading = self._meter_reading()
        channels = self.channels(now)
        if reading is None:
            if not self._blind:
                self.household.events.add(now, "guard", site=self.site.site_id if self.site else None, reading=None)
            self._blind = True
            await self._async_blind(channels, now)
            return
        self._blind = False
        self.note_house(now, channels)
        self._wake_waiting(now)
        if not channels:
            self._over_since = None
            return
        self._cuts = [(at, amps) for at, amps in self._cuts if elapsed(now, at) < GUARD_SETTLE]
        over = reading - self.limit - sum(amps for _at, amps in self._cuts)
        if over <= 0:
            self._over_since = None
            if reading <= self.limit:
                await self._async_adjust(channels, now)
            return
        if reading <= self.limit * (1 + GUARD_SMALL):
            # A small overload: cut only when it lasts (the meter is looked at again when the time is up).
            if self._over_since is None:
                self._over_since = now
                self._confirm_later()
            if elapsed(now, self._over_since) < GUARD_CONFIRM:
                return
        self._over_since = None
        house = self.house_now(channels)
        assert house is not None
        room = self.limit - house - self.margin
        self.household.events.add(
            now,
            "guard",
            site=self.site.site_id if self.site else None,
            reading=reading,
            limit=self.limit,
            over=round(over, 2),
            house=round(house, 2),
            room=round(room, 2),
            chargers=[
                {"name": channel.name, "who": channel.who, "draw": round(channel.draw, 1), "set": channel.value}
                for channel in channels
            ],
        )
        order = list(reversed(channels))  # the one to keep its current longest first
        wants = [(channel.low, max(channel.low, channel.value)) for channel in order]
        tiers = [channel.tier for channel in order]
        shares = share_room(wants, room, tiers)
        if any(share <= 0 for share in shares) and (freed := await self._async_hold_heat_pump(now)) > 0:
            self._cuts.append((now, freed))
            room += freed
            shares = share_room(wants, room, tiers)
        given = dict(zip((id(channel) for channel in order), shares, strict=True))
        for channel in channels:  # the one to be turned down first first
            share = given[id(channel)]
            if share > 0:
                if share < channel.value - 0.5:
                    await self._async_cut(channel, share, now)
                continue
            await self._async_stop(channel, now, reading)

    async def _async_cut(self, channel: Channel, value: float, now: datetime) -> None:
        """Turn a charger down; until the meter has caught up, it counts at what it drew."""
        if channel.entity is None:
            return
        if await self._async_set(channel.entity, value, now, "cut", channel.name, channel.who):
            self._cut_draw[channel.entity] = (channel.draw, now)
            self._cuts.append((now, max(0.0, channel.draw - value)))
            self.guard_events += 1

    async def _async_stop(self, channel: Channel, now: datetime, reading: float | None = None) -> None:
        """No room for even the least: the guest's charger or the car is stopped for a while; a charger
        EV Planner cannot stop goes to its least."""
        if channel.value > channel.low + 0.5:
            await self._async_cut(channel, channel.low, now)
        if channel.who == WHO_GUEST and channel.charger is not None:
            await self._async_pause_guest(channel.charger, channel.draw, now)
            return
        vehicle = channel.vehicle
        if vehicle is None or self.household.control_entity(vehicle) is None:
            return
        # What the household is told (GitHub #49): the phase over the limit, the house on it and the car.
        why: dict[str, Any] = {"limit": round(self.limit, 1), "car_amps": round(channel.draw, 1)}
        if reading is not None:
            why["reading"] = round(reading, 1)
        readings = self._phase_readings()
        if readings is not None:
            shown: list[float] = readings
            phase = max(self._on_phases(channel, shown), key=lambda i: shown[i])
            why["phase"] = phase + 1
            why["reading"] = round(shown[phase], 1)
            why["house"] = round(max(0.0, shown[phase] - channel.draw), 1)
        elif reading is not None:
            why["house"] = round(max(0.0, reading - channel.draw), 1)
        if not await self.household.async_pause_for_house(vehicle, why):
            # It did not stop: not counted as done, and the next reading tries again.
            return
        self._paused[vehicle.vehicle_id] = now + GUARD_PAUSE
        readings = self._phase_readings()
        before = readings if readings is not None else ([reading] if reading is not None else None)
        if before is not None:
            power = self.car_kw(vehicle) or self._charger_kw(vehicle) or self.household.power_reading(vehicle)
            self._stop_seen[vehicle.vehicle_id] = (list(before), now, float(power) if power else None)
        self._cuts.append((now, min(channel.draw, channel.low) if channel.entity else channel.draw))
        self.guard_events += 1

    # ------------------------------------------------------------------
    # The guard and the guest

    def _guest_charger(self, now: datetime) -> Charger | None:
        """The charger at this place the guest charges at now (None when no guest does)."""
        guest = self.household.guest
        charger = guest.charger
        if charger is None or self.household.pairing.site_of(charger) is not self.site or not guest.wants_charge(now):
            return None
        if guest.house_hold is not None and now < guest.house_hold:
            return None  # paused for the house already
        return charger

    async def _async_pause_guest(self, charger: Charger, amps: float, now: datetime) -> float:
        """Stop the guest's charging for a while, when its charger has a switch. Returns the amps freed."""
        if not charger.switch_entity:
            return 0.0
        guest = self.household.guest
        guest.house_hold = now + GUARD_PAUSE
        await self.household._async_apply_guest(now)
        stopped = charger.guest_last_sent == CONTROL_PAUSE
        self.household.events.add(now, "guard_pause", vehicle="guest", stopped=stopped)
        if not stopped:
            guest.house_hold = None
            return 0.0
        self._cuts.append((now, amps))
        self.guard_events += 1
        self.household.async_update_listeners()
        return amps

    # ------------------------------------------------------------------
    # State and storage

    def state(self, now: datetime) -> dict[str, Any] | None:
        if not self.active:
            return None
        plan = self.plan
        expected = (
            next((house for start, end, _limit, house in plan.capacity if start <= now < end), None) if plan else None
        )
        return {
            "limit": self.limit,
            "phases": self.phases,
            "meter": bool(self.meters),
            "house_now": None if (house := self.house_now()) is None else round(house, 1),
            "house_expected": None if expected is None else round(expected, 1),
            "cars": {vid: plan.amps_at(vid, now) for vid in plan.amps} if plan else {},
            "short": {vid: kwh for vid, kwh in plan.short_kwh.items() if kwh > 0.5} if plan else {},
            "cars_now": self.cars_now(),
            "guard": self.guard,
            "timeline": self.timeline(now),
            "weather": {"now": self.temperature_now(), "slope": self.forecast.slope} if self.weather_entity else None,
        }

    def cars_now(self) -> dict[str, float]:
        """What each car charging now draws per phase, from its power reading (for the energy flow)."""
        out: dict[str, float] = {}
        for vehicle in self.cars():
            reading = self.household.power_reading(vehicle)
            if reading is not None and reading > 0 and self.household.is_charging(vehicle):
                out[vehicle.vehicle_id] = round(amps_for(reading, self.car_phases(vehicle)), 1)
        return out

    def timeline(self, now: datetime, hours: int = 14) -> list[dict[str, Any]]:
        """The slots ahead: the limit, what the house is expected to draw and each car's share."""
        if self.plan is None:
            return []
        end = now + timedelta(hours=hours)
        rows = []
        for start, stop, limit, house in self.plan.capacity:
            if stop <= now or start >= end:
                continue
            cars = {vid: amps for vid, per in self.plan.amps.items() for s, _e, amps in per if s == start}
            rows.append(
                {
                    "start": start.isoformat(),
                    "end": stop.isoformat(),
                    "limit": limit,
                    "house": round(house, 1),
                    "cars": cars,
                }
            )
        return rows

    def vehicle_amps(self, vehicle_id: str, now: datetime) -> float | None:
        return self.plan.amps_at(vehicle_id, now) if self.plan else None

    def to_store(self) -> dict[str, Any]:
        return self.forecast.to_dict()

    def actuators_to_store(self) -> dict[str, Any]:
        """What EV Planner holds back right now, so a restart can let it go."""
        return {"heat_pump_held": self._held_until is not None}

    def load_actuators(self, data: Any) -> None:
        self._release_at_start = isinstance(data, dict) and bool(data.get("heat_pump_held"))

    def load(self, data: Any) -> None:
        self.forecast = HouseForecast.from_dict(data)

    def _now(self) -> datetime:
        from homeassistant.util import dt as dt_util

        return dt_util.now()
