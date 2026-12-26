"""The support file's timeline: the last 48 hours as one short line per event.

The event log (events.py) holds everything with its figures; this turns it into what a person reads
first, so a problem can be followed in two minutes::

    21:14 Tesla sat i · SoC 42 %
    21:15 Tesla plan: 00:15-02:40 → 90 % (pris 0,82) · sat i
    00:15 Tesla start
    02:40 Tesla grænse 80→100 % (tur)
    06:55 Tesla stop · 100 %
    07:02 Tesla taget ud · 100 %

Pure functions, no Home Assistant: cars and chargers by their names, never an entity id or an e-mail.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from datetime import datetime, timedelta, tzinfo
import re
from typing import Any

TIMELINE_HOURS = 48

# What is written in place of an entity id or an e-mail address found in a free text.
_ENTITY = re.compile(r"\b[a-z_]+\.[a-z0-9_]{2,}\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_GONE = "…"
DASH = "\u2013"
TIMES = "\u00d7"

# Kinds that come many times in a row: one line for the run, with how many.
_RUNS = {"start_waits", "guard", "current", "asked_car", "current_outside", "current_unclamp", "decision_waits"}

WEEKDAYS = {
    "da": ["man", "tir", "ons", "tor", "fre", "lør", "søn"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
}

TEXTS: dict[str, dict[str, str]] = {
    "da": {
        "plugged_in": "{car} sat i",
        "unplugged": "{car} taget ud",
        "away_wait": "{car} siger ude, men er sat i: venter 2 min",
        "plan": "{car} plan: {windows} → {target}",
        "plan_none": "{car} plan: intet at lade",
        "plan_error": "{car} plan: ingen ({error})",
        "price": "pris {price}",
        "why_plugged": "sat i",
        "why_target": "mål {before}→{after}",
        "why_deadline": "afgang kl. {time}",
        "charge": "{car} → lad ({reason})",
        "pause": "{car} → lader ikke ({reason})",
        "released": "{car} → frigivet",
        "start": "{name} start",
        "stop": "{name} stop",
        "failed": "fejl: {error}",
        "limit_trip": "{car} grænse {before}→{limit} (tur)",
        "limit_day": "{car} grænse {before}→{limit} (dagens mål)",
        "limit_back": "{car} grænse tilbage til {limit} (tur slut)",
        "limit_set": "{car} grænse → {limit}",
        "limit_error": "{car} grænse kunne ikke sættes: {error}",
        "trip": "{car} tur: afgang {when} → {target}",
        "trip_over": "{car} tur slut",
        "trip_removed": "{car} tur fjernet",
        "start_waits": "{car} venter på plads på forsyningen",
        "guard": "vagt: {reading} A, grænse {limit} A",
        "guard_blind": "vagt: ingen måling",
        "guard_pause": "{car} sat på pause af vagten",
        "outside_on": "{entity} tændt af noget andet end EV Planner ({name} holdt pause)",
        "guard_pause_why": "{car} sat på pause af vagten: {where} {reading} A over {limit} A (hus {house} A + bil {amps} A)",
        "guard_phase": "fase L{phase}",
        "guard_supply": "forsyningen",
        "phases_seen": "{car} lader på {phases} fase{s}{on}",
        "climate_on": "{car} klima til",
        "climate_off": "{car} klima fra",
        "plugged_note": "{car} besked: {message}",
        "charger_plugged_in": "{charger}: kabel sat i",
        "late": "{car} når det ikke: {soc} af {target}",
        "elsewhere": "{car} sat i et andet sted",
        "meter_still": "{charger}: måleren står stille, {car} tælles på effekten",
        "elsewhere_ended": "{car} ikke længere et andet sted",
        "charging_elsewhere": "{car} lader et andet sted",
        "outside_priced": "{car}: ladning ude konteret",
        "outside_added": "{car}: ladning ude skrevet ind",
        "current": "{who} {amps} A",
        "current_outside": "laderens strøm uden for området: {amps} A",
        "current_unclamp": "laderens strøm tilbage til {amps} A",
        "settings": "{car}indstilling: {changes}",
        "notification": "besked: {title}",
        "paired": "{car} ↔ {charger}",
        "asked_car": "spurgte {car}",
        "week_plan": "{car} ugeplan → {target}",
        "calendar": "{car} kalender: afgang {when} → {target}",
        "heat_pump_held": "varmepumpen holdt tilbage",
        "heat_pump_released": "varmepumpen frigivet",
        "open_charger": "{charger} åbnet",
        "hold_unknown": "{charger} slukket: ingen kendt bil",
        "shadow_differs": "Ny genkendelse ville sige {model} ({what} {subject}); i dag: {today}",
        "recognition": "Genkendelse: {what} {subject} ({by})",
        "refrain": "{car} pauses ikke: intet kan pause den, så den starter igen",
        "give_back": "{car} fik sin grænse tilbage",
        "hold_over": "{charger} tændt igen",
        "hand_back": "{charger} tændt igen: bilen, den var slukket for, er væk",
        "hold_allowed": "{charger}: bilen tilladt denne gang",
        "guest_released": "gæsten frigivet",
        "guest_cleared": "gæsten ryddet",
        "selftest": "opsætningstest: {result}",
        "fix": "rettet: {key}",
        "house_includes": "husets måler {state} bilen",
        "plans_disagree": "VAGT: planerne er uenige ({what})",
        "charger_entity": "{charger}: {old} skiftet til {new}",
        "plug_states": "{name}: {entity} er sat i ved {states}",
        "price_entity": "Prissensor: {old} skiftet til {new}",
        "house_includes_yes": "tæller",
        "house_includes_no": "tæller ikke",
        "times": TIMES + "{n}",
        "switch": "kontakt",
        "guest": "gæst",
    },
    "en": {
        "plugged_in": "{car} plugged in",
        "unplugged": "{car} unplugged",
        "away_wait": "{car} says away, but is plugged in: waiting 2 min",
        "plan": "{car} plan: {windows} → {target}",
        "plan_none": "{car} plan: nothing to charge",
        "plan_error": "{car} plan: none ({error})",
        "price": "price {price}",
        "why_plugged": "plugged in",
        "why_target": "target {before}→{after}",
        "why_deadline": "departure {time}",
        "charge": "{car} → charge ({reason})",
        "pause": "{car} → not charging ({reason})",
        "released": "{car} → released",
        "start": "{name} start",
        "stop": "{name} stop",
        "failed": "error: {error}",
        "limit_trip": "{car} limit {before}→{limit} (trip)",
        "limit_day": "{car} limit {before}→{limit} (the day's target)",
        "limit_back": "{car} limit back to {limit} (trip over)",
        "limit_set": "{car} limit → {limit}",
        "limit_error": "{car} limit could not be set: {error}",
        "trip": "{car} trip: departure {when} → {target}",
        "trip_over": "{car} trip over",
        "trip_removed": "{car} trip removed",
        "start_waits": "{car} waits for room on the supply",
        "guard": "guard: {reading} A, limit {limit} A",
        "guard_blind": "guard: no reading",
        "guard_pause": "{car} paused by the guard",
        "outside_on": "{entity} switched on by something else than EV Planner ({name} was paused)",
        "guard_pause_why": "{car} paused by the guard: {where} {reading} A over {limit} A (house {house} A + car {amps} A)",
        "guard_phase": "phase L{phase}",
        "guard_supply": "the supply",
        "phases_seen": "{car} charges on {phases} phase{s}{on}",
        "climate_on": "{car} climate on",
        "climate_off": "{car} climate off",
        "plugged_note": "{car} message: {message}",
        "charger_plugged_in": "{charger}: cable plugged in",
        "late": "{car} will not make it: {soc} of {target}",
        "elsewhere": "{car} plugged in elsewhere",
        "meter_still": "{charger}: the meter stands still, {car} is counted by the power",
        "elsewhere_ended": "{car} no longer elsewhere",
        "charging_elsewhere": "{car} charges elsewhere",
        "outside_priced": "{car}: charge away booked",
        "outside_added": "{car}: charge away written in",
        "current": "{who} {amps} A",
        "current_outside": "the charger's current outside its range: {amps} A",
        "current_unclamp": "the charger's current back to {amps} A",
        "settings": "{car}setting: {changes}",
        "notification": "message: {title}",
        "paired": "{car} ↔ {charger}",
        "asked_car": "asked {car}",
        "week_plan": "{car} week plan → {target}",
        "calendar": "{car} calendar: leaves {when} → {target}",
        "heat_pump_held": "heat pump held back",
        "heat_pump_released": "heat pump released",
        "open_charger": "{charger} opened",
        "hold_unknown": "{charger} off: no car it knows",
        "shadow_differs": "New recognition would say {model} ({what} {subject}); today: {today}",
        "recognition": "Recognition: {what} {subject} ({by})",
        "refrain": "{car} not paused: nothing can pause it so that it starts again",
        "give_back": "{car} got its limit back",
        "hold_over": "{charger} on again",
        "hand_back": "{charger} on again: the car it was off for has gone",
        "hold_allowed": "{charger}: the car allowed this time",
        "guest_released": "guest released",
        "guest_cleared": "guest cleared",
        "selftest": "setup test: {result}",
        "fix": "fixed: {key}",
        "house_includes": "the house meter {state} the car",
        "plans_disagree": "GUARD: the plans disagree ({what})",
        "charger_entity": "{charger}: {old} changed to {new}",
        "plug_states": "{name}: {entity} is plugged in at {states}",
        "price_entity": "Price sensor: {old} changed to {new}",
        "house_includes_yes": "counts",
        "house_includes_no": "does not count",
        "times": TIMES + "{n}",
        "switch": "switch",
        "guest": "guest",
    },
}

# Why there is no plan, from the planner's error keys.
PLAN_ERRORS: dict[str, dict[str, str]] = {
    "da": {
        "limit_not_above_soc": "allerede ved målet",
        "no_price_data": "ingen priser",
        "not_enough_prices": "for få priser",
        "no_window": "intet vindue før klar-tiden",
        "ceiling_too_low": "prisloftet er for lavt",
        "invalid_input": "ugyldige tal",
    },
    "en": {
        "limit_not_above_soc": "already at the target",
        "no_price_data": "no prices",
        "not_enough_prices": "too few prices",
        "no_window": "no window before the ready-by time",
        "ceiling_too_low": "the price ceiling is too low",
        "invalid_input": "invalid figures",
    },
}

REASONS: dict[str, dict[str, str]] = {
    "da": {
        "waiting": "venter på billigere time",
        "planned": "planlagt",
        "full": "mål nået",
        "charge_now": "lad nu",
        "low_soc": "lav SoC",
        "low_price": "lav pris",
        "keep_on": "holdes i gang",
        "preheat": "forvarmer fra nettet",
        "no_room": "vagten",
        "charger_busy": "laderen optaget",
        "solar": "sol",
        "late": "for sent",
        "off": "slået fra",
        "paused": "sat på pause",
        "unplugged": "ikke sat i",
        "away": "ikke hjemme",
    },
    "en": {
        "waiting": "waiting for a cheaper hour",
        "planned": "planned",
        "full": "target reached",
        "charge_now": "charge now",
        "low_soc": "low SoC",
        "low_price": "low price",
        "keep_on": "kept on",
        "preheat": "preconditioning on the grid",
        "no_room": "the guard",
        "charger_busy": "charger busy",
        "solar": "solar",
        "late": "late",
        "off": "off",
        "paused": "paused",
        "unplugged": "not plugged in",
        "away": "away",
    },
}


def clean(text: Any) -> str:
    """A free text without entity ids or e-mail addresses, and short."""
    out = _EMAIL.sub(_GONE, str(text))
    out = _ENTITY.sub(_GONE, out)
    out = " ".join(out.split())
    return out if len(out) <= 80 else out[:79] + "…"


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pct(value: Any) -> str:
    number = _num(value)
    return "?" if number is None else f"{round(number):d} %"


def _dec(value: float, lang: str, places: int = 2) -> str:
    text = f"{value:.{places}f}"
    return text.replace(".", ",") if lang == "da" else text


def _when(value: Any, tz: tzinfo | None) -> datetime | None:
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str) and value:
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            return None
    else:
        return None
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(tz) if tz is not None else moment


def _hm(value: Any, tz: tzinfo | None) -> str:
    moment = _when(value, tz)
    return moment.strftime("%H:%M") if moment else "?"


def _day_hm(value: Any, tz: tzinfo | None) -> str:
    moment = _when(value, tz)
    return moment.strftime("%d/%m %H:%M") if moment else "?"


def windows(segments: Collection[Any] | None, tz: tzinfo | None) -> str:
    """The plan's windows as clock times with minutes: "00:15-00:30, 02:00-02:40" (never "00-00"; written with an en dash)."""
    out = []
    for segment in segments or []:
        if isinstance(segment, Mapping):
            start, end = segment.get("start"), segment.get("end")
        elif isinstance(segment, list | tuple) and len(segment) >= 2:
            start, end = segment[0], segment[1]
        else:
            continue
        out.append(f"{_hm(start, tz)}{DASH}{_hm(end, tz)}")
    return ", ".join(out)


