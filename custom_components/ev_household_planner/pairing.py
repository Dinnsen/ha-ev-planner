"""Places, and finding the car at a charger.

A household can have chargers in more than one place: the home, and say a
summer house. Each place has its own supply, and a zone in Home Assistant the
cars are in when they are there.

A car either has a charger of its own, or its charger is found each time it
is plugged in. When a charger gets a car, EV Planner looks at the cars that
could be the one: those that are at the charger's place, say they are plugged
in, and are not at another charger. One left: that is the car. A car that has
not reported yet is asked to (its "refresh" entity), and when the car still
cannot be told, the household is asked on its phones. Until then the charger
has an unknown car, and is left alone.

The choice itself (``choose``) is plain Python, so it can be tested alone.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
import dataclasses
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_point_in_utc_time, async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import identify
from .catalog import charging_map, entity_lag, entity_platform, inverted_switch, pause_budget, read_charging, stop_kind
from .const import (
    ACTION_PAIR,
    CONF_CURRENT_ENTITY,
    CONF_SITE,
    CONF_ZONE,
    CONTROL_CHARGE,
    CONTROL_PAUSE,
    DOMAIN,
    GUEST_CHARGER,
    OCCUPANT_ALLOWED,
    OCCUPANT_GUEST,
    PAIR_ASK_AFTER,
    PAIR_ASK_AFTER_SLOW,
    PAIR_ASK_CAR_AT,
    PAIR_EARLIER,
    PAIR_NO_SENSOR_AFTER,
    PAIR_POWER,
    PAIR_REFRESH_GAP,
    SET_HOLD_UNKNOWN,
    SET_RECOGNITION,
    SITE_HOME,
)
from .notifications import COLOR_WARN, tag_for
from .vehicle import elapsed

if TYPE_CHECKING:
    from .household import Charger, Household
    from .vehicle import Vehicle

_LOGGER = logging.getLogger(__name__)

HOME_STATES = ("home", "on", "true")
PRESS_DOMAINS = ("button", "input_button")


# ----------------------------------------------------------------------
# Places


@dataclass(slots=True)
class Site:
    """A place with chargers and a supply of its own. The home is one, and is always there."""

    site_id: str
    name: str
    # The place's settings, with those of its parts (the sun, a home battery, a heat pump) in them.
    data: dict[str, Any] = field(default_factory=dict)
    # Its parts: {"solar": the part's id, ...}.
    parts: dict[str, str] = field(default_factory=dict)

    @property
    def home(self) -> bool:
        return self.site_id == SITE_HOME

    @property
    def zone(self) -> str | None:
        value = self.data.get(CONF_ZONE)
        return str(value) if value else None


def place_matches(hass: HomeAssistant, site: Site, place: str | None) -> bool | None:
    """Whether ``place`` (the state of a car's location entity) is this site. None when it is not known."""
    if place is None or place in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    text = place.strip().casefold()
    if site.home:
        return text in HOME_STATES
    zone = site.zone
    if not zone:
        return False
    names = {zone.split(".", 1)[-1].casefold()}
    if (state := hass.states.get(zone)) is not None:
        names.add(state.name.strip().casefold())
    return text in names


# ----------------------------------------------------------------------
# The choice


@dataclass(slots=True)
class Candidate:
    """A car that could be the one at a charger."""

    vehicle_id: str
    # What the car says: plugged in, at the charger's place, charging. None: it does not say.
    plugged: bool | None = None
    here: bool | None = None
    charging: bool | None = None
    # When it was seen to be plugged in (None: not known).
    since: datetime | None = None
    # The only car the household has that could be anywhere.
    alone: bool = False


def possible(candidates: list[Candidate], plugged_at: datetime | None) -> list[Candidate]:
    """The cars that can be the one: not unplugged, not elsewhere, and not plugged in long before the charger."""
    return [
        car
        for car in candidates
        if car.plugged is not False
        and car.here is not False
        and not (
            car.plugged is True
            and car.since is not None
            and plugged_at is not None
            and elapsed(plugged_at, car.since) > PAIR_EARLIER
        )
    ]


def choose(candidates: list[Candidate], *, plugged_at: datetime | None, drawing: bool | None) -> str | None:
    """The car at the charger, when it can be told; else None.

    One car that says it is plugged in is the one. With several, the charger's
    power tells them apart when it can: the one car that charges while the
    charger gives power, or the one that does not while it gives none. When no
    car says it is plugged in, a car without a plug sensor is the one when it
    is the only one that is here.
    """
    cars = possible(candidates, plugged_at)
    sure = [car for car in cars if car.plugged is True]
    if len(sure) == 1:
        return sure[0].vehicle_id
    if len(sure) > 1:
        if drawing is None or any(car.charging is None for car in sure):
            return None
        same = [car for car in sure if car.charging is drawing]
        return same[0].vehicle_id if len(same) == 1 else None
    blind = [car for car in cars if car.plugged is None]
    if len(blind) == 1 and (blind[0].here is True or blind[0].alone):
        return blind[0].vehicle_id
    return None


# ----------------------------------------------------------------------
# In the household


class Pairing:
    """Which car is at which charger, for one household."""

    def __init__(self, household: Household) -> None:
        self.household = household
        # When the household was asked about a charger, and when each car was asked to report for it.
        self._asked: dict[str, datetime] = {}
        self._refreshed: dict[str, dict[str, list[datetime]]] = {}

    @property
    def hass(self) -> HomeAssistant:
        return self.household.hass

    # ------------------------------------------------------------------
    # Places

    def site_of(self, charger: Charger | None) -> Site:
        sites = self.household.sites
        if charger is None:
            return sites[SITE_HOME]
        return sites[self.household.site_key(charger.config.get(CONF_SITE))]

    def place_site(self, vehicle: Vehicle) -> Site | None:
        """The place the car's location entity says it is at (None: not at one, or not known)."""
        if vehicle.home_entity is None:
            return None
        for site in self.household.sites.values():
            if place_matches(self.hass, site, vehicle.place) is True:
                return site
        return None

    def at_a_site(self, place: str | None) -> bool | None:
        """Whether a location is one of the household's places (None: not known)."""
        answers = [place_matches(self.hass, site, place) for site in self.household.sites.values()]
        if any(answer is True for answer in answers):
            return True
        return None if any(answer is None for answer in answers) else False

    def vehicle_site(self, vehicle: Vehicle) -> Site | None:
        """The place whose supply the car draws on: its charger's, else where it is.

        A car without a location entity is taken to be at home. None: the car
        is away.
        """
        charger = self.household.chargers.get(vehicle.charger_id or "")
        if charger is not None:
            return self.site_of(charger)
        if vehicle.home_entity is None:
            return self.household.sites[SITE_HOME]
        return self.place_site(vehicle)

    def here(self, vehicle: Vehicle, site: Site) -> bool | None:
        if vehicle.home_entity is None:
            return None
        return place_matches(self.hass, site, vehicle.place)

    # ------------------------------------------------------------------
    # Who could be where

    def floats(self, vehicle: Vehicle) -> bool:
        """The car's charger is found: it has none of its own, or it is at another place than its own."""
        if vehicle.finds_charger:
            return True
        fixed = self.household.chargers.get(vehicle.fixed_charger or "")
        if fixed is None:
            return False
        site = self.place_site(vehicle)
        return site is not None and site is not self.site_of(fixed)

    def _floating(self) -> list[Vehicle]:
        return [vehicle for vehicle in self.household.vehicles.values() if self.floats(vehicle)]

    def occupant(self, charger: Charger) -> str | None:
        """Who is at the charger: a car's id, ``guest``, or None (nobody, or not known)."""
        household = self.household
        if charger.occupant is not None:
            return charger.occupant
        now = household.now()
        if household.guest.charger_id == charger.charger_id and household.guest.session_active(now):
            return OCCUPANT_GUEST
        if charger.connected is False:
            return None
        own = [
            vehicle
            for vehicle in household.vehicles.values()
            if vehicle.at_charger == charger.charger_id and not self.floats(vehicle) and not vehicle.elsewhere
        ]
        plugged = [vehicle for vehicle in own if vehicle.connected is True]
        if len(plugged) == 1:
            return plugged[0].vehicle_id
        if charger.connected is True and not plugged:
            blind = [vehicle for vehicle in own if vehicle.connected is None]
            if len(blind) == 1 and not self._free():
                return blind[0].vehicle_id
        return None

    def _free(self) -> list[Vehicle]:
        """The cars whose charger is found, that are at none."""
        return [vehicle for vehicle in self._floating() if vehicle.at_charger is None]

    def unknown(self, charger: Charger) -> bool:
        """A car is plugged in to the charger, and it is not known which."""
        return (
            charger.connected is True
            and self.occupant(charger) is None
            and bool(self._candidates(charger, self._free()))
        )

    def _candidates(self, charger: Charger, free: list[Vehicle]) -> list[Candidate]:
        site = self.site_of(charger)
        alone = len(self._floating()) == 1
        return [
            Candidate(
                vehicle.vehicle_id,
                plugged=vehicle.connected,
                here=self.here(vehicle, site),
                charging=vehicle.charging,
                since=vehicle.connected_since,
                alone=alone,
            )
            for vehicle in free
        ]

    def choices(self, charger: Charger) -> list[str]:
        """The cars the household can say are at the charger, the likeliest first.

        The cars that fit come first; the others follow, as a car that says it
        is away may be the one that has not reported yet.
        """
        cars = self._candidates(charger, self._free())
        fits = {car.vehicle_id for car in possible(cars, charger.plugged_at)}
        vehicles = self.household.vehicles
        cars.sort(
            key=lambda car: (
                car.vehicle_id not in fits,
                car.plugged is not True,
                vehicles[car.vehicle_id].name.casefold(),
            )
        )
        return [car.vehicle_id for car in cars]

    def _drawing(self, charger: Charger) -> bool | None:
        power = self.household.charger_power(charger)
        if power is None:
            return None
        return power >= PAIR_POWER

    # ------------------------------------------------------------------
    # Finding

    def restore(self) -> None:
        """After a restart: what was stored is kept only where the charger is still there."""
        chargers = self.household.chargers
        for vehicle in self.household.vehicles.values():
            if vehicle.at_charger is not None and vehicle.at_charger not in chargers:
                vehicle.at_charger = None
        for charger in chargers.values():
            who = charger.occupant
            if who is None or who == OCCUPANT_GUEST:
                continue
            owner = self.household.vehicles.get(who)
            if owner is None or owner.at_charger != charger.charger_id:
                charger.occupant = None

    def _unpair(self, vehicle: Vehicle) -> None:
        charger = self.household.chargers.get(vehicle.at_charger or "")
        if charger is not None and charger.occupant == vehicle.vehicle_id:
            charger.occupant = None
        vehicle.at_charger = None

    def _pair(self, vehicle: Vehicle, charger: Charger, why: str) -> None:
        if vehicle.at_charger != charger.charger_id:
            self._unpair(vehicle)
        vehicle.at_charger = charger.charger_id
        charger.occupant = vehicle.vehicle_id
        charger.found_by = why
        _LOGGER.debug("%s is at %s (%s)", vehicle.name, charger.name, why)
        self.household.events.add(dt_util.now(), "paired", vehicle=vehicle.name, charger=charger.name, by=why)

    def resolve(self, now: datetime) -> bool:
        """Bring cars and chargers together from what they say now. True when something changed."""
        household = self.household
        chargers = household.chargers
        before = {vehicle.vehicle_id: vehicle.at_charger for vehicle in household.vehicles.values()}
        occupants = {charger.charger_id: charger.occupant for charger in chargers.values()}

        for vehicle in household.vehicles.values():
            if not self.floats(vehicle):
                # A car with a charger of its own is at it, plugged in or not.
                fixed = vehicle.fixed_charger
                vehicle.at_charger = fixed if fixed in chargers else None
                continue
            charger = chargers.get(vehicle.at_charger or "")
            if charger is None:
                vehicle.at_charger = None
                continue
            # What the household chose itself stands until the charger says the car is gone: the car
            # may be the one that has not reported yet.
            chosen = (
                charger.occupant == vehicle.vehicle_id
                and charger.found_by == "chosen"
                and charger.connected_entity is not None
            )
            gone = charger.connected is False or (
                not chosen and (vehicle.connected is False or self.here(vehicle, self.site_of(charger)) is False)
            )
            if gone:
                self._unpair(vehicle)

        for charger in chargers.values():
            who = charger.occupant
            if charger.connected is False:
                charger.occupant = None
                charger.plugged_at = None
            elif who not in (None, OCCUPANT_GUEST):
                owner = household.vehicles.get(str(who))
                if owner is None or owner.at_charger != charger.charger_id:
                    charger.occupant = None
            if charger.connected is not True or charger.occupant is not None:
                self._asked.pop(charger.charger_id, None)
            if charger.connected is not True:
                # The cars are asked at most three times for each plug-in: the log goes with the plug.
                self._refreshed.pop(charger.charger_id, None)

        # A charger with a plug sensor that got a car: the car that fits.
        for charger in chargers.values():
            if charger.connected is not True or charger.connected_entity is None:
                continue
            if self.occupant(charger) is not None:
                continue
            free = self._free()
            if not free:
                break
            found = choose(
                self._candidates(charger, free), plugged_at=charger.plugged_at, drawing=self._drawing(charger)
            )
            if found is not None:
                self._pair(household.vehicles[found], charger, "found")

        # A plugged-in car that no charger took: the charger without a plug sensor at its place,
        # when there is one, and no charger with a sensor is waiting for its car.
        for vehicle in self._free():
            if vehicle.connected is not True:
                continue
            since = vehicle.connected_since
            if since is not None and elapsed(now, since) < PAIR_NO_SENSOR_AFTER:
                continue
            spots = []
            waiting = False
            for charger in chargers.values():
                if self.here(vehicle, self.site_of(charger)) is False:
                    continue
                if self.occupant(charger) is not None:
                    continue
                if charger.connected_entity is None:
                    spots.append(charger)
                elif charger.connected is True:
                    waiting = True
            if len(spots) == 1 and not waiting:
                self._pair(vehicle, spots[0], "only_charger")

        return before != {
            vehicle.vehicle_id: vehicle.at_charger for vehicle in household.vehicles.values()
        } or occupants != {charger.charger_id: charger.occupant for charger in chargers.values()}

    # ------------------------------------------------------------------
    # Asking the cars, and the household

    async def async_follow_up(self, now: datetime) -> None:
        """For each charger that got a car: ask the cars to report, then, if still unknown, the household."""
        household = self.household
        free = self._free()
        for charger in household.chargers.values():
            cid = charger.charger_id
            tag = tag_for("pair", cid)
            await self._async_ask_cars(charger, free, now)
            if not self.unknown(charger):
                if charger.asked:
                    charger.asked = False
                    await household.notifier.clear(tag)
                continue
            if charger.plugged_at is None:
                # Plugged in before EV Planner saw it: shown in the panel, where the car can be chosen.
                continue
            if household.charger_open(charger):
                # An open place (a summer house let out): a car nobody knows charges, and nobody is asked.
                continue
            cars = self._candidates(charger, free)
            log = self._refreshed.get(cid, {})
            sure = [car for car in possible(cars, charger.plugged_at) if car.plugged is True]
            if cid in self._asked or not household.notifier.enabled:
                continue
            asked_cars = any(log.values())
            wait = PAIR_ASK_AFTER if asked_cars or len(sure) > 1 else PAIR_ASK_AFTER_SLOW
            if elapsed(now, charger.plugged_at) < wait:
                continue
            self._asked[cid] = now
            charger.asked = True
            names = self.choices(charger)[:2]
            actions = [{"action": f"{ACTION_PAIR}_{cid}_{vid}", "title": household.vehicles[vid].name} for vid in names]
            if household.guests_on:
                actions.append(
                    {"action": f"{ACTION_PAIR}_{cid}_{OCCUPANT_GUEST}", "title": household.text("pair_guest")}
                )
            if household.hold_on(charger):
                actions.append(
                    {"action": f"{ACTION_PAIR}_{cid}_{OCCUPANT_ALLOWED}", "title": household.text("pair_allow")}
                )
            await household.notifier.send(
                title=charger.name,
                message=household.text("pair_ask", charger=charger.name),
                tag=tag,
                icon="mdi:car-search",  # "which car?" (2.5.2b42)
                color=COLOR_WARN,
                actions=actions,
            )

    async def async_ask_held(self, charger: Charger, now: datetime) -> None:
        """A car nobody knows is held at the charger, and no question about it is out (no car it can be): say so,
        with "Tillad denne gang" (2.5.2b28). Once for each plug-in."""
        household = self.household
        if charger.asked or self.unknown(charger) or not household.notifier.enabled:
            return  # the question "which car?" has the answer for it, or will
        cid = charger.charger_id
        actions = [{"action": f"{ACTION_PAIR}_{cid}_{OCCUPANT_ALLOWED}", "title": household.text("pair_allow")}]
        if household.guests_on:
            actions.append({"action": f"{ACTION_PAIR}_{cid}_{OCCUPANT_GUEST}", "title": household.text("pair_guest")})
        await household.notifier.send(
            title=charger.name,
            message=household.text("hold_ask", charger=charger.name),
            tag=tag_for("pair", cid),
            icon="mdi:car-search",
            color=COLOR_WARN,
            actions=actions,
        )

    async def _async_ask_cars(self, charger: Charger, free: list[Vehicle], now: datetime) -> None:
        """A car is plugged in to the charger, and the car itself has not said so: ask it to report.

        Its cloud asks the car every few minutes, so the car is asked after one, three and eight
        minutes: the first time the car and the charger may not yet be done talking.
        """
        if charger.connected is not True or charger.plugged_at is None:
            return
        cid = charger.charger_id
        cars = [
            vehicle
            for vehicle in self.household.vehicles.values()
            # A car that may be anywhere is asked too: its location may be as old as its plug.
            if vehicle.charger_id == cid or vehicle.fixed_charger == cid or (vehicle in free and self.unknown(charger))
        ]
        if any(vehicle.connected_car is True for vehicle in cars):
            return  # the car at it has reported
        log = self._refreshed.setdefault(cid, {})
        for vehicle in cars:
            if vehicle.refresh_entity is None:
                continue
            times = log.setdefault(vehicle.vehicle_id, [])
            if len(times) >= len(PAIR_ASK_CAR_AT) or now < charger.plugged_at + PAIR_ASK_CAR_AT[len(times)]:
                continue
            if vehicle.refreshed_at is not None and elapsed(now, vehicle.refreshed_at) < PAIR_REFRESH_GAP:
                continue
            times.append(now)
            vehicle.refreshed_at = now
            self.household.events.add(
                now,
                "asked_car",
                vehicle=vehicle.name,
                charger=charger.name,
                entity=vehicle.refresh_entity,
                time=len(times),
            )
            await self._async_refresh(vehicle)

    async def async_ask_unplugged(self, charger_id: str, vehicle_ids: list[str], now: datetime) -> None:
        """The charger's plug came out: a car that was at it and still says it is plugged in is asked to report.

        Its cloud may not ask the car for long, and until it does the car and the charger stay taken.
        """
        charger = self.household.chargers.get(charger_id)
        if charger is None or charger.connected is not False:
            return  # plugged in again
        for vehicle_id in vehicle_ids:
            vehicle = self.household.vehicles.get(vehicle_id)
            if vehicle is None or vehicle.refresh_entity is None or vehicle.connected_car is False:
                continue
            if vehicle.refreshed_at is not None and elapsed(now, vehicle.refreshed_at) < PAIR_REFRESH_GAP:
                continue
            vehicle.refreshed_at = now
            self.household.events.add(
                now,
                "asked_car",
                vehicle=vehicle.name,
                charger=charger.name,
                entity=vehicle.refresh_entity,
                why="unplugged",
            )
            await self._async_refresh(vehicle)

    async def _async_refresh(self, vehicle: Vehicle) -> None:
        """Make the car's integration ask the car now: press its button, run its script, or update its entity."""
        entity = vehicle.refresh_entity
        if entity is None:
            return
        domain = entity.split(".", 1)[0]
        if domain in PRESS_DOMAINS:
            call = (domain, "press")
        elif domain == "script":
            call = ("script", "turn_on")
        else:
            call = ("homeassistant", "update_entity")
        try:
            await self.hass.services.async_call(*call, {"entity_id": entity}, blocking=False)
        except HomeAssistantError as err:
            _LOGGER.warning("Could not ask %s to report with %s: %s", vehicle.name, entity, err)

    def action(self, action: str) -> tuple[str, str] | None:
        """A tap on the question's answer: (charger id, car id or ``guest``), when it is one."""
        prefix = f"{ACTION_PAIR}_"
        if not action.startswith(prefix):
            return None
        rest = action[len(prefix) :]
        for cid in self.household.chargers:
            if rest.startswith(f"{cid}_"):
                who = rest[len(cid) + 1 :]
                if who in (OCCUPANT_GUEST, OCCUPANT_ALLOWED) or who in self.household.vehicles:
                    return cid, who
        return None

    async def async_set(self, charger_id: str, who: str | None) -> None:
        """The household says who is at a charger: a car, the guest, or (None) find it again."""
        household = self.household
        charger = household.chargers[charger_id]
        if household.recognition.steers:
            # A correction on the charger's side (N6, 2.5.2b32): a car, a guest, allowed this time, or no car here. It
            # holds until the cable is out; the car's own later report that it is elsewhere wins (D10).
            answer = {OCCUPANT_ALLOWED: "allow", OCCUPANT_GUEST: "guest", None: "none"}.get(who, who)
            household.events.add(household.now(), "recognition", what="answer", charger=charger.name, by=answer)
            household.recognition.correct(charger_id, str(answer))
            household.async_save()
            await household.async_recalculate(force=True)
            return
        current = charger.occupant
        was = household.vehicles.get(str(current)) if current not in (None, OCCUPANT_GUEST) else None
        if was is not None and self.floats(was):
            self._unpair(was)
        charger.occupant = None
        if who == OCCUPANT_ALLOWED:
            # Let this car charge until it is unplugged (2.5.2b28): no car of the household, and no guest.
            charger.allowed = True
            household.events.add(household.now(), "hold_allowed", charger=charger.name)
        elif who == OCCUPANT_GUEST:
            charger.occupant = OCCUPANT_GUEST
            charger.found_by = "chosen"
            await household.guest.async_set_input(GUEST_CHARGER, charger_id)
        elif who is not None:
            vehicle = household.vehicles[who]
            if self.floats(vehicle):
                self._pair(vehicle, charger, "chosen")
        if charger.asked:
            charger.asked = False
            await household.notifier.clear(tag_for("pair", charger_id))
        self._asked[charger_id] = household.now()
        household.async_save()
        await household.async_recalculate(force=True)


# ----------------------------------------------------------------------
# The new car recognition (2.5.2b32, PLANREGLER regel 34-37): identify.py (the frozen model, revision 16) fed with
# every reading. It runs in the shadow for every household and says where it would have decided otherwise
# ("shadow_differs"), scores itself against what happened after, and steers only with "Ny bil-genkendelse" on.

# A difference between the shadow and today counts once it has lasted this long (both have their own short delays).
SHADOW_HOLD = timedelta(minutes=3)
# A case left without proof this long is dropped.
CASE_EXPIRE = timedelta(hours=24)
# The recommendation: this many days in the shadow with no case where the shadow was wrong and today right, and at
# least this many cases settled by proof.
SCORE_DAYS = timedelta(days=14)
SCORE_MIN = 3
# The proof that a car is at a charger: its battery rose this much while the charger delivered, or its own plug and
# the charger's went out within this of each other.
PROOF_SOC = 2.0
PROOF_UNPLUG = timedelta(seconds=90)
# No car of the household rose while the charger delivered this long: not one of ours.
PROOF_FOREIGN = timedelta(minutes=40)
# The raw readings kept for the support file (enough to replay a decision).
INPUTS_KEEP = timedelta(hours=48)
# Test opsætning's findings from what the cars and chargers reported (PLAN.md §4.1; 2.5.2b33).
# lag_exceeded: a car's and its charger's plug-in edges at most this far apart are one plug-in; the later one is late
# when it came more than its table's lag and this much (at least the lag again) after the earlier one.
EDGE_WINDOW_S = 20 * 60.0
LATE_MARGIN_S = 60.0
# The measured lag a sensor is given at the most (s): beyond that it is no plug-in of the same car.
LAG_MOST_S = 20 * 60.0
# contradiction: "not plugged in" while the same device charges, for at least this long, this many times in a week.
CONTRA_S = 120.0
CONTRA_TIMES = 3
# no_zone: the car charged at a household charger while its location said it was not at the charger's place, on this
# many days in two weeks.
NO_ZONE_DAYS = 3
SEEN_KEEP = timedelta(days=14)
FINDING_WEEK = timedelta(days=7)
INPUTS_MAX = 20000
LOG_KEEP = 400
# What the model logs is written to the timeline while it steers (the rest is in the support file).
TIMELINE_KINDS = ("match", "hands_off", "unmatch", "unmatch_car", "hold", "release", "refrain", "override", "answer")
# Why the model keeps its hands off a car it would control ("Styres ikke nu").
HANDS_OFF_WHY = ("assumed", "place_unknown", "occupant_unknown", "unconfirmed", "evidence_due", "waiting_other_charger")


def _epoch(moment: datetime) -> float:
    return moment.timestamp()


class Recognition:
    """The adapter between Home Assistant and ``identify.Model``: profile, readings, and (when it steers) the levers."""

    def __init__(self, household: Household) -> None:
        self.household = household
        self.model: Any = None
        self.roles: dict[str, list[tuple[str, str, str]]] = {}
        self.inputs: deque[list[Any]] = deque(maxlen=INPUTS_MAX)
        self.since: datetime | None = None
        self.cases: list[dict[str, Any]] = []
        self.counts: dict[str, int] = {}
        self.memory: dict[str, Any] = {}
        self._differ: dict[str, dict[str, Any]] = {}
        self._unsub: list[Callable[[], None]] = []
        self._timer: Callable[[], None] | None = None
        self._act_i = 0
        self._log_i = 0
        self._plans: dict[str, str | None] = {}
        self._snap: dict[str, Any] = {}
        self._soc: dict[str, list[tuple[float, float]]] = {}
        self._unplugs: dict[str, float] = {}
        self._flow_since: dict[str, float] = {}
        self._hands_off_s: dict[str, float] = {}
        self._hands_off_at: dict[str, float] = {}
        self._lags: dict[str, float] = {}
        self._steered: bool = False
        # Red team 15's findings, outside the frozen model (PLAN.md §10): the car's own lever at home (R1), the silent
        # car beside a sleeping one (R8), an exact plug-in while another charger here has not reported (R11).
        self._own: dict[str, str] = {}
        self._asleep_done: dict[str, float] = {}
        self._vetoed: dict[str, list[dict[str, Any]]] = {}
        # What the supply guard last set at each charger (A, None: lifted), as the model was told (2.5.2b33).
        self._guards: dict[str, float | None] = {}
        # Test opsætning's progress line, counted once a day (2.5.2b33).
        self._progress: tuple[Any, dict[str, int]] | None = None
        # What the readings showed for Test opsætning (2.5.2b33): the last value of each reading and since when, the
        # plug-in edges, a sensor's late reports [(epoch, s)], contradictions per device [epoch], and the days a car
        # charged at home with its location elsewhere.
        self._last: dict[tuple[str, str], tuple[Any, float]] = {}
        self._edges: dict[str, tuple[str, str, float]] = {}
        self.late: dict[str, list[list[float]]] = {}
        self.contra: dict[str, list[float]] = {}
        self._contra_on: dict[str, float] = {}
        self.no_zone: dict[str, list[str]] = {}

    @property
    def hass(self) -> HomeAssistant:
        return self.household.hass

    @property
    def steers(self) -> bool:
        """ "Ny bil-genkendelse (beta)" is on, and the model runs: it decides which car is where, and the levers."""
        return self.model is not None and bool(self.household.settings.get(SET_RECOGNITION))

    # ------------------------------------------------------------------
    # Storage: the shadow's own record, and the model's memory over a restart (its pairings and holds).

    def load(self, stored: Any) -> None:
        if not isinstance(stored, dict):
            return
        since = dt_util.parse_datetime(str(stored.get("since") or ""))
        self.since = since
        cases = stored.get("cases")
        self.cases = [case for case in cases if isinstance(case, dict)][-200:] if isinstance(cases, list) else []
        counts = stored.get("counts")
        self.counts = (
            {str(k): int(v) for k, v in counts.items() if isinstance(v, int)} if isinstance(counts, dict) else {}
        )
        memory = stored.get("memory")
        self.memory = dict(memory) if isinstance(memory, dict) else {}
        hands = stored.get("hands_off")
        if isinstance(hands, dict):
            self._hands_off_s = {str(k): float(v) for k, v in hands.items() if isinstance(v, int | float)}
        seen = stored.get("seen")
        if isinstance(seen, dict):
            late, contra, no_zone = seen.get("late"), seen.get("contra"), seen.get("no_zone")
            if isinstance(late, dict):
                self.late = {
                    str(k): [
                        [float(a), float(b)] for a, b in v if isinstance(a, int | float) and isinstance(b, int | float)
                    ]
                    for k, v in late.items()
                    if isinstance(v, list) and all(isinstance(i, list) and len(i) == 2 for i in v)
                }
            if isinstance(contra, dict):
                self.contra = {
                    str(k): [float(a) for a in v if isinstance(a, int | float)]
                    for k, v in contra.items()
                    if isinstance(v, list)
                }
            if isinstance(no_zone, dict):
                self.no_zone = {str(k): [str(d) for d in v] for k, v in no_zone.items() if isinstance(v, list)}
        lags = stored.get("lags")
        if isinstance(lags, dict):
            self._lags = {
                str(k): float(v) for k, v in lags.items() if isinstance(v, int | float) and 0 < v <= LAG_MOST_S
            }

    def to_store(self) -> dict[str, Any]:
        return {
            "since": self.since.isoformat() if self.since else None,
            "cases": self.cases[-200:],
            "counts": self.counts,
            "memory": self._memory_now() if self.model is not None else self.memory,
            "hands_off": {k: round(v) for k, v in self._hands_off_s.items()},
            "seen": {"late": self.late, "contra": self.contra, "no_zone": self.no_zone},
            "lags": {k: round(v, 1) for k, v in self._lags.items()},
        }

    def _memory_now(self) -> dict[str, Any]:
        """The model's pairings and holds: given back to it after a restart (nothing of the user's is deleted)."""
        m = self.model
        pairs = {c: s.occupant for c, s in m.chs.items() if s is not None and s.firm and s.occupant in m.p.cars}
        return {"pairs": pairs, "holds": sorted(m.holding)}

    # ------------------------------------------------------------------
    # The profile: what the household gave EV Planner decides the car's and the charger's class (P1-P3).

    def _sensor(self, entity: str | None) -> Any:
        if not entity:
            return None
        lag, push, _slower = entity_lag(self.hass, entity)
        return identify.Sensor(lag=self._lags.get(entity, lag), push=push)

    def profile(self) -> Any:
        household = self.household
        sites = {
            site_id: identify.SiteProfile(id=site_id, other_charge_points=household.other_points(site_id))
            for site_id in household.sites
        }
        cars = {}
        for vid, vehicle in household.vehicles.items():
            place = vehicle.home_entity
            proxy = bool(place) and (str(place).startswith("person.") or entity_platform(self.hass, place) in PHONES)
            lever = None
            if vehicle.car_control_entity:
                keeps = household._lever_keeps(vehicle)
                lever = {"start": True, "stop": True, "stop_effect": "limit" if keeps else "pause"}
            plug = self._sensor(vehicle.connected_entity)
            cars[vid] = identify.CarProfile(
                id=vid,
                plug=plug,
                charging=self._sensor(vehicle.charging_entity),
                power=self._sensor(vehicle.power_entity),
                soc=self._sensor(vehicle.soc_entity),
                # R0-A: a car without a location of its own is placed by the adapter at its charger's place when it
                # says it is plugged in (as today), so a location reading it always has.
                location=None if proxy else (self._sensor(place) if place else identify.Sensor(lag=1.0, push=True)),
                location_proxy=proxy,
                location_home=SITE_HOME if place and str(place).startswith("binary_sensor.") else None,
                refresh_s=120.0 if vehicle.refresh_entity else None,
                lever=lever,
            )
        chargers = {}
        for cid, charger in household.chargers.items():
            switch = charger.switch_entity
            zero = household.zero_amp_entity(charger)
            kind = stop_kind(self.hass, switch)
            pause = "resumable" if zero else {"pause": "resumable", "cut": "cut", "ends": "ends"}.get(kind or "")
            blind = not (charger.connected_entity or charger.power_entity)
            chargers[cid] = identify.ChargerProfile(
                id=cid,
                site=household.site_key(charger.config.get(CONF_SITE)),
                # R0-B: a charger with nothing to read shows its own car's plug (the adapter feeds it).
                plug=self._sensor(charger.connected_entity) if not blind else identify.Sensor(lag=1.0, push=True),
                power=self._sensor(charger.power_entity),
                pause=pause,
                start=bool(switch or zero),
                budget=pause_budget(self.hass, switch),
                hold_unknown=cid in (household.settings.get(SET_HOLD_UNKNOWN) or []) and pause in ("resumable", "cut"),
                open_place=household.charger_open(charger),
            )
        return identify.Profile(sites=sites, cars=cars, chargers=chargers)

    # ------------------------------------------------------------------
    # Start: the model with its memory, every entity read once, then every change as it comes.

    async def async_start(self) -> None:
        household = self.household
        now = dt_util.now()
        self.since = self.since or now
        try:
            self.model = identify.Model(self.profile())
        except Exception:  # a setup the model cannot take: the shadow is off, and today's way decides
            _LOGGER.exception("The new car recognition could not start")
            self.model = None
            return
        self._roles()
        t = _epoch(now)
        self._feed(t, {"k": "restart"})
        pairs = self.memory.get("pairs") if isinstance(self.memory.get("pairs"), dict) else None
        if pairs is None:
            # Migration (2.5.2b32): today's pairings are the model's memory; nothing is deleted.
            pairs = {
                cid: charger.occupant
                for cid, charger in household.chargers.items()
                if charger.occupant in household.vehicles
            }
        for cid, vid in pairs.items():
            if cid in household.chargers and vid in household.vehicles:
                self._feed(t, {"k": "pair", "car": vid, "charger": cid})
        holds = self.memory.get("holds") if isinstance(self.memory.get("holds"), list) else None
        if holds is None:
            holds = [cid for cid, charger in household.chargers.items() if charger.hold_sent]
        for cid in holds:
            if cid in household.chargers:
                self.model.holding.add(cid)
                self.model.sent[(cid, "pause")] = "off"
        for entity in self.roles:
            self._read(entity, self.hass.states.get(entity), t)
        self._synthetic(t)
        self._unsub.append(async_track_state_change_event(self.hass, list(self.roles), self._handle))
        self._after(t)

    def stop(self) -> None:
        while self._unsub:
            self._unsub.pop()()
        if self._timer is not None:
            self._timer()
            self._timer = None

    def _roles(self) -> None:
        roles: dict[str, list[tuple[str, str, str]]] = {}

        def add(entity: str | None, kind: str, dev: str, role: str) -> None:
            if entity:
                roles.setdefault(entity, []).append((kind, dev, role))

        for vid, vehicle in self.household.vehicles.items():
            add(vehicle.connected_entity, "car", vid, "plug")
            add(vehicle.charging_entity, "car", vid, "charging")
            add(vehicle.power_entity, "car", vid, "power")
            add(vehicle.soc_entity, "car", vid, "soc")
            if vehicle.home_entity and self.model.p.cars[vid].location is not None:
                add(vehicle.home_entity, "car", vid, "location")
            add(vehicle.car_control_entity, "car", vid, "lever")
        for cid, charger in self.household.chargers.items():
            add(charger.connected_entity, "charger", cid, "plug")
            add(charger.power_entity, "charger", cid, "power")
            add(charger.switch_entity, "charger", cid, "lever")
        self.roles = roles

    # ------------------------------------------------------------------
    # Readings

    @callback
    def _handle(self, event: Event[EventStateChangedData]) -> None:
        if self.model is None:
            return
        t = _epoch(dt_util.now())
        self._read(event.data["entity_id"], event.data["new_state"], t)
        self._synthetic(t)
        self._after(t)

    def _read(self, entity: str, state: State | None, t: float) -> None:
        for kind, dev, role in self.roles.get(entity, []):
            sig = self._signal(kind, dev, role, entity, state)
            if sig is not None:
                self._feed(t, sig)
                self._observe(kind, dev, role, entity, sig["v"], t)
                if kind == "car" and role == "soc" and sig["v"] is not None:
                    self._soc.setdefault(dev, []).append((t, float(sig["v"])))
                    self._soc[dev] = self._soc[dev][-50:]

    def _signal(self, kind: str, dev: str, role: str, entity: str, state: State | None) -> dict[str, Any] | None:
        household = self.household
        raw = None if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, "") else state.state
        if kind == "car":
            vehicle = household.vehicles[dev]
            if role == "plug":
                return {"k": "car", "id": dev, "s": "plug", "v": household._read_plug(vehicle, entity)}
            if role == "charging":
                unit = state.attributes.get("unit_of_measurement") if state is not None else None
                charging = read_charging(raw, unit, charging_map(self.hass, entity))
                word: str | None
                if charging is None:
                    word = None
                elif charging:
                    word = "charging"
                else:
                    plug = None if vehicle.connected_entity else household._read_plug(vehicle, entity)
                    word = "disconnected" if plug is False else "withheld" if plug is True else "idle"
                return {"k": "car", "id": dev, "s": "charging", "v": word}
            if role == "power":
                kw = power_kw(state)
                return {"k": "car", "id": dev, "s": "power", "v": None if kw is None else (kw, None)}
            if role == "soc":
                return {"k": "car", "id": dev, "s": "soc", "v": number_of(state)}
            if role == "location":
                return {"k": "car", "id": dev, "s": "location", "v": self._place(entity, raw)}
            if role == "lever":
                unavailable = state is None or state.state == STATE_UNAVAILABLE
                return {"k": "car", "id": dev, "s": "lever", "v": None if unavailable else (raw or "unknown")}
            return None
        charger = household.chargers[dev]
        if role == "plug":
            return {"k": "charger", "id": dev, "s": "plug", "v": household._read_plug(charger, entity)}
        if role == "power":
            kw = power_kw(state)
            return {"k": "charger", "id": dev, "s": "power", "v": None if kw is None else (kw, None)}
        if role == "lever":
            if raw is None:
                return None
            on = raw == STATE_ON
            if inverted_switch(self.hass, entity):
                on = not on
            return {"k": "charger", "id": dev, "s": "lever", "v": "on" if on else "off"}
        return None

    # ------------------------------------------------------------------
    # What the readings show, for Test opsætning (PLAN.md §4.1; 2.5.2b33): measured from what EV Planner reads anyway.

    def _observe(self, kind: str, dev: str, role: str, entity: str, value: Any, t: float) -> None:
        """A reading: kept with since when it holds; a plug-in edge is matched with the other side's (lag_exceeded)."""
        key = (dev, role)
        before = self._last.get(key)
        if before is None or before[0] != value:
            self._last[key] = (value, t)
        if role != "plug" or value is not True or before is None or before[0] is not False:
            return
        # A plug-in edge (not plugged -> plugged; not from unknown, as after a restart).
        self._edges[entity] = (kind, dev, t)
        household = self.household
        if kind == "car":
            vehicle = household.vehicles.get(dev)
            charger = household.chargers.get(vehicle.charger_id or "") if vehicle is not None else None
            pairs = [charger.connected_entity] if charger is not None and charger.connected_entity else []
        else:
            pairs = [
                str(v.connected_entity)
                for v in household.vehicles.values()
                if v.connected_entity and v.charger_id == dev
            ]
        near = [
            (other, self._edges[other][2])
            for other in pairs
            if other in self._edges and 0 <= t - self._edges[other][2] <= EDGE_WINDOW_S
        ]
        if len(near) != 1:
            return  # none, or two cars at once: not one plug-in
        _other, earlier = near[0]
        late_by = t - earlier
        lag = self._lags.get(entity) or entity_lag(self.hass, entity)[0]
        if late_by <= lag + max(LATE_MARGIN_S, lag):
            return
        self.late.setdefault(entity, []).append([round(t, 1), round(late_by, 1)])
        self.late[entity] = self.late[entity][-20:]
        # The lag is raised to what was seen (PLAN.md §4.1: "den er sat op"): the model waits longer for it from now on.
        measured = min(LAG_MOST_S, late_by)
        if measured > self._lags.get(entity, 0.0):
            self._lags[entity] = measured
            self._raise_lag(kind, dev, entity, measured)
        self.household.async_save(60)

    def _raise_lag(self, kind: str, dev: str, entity: str, lag: float) -> None:
        if self.model is None:
            return
        profile = self.model.p.cars.get(dev) if kind == "car" else self.model.p.chargers.get(dev)
        if profile is None:
            return
        for kind_, dev_, role in self.roles.get(entity, []):
            if (kind_, dev_) != (kind, dev):
                continue
            sensor = getattr(profile, "plug" if role == "plug" else role, None)
            if sensor is not None and hasattr(sensor, "lag") and sensor.lag < lag:
                sensor.lag = lag

    def _observe_tick(self, now: datetime, t: float) -> None:
        """Once a minute: a device whose two sensors contradict each other, and a car charging at home whose location
        says elsewhere (no zone for the place)."""
        household = self.household
        changed = False
        for vid, vehicle in household.vehicles.items():
            plug = self._last.get((vid, "plug"))
            if vehicle.connected_entity and vehicle.charging_entity != vehicle.connected_entity:
                charging = self._last.get((vid, "charging"))
                power = self._last.get((vid, "power"))
                draws = (charging is not None and charging[0] == "charging") or (
                    power is not None and isinstance(power[0], tuple) and power[0][0] >= 1.0
                )
                since = max(
                    [plug[1] if plug else t]
                    + [item[1] for item in (charging, power) if item is not None and item[0] is not None]
                )
                changed |= self._contradiction(vid, plug is not None and plug[0] is False and draws, since, t)
            changed |= self._charged_elsewhere(now, vid, vehicle)
        for cid in household.chargers:
            plug, power = self._last.get((cid, "plug")), self._last.get((cid, "power"))
            flows = power is not None and isinstance(power[0], tuple) and power[0][0] >= 1.0
            since = max(plug[1] if plug else t, power[1] if power else t)
            changed |= self._contradiction(cid, plug is not None and plug[0] is False and flows, since, t)
        if changed:
            household.async_save(60)

    def _contradiction(self, dev: str, now_contra: bool, since: float, t: float) -> bool:
        """One contradiction counted once it has held ``CONTRA_S``; True when one was counted."""
        if not now_contra:
            self._contra_on.pop(dev, None)
            return False
        if dev in self._contra_on or t - since < CONTRA_S:
            return False
        self._contra_on[dev] = t
        self.contra.setdefault(dev, []).append(round(t, 1))
        self.contra[dev] = self.contra[dev][-20:]
        return True

    def _charged_elsewhere(self, now: datetime, vid: str, vehicle: Vehicle) -> bool:
        """The car says it is plugged in and charges, its charger says a car and gives power, and the car's location says
        it is not at the charger's place (no zone for it): a day counted for ``no_zone``."""
        place = self._last.get((vid, "location"))
        entity = vehicle.home_entity
        if place is None or place[0] is None or not entity or entity.startswith("binary_sensor."):
            return False
        household = self.household
        charger = household.chargers.get(vehicle.charger_id or "")
        if charger is None or vehicle.connected is not True or not household.is_charging(vehicle):
            return False
        plug, power = self._last.get((charger.charger_id, "plug")), self._last.get((charger.charger_id, "power"))
        flows = power is not None and isinstance(power[0], tuple) and power[0][0] >= 1.0
        site = household.pairing.site_of(charger)
        if (plug is not None and plug[0] is False) or not flows or site is None or place[0] == site.site_id:
            return False
        day = dt_util.as_local(now).date().isoformat()
        days = self.no_zone.setdefault(vid, [])
        if day in days:
            return False
        days.append(day)
        self.no_zone[vid] = days[-14:]
        return True

    def _seen_checks(self, now: datetime) -> list[dict[str, Any]]:
        """lag_exceeded (WARN), contradiction (WARN) and no_zone (INFO), from what was seen (PLAN.md §4.1)."""
        household = self.household
        out: list[dict[str, Any]] = []
        week = _epoch(now - FINDING_WEEK)
        names = {
            **{k: v.name for k, v in household.vehicles.items()},
            **{k: c.name for k, c in household.chargers.items()},
        }
        for entity, items in self.late.items():
            recent = [late for at, late in items if at >= week]
            devs = [dev for _kind, dev, _role in self.roles.get(entity, [])]
            if recent and devs:
                name = names.get(devs[0], devs[0])
                out.append(
                    {
                        "key": "lag_exceeded",
                        "state": "warn",
                        "name": name,
                        "vars": {"minutes": max(1, round(max(recent) / 60))},
                    }
                )
        for dev, times in self.contra.items():
            n = sum(1 for at in times if at >= week)
            if n >= CONTRA_TIMES and dev in names:
                out.append({"key": "contradiction", "state": "warn", "name": names[dev], "vars": {"n": n}})
        cut = dt_util.as_local(now - SEEN_KEEP).date().isoformat()
        for vid, days in self.no_zone.items():
            n = sum(1 for day in days if day >= cut)
            if n >= NO_ZONE_DAYS and vid in household.vehicles:
                out.append({"key": "no_zone", "state": "info", "name": names[vid], "vars": {"days": n}})
        return out

    def _place(self, entity: str, raw: str | None) -> str | None:
        """A site id, "away", or None (not known)."""
        if raw is None:
            return None
        if entity.startswith("binary_sensor."):
            return SITE_HOME if raw == STATE_ON else "away"
        for site in self.household.sites.values():
            if place_matches(self.hass, site, raw) is True:
                return site.site_id
        return "away"

    def _synthetic(self, t: float) -> None:
        """R0-A and R0-B (the owner's D15): where no sensor can tell, the setup does. A car without a location of its
        own is at its charger's place when it says it is plugged in; a charger with nothing to read shows its own car's
        plug."""
        household, m = self.household, self.model
        for vid, vehicle in household.vehicles.items():
            if vehicle.home_entity:
                continue
            plugged = m._car_plug(vid)
            charger = household.chargers.get(vehicle.fixed_charger or "")
            site = household.site_key(charger.config.get(CONF_SITE)) if charger is not None else SITE_HOME
            want = site if plugged is True else None
            if plugged is True and m.r[(vid, "location")].value != want:
                self._feed(t, {"k": "car", "id": vid, "s": "location", "v": want})
        for cid, charger in household.chargers.items():
            if charger.connected_entity or charger.power_entity:
                continue
            own = [v for v in household.vehicles.values() if v.fixed_charger == cid]
            plugs = [m._car_plug(v.vehicle_id) for v in own]
            value = True if any(p is True for p in plugs) else False if own and all(p is False for p in plugs) else None
            if m.r[(cid, "plug")].value != value:
                self._feed(t, {"k": "charger", "id": cid, "s": "plug", "v": value})

    def _feed(self, t: float, sig: dict[str, Any]) -> None:
        self.inputs.append([round(t, 1), sig])
        try:
            self.model.feed(t, sig)
        except Exception:  # never let the model take EV Planner down: today's way goes on
            _LOGGER.exception("The new car recognition failed on %s", sig.get("k"))

    def refresh_profile(self) -> None:
        """The household's settings that are part of the profile, as they are now (hold, open place, other points)."""
        if self.model is None:
            return
        household = self.household
        for cid, charger in household.chargers.items():
            ch = self.model.p.chargers.get(cid)
            if ch is None:
                continue
            ch.hold_unknown = cid in (household.settings.get(SET_HOLD_UNKNOWN) or []) and ch.pause in (
                "resumable",
                "cut",
            )
            ch.open_place = household.charger_open(charger)
        for site_id, site in self.model.p.sites.items():
            site.other_charge_points = household.other_points(site_id)
        self.tick(dt_util.now())

    def plan(self, vehicle_id: str, control: str | None) -> None:
        """What the plan wants for the car, for the model to act on (only while it steers)."""
        if self.model is None or vehicle_id not in self.model.p.cars:
            return
        want = {CONTROL_CHARGE: "charge", CONTROL_PAUSE: "pause"}.get(str(control)) if self.steers else None
        if self._plans.get(vehicle_id, "-") == want:
            return
        self._plans[vehicle_id] = want
        t = _epoch(dt_util.now())
        self._feed(t, {"k": "plan", "id": vehicle_id, "v": want})
        self._after(t)

    def guard(self, entity: str, amps: float | None, *, own: bool = False) -> None:
        """The supply guard (or EVP's own pause by 0 A) set a current, or lifted it (None), at a charger (2.5.2b33): the
        model is told it is EVP's own lever (A6), so its 0 A is no "the charger gives nothing", its step up from 0 A is
        EVP's start, and a pause the model holds on the same lever is sent again (K4) instead of read as someone else's
        start. In the shadow too, so the shadow is not wrong for it. ``own``: the model's own command, which it knows;
        it only lifts a 0 A the model was told of before (today's pause, before the recognition was turned on)."""
        if self.model is None:
            return
        household = self.household
        targets: set[str] = set()
        for cid, charger in household.chargers.items():
            if cid not in self.model.p.chargers:
                continue
            supply = household.supplies[household.pairing.site_of(charger).site_id]
            knobs = {household.zero_amp_entity(charger), charger.config.get(CONF_CURRENT_ENTITY)}
            if any(knob and entity in (knob, supply.knob(str(knob))) for knob in knobs):
                targets.add(cid)
        for vehicle in household.vehicles.values():
            car_current = vehicle.config.get(CONF_CURRENT_ENTITY)
            if (
                car_current
                and vehicle.charger_id in self.model.p.chargers
                and entity in (car_current, household.supply_of(vehicle).knob(str(car_current)))
            ):
                targets.add(str(vehicle.charger_id))
        if not targets:
            return
        t = _epoch(dt_util.now())
        fed = False
        for cid in sorted(targets):
            if own and (self._guards.get(cid) != 0 or not amps):
                continue
            value = None if own else amps
            if cid in self._guards and self._guards[cid] == value:
                continue  # renewed (Easee's time limit), nothing new
            self._guards[cid] = value
            self._feed(t, {"k": "guard", "id": cid, "v": value})
            fed = True
        if fed:
            self._after(t)

    def correct(self, charger_id: str, who: str) -> None:
        """A correction on the charger's page in the panel (N6): a car, "guest", "allow" or "none" (no car here)."""
        if self.model is None or charger_id not in self.model.p.chargers:
            return
        t = _epoch(dt_util.now())
        self._feed(t, {"k": "answer", "charger": charger_id, "v": who, "panel": True})
        self._resolve_by_answer(charger_id, who, t)
        self._after(t)

    @callback
    def tick(self, now: datetime) -> None:
        """Every minute: time passes for the model (its own timers come on time too), and the shadow is scored."""
        if self.model is None:
            return
        t = _epoch(now)
        try:
            self.model.advance(t)
        except Exception:
            _LOGGER.exception("The new car recognition failed to advance")
        try:
            self._observe_tick(now, t)
        except Exception:  # Test opsætning's findings never cost the tick
            _LOGGER.exception("Test opsætning's findings could not be updated")
        self._after(t)

    @callback
    def _due(self, _now: datetime) -> None:
        self._timer = None
        self.tick(dt_util.now())

    def _after(self, t: float) -> None:
        """After the model has evaluated: its next timer, its actions, the shadow's comparison and the timeline."""
        m = self.model
        if m is None:
            return
        self._asleep_step(t)
        try:
            due = m.next_due()
        except Exception:
            due = None
        if self._timer is not None:
            self._timer()
            self._timer = None
        if due is not None and due < INF:
            self._timer = async_track_point_in_utc_time(
                self.hass, self._due, dt_util.utc_from_timestamp(max(due, t) + 0.05)
            )
        steers = self.steers
        if steers != self._steered:
            self._steered = steers
            if not steers:
                self._plans.clear()
        actions = m.actions[self._act_i :]
        self._act_i = len(m.actions)
        if steers:
            for action in actions:
                if not self._veto(action):
                    self._act(action)
            self._unveto()
            self._own_step()
        self._timeline(t, steers)
        snap = m.snapshot()
        changed = snap != self._snap
        self._snap = snap
        self._count_hands_off(t, snap)
        if steers:
            if changed:
                self.household.schedule_recalculate()
        else:
            self._compare(t, snap)
        self._settle_cases(t)

    def _act(self, action: dict[str, Any]) -> None:
        self.household.config_entry.async_create_task(
            self.hass, self.household.async_recognition_act(action), f"{DOMAIN} recognition"
        )

    # R11: a pairing made by an exact plug-in is not acted on while another charger at the place, whose plug entity is
    # polled, has not reported since that plug-in (the car may be in it): its commands wait, as hands off.

    def _edge_too_soon(self, charger_id: str) -> bool:
        """A pairing by an exact plug-in, while another charger at the place with a polled plug entity has not
        reported since (its lag), or has reported a car since that no car of the household explains: the car may be in
        that one (red team 15, R11). Hands off until it is told."""
        m = self.model
        s = m.chs.get(charger_id)
        if s is None or not s.firm or s.by != "edge":
            return False
        site = m.p.chargers[charger_id].site
        for c2, ch2 in m.p.chargers.items():
            if c2 == charger_id or ch2.site != site or ch2.plug is None or _live(ch2.plug):
                continue
            s2 = m.chs.get(c2)
            if s2 is not None and s2.firm and s2.occupant in m.p.cars:
                continue  # (another car of the household is in it: it explains its car)
            rd = m.r[(c2, "plug")]
            silent = rd.arr < s.start and m.now < s.start + ch2.plug.lag + identify.SETTLE
            shows = rd.value is True and rd.first1 >= s.start - ch2.plug.lag - identify.SETTLE
            if silent or shows:
                return True
        return False

    def _held_back(self, charger_id: str) -> str | None:
        """The car whose charger's pairing waits for another charger here (R11), if any."""
        if charger_id in self._vetoed:
            s = self.model.chs.get(charger_id)
            return s.occupant if s is not None else None
        return None

    def _veto(self, action: dict[str, Any]) -> bool:
        if action.get("kind") != "command":
            return False
        target = str(action.get("target") or "")
        if action.get("lever") == "pause" and target in self.model.p.chargers and target in self._vetoed:
            self._vetoed[target].append(action)
            return True
        if (
            action.get("lever") == "pause"
            and str(action.get("reason") or "").startswith("plan")
            and target in self.model.p.chargers
            and self._edge_too_soon(target)
        ):
            self._vetoed[target] = [action]
            return True
        if action.get("lever") == "car" and action.get("reason") == "one_lever":
            # (the car's own lever is not given back for a charger pause that waits)
            held = {self._held_back(c) for c in self._vetoed}
            if target in held:
                for c in self._vetoed:
                    if self._held_back(c) == target:
                        self._vetoed[c].append(action)
                return True
        return False

    def _unveto(self) -> None:
        m = self.model
        for c in list(self._vetoed):
            if self._edge_too_soon(c):
                # (the car's own lever, held for the plan's pause, is given back when its plan says charge)
                x = self._held_back(c)
                if x is not None and m.plan.get(x) == "charge":
                    keep = []
                    for action in self._vetoed[c]:
                        if action.get("lever") == "car" and action.get("value") == "on":
                            self._act(action)
                        else:
                            keep.append(action)
                    self._vetoed[c] = keep
                continue
            queued = self._vetoed.pop(c)
            for action in queued:
                key = (action["target"], action["lever"])
                if m.sent.get(key) == action["value"]:
                    self._act(action)

    # R1: D12's own-lever clause where the model keeps its hands off for want of a charger the car may be in: a car
    # that says itself, live, that it is plugged in, and whose own place says it is at a household place, follows its
    # plan by its own switch (as a car at a charge point EV Planner does not see is, the owner's D15).

    def _own_lever_home(self, x: str) -> bool:
        m = self.model
        cs, cp = m.cars.get(x), m.p.cars[x]
        if cs is None or cs.manual or not (cp.lever and cp.lever.get("stop")):
            return False
        if not _live(cp.plug or cp.charging) or not m._reports(x) or cp.plug_only_with_energy:
            return False
        if m._car_plug(x) is not True or m._sensor_unknown(x) or m._evidence_due(x) is not None:
            return False
        return m._x_site(x, cs.start, cs.obs0) in m.p.sites

    def _own_step(self) -> None:
        m = self.model
        for x in m.p.cars:
            route, why = m.may_control(x)
            want = m.plan.get(x)
            use = route is None and why in HANDS_OFF_WHY and want in ("pause", "charge") and self._own_lever_home(x)
            sent = self._own.get(x)
            if use:
                value = "off" if want == "pause" else ("on" if sent == "off" else None)
                if value is not None and value != sent:
                    self._own[x] = value
                    self._act(
                        {
                            "kind": "command",
                            "target": x,
                            "lever": "car",
                            "value": value,
                            "reason": "plan(own_lever_home)",
                            "car": x,
                        }
                    )
            elif sent is not None:
                self._own.pop(x)
                if sent == "off" and m.sent.get((x, "car")) != "off":
                    self._act(
                        {"kind": "command", "target": x, "lever": "car", "value": "on", "reason": "give_back", "car": x}
                    )

    # R8: a car that reports nothing is the car in a charger the model cannot decide, when every other car that may be
    # in it is asleep (its own switch there, its own cable unknown now, its last cable report "unplugged": a plug-in
    # wakes a car, so it cannot be this one). Told to the model as a correction on the charger's side.

    def _asleep(self, y: str) -> bool:
        m = self.model
        rd = m.r[(y, "plug_own")]
        return bool(
            m.p.cars[y].lever is not None
            and rd.value is None
            and rd.known is False
            and m.r[(y, "lever")].value is not None
            and y not in m.lever_away
        )

    def _asleep_step(self, t: float) -> None:
        m = self.model
        for c, s in m.chs.items():
            if s is None or s.firm or not s.hands_off or self._asleep_done.get(c) == s.start:
                continue
            try:
                cands, _ev = m._candidates(c, s)
            except Exception:
                continue
            silent = [x for x in cands if not m._reports(x)]
            others = [x for x in cands if m._reports(x)]
            if len(silent) == 1 and others and all(self._asleep(y) for y in others):
                self._asleep_done[c] = s.start
                self._feed(t, {"k": "answer", "charger": c, "v": silent[0], "panel": True})
                self.household.events.add(
                    dt_util.now(),
                    "recognition",
                    what="asleep",
                    charger=self.household.chargers[c].name,
                    vehicle=self.household.vehicles[silent[0]].name,
                )

    def _timeline(self, t: float, steers: bool) -> None:
        log = self.model.log
        new = log[self._log_i :]
        self._log_i = len(log)
        if len(log) > 4 * LOG_KEEP:
            del log[: len(log) - LOG_KEEP]
            self._log_i = len(log)
        if not steers:
            return
        vehicles, chargers = self.household.vehicles, self.household.chargers
        for entry in new:
            if entry.get("kind") not in TIMELINE_KINDS:
                continue
            car = vehicles.get(str(entry.get("car") or ""))
            charger = chargers.get(str(entry.get("charger") or ""))
            self.household.events.add(
                dt_util.now(),
                "recognition",
                what=entry.get("kind"),
                vehicle=car.name if car else None,
                charger=charger.name if charger else None,
                by=entry.get("by") or entry.get("why") or entry.get("how"),
            )

    # ------------------------------------------------------------------
    # What the model says, for the household (when it steers)

    def car(self, vehicle_id: str) -> dict[str, Any]:
        return dict((self._snap.get("cars") or {}).get(vehicle_id) or {})

    def charger(self, charger_id: str) -> dict[str, Any]:
        return dict((self._snap.get("chargers") or {}).get(charger_id) or {})

    def route(self, vehicle_id: str) -> tuple[str | None, str]:
        """By which lever EVP may act for the car now (A1), or (None, why)."""
        if self.model is None or vehicle_id not in self.model.p.cars:
            return None, "not_known"
        route, why = self.model.may_control(vehicle_id)
        if (
            route is None
            and why in HANDS_OFF_WHY
            and self._own_lever_home(vehicle_id)
            and self.model.plan.get(vehicle_id) in ("pause", "charge")
        ):
            return "car", "own_lever_home"
        if route is not None and route.startswith("charger:") and self._held_back(route.split(":", 1)[1]) == vehicle_id:
            return None, "waiting_other_charger"
        return route, str(why)

    def write_vehicle(self, vehicle: Vehicle) -> None:
        """The model's conclusion is the car's (while it steers): plugged in, where, at which charger. Where no sensor
        of the car tells (no plug or charging sensor, no location of its own), today's reading stays (R0-A)."""
        snap = self.car(vehicle.vehicle_id)
        if not snap:
            return
        reports = bool(vehicle.connected_entity or vehicle.charging_entity)
        at = snap.get("at") or snap.get("probably")
        if reports:
            vehicle.connected = snap.get("plugged")
        elif at in self.household.chargers:
            vehicle.connected = True
        vehicle.plugged_by_charger = False
        vehicle.elsewhere = False
        vehicle.away_since = None
        if vehicle.home_entity and snap.get("place") is not None:
            place = snap["place"]
            vehicle.home = place in self.household.sites
        if at in self.household.chargers:
            vehicle.at_charger = str(at)
        elif vehicle.fixed_charger in self.household.chargers:
            vehicle.at_charger = vehicle.fixed_charger
        elif vehicle.finds_charger:
            vehicle.at_charger = None
        route, why = self.route(vehicle.vehicle_id)
        vehicle.hands_off = why if route is None and why in HANDS_OFF_WHY and vehicle.connected is True else None

    def write_charger(self, charger: Charger) -> None:
        snap = self.charger(charger.charger_id)
        if not snap:
            return
        who = snap.get("occupant")
        charger.occupant = str(who) if who in self.household.vehicles else None
        charger.found_by = "recognition" if charger.occupant else None
        charger.model_occupant = who if isinstance(who, str) else None
        charger.hands_off = bool(snap.get("hands_off"))
        if self._held_back(charger.charger_id) is not None:
            # (R11: paired by an exact plug-in while another charger here may have the car: not acted on, not shown)
            charger.occupant, charger.found_by, charger.hands_off = None, None, True

    # ------------------------------------------------------------------
    # The shadow: where it would decide otherwise than today, and who was right (D16)

    def _today(self) -> dict[str, Any]:
        household = self.household
        out: dict[str, Any] = {}
        for cid, charger in household.chargers.items():
            out[f"occupant:{cid}"] = household.pairing.occupant(charger) if charger.connected is not False else None
        for vid, vehicle in household.vehicles.items():
            out[f"plugged:{vid}"] = vehicle.connected
        return out

    def _compare(self, t: float, snap: dict[str, Any]) -> None:
        today = self._today()
        model: dict[str, Any] = {}
        for cid, ch in (snap.get("chargers") or {}).items():
            occ = ch.get("occupant")
            model[f"occupant:{cid}"] = occ if occ not in ("none",) else None
            if ch.get("hands_off"):
                model[f"occupant:{cid}"] = "?"
        for vid, car in (snap.get("cars") or {}).items():
            if self.household.vehicles[vid].connected_entity or self.household.vehicles[vid].charging_entity:
                model[f"plugged:{vid}"] = car.get("plugged")
        for key, mine in model.items():
            theirs = today.get(key)
            if key.startswith("occupant:") and mine is None and theirs is None:
                continue
            same = mine == theirs or (
                key.startswith("occupant:") and mine in ("foreign", "guest") and theirs == OCCUPANT_GUEST
            )
            if same or (mine == "?" and theirs is None):
                self._differ.pop(key, None)
                continue
            open_ = self._differ.get(key)
            if open_ is None or open_["today"] != theirs or open_["model"] != mine:
                self._differ[key] = {"t": t, "today": theirs, "model": mine, "case": False}
                continue
            if not open_["case"] and t - open_["t"] >= SHADOW_HOLD.total_seconds():
                open_["case"] = True
                self._open_case(key, theirs, mine, t)

    def _open_case(self, key: str, today: Any, model: Any, t: float) -> None:
        kind, subject = key.split(":", 1)
        household = self.household
        name = household.chargers.get(subject) or household.vehicles.get(subject)
        case = {
            "at": dt_util.utc_from_timestamp(t).isoformat(),
            "t": t,
            "kind": kind,
            "subject": subject,
            "today": today,
            "model": model,
            "soc": {vid: self._last_soc(vid) for vid in household.vehicles},
            "result": None,
        }
        self.cases.append(case)
        self.cases = self.cases[-200:]
        self._bump("cases")
        household.events.add(
            dt_util.now(),
            "shadow_differs",
            what=kind,
            charger=name.name if kind == "occupant" and name else None,
            vehicle=name.name if kind == "plugged" and name else None,
            today=self._who(today),
            model=self._who(model),
        )
        household.async_save()

    def _who(self, value: Any) -> Any:
        vehicle = self.household.vehicles.get(str(value)) if value is not None else None
        return vehicle.name if vehicle else value

    def _last_soc(self, vehicle_id: str) -> float | None:
        hist = self._soc.get(vehicle_id) or []
        return hist[-1][1] if hist else None

    def _bump(self, key: str, n: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + n

    def _settle_cases(self, t: float) -> None:
        """The proof that came since a case was opened: a car's battery rose while the charger delivered, its plug and
        the charger's went out together, or no car of the household rose while the charger delivered."""
        if not self.cases:
            return
        m = self.model
        for case in self.cases:
            if case.get("result") is not None:
                continue
            if t - float(case.get("t") or t) > CASE_EXPIRE.total_seconds():
                case["result"] = "expired"
                continue
            truth = self._truth(case, t)
            if truth is not None:
                self._settle(case, truth)
        # Remembered energy for the "not ours" proof: when each charger began to deliver.
        for cid in m.p.chargers:
            flow = m._ch_flow(cid)
            if flow is True:
                self._flow_since.setdefault(cid, t)
            else:
                self._flow_since.pop(cid, None)

    def _truth(self, case: dict[str, Any], t: float) -> Any:
        household, m = self.household, self.model
        subject, kind = str(case["subject"]), case["kind"]
        start = float(case.get("t") or t)
        if kind == "occupant" and subject in household.chargers:
            if m._ch_flow(subject) is True:
                risen = [
                    vid
                    for vid, before in (case.get("soc") or {}).items()
                    if before is not None and (now := self._last_soc(vid)) is not None and now - before >= PROOF_SOC
                ]
                if len(risen) == 1:
                    return risen[0]
                since = self._flow_since.get(subject)
                with_soc = [vid for vid, v in household.vehicles.items() if v.soc_entity]
                if (
                    not risen
                    and since is not None
                    and t - max(since, start) >= PROOF_FOREIGN.total_seconds()
                    and len(with_soc) == len(household.vehicles)
                ):
                    return "guest"
            gone = self._unplugs.get(f"charger:{subject}")
            if gone is not None and gone >= start:
                cars = [
                    vid
                    for vid in household.vehicles
                    if (at := self._unplugs.get(f"car:{vid}")) is not None
                    and abs(at - gone) <= PROOF_UNPLUG.total_seconds()
                ]
                if len(cars) == 1:
                    return cars[0]
        if kind == "plugged" and subject in household.vehicles:
            before = (case.get("soc") or {}).get(subject)
            now = self._last_soc(subject)
            if before is not None and now is not None and now - before >= PROOF_SOC:
                return True
        return None

    def note_unplug(self, what: str, ident: str) -> None:
        """A car's own plug or a charger's went out now (for the proof)."""
        t = _epoch(dt_util.now())
        self._unplugs[f"{what}:{ident}"] = t
        if self.model is not None:
            self._settle_cases(t)

    def _resolve_by_answer(self, charger_id: str, who: str, t: float) -> None:
        truth: Any = who if who in self.household.vehicles else "guest" if who in ("guest", "allow") else None
        for case in self.cases:
            if case.get("result") is None and case["kind"] == "occupant" and case["subject"] == charger_id:
                self._settle(case, truth)

    def _settle(self, case: dict[str, Any], truth: Any) -> None:
        def right(value: Any) -> bool:
            if truth == "guest":
                return value in ("guest", "foreign", "allowed", OCCUPANT_GUEST)
            return bool(value == truth)

        model, today = right(case["model"]), right(case["today"])
        unsure = case["model"] in ("?", None)
        case["truth"] = truth
        case["result"] = (
            "both"
            if model and today
            else "model"
            if model
            else "unsure"
            if unsure and today
            else "today"
            if today
            else "neither"
        )
        case["settled"] = dt_util.now().isoformat()
        self._bump("resolved")
        self._bump(f"right_{case['result']}")
        self.household.async_save()

    def recommend(self, now: datetime) -> dict[str, int] | None:
        """D16: after 14 days in the shadow with no case where it was wrong and today was right (and enough cases
        settled by proof), the new recognition is recommended. It never turns itself on."""
        if self.since is None or now - self.since < SCORE_DAYS or self.steers:
            return None
        window = now - SCORE_DAYS
        recent = [
            case
            for case in self.cases
            if case.get("result") not in (None, "expired")
            and (at := dt_util.parse_datetime(str(case.get("at") or ""))) is not None
            and at >= window
        ]
        if any(case["result"] == "today" for case in recent):
            return None
        settled = [case for case in self.cases if case.get("result") not in (None, "expired")]
        if len(settled) < SCORE_MIN:
            return None
        right = sum(1 for case in settled if case["result"] in ("model", "both"))
        return {"right": right, "total": len(settled)}

    def _count_hands_off(self, t: float, snap: dict[str, Any]) -> None:
        """How long each charger was "hands off" (the model could not tell), for Test opsætning."""
        for cid, ch in (snap.get("chargers") or {}).items():
            if ch.get("hands_off"):
                at = self._hands_off_at.get(cid)
                if at is not None:
                    self._hands_off_s[cid] = self._hands_off_s.get(cid, 0.0) + max(0.0, t - at)
                self._hands_off_at[cid] = t
            else:
                self._hands_off_at.pop(cid, None)

    # ------------------------------------------------------------------
    # Test opsætning and the support file

    def checks(self, now: datetime) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.model is None:
            return out
        household = self.household
        if self.steers:
            for cid, seconds in self._hands_off_s.items():
                charger = household.chargers.get(cid)
                if charger is not None and seconds >= 60:
                    out.append(
                        {
                            "key": "hands_off",
                            "state": "warn",
                            "name": charger.name,
                            "vars": {"minutes": round(seconds / 60)},
                        }
                    )
        names = {
            **{k: v.name for k, v in household.vehicles.items()},
            **{k: c.name for k, c in household.chargers.items()},
        }
        try:
            found = self.model.selftest()
        except Exception:
            found = []
        for item in found:
            dev = item.get("charger") or item.get("car") or item.get("target")
            state = "warn" if item.get("severity") == "WARN" else "info"
            values = {key: item[key] for key in ("hours",) if key in item}
            text = str(item.get("text") or "")
            hours = next((int(word) for word in text.split() if word.isdigit()), None)
            if hours is not None:
                values["hours"] = hours
            out.append({"key": item["id"], "state": state, "name": names.get(str(dev), str(dev)), "vars": values})
        out.extend(self._seen_checks(now))
        if (best := self.recommend(now)) is not None:
            out.append({"key": "recognition_ready", "state": "info", "name": None, "vars": best})
        elif (progress := self.progress(now)) is not None:
            out.append({"key": "recognition_progress", "state": "info", "name": None, "vars": progress})
        return out

    def progress(self, now: datetime) -> dict[str, int] | None:
        """How the new recognition does in the shadow (2.5.2b33): days since it began, and how many of the settled cases
        it was right in. Counted once a day; None while it steers, or before it has run."""
        if self.since is None or self.steers:
            return None
        day = dt_util.as_local(now).date()
        if self._progress is not None and self._progress[0] == day:
            return self._progress[1]
        settled = [case for case in self.cases if case.get("result") not in (None, "expired")]
        right = sum(1 for case in settled if case["result"] in ("model", "both"))
        values = {"days": max(0, (now - self.since).days), "right": right, "total": len(settled)}
        self._progress = (day, values)
        return values

    def support(self) -> dict[str, Any]:
        """The support file's ``identify`` block: the conclusions, the profile, the score, and the raw readings of the
        last 48 hours, so a decision can be replayed exactly in identify.py."""
        if self.model is None:
            return {"running": False}
        m = self.model
        cut = _epoch(dt_util.now() - INPUTS_KEEP)
        profile = {
            "cars": {k: dataclasses.asdict(v) for k, v in m.p.cars.items()},
            "chargers": {k: dataclasses.asdict(v) for k, v in m.p.chargers.items()},
            "sites": {k: dataclasses.asdict(v) for k, v in m.p.sites.items()},
        }
        routes = {}
        for vid in m.p.cars:
            route, why = self.route(vid)
            routes[vid] = {"route": route, "why": why}
        return {
            "running": True,
            "steers": self.steers,
            "model": identify.__name__.rsplit(".", 1)[-1],
            "since": self.since.isoformat() if self.since else None,
            "snapshot": self._snap,
            "routes": routes,
            "profile": _plain_json(profile),
            "score": dict(self.counts),
            "cases": self.cases[-50:],
            "recommend": self.recommend(dt_util.now()),
            "hands_off_s": {k: round(v) for k, v in self._hands_off_s.items()},
            "log": _plain_json(m.log[-LOG_KEEP:]),
            "inputs": _plain_json([item for item in self.inputs if item[0] >= cut]),
        }


PHONES = frozenset({"mobile_app", "life360", "icloud", "owntracks", "gpslogger"})


def _plain_json(value: Any) -> Any:
    if isinstance(value, float):
        return None if value != value else ("inf" if value == INF else "-inf" if value == -INF else round(value, 3))
    if isinstance(value, dict):
        return {str(k): _plain_json(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain_json(v) for v in value]
    if isinstance(value, set):
        return sorted((_plain_json(v) for v in value), key=str)
    return value


def number_of(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        return float(state.state)
    except (TypeError, ValueError):
        return None


def power_kw(state: State | None) -> float | None:
    """A power reading in kW (W and MW turned)."""
    value = number_of(state)
    if value is None or state is None:
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "")
    if unit == "W":
        return value / 1000
    if unit == "MW":
        return value * 1000
    return value


INF = float("inf")
_live: Callable[[Any], bool] = identify._live
