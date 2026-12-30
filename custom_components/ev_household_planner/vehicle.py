"""A car of the household: its settings, plan, decision and statistics.

Pure Python without Home Assistant imports. The household coordinator reads
the car's sensors, hands the values in, and acts on the decision.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Any
from uuid import uuid4

from homeassistant.util import dt as dt_util

from .catalog import read_plug, states_list
from .const import (
    BLIP_KWH,
    CHARGER_AUTO,
    COMMANDS_PER_HOUR,
    CONF_BATTERY_CAPACITY,
    CONF_CALENDAR_ENTITY,
    CONF_CALENDAR_KEYWORD,
    CONF_CAPACITY_ENTITY,
    CONF_CHARGE_POWER,
    CONF_CHARGER,
    CONF_CHARGING_ENTITY,
    CONF_CLIMATE_ENTITY,
    CONF_CONNECTED_ENTITY,
    CONF_CONTROL,
    CONF_CONTROL_BACKUP,
    CONF_CONTROL_ENTITY,
    CONF_HIDE_MAP,
    CONF_HOME_ENTITY,
    CONF_IMPORTED_SPEED,
    CONF_PLUGGED_STATES,
    CONF_POWER_ENTITY,
    CONF_REFRESH_ENTITY,
    CONF_SOC_ENTITY,
    CONF_TARGET_ENTITY,
    CONF_UNPLUGGED_STATES,
    CONTROL_CAR,
    CONTROL_CHARGE,
    CONTROL_CHARGER,
    CONTROL_NONE,
    CONTROL_RELEASED,
    DEFAULT_BATTERY_CAPACITY,
    DEFAULT_CHARGE_POWER,
    DEFAULT_UNPLUGGED_STATES,
    DEFAULT_VEHICLE_SETTINGS,
    FOUND_AT_KEPT,
    HISTORY_LIMIT,
    MODE_CHARGE_NOW,
    MODE_OFF,
    MODE_PAUSE,
    NO_CHARGER,
    OPPORTUNISTIC_OFF,
    OUTSIDE_UNPAID,
    PAUSES_IN_WINDOW,
    PAUSES_WINDOW,
    PERIOD_JOIN,
    SCHEDULE_NONE,
    SET_CALENDAR_KEYWORD,
    SET_CAPACITY,
    SET_CEILING,
    SET_CEILING_ABOVE,
    SET_CEILING_ENABLED,
    SET_CEILING_RELATIVE,
    SET_CLIMATE_ENTITY,
    SET_CONTINUOUS,
    SET_DAY_FIXED,
    SET_DAY_ONCE,
    SET_DAY_TARGETS,
    SET_EARLIEST_START,
    SET_EARLY_ENABLED,
    SET_EARLY_WITHIN,
    SET_FOLLOW_LEVEL,
    SET_JOIN_ENABLED,
    SET_JOIN_WITHIN,
    SET_KEEP_ON,
    SET_LOW_PRICE_ENABLED,
    SET_LOW_PRICE_LEVEL,
    SET_LOW_PRICE_SOC,
    SET_LOW_PRICE_STEPS,
    SET_LOW_SOC_ENABLED,
    SET_LOW_SOC_LEVEL,
    SET_LOW_SOC_MARGIN,
    SET_MANUAL_SOC,
    SET_MIN_SOC,
    SET_MODE,
    SET_NOTIFY_TARGETS,
    SET_NOW_TARGET,
    SET_OPPORTUNISTIC,
    SET_OPPORTUNISTIC_LEVEL,
    SET_PREHEAT_LIMIT_FROM,
    SET_READY_BY,
    SET_SCHEDULE,
    SET_TARGET_SOC,
    SET_TARGET_STEP,
    SET_TOPUP_ENABLED,
    SET_TOPUP_LEVEL,
    SET_TRIP,
    SET_TRIP_LIMIT_FROM,
    SET_USE_EARLIEST_START,
    SET_USE_READY_BY,
    STATUS_CHARGER_BUSY,
    STATUS_CHARGING,
    STATUS_CHARGING_NOW,
    STATUS_COMPLETED,
    STATUS_HANDS_OFF,
    STATUS_KEEPING_ON,
    STATUS_LOW_PRICE,
    STATUS_LOW_SOC,
    STATUS_NO_PLAN,
    STATUS_NO_SOC,
    STATUS_OFF,
    STATUS_PAUSED,
    STATUS_PLANNED,
    STATUS_PREHEATING,
    STATUS_SOLAR,
    STATUS_UNPLUGGED,
    STATUS_WAITING_ROOM,
    STATUS_WAITING_SUN,
    TARGET_STEP_AUTO,
    TARGET_STEPS,
    WEEKDAYS,
)
from .learning import (
    SOURCE_ESTIMATED,
    SOURCE_IMPORTED,
    SOURCE_LEARNED,
    SOURCE_MEASURING,
    ChargeMeter,
    Learned,
    capacity_estimate,
)
from .planner import estimated_speed
from .rules import Decision, Rules, VehiclePlan, low_price_step, low_price_steps, next_deadline, parse_hhmm
from .soc_estimate import SocEstimate

# Share of the energy from the wall that reaches the battery when charging on AC:
# for the estimate before a car has shown its real speed.
CHARGE_EFFICIENCY = 0.9
CHARGING_STATES = {"on", "charging", "true", "yes", "active"}
# A single charge level step above this is a glitch (or a car swap), not charging.
MAX_SOC_STEP = 60.0
MONTHS_KEPT = 24
# A session keeps at most this many periods; older ones are joined.
MAX_PERIODS = 30
# Settings of older versions that are no longer used.
RETIRED_SETTINGS = ("charging_efficiency",)

REASON_STATUS = {
    "off": STATUS_OFF,
    "unplugged": STATUS_UNPLUGGED,
    "away": STATUS_UNPLUGGED,
    "paused": STATUS_PAUSED,
    "full": STATUS_COMPLETED,
    "charge_now": STATUS_CHARGING_NOW,
    "low_soc": STATUS_LOW_SOC,
    "low_price": STATUS_LOW_PRICE,
    "planned": STATUS_CHARGING,
    "keep_on": STATUS_KEEPING_ON,
    "preheat": STATUS_PREHEATING,
    "charger_busy": STATUS_CHARGER_BUSY,
    "solar": STATUS_SOLAR,
    "late": STATUS_CHARGING,
    "no_room": STATUS_WAITING_ROOM,
}


def to_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN


def is_charging_state(state: str | None) -> bool | None:
    """Whether an entity state means "charging": on/charging, or a power above zero."""
    if state is None or state in ("unknown", "unavailable", ""):
        return None
    number = to_float(state)
    if number is not None:
        return number > 0.05
    return state.lower() in CHARGING_STATES


def month_key(moment: datetime) -> str:
    return moment.strftime("%Y-%m")


def elapsed(later: datetime, earlier: datetime) -> timedelta:
    """The real time between two moments.

    Two local times in the same time zone subtract on the wall clock in
    Python, so the night the clocks go back would lose an hour (and the
    night they go forward gain one). In UTC it is the time that passed.
    """
    return later.astimezone(UTC) - earlier.astimezone(UTC)


# A battery may be a bit smaller than set, and a band a bit faster than the whole charge (2.5.0b93, GitHub #39).
SPEED_ROOM = 1.25
BAND_ROOM = 1.15


@dataclass(slots=True)
class Period:
    """A stretch of charging inside a session; ``end`` is None while it charges."""

    start: datetime
    end: datetime | None = None

    def minutes(self, now: datetime) -> float:
        return max(0.0, elapsed(self.end or now, self.start).total_seconds() / 60)

    def to_dict(self) -> dict[str, str | None]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat() if self.end else None}


@dataclass(slots=True)
class Session:
    """A charge, for history and notifications.

    With a plug sensor a session runs from the first charging after the car
    is plugged in until it is unplugged, so a plan in several periods (and the
    few minutes a car charges by itself when it is plugged in) is one entry.
    Without one, a session is one charge.
    """

    start: datetime
    start_soc: float | None
    energy: float = 0.0
    cost: float = 0.0
    reason: str = ""
    periods: list[Period] = field(default_factory=list)
    # The session's energy when the running (or last) period began.
    period_energy: float = 0.0
    # The charger the car charged at (its name, for the history).
    charger: str | None = None
    # kWh by how they were counted: power, soc (the rising level) or time.
    sources: dict[str, float] = field(default_factory=dict)
    # kWh of it that came from the sun.
    solar: float = 0.0
    # Charged away from the household's chargers (out, at a fast charger, at a charger at home EV Planner does
    # not have): kept for what is learned, not counted in the month or its price.
    elsewhere: bool = False
    # What the same kWh had cost at the mean price of the day they were charged on (the History's receipt,
    # 2.5.2b13): the cost itself where that day's mean is not known, so nothing is saved that was not.
    mean_cost: float = 0.0

    @property
    def charging(self) -> bool:
        return bool(self.periods) and self.periods[-1].end is None

    @property
    def last_period_energy(self) -> float:
        return max(0.0, self.energy - self.period_energy)

    @property
    def open_since(self) -> datetime | None:
        """When the running period began; None when it does not charge."""
        return self.periods[-1].start if self.charging else None

    def open_period(self, now: datetime) -> bool:
        """Charging (again); True when a period that had ended is taken up again after a real pause."""
        if self.charging:
            return False
        last = self.periods[-1] if self.periods else None
        if last is not None and last.end is not None and elapsed(now, last.end) <= PERIOD_JOIN:
            # A charging sensor that flickers: the same period goes on.
            last.end = None
            return False
        self.periods.append(Period(now))
        self.period_energy = self.energy
        if len(self.periods) > MAX_PERIODS:
            first, second = self.periods[0], self.periods.pop(1)
            first.end = second.end
        return last is not None

    def close_period(self, now: datetime) -> bool:
        """Charging stopped; True when a period was running."""
        if not self.charging:
            return False
        period = self.periods[-1]
        period.end = max(now, period.start)
        return True

    def charging_minutes(self, now: datetime) -> float:
        return sum(period.minutes(now) for period in self.periods)

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "start_soc": self.start_soc,
            "energy": self.energy,
            "cost": self.cost,
            "reason": self.reason,
            "periods": [period.to_dict() for period in self.periods],
            "period_energy": self.period_energy,
            "sources": dict(self.sources),
            "solar": self.solar,
            "charger": self.charger,
            "elsewhere": self.elsewhere,
            "mean_cost": self.mean_cost,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Session | None:
        try:
            start = datetime.fromisoformat(str(data["start"]))
        except (KeyError, ValueError):
            return None
        periods: list[Period] = []
        for item in data.get("periods") or []:
            try:
                begin = datetime.fromisoformat(str(item["start"]))
                end = datetime.fromisoformat(str(item["end"])) if item.get("end") else None
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            periods.append(Period(begin, end))
        sources = data.get("sources")
        return cls(
            start=start,
            start_soc=to_float(data.get("start_soc")),
            energy=float(data.get("energy") or 0.0),
            cost=float(data.get("cost") or 0.0),
            reason=str(data.get("reason") or ""),
            periods=periods,
            period_energy=float(data.get("period_energy") or 0.0),
            sources={str(k): float(v) for k, v in sources.items() if isinstance(v, int | float)}
            if isinstance(sources, Mapping)
            else {},
            solar=float(data.get("solar") or 0.0),
            charger=str(data["charger"]) if data.get("charger") else None,
            elsewhere=data.get("elsewhere") is True,
            # An older session has none: as if it cost what it cost, so nothing of it counts as saved.
            mean_cost=float(data["mean_cost"])
            if isinstance(data.get("mean_cost"), int | float)
            else float(data.get("cost") or 0.0),
        )


def default_keyword(name: str) -> str:
    """A car's word in a calendar when none is set: the first word of its name ("Tesla", "Elroq")."""
    words = [word for word in str(name or "").split() if len(word) >= 2]
    return words[0] if words else ""