class _Context:
    """What earlier events said: the plan line says why it was made again."""

    def __init__(self) -> None:
        self.plugged: dict[str, datetime] = {}
        self.plans: dict[str, dict[str, Any]] = {}


def _name(item: Mapping[str, Any], names: Mapping[str, str], t: dict[str, str]) -> str:
    """The car or charger a line is about, by name; an entity id becomes the name it belongs to."""
    if item.get("name"):
        return clean(item["name"])
    if item.get("vehicle"):
        vehicle = str(item["vehicle"])
        return t["guest"] if vehicle == "guest" else clean(vehicle)
    entity = item.get("entity")
    if entity and entity in names:
        return clean(names[entity])
    return t["switch"]


def line(
    item: Mapping[str, Any],
    *,
    lang: str = "da",
    tz: tzinfo | None = None,
    names: Mapping[str, str] | None = None,
    context: _Context | None = None,
) -> str | None:
    """One event as a short text (without its time), or None for an event that says nothing to a person."""
    t = TEXTS.get(lang, TEXTS["en"])
    reasons = REASONS.get(lang, REASONS["en"])
    names = names or {}
    ctx = context or _Context()
    kind = str(item.get("kind") or "")
    car = _name(item, names, t)
    at = _when(item.get("at"), tz)
    vid = str(item.get("vehicle") or "")

    if kind == "plugged_in":
        if at is not None:
            ctx.plugged[vid] = at
        text = t["plugged_in"].format(car=car)
        return f"{text} · SoC {_pct(item['soc'])}" if _num(item.get("soc")) is not None else text
    if kind == "outside_on":
        return t["outside_on"].format(entity=clean(item.get("entity") or "?"), name=clean(item.get("name") or "?"))
    if kind == "away_wait":
        return t["away_wait"].format(car=car)
    if kind == "unplugged":
        text = t["unplugged"].format(car=car)
        return f"{text} · {_pct(item['soc'])}" if _num(item.get("soc")) is not None else text
    if kind == "plan":
        before = ctx.plans.get(vid)
        ctx.plans[vid] = dict(item)
        if item.get("error"):
            error = PLAN_ERRORS.get(lang, PLAN_ERRORS["en"]).get(str(item["error"]), clean(item["error"]))
            text = t["plan_error"].format(car=car, error=error)
        elif not item.get("segments"):
            text = t["plan_none"].format(car=car)
        else:
            text = t["plan"].format(car=car, windows=windows(item["segments"], tz), target=_pct(item.get("target")))
            cost, energy = _num(item.get("cost")), _num(item.get("energy"))
            if cost is not None and energy:
                text += f" ({t['price'].format(price=_dec(cost / energy, lang))})"
        why = []
        plugged = ctx.plugged.get(vid)
        if plugged is not None and at is not None and timedelta(0) <= at - plugged <= timedelta(minutes=3):
            why.append(t["why_plugged"])
        elif before is not None:
            if _num(before.get("target")) != _num(item.get("target")) and _num(item.get("target")) is not None:
                why.append(t["why_target"].format(before=_pct(before.get("target")), after=_pct(item.get("target"))))
            if before.get("deadline") != item.get("deadline") and item.get("deadline"):
                why.append(t["why_deadline"].format(time=_hm(item.get("deadline"), tz)))
        return " · ".join([text, *why])
    if kind == "decision":
        reason = reasons.get(str(item.get("reason")), clean(item.get("reason") or ""))
        control = item.get("control")
        if control == "charge":
            return t["charge"].format(car=car, reason=reason)
        if control == "pause":
            # Unplugged and away are said by their own events; the plan's pause says why it waits.
            if item.get("reason") in ("unplugged",):
                return None
            return t["pause"].format(car=car, reason=reason)
        return t["released"].format(car=car)
    if kind == "command":
        text = t["start" if item.get("on") else "stop"].format(name=car)
        if _num(item.get("soc")) is not None:
            text += f" · {_pct(item['soc'])}"
        if item.get("error"):
            text += f" ({t['failed'].format(error=clean(item['error']))})"
        return text
    if kind == "car_limit":
        if item.get("error"):
            return t["limit_error"].format(car=car, error=clean(item["error"]))
        if item.get("by") == "day" and _num(item.get("before")) is not None:
            return t["limit_day"].format(
                car=car, before=_pct(item["before"]).replace(" %", ""), limit=_pct(item.get("limit"))
            )
        if item.get("by") == "trip":
            if _num(item.get("before")) is not None:
                return t["limit_trip"].format(
                    car=car, before=_pct(item["before"]).replace(" %", ""), limit=_pct(item.get("limit"))
                )
            return t["limit_set"].format(car=car, limit=_pct(item.get("limit")))
        if item.get("by") == "trip_over":
            return t["limit_back"].format(car=car, limit=_pct(item.get("limit")))
        return t["limit_set"].format(car=car, limit=_pct(item.get("limit")))
    if kind == "trip":
        if not item.get("deadline"):
            return t["trip_removed"].format(car=car)
        return t["trip"].format(car=car, when=_day_hm(item.get("deadline"), tz), target=_pct(item.get("target")))
    if kind == "trip_over":
        return t["trip_over"].format(car=car)
    if kind == "start_waits":
        return t["start_waits"].format(car=car)
    if kind == "guard":
        if item.get("reading") is None:
            return t["guard_blind"]
        reading, limit = _num(item.get("reading")), _num(item.get("limit"))
        return t["guard"].format(
            reading=_dec(reading, lang, 1) if reading is not None else "?",
            limit=_dec(limit, lang, 0) if limit is not None else "?",
        )
    if kind == "guard_pause":
        reading, limit = _num(item.get("reading")), _num(item.get("limit"))
        if reading is None or limit is None:
            return t["guard_pause"].format(car=car)
        house, amps = _num(item.get("house")), _num(item.get("car_amps"))
        phase = item.get("phase")
        return t["guard_pause_why"].format(
            car=car,
            where=t["guard_phase"].format(phase=phase) if phase else t["guard_supply"],
            reading=_dec(reading, lang, 1),
            limit=_dec(limit, lang, 0),
            house=_dec(house, lang, 1) if house is not None else "?",
            amps=_dec(amps, lang, 1) if amps is not None else "?",
        )
    if kind == "phases_seen":
        phases = _num(item.get("phases")) or 3
        phase = item.get("phase")
        return t["phases_seen"].format(
            car=car,
            phases=int(phases),
            s="r" if phases != 1 and lang == "da" else ("s" if phases != 1 else ""),
            on=f" (L{int(phase) + 1})" if isinstance(phase, int) else "",
        )
    if kind == "climate":
        text = t["climate_on" if item.get("on") else "climate_off"].format(car=car)
        if item.get("error"):
            text += f" ({t['failed'].format(error=clean(item['error']))})"
        return text
    if kind == "plugged_note":
        return t["plugged_note"].format(car=car, message=clean(item.get("message") or ""))
    if kind == "charger_plugged_in":
        return t["charger_plugged_in"].format(charger=clean(item.get("charger") or "?"))
    if kind == "late":
        return t["late"].format(car=car, soc=_pct(item.get("soc")), target=_pct(item.get("target")))
    if kind in (
        "elsewhere",
        "elsewhere_ended",
        "charging_elsewhere",
        "trip_over",
        "guard_pause",
        "outside_priced",
        "outside_added",
    ):
        return t[kind].format(car=car)
    if kind == "meter_still":
        return t[kind].format(car=car, charger=clean(item.get("charger") or "?"))
    if kind == "current":
        amps = _num(item.get("amps"))
        who = clean(item.get("vehicle")) if item.get("vehicle") else t["switch"]
        text = t["current"].format(who=who, amps=_dec(amps, lang, 0) if amps is not None else "?")
        if item.get("error"):
            text += f" ({t['failed'].format(error=clean(item['error']))})"
        return text
    if kind in ("current_outside", "current_unclamp"):
        amps = _num(item.get("amps"))
        return t[kind].format(amps=_dec(amps, lang, 0) if amps is not None else "?")
    if kind == "settings":
        changes = item.get("changes")
        if not isinstance(changes, Mapping) or not changes:
            return None
        parts = []
        for key, value in list(changes.items())[:4]:
            shown = "-" if value is None else value if isinstance(value, str | int | float | bool) else "…"
            parts.append(f"{clean(key)}={clean(shown)}")
        if len(changes) > 4:
            parts.append(f"+{len(changes) - 4}")
        prefix = f"{car} " if item.get("vehicle") else ""
        return t["settings"].format(car=prefix, changes=", ".join(parts))
    if kind == "notification":
        return t["notification"].format(title=clean(item.get("title") or item.get("message") or ""))
    if kind == "paired":
        return t["paired"].format(car=car, charger=clean(item.get("charger") or "?"))
    if kind == "asked_car":
        return t["asked_car"].format(car=car)
    if kind == "week_plan":
        return t["week_plan"].format(car=car, target=_pct(item.get("target")))
    if kind == "calendar":
        return t["calendar"].format(car=car, when=_day_hm(item.get("departure"), tz), target=_pct(item.get("target")))
    if kind == "open_charger":
        return t["open_charger"].format(charger=clean(item.get("charger") or "?"))
    if kind in ("shadow_differs", "recognition"):
        subject = clean(item.get("vehicle") or item.get("charger") or "")
        return t[kind].format(
            what=clean(item.get("what") or ""),
            subject=subject,
            model=clean(str(item.get("model"))),
            today=clean(str(item.get("today"))),
            by=clean(str(item.get("by") or "-")),
        )
    if kind in ("refrain", "give_back"):
        return t[kind].format(car=car)
    if kind in ("hold_unknown", "hold_over", "hold_allowed", "hand_back"):
        return t[kind].format(charger=clean(item.get("charger") or "?"))
    if kind in ("heat_pump_held", "heat_pump_released", "guest_released", "guest_cleared"):
        return t[kind]
    if kind == "selftest":
        return t["selftest"].format(result=clean(item.get("result") or ""))
    if kind == "fix":
        return t["fix"].format(key=clean(item.get("key") or ""))
    if kind == "house_includes":
        state = t["house_includes_yes"] if item.get("value") else t["house_includes_no"]
        return t["house_includes"].format(state=state)
    if kind == "plans_disagree":
        return t["plans_disagree"].format(what=", ".join(clean(str(p)) for p in item.get("problems") or []))
    if kind == "plug_states":
        return t["plug_states"].format(
            name=clean(item.get("name") or "?"),
            entity=clean(item.get("entity") or "?"),
            states=clean(item.get("states") or "-"),
        )
    if kind.startswith("insight") or kind in ("decision_waits",):
        return None
    # Anything else: its kind and whose it is, nothing more.
    return f"{car} {clean(kind)}" if item.get("vehicle") else clean(kind)


