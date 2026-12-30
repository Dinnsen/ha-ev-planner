"""Constants for EV Planner."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "ev_household_planner"
DEFAULT_NAME: Final = "EV Planner"
MANUFACTURER: Final = "Dinnsen"
DOCS_URL: Final = "https://github.com/Dinnsen/ha-ev-planner"
PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
    Platform.TIME,
]
USER_AGENT: Final = "EVPlannerHomeAssistant (+https://github.com/Dinnsen/ha-ev-planner)"

# ----------------------------------------------------------------------
# Config entry: the household

CONF_PRICE_ENTITY: Final = "price_entity"
CONF_CURRENCY: Final = "currency"
CONF_NOTIFY: Final = "notify_services"
CONF_MOTORAPI_KEY: Final = "motorapi_api_key"
CONF_COUNTRY: Final = "country"
CONF_PLATE_PROVIDER: Final = "plate_provider"

DEFAULT_CURRENCY: Final = "DKK"
CURRENCIES: Final = ["DKK", "EUR", "USD", "SEK", "NOK"]
COUNTRY_DENMARK: Final = "Denmark"
# Any other country: everything works, except looking up guest cars by license plate.
COUNTRY_OTHER: Final = "other"
DEFAULT_COUNTRY: Final = COUNTRY_DENMARK
COUNTRIES: Final = [COUNTRY_DENMARK, COUNTRY_OTHER]
DEFAULT_PLATE_PROVIDER: Final = "motorapi_dk"

# Settings that belong to the connection (changed via reconfigure) as opposed
# to preferences (changed via options).
CONNECTION_KEYS: Final = (CONF_PRICE_ENTITY, CONF_COUNTRY, CONF_MOTORAPI_KEY)

# ----------------------------------------------------------------------
# Subentries

SUBENTRY_VEHICLE: Final = "vehicle"
SUBENTRY_CHARGER: Final = "charger"
# A place with chargers and a supply of its own, besides the home: a summer house, say.
SUBENTRY_SITE: Final = "site"
SITE_HOME: Final = "home"
# The place that is the home has this in its data. Every household has one.
CONF_HOME: Final = "home"
# The sun on the roof, a home battery and a heat pump: a part each, at a place.
SUBENTRY_SOLAR: Final = "solar"
SUBENTRY_BATTERY: Final = "battery"
SUBENTRY_HEAT_PUMP: Final = "heat_pump"
PART_TYPES: Final = (SUBENTRY_SOLAR, SUBENTRY_BATTERY, SUBENTRY_HEAT_PUMP)
# A place: the zone in Home Assistant the cars are in when they are there.
CONF_ZONE: Final = "zone"
# A charger: the place it is at (none: the home).
CONF_SITE: Final = "site"

# Vehicle
CONF_SOURCE: Final = "source"
SOURCE_MANUAL: Final = "manual"
CONF_IMPORTED_FROM: Final = "imported_from"
CONF_BATTERY_CAPACITY: Final = "battery_capacity"
CONF_CHARGE_POWER: Final = "charge_power"
CONF_SOC_ENTITY: Final = "soc_entity"
CONF_MODEL: Final = "model"
CONF_DEVICE: Final = "device"
CONF_CAPACITY_ENTITY: Final = "capacity_entity"
CONF_TARGET_ENTITY: Final = "target_entity"
CONF_CONNECTED_ENTITY: Final = "connected_entity"
CONF_UNPLUGGED_STATES: Final = "unplugged_states"
# The states of a status sensor that mean a car (2.5.2b30): with the list, any other state is not known.
CONF_PLUGGED_STATES: Final = "plugged_states"
CONF_HOME_ENTITY: Final = "home_entity"
CONF_CHARGER: Final = "charger"
CONF_CONTROL: Final = "control"
# The other of the car and the charger steps in when the first does not answer.
CONF_CONTROL_BACKUP: Final = "control_backup"
# Insight's map, places and trips are not shown for the car; the log goes on.
CONF_HIDE_MAP: Final = "hide_map"
# A button, script or entity that makes the car's integration ask the car now, when a charger gets a car.
CONF_REFRESH_ENTITY: Final = "refresh_entity"
CONF_CONTROL_ENTITY: Final = "control_entity"
CONF_CHARGING_ENTITY: Final = "charging_entity"
# The car's own charging power sensor (kW), to learn the power and count the energy.
CONF_POWER_ENTITY: Final = "power_entity"
# The charging speed (% per hour) of a car imported from EV Smart Charging.
CONF_IMPORTED_SPEED: Final = "imported_speed"
CONF_CALENDAR_ENTITY: Final = "calendar_entity"
CONF_CALENDAR_KEYWORD: Final = "calendar_keyword"
# The car's climate: a climate entity (set to heat or cool at a temperature), or a switch, button or script.
CONF_CLIMATE_ENTITY: Final = "climate_entity"

CONTROL_CAR: Final = "car"
CONTROL_CHARGER: Final = "charger"
CONTROL_NONE: Final = "none"
CONTROL_SOURCES: Final = [CONTROL_CAR, CONTROL_CHARGER, CONTROL_NONE]
# The chargers (their ids) that pause a car by their current (0 A) instead of their switch: an Easee charger's
# option, off by default (2.5.0b109, GitHub #43). A car paused so is ``paused_by`` this.
SET_PAUSE_BY_CURRENT: Final = "pause_by_current"
PAUSED_BY_CURRENT: Final = "current"
# The chargers (their ids) that hold a car EV Planner does not know: switched off until the car is found, a guest, or
# allowed this time (2.5.2b28, GitHub #45 and #57). Off by default; only a charger with a switch and a plug sensor.
SET_HOLD_UNKNOWN: Final = "hold_unknown"
# "Ny bil-genkendelse (beta)" (2.5.2b32, D16): the new recognition steers. Off by default for every household; it runs
# in the shadow either way, and Test opsætning recommends it once it has been right for 14 days.
SET_RECOGNITION: Final = "recognition"
# A car at a held charger that EV Planner does not know is held after this long: a car of the household that is
# found a moment later (or that said "away" for a few seconds) is not stopped for it.
HOLD_UNKNOWN_AFTER: Final = timedelta(minutes=2)

DEFAULT_BATTERY_CAPACITY: Final = 75.0
DEFAULT_CHARGE_POWER: Final = 11.0
DEFAULT_UNPLUGGED_STATES: Final = ["off", "disconnected", "unplugged", "not_connected", "false"]
NO_CHARGER: Final = "none"
# The car's charger: found each time, from where the car is and which charger got a car.
CHARGER_AUTO: Final = "auto"
# Who is at a charger, besides a car's id.
OCCUPANT_GUEST: Final = "guest"
# An answer to "which car?" that is no car: let this one charge, until it is unplugged (2.5.2b28).
OCCUPANT_ALLOWED: Final = "allowed"
# The "Connected car" sensor of a charger (2.5.2b34), besides a car's name and "guest".
CONNECTED_NONE: Final = "none"
CONNECTED_UNKNOWN: Final = "unknown_car"
# The car's status: plugged in at a charger EV Planner does not know.
CONNECTED_OTHER: Final = "other"

# Finding the car at a charger.
# A car that said "plugged in" this long before the charger got its car was not the one.
PAIR_EARLIER: Final = timedelta(minutes=10)
# The household is asked when the car has not been found after this long: with cars that
# were asked to report, and with cars that report when they like.
PAIR_ASK_AFTER: Final = timedelta(minutes=5)
PAIR_ASK_AFTER_SLOW: Final = timedelta(minutes=12)
# A car its charger says is plugged in, and that has not said so itself, is asked to report this
# long after the plug went in (each once), and never more often than every ``PAIR_REFRESH_GAP``.
# Some car clouds allow few calls (Skoda: 20 an hour), so three, and none once the car has answered.
PAIR_ASK_CAR_AT: Final = (timedelta(seconds=30), timedelta(minutes=2), timedelta(minutes=8))
PAIR_REFRESH_GAP: Final = timedelta(seconds=30)
# A plugged-in car that no charger with a plug sensor took goes to the one without, after this long.
# A car whose charger is found each time: its last plug-ins, kept to tell the charger it uses from (30/12, 2.5.2bNN).
FOUND_AT_KEPT: Final = 10
PAIR_NO_SENSOR_AFTER: Final = timedelta(minutes=3)
# A charger draws this much (kW) when a car charges on it.
PAIR_POWER: Final = 0.5
ACTION_PAIR: Final = "EVP_PAIR"

# Pauses: a charger is paused at most this many times in ten minutes (Peblar's own limit is three),
# so a start waits when the next pause would be one too many.
PAUSES_WINDOW: Final = timedelta(minutes=10)
PAUSES_IN_WINDOW: Final = 3

# Charger
CONF_POWER: Final = "power"
CONF_SWITCH_ENTITY: Final = "switch_entity"
# A charger started and stopped with a dropdown (go-e's "Force state", GitHub #51): the option that charges and the one
# that does not. Empty: found among the dropdown's options (On/Off, Charge/Don't charge, 2/1).
CONF_SWITCH_ON: Final = "switch_on_option"
CONF_SWITCH_OFF: Final = "switch_off_option"
# A number entity that sets the charging current (A): on the car (Tesla's charging amps) or the charger.
CONF_CURRENT_ENTITY: Final = "current_entity"
# The car's own charging current limit (A), a sensor that may only be read, e.g. Volvo's (GitHub #59, 2.5.2b33).
CONF_CAR_CURRENT_LIMIT: Final = "car_current_limit"
# Shared supply (options): the most the house may draw per phase, its phases, the meter and,
# without a meter, what the house is expected to draw.
CONF_SUPPLY_LIMIT: Final = "supply_limit"
CONF_SUPPLY_PHASES: Final = "supply_phases"
# Added to every price (per kWh), for a price sensor without tariffs and taxes.
CONF_PRICE_ADD: Final = "price_add"
# What a kWh sent to the grid pays: a fixed price, or a sensor with the price now. A kWh of the
# sun in a car costs that much, as it was not sold.
CONF_EXPORT_PRICE: Final = "export_price"
CONF_EXPORT_PRICE_ENTITY: Final = "export_price_entity"
CONF_SUPPLY_METER: Final = "supply_meter"
CONF_SUPPLY_RESERVE: Final = "supply_reserve"
# What is kept free under the limit on the busiest phase (A, 0-3): the cars get the limit less the house
# less this. 0 runs the supply right up to its fuse, with nothing for a reading that comes late.
CONF_SUPPLY_MARGIN: Final = "supply_margin"
DEFAULT_SUPPLY_MARGIN: Final = 1.0
MAX_SUPPLY_MARGIN: Final = 3.0
# Shared supply: lower the cars at once when the house draws more than planned (needs a meter and a current setting).
CONF_SUPPLY_GUARD: Final = "supply_guard"
# A place's own price sensor (a summer house in another price area); none: the household's.
CONF_SITE_PRICE_ENTITY: Final = "site_price_entity"
# How long the guard looks back for the house's peaks before it turns the cars up (minutes).
CONF_SUPPLY_WAIT: Final = "supply_wait"
DEFAULT_SUPPLY_WAIT: Final = 15
# Shared supply: how cars share a slot there is not room for all of them in. In line (the first
# takes what it needs), or by need (each a share by the kWh it lacks).
CONF_SUPPLY_SHARE: Final = "supply_share"
SHARE_QUEUE: Final = "queue"
SHARE_NEED: Final = "need"
SHARE_OPTIONS: Final = [SHARE_QUEUE, SHARE_NEED]
# The weather: a weather entity whose hourly forecast moves the house forecast with the temperature.
CONF_WEATHER_ENTITY: Final = "weather_entity"
# A heat pump: its power (shown, and part of the house), and a switch that holds it back (on) for a while
# when the house and the cars need more than the limit, before a car is stopped.
CONF_HEAT_PUMP_POWER: Final = "heat_pump_power"
CONF_HEAT_PUMP_BLOCK: Final = "heat_pump_block"
# The sun: a grid power sensor (W or kW, positive when the house buys) turns it on.
CONF_GRID_POWER: Final = "grid_power"
CONF_GRID_INVERTED: Final = "grid_power_inverted"
CONF_SOLAR_POWER: Final = "solar_power"
CONF_BATTERY_SOC: Final = "battery_soc"
CONF_BATTERY_POWER: Final = "battery_power"  # positive when the home battery charges
CONF_BATTERY_INVERTED: Final = "battery_power_inverted"
# Below this level the home battery keeps the sun it takes; above it the cars may have it.
CONF_BATTERY_FIRST: Final = "battery_first_until"
DEFAULT_BATTERY_FIRST: Final = 100.0
# A switch that holds the home battery (no discharging) while a car charges from the grid.
CONF_BATTERY_HOLD: Final = "battery_hold"
# Use the solar forecast of the Energy dashboard.
CONF_SOLAR_FORECAST: Final = "solar_forecast"
# A switch that sets the charger to three phases (on) or one (off).
CONF_PHASE_ENTITY: Final = "phase_entity"
DEFAULT_SUPPLY_RESERVE: Final = 6.0
CONF_ENERGY_ENTITY: Final = "energy_entity"

# ----------------------------------------------------------------------
# Vehicle settings (stored, edited with entities and in the panel)

SET_MODE: Final = "mode"
SET_TARGET_SOC: Final = "target_soc"
# The steps the target moves in: "auto" (the car's own charge limit's, as before), or 1, 5 or 10 %.
# With 1, 5 or 10 EV Planner stops the car at the target itself, and sets the car's limit to the
# step above it as a safety net (80 % for 75 % on a car that takes tens).
SET_TARGET_STEP: Final = "target_step"
TARGET_STEP_AUTO: Final = "auto"
TARGET_STEPS: Final = [TARGET_STEP_AUTO, "1", "5", "10"]
SET_MANUAL_SOC: Final = "manual_soc"
SET_MIN_SOC: Final = "min_soc"
SET_READY_BY: Final = "ready_by"
SET_USE_READY_BY: Final = "use_ready_by"
SET_SCHEDULE: Final = "schedule"
SET_EARLIEST_START: Final = "earliest_start"
# The battery size the household took from what the charges show (kWh), over the setup's.
SET_CAPACITY: Final = "capacity"
SET_USE_EARLIEST_START: Final = "use_earliest_start"
SET_CONTINUOUS: Final = "continuous"
# The phases the car charges on (GitHub #49, 2.5.2b10): "auto" (as seen on the place's meters), "1" or "3".
SET_PHASES: Final = "phases"
PHASES_CHOICES: Final = ("auto", "1", "3")
# Split plans: one period instead, when that costs at most this much more per kWh.
SET_JOIN_ENABLED: Final = "join_period"
SET_JOIN_WITHIN: Final = "join_within"
SET_CEILING_ENABLED: Final = "price_ceiling_enabled"
SET_CEILING: Final = "price_ceiling"
# The ceiling as the average price up to the ready-by time plus this many percent.
SET_CEILING_RELATIVE: Final = "price_ceiling_relative"
SET_CEILING_ABOVE: Final = "price_ceiling_above"
SET_LOW_PRICE_ENABLED: Final = "low_price_charging"
SET_LOW_PRICE_LEVEL: Final = "low_price_level"
SET_LOW_SOC_ENABLED: Final = "low_soc_charging"
SET_LOW_SOC_LEVEL: Final = "low_soc_level"
# Once it charges for a low battery, it goes on to the level and this much more (GitHub #38; 2.5.0b91).
SET_LOW_SOC_MARGIN: Final = "low_soc_margin"
SET_OPPORTUNISTIC: Final = "opportunistic"
SET_OPPORTUNISTIC_LEVEL: Final = "opportunistic_level"
SET_FOLLOW_LEVEL: Final = "follow_level"
SET_KEEP_ON: Final = "keep_charger_on"
SET_REMINDER: Final = "reminder"
SET_REMINDER_TIME: Final = "reminder_time"
SET_REMINDER_SOC: Final = "reminder_soc"
SET_REMINDER_PRICE_ENABLED: Final = "reminder_price_enabled"
SET_REMINDER_PRICE: Final = "reminder_price"
SET_REMINDER_DAYS: Final = "reminder_days"
SET_REMINDER_REPEAT: Final = "reminder_repeat"
SET_REMINDER_HORIZON: Final = "reminder_horizon"
SET_NOTIFY_TARGETS: Final = "notify_targets"
# A reminder is repeated at most this many times a day.
REMINDER_MAX_REPEATS: Final = 3
SET_LIVE: Final = "live_notification"
SET_NOTIFY_DONE: Final = "notify_done"
SET_NOTIFY_PLUG: Final = "notify_plug"
# A message at the ready-by time with how it went, and a warning when the car cannot be ready.
SET_NOTIFY_RECEIPT: Final = "notify_receipt"
# Messages about the car also when it is away from the household's places (charging on the road).
SET_NOTIFY_AWAY: Final = "notify_away"
# Charge earlier when it costs at most ``early_within`` more per kWh than the cheapest plan.
SET_EARLY_ENABLED: Final = "prefer_early"
SET_KNOWN_PRICES: Final = "known_prices"
# Insight learns the car's even and odd weeks apart (GitHub #48; 2.5.2b4).
SET_WEEK_PARITY: Final = "week_parity"
SET_CHARGE_ON_LATE: Final = "charge_on_late"
# A one-off ready-by time (a preset: tomorrow morning, this afternoon, the weekend, a holiday), before the week plan.
SET_TRIP: Final = "trip"
SET_MORNING: Final = "morning_time"
SET_AFTERNOON: Final = "afternoon_time"
SET_MIDDAY: Final = "midday_time"
SET_EVENING: Final = "evening_time"
TRIP_MORNING: Final = "morning"
TRIP_AFTERNOON: Final = "afternoon"
TRIP_TOMORROW_AFTERNOON: Final = "tomorrow_afternoon"
TRIP_MIDDAY: Final = "midday"
TRIP_EVENING: Final = "evening"
TRIP_WEEKEND: Final = "weekend"
TRIP_HOLIDAY: Final = "holiday"
# One departure moved, from the week plan's editor (2.5.0b48): that day only, at its own time.
TRIP_ONCE: Final = "once"
TRIP_KINDS: Final = (
    TRIP_MORNING,
    TRIP_MIDDAY,
    TRIP_EVENING,
    TRIP_AFTERNOON,
    TRIP_TOMORROW_AFTERNOON,
    TRIP_WEEKEND,
    TRIP_HOLIDAY,
)
# The weekend charges only at the cheapest prices: at most this share above the lowest known.
TRIP_WEEKEND_ABOVE: Final = 0.10
# A holiday charges only in the cheapest hours: this share of them.
TRIP_HOLIDAY_SHARE: Final = 0.10
# The climate: the temperature, how long before leaving, and whether it starts by itself.
SET_CLIMATE_TEMP: Final = "climate_temperature"
SET_CLIMATE_MINUTES: Final = "climate_minutes"
SET_CLIMATE_AUTO: Final = "climate_auto"
SET_CLIMATE_BELOW: Final = "climate_below"
SET_CLIMATE_PLUGGED: Final = "climate_plugged_only"
# The climate before the week plan's ready-by time, per weekday: {"mon": 21.5}.
SET_DAY_CLIMATE: Final = "day_climate"
# The word that marks a car's trips in the household's calendars (the first word of its name by default).
SET_CALENDAR_KEYWORD: Final = "calendar_keyword"
# The car's climate, chosen in the panel (before 2.5 in its setup; none: found on the car's device).
SET_CLIMATE_ENTITY: Final = "climate_entity"
SET_EARLY_WITHIN: Final = "early_within"
# Charge to ``topup_level`` at the cheapest prices, and the rest just before the ready-by time.
SET_TOPUP_ENABLED: Final = "topup"
SET_TOPUP_LEVEL: Final = "topup_level"
# Shared supply: what a car must have by its ready-by time before other cars fill up (0: its whole target),
# and whether it comes first when there is not enough for every car.
SET_MUST_SOC: Final = "must_soc"
SET_PRIORITY: Final = "priority"
PRIORITY_NORMAL: Final = "normal"
PRIORITY_FIRST: Final = "first"
PRIORITY_OPTIONS: Final = [PRIORITY_NORMAL, PRIORITY_FIRST]
# Charging on the sun: off, the sun and the plan, or only the sun.
SET_SOLAR: Final = "solar"
SOLAR_OFF: Final = "off"
SOLAR_SURPLUS: Final = "surplus"
SOLAR_ONLY: Final = "only"
SOLAR_OPTIONS: Final = [SOLAR_OFF, SOLAR_SURPLUS, SOLAR_ONLY]
# How the car looks in the panel's drawing of the house.
SET_BODY: Final = "body"
BODY_OPTIONS: Final = ["mini", "sedan", "suv", "estate", "van", "photo"]
SET_PAINT: Final = "paint"
SET_SPOT: Final = "spot"
SPOT_OPTIONS: Final = ["auto", "left", "right"]
PAINT_OPTIONS: Final = ["white", "black"]
# A target per weekday of the ready-by time: {"fri": 100}.
SET_DAY_TARGETS: Final = "day_targets"
# The days whose own target is Fast (2.5.0b46): kept to also while Insight's week plan steers ("Auto").
SET_DAY_FIXED: Final = "day_fixed"
# The week plan changed for one date only (2.5.0b61): {"2026-11-25": {"time": "07:00" | "none" | None,
# "target": 90 | None}}. Each date has its own, so one does not take another's place; the week plan's
# other days are as they are. A date gone by is dropped.
SET_DAY_ONCE: Final = "day_once"
# "Ingen afgang" (2.5.0b99; PLANREGLER.md, rule 16): the days Insight puts no learned departure in. A weekday
# ("thu", every week) or a date ("2026-11-26", that day only). The day's ready-by is "none" as before, so without
# Insight nothing is different.
SET_DAY_OFF: Final = "day_off"
# Lad nu to this level (2.5.0b47, the quick menu): only while the mode is Lad nu, then forgotten.
SET_NOW_TARGET: Final = "now_target"
# The car's own limit before a trip's higher target raised it (2.5.0b65): put back when the trip is over.
SET_TRIP_LIMIT_FROM: Final = "trip_limit_from"
# What raised the car's limit, and for which departure: {"by": trip|day|low_price, "at": iso} (2.5.2b37).
SET_DAY_LIMIT_FOR: Final = "day_limit_for"
# Warmth from the grid while the car preconditions at home (PLANREGLER.md, rule 26; 2.5.2b28): the charger is on while
# the climate runs; a car that would charge has its own limit set to its level for it (and back after), or may charge
# a little when its limit cannot be set and that is allowed. The limit it had is kept until it is set back.
SET_PREHEAT_GRID: Final = "preheat_grid"
SET_PREHEAT_CHARGE: Final = "preheat_charge"
SET_PREHEAT_LIMIT_FROM: Final = "preheat_limit_from"
# The week plan (2.5.0b35): the level the low-price hours charge to (0: the target), a full charge every so
# many days (Tesla asks for 100 % once a week), and how much a charge takes: "cheapest" (what is needed, and
# more in the week's cheapest hours) or "fill" (every stay to the target).
SET_LOW_PRICE_SOC: Final = "low_price_soc"
# More steps for "Lad ved lav pris" (2.5.0b110; PLANREGLER.md, rule 18): [price, level] pairs on top of the first
# (low_price_level, low_price_soc). The highest level among the steps at or over the price applies; 0 is the target.
SET_LOW_PRICE_STEPS: Final = "low_price_steps"
SET_FULL_ENABLED: Final = "full_charge"
SET_FULL_LEVEL: Final = "full_level"
SET_FULL_DAYS: Final = "full_days"
SET_AMOUNT: Final = "charge_amount"
AMOUNT_CHEAPEST: Final = "cheapest"
AMOUNT_FILL: Final = "fill"
AMOUNT_OPTIONS: Final = [AMOUNT_CHEAPEST, AMOUNT_FILL]

MODE_SMART: Final = "smart"
MODE_CHARGE_NOW: Final = "charge_now"
MODE_PAUSE: Final = "pause"
MODE_OFF: Final = "off"
MODES: Final = [MODE_SMART, MODE_CHARGE_NOW, MODE_PAUSE, MODE_OFF]

OPPORTUNISTIC_OFF: Final = "off"
OPPORTUNISTIC_LOWER: Final = "lower_ceiling"
OPPORTUNISTIC_FOLLOW: Final = "follow_end_price"
OPPORTUNISTIC_OPTIONS: Final = [OPPORTUNISTIC_OFF, OPPORTUNISTIC_LOWER, OPPORTUNISTIC_FOLLOW]

WEEKDAYS: Final = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
SCHEDULE_DEFAULT: Final = "default"
SCHEDULE_NONE: Final = "none"

# Not a setting: makes a car forget that it does not charge again after a pause.
FORGET_RESUME: Final = "forget_resume"

DEFAULT_VEHICLE_SETTINGS: Final[dict[str, object]] = {
    SET_MODE: MODE_SMART,
    SET_TARGET_SOC: 80.0,
    SET_TARGET_STEP: TARGET_STEP_AUTO,
    SET_MANUAL_SOC: 50.0,
    SET_MIN_SOC: 0.0,
    SET_READY_BY: "07:00",
    SET_USE_READY_BY: True,
    SET_SCHEDULE: {},
    SET_EARLIEST_START: "18:00",
    SET_USE_EARLIEST_START: False,
    SET_CONTINUOUS: False,
    SET_PHASES: "auto",
    SET_JOIN_ENABLED: False,
    SET_JOIN_WITHIN: 0.05,
    SET_CEILING_ENABLED: False,
    SET_CEILING: 2.0,
    SET_CEILING_RELATIVE: False,
    SET_CEILING_ABOVE: 10.0,
    SET_LOW_PRICE_ENABLED: False,
    SET_LOW_PRICE_LEVEL: 0.3,
    SET_LOW_SOC_ENABLED: False,
    SET_LOW_SOC_LEVEL: 20.0,
    SET_LOW_SOC_MARGIN: 0.0,
    SET_OPPORTUNISTIC: OPPORTUNISTIC_OFF,
    SET_OPPORTUNISTIC_LEVEL: 50.0,
    SET_FOLLOW_LEVEL: 90.0,
    SET_KEEP_ON: False,
    SET_REMINDER: False,
    SET_REMINDER_TIME: "16:00",
    SET_REMINDER_SOC: 60.0,
    SET_REMINDER_PRICE_ENABLED: False,
    SET_REMINDER_PRICE: 2.2,
    SET_REMINDER_DAYS: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
    SET_REMINDER_REPEAT: 0,
    SET_REMINDER_HORIZON: 24,
    SET_NOTIFY_TARGETS: [],
    SET_LIVE: False,
    SET_NOTIFY_DONE: False,
    # Off for a new car since 2.5.0b112 (the owner's decision: fewer messages); a car a household had before keeps
    # what it had (household.OLD_CAR_MESSAGES, written once).
    SET_NOTIFY_PLUG: False,
    SET_NOTIFY_RECEIPT: False,
    SET_NOTIFY_AWAY: False,
    SET_EARLY_ENABLED: False,
    SET_KNOWN_PRICES: False,
    SET_WEEK_PARITY: False,
    SET_CHARGE_ON_LATE: True,
    SET_TRIP: None,
    SET_MORNING: "06:00",
    SET_AFTERNOON: "15:00",
    SET_MIDDAY: "12:00",
    SET_EVENING: "17:00",
    SET_CLIMATE_TEMP: 21.0,
    SET_CLIMATE_MINUTES: 15,
    SET_CLIMATE_AUTO: False,
    SET_CLIMATE_BELOW: 5.0,
    SET_CLIMATE_PLUGGED: True,
    SET_DAY_CLIMATE: {},
    SET_CALENDAR_KEYWORD: "",
    SET_CLIMATE_ENTITY: "",
    SET_EARLY_WITHIN: 0.02,
    SET_TOPUP_ENABLED: False,
    SET_TOPUP_LEVEL: 80.0,
    SET_MUST_SOC: 0.0,
    SET_PRIORITY: PRIORITY_NORMAL,
    SET_SOLAR: SOLAR_OFF,
    SET_BODY: "sedan",
    SET_PAINT: "white",
    SET_SPOT: "auto",
    SET_DAY_TARGETS: {},
    SET_DAY_FIXED: [],
    SET_DAY_ONCE: {},
    SET_DAY_OFF: [],
    SET_NOW_TARGET: None,
    SET_TRIP_LIMIT_FROM: None,
    SET_DAY_LIMIT_FOR: None,
    # On (the owner, 14/12): the warmth from the grid wherever it can be had; off, the battery warms the car.
    SET_PREHEAT_GRID: True,
    SET_PREHEAT_CHARGE: False,
    SET_PREHEAT_LIMIT_FROM: None,
    SET_LOW_PRICE_SOC: 0.0,
    SET_LOW_PRICE_STEPS: [],
    SET_FULL_ENABLED: False,
    SET_FULL_LEVEL: 100.0,
    SET_FULL_DAYS: 7,
    SET_AMOUNT: AMOUNT_CHEAPEST,
}

# ----------------------------------------------------------------------
# State

CONTROL_RELEASED: Final = "released"
CONTROL_CHARGE: Final = "charge"
CONTROL_PAUSE: Final = "pause"
CONTROL_OPTIONS: Final = [CONTROL_RELEASED, CONTROL_CHARGE, CONTROL_PAUSE]

# Why the vehicle should (not) charge now.
REASON_OFF: Final = "off"
REASON_PAUSED: Final = "paused"
REASON_UNPLUGGED: Final = "unplugged"
REASON_AWAY: Final = "away"
REASON_FULL: Final = "full"
REASON_CHARGE_NOW: Final = "charge_now"
REASON_LOW_SOC: Final = "low_soc"
REASON_LOW_PRICE: Final = "low_price"
REASON_PLANNED: Final = "planned"
REASON_KEEP_ON: Final = "keep_on"
REASON_WAITING: Final = "waiting"
# Charging is decided, but the supply has no room (6 A) for the car now: it starts when the meter shows it.
REASON_NO_ROOM: Final = "no_room"
REASON_CHARGER_BUSY: Final = "charger_busy"
REASON_SOLAR: Final = "solar"
REASON_PREHEAT: Final = "preheat"
REASON_LATE: Final = "late"

STATUS_OFF: Final = "off"
STATUS_PAUSED: Final = "paused"
STATUS_UNPLUGGED: Final = "unplugged"
STATUS_PLANNED: Final = "planned"
STATUS_CHARGING: Final = "charging"
STATUS_CHARGING_NOW: Final = "charging_now"
STATUS_LOW_SOC: Final = "charging_low_soc"
STATUS_LOW_PRICE: Final = "charging_low_price"
STATUS_KEEPING_ON: Final = "keeping_on"
STATUS_COMPLETED: Final = "completed"
STATUS_NO_PLAN: Final = "no_plan"
STATUS_CHARGER_BUSY: Final = "charger_busy"
STATUS_NO_SOC: Final = "no_soc"
STATUS_SOLAR: Final = "charging_solar"
STATUS_WAITING_SUN: Final = "waiting_for_sun"
STATUS_WAITING_ROOM: Final = "waiting_for_room"
STATUS_PREHEATING: Final = "preheating"
# The new car recognition cannot tell where the car is, and keeps its hands off it (2.5.2b32): "Styres ikke nu".
STATUS_HANDS_OFF: Final = "hands_off"
ERROR_INVALID_INPUT: Final = "invalid_input"
ERROR_LIMIT_NOT_ABOVE_SOC: Final = "limit_not_above_soc"
ERROR_NO_PRICE_DATA: Final = "no_price_data"
ERROR_NOT_ENOUGH_PRICES: Final = "not_enough_prices"
ERROR_NO_WINDOW: Final = "no_window"
ERROR_CEILING_TOO_LOW: Final = "ceiling_too_low"
VEHICLE_STATUS_OPTIONS: Final = [
    STATUS_OFF,
    STATUS_PAUSED,
    STATUS_UNPLUGGED,
    STATUS_PLANNED,
    STATUS_CHARGING,
    STATUS_CHARGING_NOW,
    STATUS_LOW_SOC,
    STATUS_LOW_PRICE,
    STATUS_KEEPING_ON,
    STATUS_COMPLETED,
    STATUS_NO_PLAN,
    STATUS_CHARGER_BUSY,
    STATUS_NO_SOC,
    STATUS_SOLAR,
    STATUS_WAITING_SUN,
    STATUS_WAITING_ROOM,
    ERROR_NO_PRICE_DATA,
    ERROR_NOT_ENOUGH_PRICES,
    ERROR_NO_WINDOW,
    ERROR_CEILING_TOO_LOW,
    STATUS_PREHEATING,
    STATUS_HANDS_OFF,
]

# Guest (EV Guest's statuses)
GUEST_READY: Final = "ready"
GUEST_PLANNED: Final = "planned"
GUEST_CHARGING: Final = "charging"
GUEST_COMPLETED: Final = "completed"
GUEST_STOPPED: Final = "stopped"
GUEST_STATUS_OPTIONS: Final = [
    GUEST_READY,
    GUEST_PLANNED,
    GUEST_CHARGING,
    GUEST_COMPLETED,
    GUEST_STOPPED,
    ERROR_INVALID_INPUT,
    ERROR_LIMIT_NOT_ABOVE_SOC,
    ERROR_NO_PRICE_DATA,
    ERROR_NOT_ENOUGH_PRICES,
    ERROR_NO_WINDOW,
]
ERROR_LICENSE_PLATE_REQUIRED: Final = "license_plate_required"
ERROR_MOTORAPI_KEY_MISSING: Final = "motorapi_key_missing"
ERROR_INVALID_API_KEY: Final = "invalid_api_key"
ERROR_VEHICLE_NOT_FOUND: Final = "vehicle_not_found"
ERROR_LOOKUP_FAILED: Final = "lookup_failed"

GUEST_PLATE: Final = "license_plate"
GUEST_SOC: Final = "soc"
GUEST_BATTERY: Final = "battery_capacity"
GUEST_POWER: Final = "charger_power"
GUEST_LIMIT: Final = "charge_limit"
GUEST_READY_BY: Final = "charge_completion_time"
GUEST_USE_READY_BY: Final = "use_completion_time"
GUEST_CONTINUOUS: Final = "continuous_charging_preferred"
GUEST_CHARGER: Final = "charger"
# The guest's ready-by time as one of the household's departures (its id; empty: the guest's own time).
GUEST_DEPARTURE: Final = "departure"
# The most the guest's charge may cost per kWh (None: no ceiling).
GUEST_CEILING: Final = "price_ceiling"
# The steps the guest's target moves in (1, 5 or 10 %).
GUEST_STEP: Final = "target_step"

RELEASE_PLAN_END: Final = "plan_end"
RELEASE_NEW_GUEST: Final = "new_guest"
RELEASE_UNPLUGGED: Final = "unplugged"
RELEASE_CLEARED: Final = "cleared"
RELEASE_STOPPED: Final = "stopped"
# A car of the household was plugged in at the guest's charger: the guest has gone.
RELEASE_HOUSEHOLD: Final = "household_car"

# ----------------------------------------------------------------------
# Timing

PLANNING_HORIZON: Final = timedelta(hours=48)
# How far ahead the graphs show the price forecast after the published prices (2.5.2b1).
SHOWN_FORECAST: Final = timedelta(hours=49)
RECALCULATE_DELAY: Final = 1.0
METER_GRACE: Final = timedelta(minutes=10)
PROGRESS_INTERVAL: Final = timedelta(minutes=1)
UNPLUG_DELAY: Final = timedelta(minutes=1)
# A guest that drove off after the charge is forgotten after this; the charge stays in the history.
GUEST_CLEAR_AFTER: Final = timedelta(minutes=30)
POST_PLAN_HOLD: Final = timedelta(hours=24)
VERIFY_DELAY: Final = timedelta(minutes=6)
# Waits between the checks that charging did what it was told: a command that
# did not take is sent again after each of the first ones, then reported.
VERIFY_BACKOFF: Final = (timedelta(minutes=6), timedelta(minutes=12))
# While a problem is reported, it is checked (and the command sent once more) this often.
PROBLEM_RECHECK: Final = timedelta(minutes=30)
# ... and sent once more after each of these with nothing changed, then not until something changes (2.5.2b38).
PROBLEM_BACKOFF: Final = (timedelta(minutes=30), timedelta(hours=1), timedelta(hours=2))
# At most this many commands per car per hour, so a car that does not listen is not flooded.
COMMANDS_PER_HOUR: Final = 12
# A command to a car or charger is given up after this long (seconds): a cloud that hangs holds nothing else up.
COMMAND_TIMEOUT: Final = 30.0
# After a command that failed, the next try waits this long: longer each time in a row.
CONTROL_BACKOFF: Final = (
    timedelta(minutes=1),
    timedelta(minutes=2),
    timedelta(minutes=5),
    timedelta(minutes=10),
    timedelta(minutes=15),
)
# This many failed commands in a row are reported as a repair, until one gets through.
CONTROL_FAILS_ISSUE: Final = 3
# A car EV Planner has paused is not started again within this time (a changed mode starts it at once).
MIN_REST: Final = timedelta(minutes=2)
# Counters (energy, time) are written to disk at most this often (seconds); the rest within a second.
SAVE_COUNTERS: Final = 120.0
# Many updates in a row postpone the recalculation, but never longer than this (seconds).
RECALCULATE_MAX_WAIT: Final = 5.0
# A charging sensor that does not answer is asked again this many times before the check gives up.
VERIFY_UNKNOWN_TRIES: Final = 5
# The same command is not sent again within this time, except to check it.
COMMAND_REPEAT: Final = timedelta(seconds=60)
# A car with a plug sensor must stay unplugged this long before its charge goes to the history.
UNPLUG_CONFIRM: Final = timedelta(minutes=2)
# A plugged-in car whose place says "away" is away after this long (2.5.2b28): a Tesla's "located at home" falls off
# for a few seconds several times a day, and its charge was let go of and taken again each time. The cable going out
# counts at once, as before.
AWAY_CONFIRM: Final = timedelta(minutes=2)
# Something else turns a switch on again that EV Planner turned off (2.5.2b28, GitHub #57): this many times within
# ``OUTSIDE_ON_WITHIN`` and the household is told, at most once a day for each switch. A switch EV Planner itself
# turned on this little while ago is its own.
OUTSIDE_ON_TIMES: Final = 2
OUTSIDE_ON_WITHIN: Final = timedelta(hours=1)
OUTSIDE_ON_TOLD: Final = timedelta(hours=24)
OUTSIDE_ON_OWN: Final = timedelta(seconds=90)
# Charging that stops and starts again within this time is one period (a charging sensor that flickers).
PERIOD_JOIN: Final = timedelta(minutes=2)
# Without a plug sensor, a charge smaller than this without a rise in the charge level is a blip: it
# is joined to the next charge that starts within BLIP_HOLD, else it is left out of the history.
BLIP_KWH: Final = 0.5
BLIP_HOLD: Final = timedelta(hours=6)
# A guest car seen unplugged in a pause between periods: checked again this long after the next
# period starts (some chargers report "no car" while charging is paused).
GUEST_PAUSE_UNPLUG_CHECK: Final = timedelta(minutes=5)
CALENDAR_REFRESH: Final = timedelta(minutes=15)
CALENDAR_LOOKAHEAD: Final = timedelta(hours=36)
LIVE_MIN_INTERVAL: Final = timedelta(minutes=5)
WIDGET_MIN_INTERVAL: Final = timedelta(minutes=15)

# ----------------------------------------------------------------------
# Storage, actions, misc

STORAGE_VERSION: Final = 1
STORAGE_KEY: Final = f"{DOMAIN}.{{entry_id}}"
# The panel's modes (2.5.0b111): Classic ("simple"), Modern ("classic") and Futuristic ("futuristic"). The household
# keeps the one a person who chose none lands on, decided once (see ``household.mode_default_of``).
PANEL_MODE_SIMPLE: Final = "simple"
PANEL_MODE_FUTURISTIC: Final = "futuristic"
PANEL_MODE_DEFAULTS: Final = (PANEL_MODE_SIMPLE, PANEL_MODE_FUTURISTIC)
HISTORY_LIMIT: Final = 200
# A charge away from home (kontering, 2.5.2b8): paid by the household, free, paid by the employer, or on a
# subscription. Free and the employer's count in the kWh and km, not in what the driving cost.
OUTSIDE_KINDS: Final = ("paid", "free", "work", "sub")
OUTSIDE_UNPAID: Final = ("free", "work")

SERVICE_RECALCULATE: Final = "recalculate"
SERVICE_SET_MODE: Final = "set_mode"
SERVICE_SET_TRIP: Final = "set_trip"
SERVICE_CLIMATE: Final = "climate"
SERVICE_GUEST_LOOKUP: Final = "guest_lookup"
SERVICE_GUEST_PLAN: Final = "guest_plan"
SERVICE_GUEST_CHARGE_NOW: Final = "guest_charge_now"
SERVICE_GUEST_STOP: Final = "guest_stop"
SERVICE_NEW_GUEST: Final = "new_guest"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
ATTR_VEHICLE: Final = "vehicle"
ATTR_MODE: Final = "mode"

EVENT_NOTIFICATION_ACTION: Final = "mobile_app_notification_action"
ACTION_CHARGE_NOW: Final = "EV_PLANNER_CHARGE_NOW"
ACTION_FOLLOW_PLAN: Final = "EV_PLANNER_FOLLOW_PLAN"
# Insight's question about tonight (2.5.0b83): keep the car that is plugged in, or swap to the one the plan wants.
ACTION_KEEP_NIGHT: Final = "EV_PLANNER_KEEP_NIGHT"
ACTION_SWAP_NIGHT: Final = "EV_PLANNER_SWAP_NIGHT"
# "Færre af denne slags" on Insight's "I aften" and "I nat" (2.5.0b85).
ACTION_FEWER: Final = "EV_PLANNER_FEWER"
# A charge away from home: its price written in the message, or "free" (kontering, 2.5.2b8). Android's companion app
# answers a written reply as "REPLY".
ACTION_OUTSIDE: Final = "EV_PLANNER_OUTSIDE"
ACTION_OUTSIDE_FREE: Final = "EV_PLANNER_OUTFREE"
ACTION_REPLY: Final = "REPLY"
EVENT_NOTIFICATION_CLEARED: Final = "mobile_app_notification_cleared"

ISSUE_PRICE_ENTITY_MISSING: Final = "price_entity_missing"
ISSUE_ENTITY_MISSING: Final = "entity_missing"
ISSUE_CONTROL_FAILED: Final = "control_failed"
ISSUE_CHARGER_MISSING: Final = "charger_missing"
ISSUE_SOC_SHARED: Final = "soc_shared"

DATASET_CACHE_KEY: Final = f"{DOMAIN}_open_ev_data_cache"
DATASET_CACHE_TTL: Final = timedelta(hours=24)
MOTORAPI_BASE_URL: Final = "https://v1.motorapi.dk"
NHTSA_DECODE_URL: Final = "https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValuesExtended/{vin}?format=json"
OPEN_EV_DATA_URL: Final = "https://raw.githubusercontent.com/KilowattApp/open-ev-data/main/data/ev-data.json"
OPEN_EV_DATA_FALLBACK_URL: Final = "https://raw.githubusercontent.com/KilowattApp/open-ev-data/master/data/ev-data.json"

REDACT_KEYS: Final = {CONF_MOTORAPI_KEY, "vin", GUEST_PLATE, "plate", "plates"}

ESC_DOMAIN: Final = "ev_smart_charging"

# What used to be settings of the whole household (under Configure) and now belongs to a place, or
# to a part at a place. Read from the old settings as long as they are still there.
SITE_KEYS: Final = (
    CONF_ZONE,
    CONF_SITE_PRICE_ENTITY,
    CONF_SUPPLY_LIMIT,
    CONF_SUPPLY_PHASES,
    CONF_SUPPLY_METER,
    CONF_SUPPLY_RESERVE,
    CONF_SUPPLY_MARGIN,
    CONF_SUPPLY_GUARD,
    CONF_SUPPLY_WAIT,
    CONF_SUPPLY_SHARE,
    CONF_WEATHER_ENTITY,
    CONF_GRID_POWER,
    CONF_GRID_INVERTED,
    CONF_EXPORT_PRICE,
    CONF_EXPORT_PRICE_ENTITY,
)
PART_KEYS: Final = {
    SUBENTRY_SOLAR: (CONF_SOLAR_POWER, CONF_SOLAR_FORECAST),
    SUBENTRY_BATTERY: (
        CONF_BATTERY_SOC,
        CONF_BATTERY_POWER,
        CONF_BATTERY_INVERTED,
        CONF_BATTERY_FIRST,
        CONF_BATTERY_HOLD,
    ),
    SUBENTRY_HEAT_PUMP: (CONF_HEAT_PUMP_POWER, CONF_HEAT_PUMP_BLOCK),
}
MOVED_KEYS: Final = (*SITE_KEYS, *(key for keys in PART_KEYS.values() for key in keys))

# The message centre's kinds of message (each with its own choices), and the holidays and special days.
MESSAGE_KINDS: Final = (
    "evening",
    "reminder",
    "plug",
    "live",
    "done",
    "short",
    "receipt",
    "outside",
    "guard",
    "pick",
    "problem",
    "pair",
)
# These are always sent; only who gets them, the look and the quiet hours can be chosen.
MESSAGE_ALWAYS: Final = ("problem", "pair")
# These go through the quiet hours unless the household says otherwise.
MESSAGE_THROUGH: Final = ("short", "problem", "pair")
DAY_KEYS: Final = (
    "jul",
    "nytaar",
    "fastelavn",
    "paaske",
    "halloween",
    "fodselsdag",
    "grundlov",
    "sankthans",
    "valentin",
    "aarsdag",
    "bryllup",
)

# Få hjælp, phase B (2.5.0b79): EV Planner's own help, a Worker that files a package in a private repo. Empty: not
# set up yet (the app then shares the package or opens a GitHub issue).
HELP_ENDPOINT: Final = "https://evp-help.c-dinnsen.workers.dev"