@dataclass(slots=True)
class Vehicle:
    """One car, from a vehicle subentry."""

    vehicle_id: str
    name: str
    config: dict[str, Any]
    settings: dict[str, Any] = field(default_factory=dict)

    # Live values, read from the car's entities.
    soc: float | None = None
    target_from_car: float | None = None
    # The car's limit last seen (kept while the car is offline), and the last one EV Planner set: a
    # change that is neither was made in the car or its app.
    limit_seen: float | None = None
    limit_sent: float | None = None
    limit_sent_at: datetime | None = None
    limit_before: float | None = None
    # The car says it is plugged in, and its charger has said for a while that nothing is: it is at
    # another charger, one EV Planner does not know. EV Planner leaves it alone there.
    elsewhere: bool = False
    odd_since: datetime | None = None
    # The level under which the car cannot be paused (a Mercedes: its charge limit goes no lower than 50 %,
    # so "pause" by the limit does nothing below it). None: it can be paused at any level.
    pause_floor: float | None = None
    # Battery capacity in kWh as the car reports it, when it does.
    capacity_from_car: float | None = None
    connected: bool | None = None
    # Its own limit is under the next departure's target, and EV Planner raises it when that stay starts or a charge
    # for it does (2.5.2b39): no warning that the car stops at its limit meanwhile.
    limit_pending: bool = False
    # What the car's own plug sensor says; ``connected`` can also come from its charger's plug.
    connected_car: bool | None = None
    # The climate entity of the car's own device, when none is chosen.
    found_climate: str | None = None
    # The car counts as plugged in because its charger says a car is, and only it can be.
    plugged_by_charger: bool = False
    home: bool | None = None
    charging: bool | None = None
    # Where the car is, as its location entity says it (a zone's name, "home", "not_home" ...).
    place: str | None = None
    # When the car was seen to be plugged in (None when it was plugged in already when it was first read).
    connected_since: datetime | None = None
    # Plugged in at another charger at its place than the one chosen for it (2.5.2b35, a tester): (that charger, when).
    wrong_charger: tuple[str, datetime] | None = None
    # The plug-in this car's "plugged in" message was sent (or given up) for.
    plug_noted: datetime | None = None
    # The charger the car is at now: its own when it has one, else the one it was found at.
    at_charger: str | None = None
    # A car whose charger is found each time: the chargers it was found at, one for each plug-in, the latest last
    # (30/12, 2.5.2b44): the week plan has it at the one it uses, also while it is not plugged in.
    found_at: list[str] = field(default_factory=list)
    # The charger the latest plug-in was counted for in ``found_at`` (not stored: the stored ``at_charger`` sets it).
    found_noted: str | None = None
    # When the car was last asked to report, to find the charger it is at.
    refreshed_at: datetime | None = None
    # Charging power in kW as the car reports it, when it does.
    power_from_car: float | None = None
    # What the car can be given now against what it could when its speed was learned (2.5.2b33, GitHub #59).
    speed_ratio: float = 1.0

    # What the car has shown of its charging speed and power.
    meter: ChargeMeter = field(default_factory=ChargeMeter)
    learned: Learned = field(default_factory=Learned)

    # Planning
    plan: VehiclePlan | None = None
    plan_error: str | None = None
    deadline: datetime | None = None
    calendar_event: datetime | None = None
    calendar_target: float | None = None
    calendar_summary: str | None = None
    # What the calendar event asks of the climate: a temperature, True (the car's setting), or None.
    calendar_climate: float | bool | None = None
    # The departure the climate was last started for, so it is started once.
    climate_started_for: datetime | None = None
    climate_on_at: datetime | None = None
    # Preconditioning now with warmth from the grid (rule 26): the level the car's own limit is set to for it, or None.
    preheating: bool = False
    # Its climate runs where it may have warmth from the grid (rule 26), whether or not it may have it now.
    preheat_climate: bool = False
    preheat_limit: float | None = None
    planned_at: datetime | None = None
    decision: Decision = field(default_factory=lambda: Decision(CONTROL_RELEASED, "off"))
    # Charging at a low price: the step (its price, the level it charges to) and the price it was decided at, so
    # every screen and message names the same (PLANREGLER.md, rules 5 and 18; 2.5.0b110).
    low_step: tuple[float, float, float] | None = None
    # The car's own limit is raised for a low-price step now (the limit before is SET_TRIP_LIMIT_FROM; 2.5.0b110).
    step_raised: bool = False
    plan_done: bool = False
    # The stay (its ready-by time) the car has been at its target for since it was plugged in, and the ready-by time
    # that passed last (PLANREGLER.md, rule 30; 2.5.2b29).
    reached_for: datetime | None = None
    last_deadline: datetime | None = None
    # The ready-by time came before the target: charging on to this target, while plugged in.
    late_target: float | None = None
    # The charger's energy meter when the car's charging was last counted by it (kWh).
    meter_kwh: float | None = None
    meter_at: datetime | None = None
    # kWh counted by the power (or the time) while the meter stood still; taken off when it catches up (2.5.1b7).
    meter_covered: float = 0.0
    other_cost: float | None = None  # the plan's cost on the other prices (known or forecast), when they differ
    # The week plan's part for the car's stay at home: charge to this (%) by this time. None: not steered.
    week_target: float | None = None
    week_deadline: datetime | None = None
    # When the car last charged at home while its charger said no car: another charger there (2.5.0b89).
    other_charger_at: datetime | None = None
    # One moment for each plug-in at home with no charger of EV Planner showing it (2.5.2b32): Test opsætning counts
    # them for a week ("other_charge_point").
    other_charger_log: list[str] = field(default_factory=list)
    trip_cap: float | None = None  # the price a departure at the cheapest prices only never goes over
    # The plan came from storage (Home Assistant restarted) and has not been acted on yet.
    plan_restored: bool = False

    # Control
    last_sent: str | None = None
    last_sent_at: datetime | None = None
    # When commands went to the car or charger in the last hour (a limit against flooding it).
    sent_log: list[datetime] = field(default_factory=list)
    enforce_until: datetime | None = None
    control_error: str | None = None
    # Commands that failed in a row, and when the next may be tried.
    fail_count: int = 0
    retry_after: datetime | None = None
    # When EV Planner last paused the car: it rests a little before it is started again.
    paused_at: datetime | None = None
    # What paused it ("car" or "charger", or "current": its Easee charger at 0 A, 2.5.0b109): the one that
    # stopped it is the one that starts it.
    paused_by: str | None = None
    # When it was paused in the last minutes (a charger takes only so many pauses in a row).
    pause_log: list[datetime] = field(default_factory=list)
    # Nothing could pause it so that it starts again (2.5.2b32): it was not stopped, and the timeline says so once.
    refrained: bool = False
    # The new car recognition cannot tell where the car is now and keeps its hands off it (2.5.2b32): why.
    hands_off: str | None = None
    problem: bool = False
    # What the car's state was when a problem was reported (2.5.2b38): the command is sent again only when it changes.
    problem_seen: tuple[Any, ...] | None = None
    problem_tries: int = 0  # more tries since, with nothing changed (PROBLEM_BACKOFF)
    verify_attempts: int = 0

    # When the plug sensor last said "unplugged" (None while plugged in or unknown).
    unplugged_at: datetime | None = None
    # Since when its place has said "away" while it is plugged in at home (2.5.2b28), and where it was before.
    away_since: datetime | None = None
    # When the charging sensor last changed, and up to when energy was counted by time.
    charging_changed_at: datetime | None = None
    counted_at: datetime | None = None

    # Statistics
    session: Session | None = None
    months: dict[str, dict[str, float]] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)
    last_soc_seen: float | None = None
    last_rise: datetime | None = None
    # When the car's power reading last counted energy.
    power_counted_at: datetime | None = None

    # Notifications
    live_active: bool = False
    live_sent_at: datetime | None = None
    live_sent_soc: float | None = None
    live_sent_reason: str | None = None
    reminded_on: str | None = None
    # Reminders sent on ``reminded_on`` (0: checked, but not sent), and when the last one went.
    reminders_sent: int = 0
    reminded_at: datetime | None = None
    # A "paused" message is on the phones; it is removed when the car charges again.
    pause_notice: bool = False
    # What the plan for the next ready-by time promised, for the morning receipt.
    night: dict[str, Any] | None = None
    # How the last morning went (for the panel), and the ready-by time a "cannot make it" warning went for.
    last_receipt: dict[str, Any] | None = None
    warned_for: str | None = None
    # A limit set in the car's app for one departure, to be set back after it (rule 22): {after, value}.
    limit_back: dict[str, Any] | None = None
    # How the car has been seen to charge on the place's three phase meters (GitHub #49): {phases, phase, count}.
    phases_seen: dict[str, Any] | None = None
    # The level estimated between late readings, from what the charger gave (GitHub #52, 2.5.2b33; rule 40).
    soc_guess: SocEstimate = field(default_factory=SocEstimate)

    def __post_init__(self) -> None:
        imported = self.config.get("imported_settings")
        initial = dict(imported) if isinstance(imported, Mapping) else {}
        self.settings = {**DEFAULT_VEHICLE_SETTINGS, **initial, **(self.settings or {})}
        self.settings[SET_SCHEDULE] = dict(self.settings.get(SET_SCHEDULE) or {})
        self.settings[SET_DAY_TARGETS] = dict(self.settings.get(SET_DAY_TARGETS) or {})
        for key in RETIRED_SETTINGS:
            self.settings.pop(key, None)
        self.learned.check_basis(self.basis)
        self.at_charger = self.fixed_charger

    # ------------------------------------------------------------------
    # Configuration

    @property
    def capacity(self) -> float:
        """Usable battery in kWh: the car's own figure when it has one, else the one the household took from what was
        learned (a settings check, 2.5.0b76), else the setup's."""
        if self.capacity_from_car is not None and self.capacity_from_car > 0:
            return self.capacity_from_car
        chosen = to_float(self.settings.get(SET_CAPACITY))
        if chosen is not None and chosen > 0:
            return chosen
        return to_float(self.config.get(CONF_BATTERY_CAPACITY)) or DEFAULT_BATTERY_CAPACITY

    @property
    def capacity_learned(self) -> tuple[float, int] | None:
        """The battery's size as the charges show it: (kWh, how many charges), or None."""
        return capacity_estimate(self.history, CHARGE_EFFICIENCY)

    @property
    def notify_to(self) -> list[str]:
        """The phones this car's messages go to; empty means all of the household's."""
        chosen = self.settings.get(SET_NOTIFY_TARGETS)
        return [str(item) for item in chosen] if isinstance(chosen, list) else []

    @property
    def capacity_entity(self) -> str | None:
        return self.config.get(CONF_CAPACITY_ENTITY) or None

    @property
    def configured_power(self) -> float:
        return to_float(self.config.get(CONF_CHARGE_POWER)) or DEFAULT_CHARGE_POWER

    @property
    def own_power(self) -> float:
        """What the car itself charges at (kW), for its phases (rule 38, 2.5.2b33): learned, else measured in this
        charge, else its setup. Not what a charger or a limit held it to: a charge held down teaches no power."""
        if self.learned.power is not None:
            return self.learned.power
        if not self.meter.throttled and not self.meter.limited and (power := self.meter.power) is not None:
            return power
        return self.configured_power

    @property
    def power_entity(self) -> str | None:
        return self.config.get(CONF_POWER_ENTITY) or None

    @property
    def basis(self) -> tuple[float, float]:
        """The battery capacity and charging power from the car's setup."""
        capacity = to_float(self.config.get(CONF_BATTERY_CAPACITY)) or DEFAULT_BATTERY_CAPACITY
        return (capacity, self.configured_power)

    @property
    def imported_speed(self) -> float | None:
        """The charging speed (% per hour) EV Smart Charging had for the car."""
        speed = to_float(self.config.get(CONF_IMPORTED_SPEED))
        return speed if speed is not None and speed > 0 else None

    def charge_speed(self, power: float) -> tuple[float, str]:
        """The charging speed to plan with (% per hour), and where it comes from.

        The charge that is going on, once it has shown enough; else what the
        car has taught before; else EV Smart Charging's figure; else the
        charging power against the battery capacity, less 10 % lost on the
        way (the speeds a car shows have their losses in them already).
        """
        top = self.most_speed(power)
        if (speed := self.meter.speed) is not None:
            return min(speed, top), SOURCE_MEASURING
        if self.learned.speed is not None:
            return min(self.learned.speed * self.speed_scale(power), top), SOURCE_LEARNED
        if (speed := self.imported_speed) is not None:
            return min(speed, top), SOURCE_IMPORTED
        return estimated_speed(self.capacity, power * CHARGE_EFFICIENCY), SOURCE_ESTIMATED

    def full_speed(self, power: float) -> float:
        """What all of the charger's power fills of the battery as it is set (% per hour), nothing lost."""
        return power / self.capacity * 100 if self.capacity and power > 0 else float("inf")

    def most_speed(self, power: float) -> float:
        """The fastest a car is planned to charge (% per hour): the charger's power, with room for a battery that
        is a bit smaller than set (2.5.0b93). A speed above it is a reading gone wrong."""
        return self.full_speed(power) * SPEED_ROOM

    def speeds(self, power: float) -> tuple[tuple[float, float, float], ...]:
        """The learned bands as (from %, to %, speed), none much faster than the car charges, nor than the charger
        gives (GitHub #39: a band of 17.4 %/h for a car that charges 11.1 %/h on 11 kW of 80 kWh planned 56 kWh in
        4 h 15 min; 2.5.0b93)."""
        top = max(self.charge_speed(power)[0], self.full_speed(power)) * BAND_ROOM
        scale = self.speed_scale(power)
        return tuple((low, high, min(speed * scale, top)) for low, high, speed in self.learned.speeds())

    def speed_scale(self, power: float) -> float:
        """What a learned speed is multiplied by (GitHub #59, 2.5.2b33): what the car can be given now against what it
        could be given when the speed was learned (``speed_ratio``, set with the power). A car set down to 10 A, or at
        a charger that gives less, charges slower; 1 when nothing is known."""
        return self.speed_ratio if power > 0 and self.speed_ratio > 0 else 1.0

    def finish_measurement(self, *, unplugged: bool = False) -> bool:
        """Learn from what the car has shown, once it is enough or the car is unplugged.

        A charge that rose less than enough is kept and measured on, so a
        plan in several periods counts as one charge. Returns True when
        something was learned.
        """
        if self.meter.speed is None and not unplugged:
            return False
        learned_power = self.meter.power is not None and not self.meter.throttled
        learned_speed = self.learned.add(self.meter, ended=unplugged)
        self.meter = ChargeMeter()
        return learned_speed or learned_power

    @property
    def soc_entity(self) -> str | None:
        return self.config.get(CONF_SOC_ENTITY) or None

    @property
    def target_entity(self) -> str | None:
        return self.config.get(CONF_TARGET_ENTITY) or None

    @property
    def connected_entity(self) -> str | None:
        return self.config.get(CONF_CONNECTED_ENTITY) or None

    @property
    def home_entity(self) -> str | None:
        return self.config.get(CONF_HOME_ENTITY) or None

    @property
    def charging_entity(self) -> str | None:
        return self.config.get(CONF_CHARGING_ENTITY) or None

    @property
    def calendar_entity(self) -> str | None:
        return self.config.get(CONF_CALENDAR_ENTITY) or None

    @property
    def calendar_takes_all(self) -> bool:
        """A calendar of the car's own from its setup, with no word set: every event in it is a trip."""
        own = str(self.settings.get(SET_CALENDAR_KEYWORD) or "").strip()
        return not own and not str(self.config.get(CONF_CALENDAR_KEYWORD) or "").strip()

    @property
    def calendar_keyword(self) -> str:
        """The word that marks this car's trips: its own, the one from its setup, or its name's first word."""
        own = str(self.settings.get(SET_CALENDAR_KEYWORD) or "").strip()
        if own:
            return own
        legacy = str(self.config.get(CONF_CALENDAR_KEYWORD) or "").strip()
        if legacy:
            return legacy
        return default_keyword(self.name)

    @property
    def climate_entity(self) -> str | None:
        return (
            str(self.settings.get(SET_CLIMATE_ENTITY) or "")
            or self.config.get(CONF_CLIMATE_ENTITY)
            or self.found_climate
        )

    @property
    def trip(self) -> dict[str, Any] | None:
        """The one-off ready-by time (a preset) while it is ahead: kind, at, and a target."""
        trip = self.settings.get(SET_TRIP)
        if not isinstance(trip, Mapping):
            return None
        at = trip.get("at")
        moment = datetime.fromisoformat(at) if isinstance(at, str) else None
        if moment is None:
            return None
        return {**trip, "at": moment}

    @property
    def fixed_charger(self) -> str | None:
        """The charger chosen for the car in its setup (None: no charger, or found each time)."""
        value = self.config.get(CONF_CHARGER)
        return None if value in (None, "", NO_CHARGER, CHARGER_AUTO) else str(value)

    @property
    def finds_charger(self) -> bool:
        """The car's charger is found each time it is plugged in."""
        return self.config.get(CONF_CHARGER) == CHARGER_AUTO

    @property
    def charger_id(self) -> str | None:
        """The charger the car is at now."""
        return self.at_charger

    def note_found(self) -> bool:
        """A car whose charger is found each time: the charger it was found at counts once for each plug-in. True when
        one was added (to be stored)."""
        if not self.finds_charger:
            return False
        if self.at_charger is None:
            self.found_noted = None
            return False
        if self.at_charger == self.found_noted or self.connected is False:
            return False  # counted already, or the cable is out (a car without a plug sensor: found by its charger)
        self.found_noted = self.at_charger
        self.found_at = [*self.found_at, self.at_charger][-FOUND_AT_KEPT:]
        return True

    def usual_charger(self, chargers: Mapping[str, Any]) -> str | None:
        """The charger a car whose charger is found each time uses (30/12, 2.5.2b44): the one it was found at the most
        in its last plug-ins, the latest of them on a tie. With none counted yet (a car from before), the chargers its
        last charges at home were at, by name, where the name is one charger's. None: not known (a new car)."""
        if not self.finds_charger:
            return None
        found = [cid for cid in self.found_at if cid in chargers][-FOUND_AT_KEPT:]
        if not found:
            names: dict[str, list[str]] = {}
            for cid, charger in chargers.items():
                names.setdefault(str(getattr(charger, "name", "") or ""), []).append(cid)
            for entry in self.history:
                if len(found) >= FOUND_AT_KEPT:
                    break
                ids = names.get(str(entry.get("charger") or ""))
                if entry.get("elsewhere") or not ids or len(ids) != 1:
                    continue
                found.insert(0, ids[0])  # the history is the latest first
        if not found:
            return None
        counts = {cid: found.count(cid) for cid in found}
        most = max(counts.values())
        return next(cid for cid in reversed(found) if counts[cid] == most)

    @property
    def control_backup(self) -> bool:
        return bool(self.config.get(CONF_CONTROL_BACKUP))

    @property
    def hide_map(self) -> bool:
        """Insight's map, places and trips are not shown for the car (set in its setup)."""
        return bool(self.config.get(CONF_HIDE_MAP))

    @property
    def refresh_entity(self) -> str | None:
        return self.config.get(CONF_REFRESH_ENTITY) or None

    @property
    def control(self) -> str:
        value = self.config.get(CONF_CONTROL) or CONTROL_NONE
        return value if value in (CONTROL_CAR, CONTROL_CHARGER, CONTROL_NONE) else CONTROL_NONE

    @property
    def car_control_entity(self) -> str | None:
        return self.config.get(CONF_CONTROL_ENTITY) or None

    @property
    def unplugged_states(self) -> set[str]:
        return set(states_list(self.config.get(CONF_UNPLUGGED_STATES) or DEFAULT_UNPLUGGED_STATES))

    @property
    def plugged_states(self) -> set[str]:
        """The states that mean plugged in (2.5.2b30); empty: every state that is not "unplugged", as before."""
        return set(states_list(self.config.get(CONF_PLUGGED_STATES)))

    def watched_entities(self) -> list[str]:
        return [
            entity
            for entity in (
                self.soc_entity,
                self.target_entity,
                self.capacity_entity,
                self.connected_entity,
                self.home_entity,
                self.charging_entity,
                self.car_control_entity,
            )
            if entity
        ]

    # ------------------------------------------------------------------
    # Live values

    def read_connected(self, state: str | None, known: Mapping[str, bool | None] | None = None) -> bool | None:
        """Plugged in, not, or not known (a fault, an offline car, a state not on the lists): ``catalog.read_plug``."""
        return read_plug(state, self.plugged_states, self.unplugged_states, known)

    @staticmethod
    def read_home(state: str | None) -> bool | None:
        if state is None or state in ("unknown", "unavailable"):
            return None
        return state.lower() in ("home", "on", "true")

    @property
    def at_home(self) -> bool | None:
        """Whether EV Planner may act on the car where it is.

        None without a home entity (the car is taken to be at home). With
        one, an unknown location counts as away: better to leave a charge
        on the road alone than to stop it.
        """
        if self.elsewhere:
            return False
        if self.home_entity is None:
            return self.home
        return self.home is True

    @property
    def has_soc_sensor(self) -> bool:
        return self.soc_entity is not None

    @property
    def current_soc(self) -> float | None:
        """The charge level to plan from: the car's sensor (estimated from what the charger gave since, while the
        reading is late: rule 40), or the manual value."""
        if self.has_soc_sensor:
            if self.soc is not None and self.soc_guess.value is not None:
                return max(self.soc, self.soc_guess.value)
            return self.soc
        return to_float(self.settings.get(SET_MANUAL_SOC))

    def week_days(
        self, now: datetime | None = None, *, dated: bool = True
    ) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
        """The week plan as it is for the coming seven days: the schedule, the days' targets and the Fast days.

        A date with a change of its own (``day_once``) takes its weekday's place: its time (or none), and
        its target, which is Fast. Within seven days a weekday is one date, so the other days are untouched.
        ``dated`` False: the weekdays alone, for a day a week or more ahead (2.5.0b105, rule 16).
        """
        schedule = dict(self.settings.get(SET_SCHEDULE) or {})
        raw = self.settings.get(SET_DAY_TARGETS)
        targets = dict(raw) if isinstance(raw, Mapping) else {}
        fixed_raw = self.settings.get(SET_DAY_FIXED)
        fixed = [day for day in fixed_raw if day in WEEKDAYS] if isinstance(fixed_raw, list | tuple) else []
        once = self.settings.get(SET_DAY_ONCE)
        if not dated or not isinstance(once, Mapping) or not once:
            return schedule, targets, fixed
        now = dt_util.as_local(now) if now is not None else dt_util.now()
        for offset in range(7):
            day = (now + timedelta(days=offset)).date()
            entry = once.get(day.isoformat())
            if not isinstance(entry, Mapping):
                continue
            weekday = WEEKDAYS[day.weekday()]
            moment = entry.get("time")
            if offset == 0 and moment not in (None, SCHEDULE_NONE):
                at = parse_hhmm(moment)
                if at is not None and now.time() >= at:
                    # Today's own time has gone by: the weekday is the week plan's again (next week's).
                    continue
            if moment is not None:
                schedule[weekday] = moment
            target = to_float(entry.get("target"))
            if target is not None:
                targets[weekday] = target
                if weekday not in fixed:
                    fixed.append(weekday)
            else:
                # The date keeps Auto (or the car's usual target), whatever its weekday has otherwise.
                targets.pop(weekday, None)
                fixed = [d for d in fixed if d != weekday]
        return schedule, targets, fixed

    @property
    def day_target(self) -> float | None:
        """The target set for the weekday of the next ready-by time (not a calendar trip's)."""
        deadline = self.deadline
        if deadline is None or deadline == self.calendar_event:
            return None
        return to_float(self.week_days()[1].get(WEEKDAYS[deadline.weekday()]))

    @property
    def day_fixed(self) -> bool:
        """The departure's day has its own target, and it is Fast: Insight's week plan keeps to it."""
        if self.day_target is None or self.deadline is None:
            return False
        return WEEKDAYS[self.deadline.weekday()] in self.week_days()[2]

    @property
    def target(self) -> float:
        """The charge level to aim for in this stay: the week plan's, else the wanted one.

        A trip or a calendar's target is never changed by the week plan, and neither is the
        departure's day's own target when it is Fast. Otherwise the week plan's is used (Auto).
        """
        if self.mode == MODE_CHARGE_NOW and (now := to_float(self.settings.get(SET_NOW_TARGET))) is not None:
            # Lad nu to a level of its own (the quick menu).
            return min(100.0, now)
        wanted = self.wanted_target
        week = self.week_target
        if week is None or self.own_target:
            return wanted
        # The week plan steers (PLANREGLER.md, rule 1; 2.5.0b82): its target is the one. It has the minimum and a
        # Fast day's target in it as requirements already; lifting it here to the minimum made a second plan that
        # could not be done (a car not plugged in, or the other car's night).
        return min(100.0, week)

    @property
    def trip_target_free(self) -> bool:
        """The next ready-by time has no trip's or calendar's own target: the departure's day's own counts."""
        if self.calendar_target is not None:
            return False
        trip = self.trip
        return trip is None or self.deadline != trip["at"] or to_float(trip.get("target")) is None

    @property
    def own_target(self) -> bool:
        """A trip's or a calendar's own target for this stay: the week plan does not change it."""
        return self.calendar_target is not None or (self.trip is not None and self.deadline == self.trip["at"])

    @property
    def wanted_target(self) -> float:
        """The charge level to aim for: a calendar trip, the weekday's, the car's own limit, or the setting."""
        if self.calendar_target is not None:
            return self.calendar_target
        trip = self.trip
        if trip is not None and self.deadline == trip["at"] and (wanted := to_float(trip.get("target"))) is not None:
            return wanted
        if (day := self.day_target) is not None:
            return day
        if self.target_entity and (limit := self.car_limit) is not None and self.own_step is None:
            return limit
        return to_float(self.settings.get(SET_TARGET_SOC)) or 80.0

    @property
    def car_limit(self) -> float | None:
        """The car's own charge limit as the household has it: before EV Planner raised it for a low-price step.

        While a step charges over the limit, EV Planner raises it (as for a trip) and puts it back afterwards
        (PLANREGLER.md, rules 11 and 18; 2.5.0b110). The raised limit is not the car's target meanwhile.
        """
        if self.step_raised and (before := to_float(self.settings.get(SET_TRIP_LIMIT_FROM))) is not None:
            return before
        held = self.settings.get(SET_PREHEAT_LIMIT_FROM)
        if isinstance(held, Mapping) and self.target_from_car is not None:
            # Set to the car's level for the warmth from the grid (rule 26): the limit before is the car's own.
            to, before = to_float(held.get("to")), to_float(held.get("from"))
            if to is not None and before is not None and abs(self.target_from_car - to) < 0.5:
                return before
        return self.target_from_car

    @property
    def limit_settable(self) -> bool:
        """EV Planner can set the car's own limit (a number): it raises it for a trip and a low-price step."""
        return bool(self.target_entity) and str(self.target_entity).split(".", 1)[0] in ("number", "input_number")

    @staticmethod
    def step_of(value: object) -> float | None:
        text = str(value or TARGET_STEP_AUTO)
        return float(text) if text in TARGET_STEPS and text != TARGET_STEP_AUTO else None

    @property
    def own_step(self) -> float | None:
        """The steps the target moves in, when chosen (1, 5 or 10 %); None: the car's own limit decides."""
        return self.step_of(self.settings.get(SET_TARGET_STEP))

    @property
    def stops_itself(self) -> bool:
        """The car stops at the target by itself, so it can be left on when it is there.

        Left on, a car charges to its own limit. That is the target when the
        target is full, or when the car's own limit is known and no higher.
        With a lower target than the car's limit, or a limit nobody knows,
        "on" would charge the car past the target: it is paused instead.
        """
        target = self.target
        if target >= 99.5:
            return True
        limit = self.target_from_car if self.target_entity else None
        return limit is not None and limit <= target + 1

    @property
    def mode(self) -> str:
        return str(self.settings.get(SET_MODE) or "smart")

    # ------------------------------------------------------------------
    # Rules and deadline

    def rules(self) -> Rules:
        s = self.settings
        # While the week plan steers, it does what topping up cheaply and lowering the ceiling did: they rest.
        steered = self.week_target is not None
        return Rules(
            min_soc=to_float(s.get(SET_MIN_SOC)) or 0.0,
            ceiling=to_float(s.get(SET_CEILING)) if s.get(SET_CEILING_ENABLED) else None,
            ceiling_above=(to_float(s.get(SET_CEILING_ABOVE)) or 0.0)
            if s.get(SET_CEILING_ENABLED) and s.get(SET_CEILING_RELATIVE)
            else None,
            opportunistic=OPPORTUNISTIC_OFF if steered else str(s.get(SET_OPPORTUNISTIC) or OPPORTUNISTIC_OFF),
            opportunistic_level=to_float(s.get(SET_OPPORTUNISTIC_LEVEL)) or 50.0,
            follow_level=to_float(s.get(SET_FOLLOW_LEVEL)) or 90.0,
            # While the week plan steers, the low price is in it and nowhere else (rule 1; 2.5.2b24): laid on top
            # here, it charged to the week plan's target at the first step's price.
            low_price_level=to_float(s.get(SET_LOW_PRICE_LEVEL))
            if s.get(SET_LOW_PRICE_ENABLED) and not steered
            else None,
            **self._low_price_steps(steered),
            low_soc_level=self._low_soc_level(),
            keep_on=bool(s.get(SET_KEEP_ON)) and self.stops_itself,
            join_within=max(0.0, to_float(s.get(SET_JOIN_WITHIN)) or 0.0) if s.get(SET_JOIN_ENABLED) else None,
            early_within=max(0.0, to_float(s.get(SET_EARLY_WITHIN)) or 0.0) if s.get(SET_EARLY_ENABLED) else None,
            topup_level=to_float(s.get(SET_TOPUP_LEVEL)) if s.get(SET_TOPUP_ENABLED) and not steered else None,
        )

    def _low_price_steps(self, steered: bool) -> dict[str, Any]:
        """The low-price steps for the car's own planner: "Lad ved lav pris" in steps (rule 18; 2.5.0b110).

        The first step's level and the extra steps, under the ceilings of rule 11: the departure's Fast target, and
        the car's own limit when EV Planner cannot set it (one it can set is raised for the step, as for a trip). While
        the week plan steers, the steps are in it (insight._week_car), not laid on top here (rule 1): the low price
        only charges in it (2.5.2b24).
        """
        s = self.settings
        if steered or not s.get(SET_LOW_PRICE_ENABLED):
            return {}
        top = self.target_from_car if self.target_entity and not self.limit_settable else None
        if self.day_fixed and (fast := self.day_target) is not None:
            top = fast if top is None else min(top, fast)
        return {
            "low_price_soc": max(0.0, min(100.0, to_float(s.get(SET_LOW_PRICE_SOC)) or 0.0)),
            "low_price_steps": low_price_steps(s.get(SET_LOW_PRICE_STEPS)),
            "low_price_top": top,
        }

    def low_price_step(self, price: float | None) -> tuple[float, float] | None:
        """The low-price step the price is at or under now, and the level it charges to (rule 18; 2.5.0b110)."""
        return low_price_step(self.rules(), price, self.target)

    def _low_soc_level(self) -> float | None:
        """Charge at once below this: the setting, or where the car cannot be paused anyway (it charges there)."""
        s = self.settings
        level = to_float(s.get(SET_LOW_SOC_LEVEL)) if s.get(SET_LOW_SOC_ENABLED) else None
        margin = to_float(s.get(SET_LOW_SOC_MARGIN)) or 0.0
        if level is not None and margin > 0 and self.decision.reason == "low_soc":
            # Charging for a low battery: on to the level and the margin, not a minute for each per cent it
            # drops (GitHub #38; 2.5.0b91). It starts again only under the level. The target still stops it.
            level += margin
        if self.pause_floor is not None:
            floor = min(self.pause_floor, self.target)
            level = floor if level is None else max(level, floor)
        return level

    @property
    def restart_margin(self) -> float:
        """How far (%) a car that has reached its target may drop before a new plan: the margin of GitHub #38.

        "Lad ved lavt batteri" goes on by it ("Og videre"); 0 when that rule is off (PLANREGLER.md, rule 30).
        """
        s = self.settings
        return max(0.0, to_float(s.get(SET_LOW_SOC_MARGIN)) or 0.0) if s.get(SET_LOW_SOC_ENABLED) else 0.0

    @property
    def ready_by(self) -> time | None:
        return parse_hhmm(self.settings.get(SET_READY_BY))

    @property
    def earliest_start(self) -> time | None:
        if not self.settings.get(SET_USE_EARLIEST_START):
            return None
        return parse_hhmm(self.settings.get(SET_EARLIEST_START))

    @property
    def continuous(self) -> bool:
        return bool(self.settings.get(SET_CONTINUOUS))

    @property
    def plan_continuous(self) -> bool:
        """Plan in one period: the setting, or a car that does not charge again after a pause."""
        return self.continuous or self.learned.resumes is False

    def own_deadline(self, now: datetime) -> datetime | None:
        """The household's own next ready-by time, without the week plan's: what "Næste afgang" shows (2.5.0b90)."""
        week, self.week_deadline = self.week_deadline, None
        try:
            return self.next_deadline(now)
        finally:
            self.week_deadline = week

    def next_deadline(self, now: datetime) -> datetime | None:
        """The ready-by time: the week plan's stay when it steers; else a calendar trip, a one-off trip, the days."""
        week = self.week_deadline
        trip = self.trip
        trip_at = trip["at"] if trip is not None and trip["at"] > now else None
        event = self.calendar_event
        if (
            week is not None
            and week > now
            and (trip_at is None or trip_at >= week)
            and (event is None or event <= now or event >= week)
        ):
            # The week plan's stay: done by the time the car is expected to leave. A trip and a calendar's are in the
            # week plan as departures (2.5.0b92), so the stay ends by them; one before it is a week not made again yet.
            return week
        if trip_at is not None:
            return event if event is not None and now < event < trip_at else trip_at
        return next_deadline(
            now,
            default=self.ready_by,
            use_default=bool(self.settings.get(SET_USE_READY_BY, True)),
            schedule=self.week_days(now)[0],
            event=event,
        )

    # ------------------------------------------------------------------
    # Status

    def status(self) -> str:
        """The vehicle status sensor."""
        decision = self.decision
        if self.hands_off and decision.reason not in ("unplugged", "away", "off"):
            return STATUS_HANDS_OFF
        if decision.reason in REASON_STATUS and decision.reason not in ("unplugged", "away"):
            return REASON_STATUS[decision.reason]
        if decision.reason in ("unplugged", "away"):
            return STATUS_UNPLUGGED
        # Waiting, but the car charges anyway (started from its app or the
        # charger's, or a car EV Planner cannot control): say so.
        if self.charging is True and self.connected is not False:
            return STATUS_CHARGING
        # Waiting: a plan ahead, or why there is none.
        if self.current_soc is None:
            return STATUS_NO_SOC
        if self.plan is not None and self.plan.segments and not self.plan.fallback:
            return STATUS_PLANNED
        if self.plan_error == "limit_not_above_soc":
            return STATUS_COMPLETED
        if self.plan_error in ("solar_only", "solar_expected"):
            return STATUS_WAITING_SUN
        if self.plan_error in ("no_price_data", "not_enough_prices", "no_window", "ceiling_too_low"):
            return self.plan_error
        return STATUS_NO_PLAN

    @property
    def charge_now(self) -> bool:
        return self.decision.control == CONTROL_CHARGE

    def summary(self, now: datetime, fmt_time: Any, fmt_money: Any) -> str:
        """A short line for widgets, e.g. ``03.00-04.10 · 12,45 kr.``."""
        status = self.status()
        if status in (STATUS_OFF, STATUS_PAUSED, STATUS_COMPLETED, STATUS_NO_SOC):
            return status
        plan = self.plan
        if plan is not None and plan.segments and plan.end is not None and plan.end > now:
            start = plan.start or now
            return f"{fmt_time(max(start, now))}-{fmt_time(plan.end)} · {fmt_money(plan.cost)}"
        return status

    # ------------------------------------------------------------------
    # Mode helpers

    def mode_after_charge_now(self) -> str | None:
        """Lad nu falls back to Smart when the car is full or unplugged."""
        if self.mode != MODE_CHARGE_NOW:
            return None
        soc = self.current_soc
        if self.connected is False or (soc is not None and soc >= self.target - 1e-9):
            return "smart"
        return None

    @property
    def controls_charging(self) -> bool:
        return self.control != CONTROL_NONE and self.mode not in (MODE_OFF,)

    @property
    def paused_by_user(self) -> bool:
        return self.mode == MODE_PAUSE

    # ------------------------------------------------------------------
    # Statistics

    def add_energy(
        self,
        now: datetime,
        kwh: float,
        price: float | None,
        source: str = "power",
        solar: float = 0.0,
        solar_price: float = 0.0,
        mean: float | None = None,
    ) -> None:
        """Count charged energy for the running session and the month.

        ``solar`` of it came from the sun: it costs ``solar_price`` per kWh
        (what it would have been sold for), nothing without one. ``mean``: the mean price of the day, for
        what the same kWh had cost then (the receipt in History, 2.5.2b13).
        """
        if kwh <= 0:
            return
        solar = max(0.0, min(kwh, solar))
        cost = ((kwh - solar) * price if price is not None else 0.0) + solar * max(0.0, solar_price)
        month = self.months.setdefault(month_key(now), {"energy": 0.0, "cost": 0.0, "sessions": 0.0})
        month["energy"] = round(month["energy"] + kwh, 4)
        month["cost"] = round(month["cost"] + cost, 4)
        if solar:
            month["solar"] = round(month.get("solar", 0.0) + solar, 4)
        if mean is not None and price is not None:
            # What was saved against the day's mean price (2.5.2b41: one "Sparet", the History's receipt's).
            month["saved"] = round(month.get("saved", 0.0) + (kwh - solar) * (mean - price), 4)
        if self.session is not None:
            self.session.energy += kwh
            self.session.cost += cost
            self.session.mean_cost += (
                (kwh - solar) * mean + solar * max(0.0, solar_price) if mean is not None and price is not None else cost
            )
            self.session.solar += solar
            self.session.sources[source] = round(self.session.sources.get(source, 0.0) + kwh, 4)
        for key in sorted(self.months)[:-MONTHS_KEPT]:
            self.months.pop(key, None)

    def seed_saved(self, day_mean: Callable[[str], float | None] | None = None) -> bool:
        """A month from before 2.5.2b41 has no "saved": the charges in it, as the History's receipt counts them
        (``mean_cost - cost``; a charge from before 2.5.2b13 at Insight's mean price of its day). Whether any was."""
        seeded = False
        for key, month in self.months.items():
            if "saved" in month:
                continue
            total = 0.0
            for entry in self.history:
                start = str(entry.get("start") or "")
                cost, mean, energy = entry.get("cost"), entry.get("mean_cost"), entry.get("energy")
                if entry.get("elsewhere") or not start.startswith(key) or not isinstance(cost, int | float):
                    continue
                if not isinstance(mean, int | float) and day_mean is not None and isinstance(energy, int | float):
                    price = day_mean(start[:10])
                    mean = None if price is None else float(energy) * price
                if isinstance(mean, int | float) and isinstance(energy, int | float) and energy > 0:
                    total += float(mean) - float(cost)
            if total:
                month["saved"] = round(total, 4)
                seeded = True
        return seeded

    @property
    def month_saved(self) -> float | None:
        """Saved this month against each day's mean price (the History's receipt; 2.5.2b41)."""
        month = self.months.get(month_key(dt_util.now()))
        return 0.0 if month is None else round(float(month.get("saved", 0.0)), 2)

    @property
    def plug_sessions(self) -> bool:
        """Whether a charge lasts until the car is unplugged (the car has a plug sensor)."""
        return self.connected_entity is not None

    @staticmethod
    def soc_energy(old: float | None, new: float | None, speed: float, power: float) -> float:
        """Energy drawn for a rise in the charge level: the charging time it took at ``power``."""
        if old is None or new is None or speed <= 0:
            return 0.0
        step = new - old
        if step <= 0 or step > MAX_SOC_STEP:
            return 0.0
        return step / speed * power

    def start_session(self, now: datetime, reason: str) -> bool:
        """The car charges: a session (and a period in it) is running.

        Returns True when charging is taken up again after a pause in the same
        session, which shows the car starts again after a pause.
        """
        if self.session is None:
            self.session = Session(start=now, start_soc=self.current_soc, reason=reason)
        return self.session.open_period(now)

    def stop_charging(self, now: datetime) -> bool:
        """Charging stopped; True when a period was running."""
        return self.session is not None and self.session.close_period(now)

    def end_session(self, now: datetime, *, min_energy: float = 0.1, place: str | None = None) -> dict[str, Any] | None:
        """Close the session; returns the history entry when something was charged.

        ``place``: where a charge away from home was (a zone's name), when that is known.
        """
        session, self.session = self.session, None
        if session is None:
            return None
        session.close_period(now)
        # The charge ended when it stopped charging, not when the car was unplugged or the entry saved (GitHub #54).
        ended = session.periods[-1].end if session.periods and session.periods[-1].end is not None else now
        if session.elsewhere:
            return self._end_elsewhere(session, now, place, ended)
        if session.energy < min_energy:
            return None
        month = self.months.setdefault(month_key(session.start), {"energy": 0.0, "cost": 0.0, "sessions": 0.0})
        month["sessions"] = month.get("sessions", 0.0) + 1
        source = max(session.sources, key=lambda key: session.sources[key]) if session.sources else None
        entry = {
            "id": uuid4().hex,
            "start": session.start.isoformat(),
            "end": ended.isoformat(),
            "energy": round(session.energy, 2),
            "cost": round(session.cost, 2),
            "mean_cost": round(session.mean_cost, 2),
            "start_soc": session.start_soc,
            "end_soc": self.current_soc,
            "reason": session.reason,
            "periods": [period.to_dict() for period in session.periods],
            "charging_minutes": round(session.charging_minutes(now)),
            "plugged": self.plug_sessions,
            "source": source,
            "solar": round(session.solar, 2),
            "charger": session.charger,
        }
        self.history = [entry, *self.history][:HISTORY_LIMIT]
        return entry

    def _end_elsewhere(
        self, session: Session, now: datetime, place: str | None = None, ended: datetime | None = None
    ) -> dict[str, Any] | None:
        """A charge away from the household's chargers: in the history as charged elsewhere, with what the
        level rose (and about the energy that is), without a price until the household gives it (kontering,
        2.5.2b8); in the month's figures for away, not the home's."""
        end_soc = self.current_soc
        if session.start_soc is None or end_soc is None or end_soc - session.start_soc < 1:
            return None
        entry = {
            "id": uuid4().hex,
            "start": session.start.isoformat(),
            "end": (ended or now).isoformat(),
            "energy": round((end_soc - session.start_soc) / 100 * self.capacity, 2),
            "cost": None,
            "start_soc": session.start_soc,
            "end_soc": end_soc,
            "reason": session.reason,
            "periods": [period.to_dict() for period in session.periods],
            "charging_minutes": round(session.charging_minutes(now)),
            "plugged": self.plug_sessions,
            "source": "soc",
            "solar": 0.0,
            "charger": None,
            "elsewhere": True,
            "place": place,
            "kind": None,
        }
        self._count_outside(entry, 1)
        self.history = [entry, *self.history][:HISTORY_LIMIT]
        return entry

    # ------------------------------------------------------------------
    # Charges away from home: their price, given by the household (kontering, 2.5.2b8)

    @staticmethod
    def outside_paid(entry: Mapping[str, Any]) -> float:
        """What a charge away cost the household: its price, unless it was free or the employer paid."""
        cost = entry.get("cost")
        if not isinstance(cost, int | float) or entry.get("kind") in OUTSIDE_UNPAID:
            return 0.0
        return float(cost)

    def _count_outside(self, entry: Mapping[str, Any], sign: int) -> None:
        """A charge away in (sign 1) or out of (-1) its month's figures for away."""
        try:
            key = month_key(datetime.fromisoformat(str(entry["start"])))
        except (KeyError, ValueError):
            return
        month = self.months.setdefault(key, {"energy": 0.0, "cost": 0.0, "sessions": 0.0})
        energy = float(entry.get("energy") or 0.0)
        month["out_energy"] = round(max(0.0, month.get("out_energy", 0.0) + sign * energy), 4)
        month["out_sessions"] = max(0.0, month.get("out_sessions", 0.0) + sign)
        month["out_cost"] = round(max(0.0, month.get("out_cost", 0.0) + sign * self.outside_paid(entry)), 4)
        if entry.get("kind") in OUTSIDE_UNPAID:
            month["out_free"] = round(max(0.0, month.get("out_free", 0.0) + sign * energy), 4)

    def price_outside(self, entry_id: str, cost: float | None, kind: str | None) -> dict[str, Any] | None:
        """The household gives a charge away its price and kind ("paid", "free", "work", "sub"); None clears it."""
        entry = next((e for e in self.history if e.get("id") == entry_id and e.get("elsewhere")), None)
        if entry is None:
            return None
        self._count_outside(entry, -1)
        entry["cost"] = None if cost is None else round(max(0.0, float(cost)), 2)
        entry["kind"] = kind
        self._count_outside(entry, 1)
        return entry

    def add_outside(
        self,
        start: datetime,
        energy: float,
        *,
        cost: float | None = None,
        kind: str | None = None,
        place: str | None = None,
    ) -> dict[str, Any]:
        """A charge away the household writes in itself (EV Planner did not see it)."""
        entry = {
            "id": uuid4().hex,
            "start": start.isoformat(),
            "end": start.isoformat(),
            "energy": round(max(0.0, float(energy)), 2),
            "cost": None if cost is None else round(max(0.0, float(cost)), 2),
            "start_soc": None,
            "end_soc": None,
            "reason": "manual",
            "periods": [],
            "charging_minutes": 0,
            "plugged": False,
            "source": "manual",
            "solar": 0.0,
            "charger": None,
            "elsewhere": True,
            "place": place,
            "kind": kind,
        }
        self._count_outside(entry, 1)
        self.history = sorted([entry, *self.history], key=lambda e: str(e.get("start") or ""), reverse=True)[
            :HISTORY_LIMIT
        ]
        return entry

    def forget(self, entry_id: str | None) -> None:
        """One history entry deleted (all with None); a charge away also leaves its month's figures for away."""
        for entry in self.history:
            if entry.get("elsewhere") and (entry_id is None or entry.get("id") == entry_id):
                self._count_outside(entry, -1)
        self.history = [] if entry_id is None else [e for e in self.history if e.get("id") != entry_id]

    def _mark_away_charges(self) -> None:
        """Charges kept before 2.5.0b30 while the car was away: charged elsewhere now, and taken out of the
        month's figures they were counted in."""
        for entry in self.history:
            if entry.get("reason") != "away" or entry.get("elsewhere"):
                continue
            try:
                month = self.months.get(month_key(datetime.fromisoformat(str(entry["start"]))))
            except (KeyError, ValueError):
                month = None
            if month is not None:
                month["energy"] = round(max(0.0, month.get("energy", 0.0) - float(entry.get("energy") or 0.0)), 4)
                month["cost"] = round(max(0.0, month.get("cost", 0.0) - float(entry.get("cost") or 0.0)), 4)
                month["sessions"] = max(0.0, month.get("sessions", 0.0) - 1)
            entry["elsewhere"] = True
            entry["cost"] = None
            entry["charger"] = None

    def session_is_blip(self) -> bool:
        """A session too small to stand on its own in the history (no rise in the charge level)."""
        session = self.session
        if session is None or session.energy >= BLIP_KWH:
            return False
        soc = self.current_soc
        rose = soc is not None and session.start_soc is not None and soc - session.start_soc >= 1
        return not rose

    def count_command(self, now: datetime, stop: bool = False) -> bool:
        """Note a command to the car or charger; False when the hourly limit is reached.

        A stop is always let through, and the last of the hour's commands is
        kept for one: a start is refused when only that one is left.
        """
        self.sent_log = [moment for moment in self.sent_log if elapsed(now, moment) < timedelta(hours=1)]
        self.pause_log = [moment for moment in self.pause_log if elapsed(now, moment) < PAUSES_WINDOW]
        if stop:
            self.sent_log.append(now)
            self.pause_log.append(now)
            return True
        if len(self.sent_log) >= COMMANDS_PER_HOUR - 1:
            return False
        if len(self.pause_log) >= PAUSES_IN_WINDOW:
            # Started now, the next pause would be one more than a charger takes in ten minutes.
            return False
        self.sent_log.append(now)
        return True

    def month(self, now: datetime) -> dict[str, float]:
        return self.months.get(month_key(now), {"energy": 0.0, "cost": 0.0, "sessions": 0.0})

    # ------------------------------------------------------------------
    # Storage

    def to_store(self) -> dict[str, Any]:
        return {
            "settings": self.settings,
            "months": self.months,
            "history": self.history,
            # Since when it is plugged in, and the last departure: kept over a restart (2.5.2b39, rule 11).
            "connected_since": self.connected_since.isoformat() if self.connected_since else None,
            "last_deadline": self.last_deadline.isoformat() if self.last_deadline else None,
            "session": self.session.to_dict() if self.session else None,
            "last_sent": self.last_sent,
            "paused_by": self.paused_by,
            "at_charger": self.at_charger if self.finds_charger else None,
            "found_at": self.found_at[-FOUND_AT_KEPT:],
            "elsewhere": self.elsewhere,
            "odd_since": self.odd_since.isoformat() if self.odd_since else None,
            "other_charger_at": self.other_charger_at.isoformat() if self.other_charger_at else None,
            "other_charger_log": self.other_charger_log[-20:],
            "last_soc_seen": self.last_soc_seen,
            "live_active": self.live_active,
            "reminded_on": self.reminded_on,
            "reminders_sent": self.reminders_sent,
            "reminded_at": self.reminded_at.isoformat() if self.reminded_at else None,
            "plan_done": self.plan_done,
            "late_target": self.late_target,
            "plan": self.plan.to_dict() if self.plan is not None else None,
            "pause_notice": self.pause_notice,
            "meter": self.meter.to_dict(),
            "learned": self.learned.to_dict(),
            "night": self.night,
            "last_receipt": self.last_receipt,
            "warned_for": self.warned_for,
            "limit_back": self.limit_back,
            "phases_seen": self.phases_seen,
            "soc_guess": self.soc_guess.to_dict(),
        }

    def load(self, data: Mapping[str, Any] | None) -> None:
        if not isinstance(data, Mapping):
            return
        settings = data.get("settings")
        if isinstance(settings, Mapping):
            self.settings = {**DEFAULT_VEHICLE_SETTINGS, **settings}
            self.settings[SET_SCHEDULE] = dict(self.settings.get(SET_SCHEDULE) or {})
            self.settings[SET_DAY_TARGETS] = dict(self.settings.get(SET_DAY_TARGETS) or {})
            for key in RETIRED_SETTINGS:
                self.settings.pop(key, None)
        for key in ("connected_since", "last_deadline"):
            if isinstance(value := data.get(key), str) and (moment := dt_util.parse_datetime(value)) is not None:
                setattr(self, key, moment)
        months = data.get("months")
        if isinstance(months, Mapping):
            self.months = {
                str(key): {k: float(v) for k, v in value.items() if isinstance(v, int | float)}
                for key, value in months.items()
                if isinstance(value, Mapping)
            }
        history = data.get("history")
        if isinstance(history, list):
            self.history = [item for item in history if isinstance(item, dict)][:HISTORY_LIMIT]
            self._mark_away_charges()
        session = data.get("session")
        self.session = Session.from_dict(session) if isinstance(session, Mapping) else None
        last_sent = data.get("last_sent")
        self.last_sent = last_sent if last_sent in (CONTROL_CHARGE, "pause") else None
        paused_by = data.get("paused_by")
        self.paused_by = paused_by if paused_by in ("car", "charger", "current") else None
        at_charger = data.get("at_charger")
        if self.finds_charger and isinstance(at_charger, str):
            # Checked against the chargers there are when the household starts.
            self.at_charger = at_charger
            self.found_noted = at_charger  # the plug-in under way is counted already
        found_at = data.get("found_at")
        if isinstance(found_at, list):
            self.found_at = [str(item) for item in found_at if isinstance(item, str)][-FOUND_AT_KEPT:]
        self.elsewhere = data.get("elsewhere") is True
        log = data.get("other_charger_log")
        self.other_charger_log = (
            [str(item) for item in log if isinstance(item, str)][-20:] if isinstance(log, list) else []
        )
        other = data.get("other_charger_at")
        try:
            self.other_charger_at = datetime.fromisoformat(other) if isinstance(other, str) else None
        except ValueError:
            self.other_charger_at = None
        # How long the car has said plugged in while its charger said no car: kept over a restart.
        odd = data.get("odd_since")
        try:
            self.odd_since = datetime.fromisoformat(odd) if isinstance(odd, str) else None
        except ValueError:
            self.odd_since = None
        self.last_soc_seen = to_float(data.get("last_soc_seen"))
        self.live_active = bool(data.get("live_active"))
        reminded = data.get("reminded_on")
        self.reminded_on = str(reminded) if reminded else None
        sent = data.get("reminders_sent")
        self.reminders_sent = int(sent) if isinstance(sent, int) else (1 if self.reminded_on else 0)
        at = data.get("reminded_at")
        try:
            self.reminded_at = datetime.fromisoformat(at) if isinstance(at, str) else None
        except ValueError:
            self.reminded_at = None
        self.plan_done = bool(data.get("plan_done"))
        self.late_target = to_float(data.get("late_target"))
        self.plan = VehiclePlan.from_dict(data.get("plan"))
        self.plan_restored = self.plan is not None
        self.pause_notice = bool(data.get("pause_notice"))
        self.meter = ChargeMeter.from_dict(data.get("meter"))
        self.learned = Learned.from_dict(data.get("learned"))
        night, receipt, warned = data.get("night"), data.get("last_receipt"), data.get("warned_for")
        self.night = dict(night) if isinstance(night, Mapping) else None
        self.last_receipt = dict(receipt) if isinstance(receipt, Mapping) else None
        self.warned_for = warned if isinstance(warned, str) else None
        back = data.get("limit_back")
        self.limit_back = dict(back) if isinstance(back, Mapping) else None
        seen = data.get("phases_seen")
        self.phases_seen = dict(seen) if isinstance(seen, Mapping) else None
        self.soc_guess = SocEstimate.from_dict(data.get("soc_guess"))
        if self.learned.check_basis(self.basis):
            # The capacity or power was changed: what was measured with the old one goes too.
            self.meter = ChargeMeter()