def lines(
    events: Iterable[Mapping[str, Any]],
    *,
    lang: str = "da",
    tz: tzinfo | None = None,
    names: Mapping[str, str] | None = None,
    now: datetime | None = None,
    hours: int = TIMELINE_HOURS,
) -> list[str]:
    """The last ``hours`` of events, oldest first, as "HH:MM text" lines; a new day starts with its date.

    Events of the same kind for the same car one after the other become one line with "xn" (a times sign), and
    the time it went on to ("21:14-21:40", with an en dash).
    """
    t = TEXTS.get(lang, TEXTS["en"])
    days = WEEKDAYS.get(lang, WEEKDAYS["en"])
    ctx = _Context()
    since = (now - timedelta(hours=hours)) if now is not None else None
    rows: list[tuple[datetime, datetime, str, tuple[Any, ...], int]] = []
    for item in events:
        at = _when(item.get("at"), tz)
        if at is None:
            continue
        text = line(item, lang=lang, tz=tz, names=names, context=ctx)
        if since is not None and at < since:
            continue
        if not text:
            continue
        kind = str(item.get("kind") or "")
        key: tuple[Any, ...] = (kind, item.get("vehicle"), item.get("entity")) if kind in _RUNS else (text,)
        if rows and rows[-1][3] == key:
            first, _last, shown, _key, count = rows[-1]
            rows[-1] = (first, at, shown, key, count + 1)
            continue
        rows.append((at, at, text, key, 1))
    out: list[str] = []
    day = None
    for first, last, text, _key, count in rows:
        if first.date() != day:
            day = first.date()
            out.append(f"— {days[first.weekday()]} {first.strftime('%d/%m')} —")
        stamp = first.strftime("%H:%M")
        if count > 1:
            if last.strftime("%H:%M") != stamp:
                stamp += DASH + last.strftime("%H:%M")
            text += f" {t['times'].format(n=count)}"
        out.append(f"{stamp} {text}")
    return out
