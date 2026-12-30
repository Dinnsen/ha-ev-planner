"""The support file's timeline: one short line per event, the last 48 hours."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.ev_household_planner.timeline import DASH, TIMES, clean, line, lines, windows

TZ = ZoneInfo("Europe/Copenhagen")
EVENING = datetime(2026, 11, 22, 21, 14, tzinfo=TZ)


def at(minutes: float) -> str:
    return (EVENING + timedelta(minutes=minutes)).isoformat()


def a_short_night() -> list[dict]:
    """A tester (2.5.0b65): a short plan the page showed as "lader 00-00", and Morgen at 100 % with the car at 80 %."""
    return [
        {"at": at(0), "kind": "plugged_in", "vehicle": "Tesla", "by": "car", "soc": 42.0},
        {
            "at": at(1),
            "kind": "plan",
            "vehicle": "Tesla",
            "soc": 42.0,
            "target": 90.0,
            "segments": [
                [
                    datetime(2026, 11, 23, 0, 15, tzinfo=TZ).isoformat(),
                    datetime(2026, 11, 23, 0, 30, tzinfo=TZ).isoformat(),
                ]
            ],
            "cost": 2.05,
            "energy": 2.5,
        },
        {"at": at(1), "kind": "decision", "vehicle": "Tesla", "control": "pause", "reason": "waiting"},
        {"at": at(181), "kind": "command", "entity": "switch.tesla_charger", "on": True, "name": "Tesla", "soc": 42.0},
        {"at": at(300), "kind": "car_limit", "vehicle": "Tesla", "limit": 100.0, "before": 80.0, "by": "trip"},
        {
            "at": at(581),
            "kind": "command",
            "entity": "switch.tesla_charger",
            "on": False,
            "name": "Tesla",
            "soc": 100.0,
        },
        {"at": at(588), "kind": "unplugged", "vehicle": "Tesla", "soc": 100.0},
    ]


def test_a_short_night_reads_minute_by_minute() -> None:
    out = lines(a_short_night(), lang="da", tz=TZ)
    assert out[0] == "— søn 22/11 —"
    assert out[1] == "21:14 Tesla sat i · SoC 42 %"
    assert out[2] == f"21:15 Tesla plan: 00:15{DASH}00:30 → 90 % (pris 0,82) · sat i"
    assert out[3] == "21:15 Tesla → lader ikke (venter på billigere time)"
    assert out[4] == "— man 23/11 —"
    assert out[5] == "00:15 Tesla start · 42 %"
    assert out[6] == "02:14 Tesla grænse 80→100 % (tur)"
    assert out[7] == "06:55 Tesla stop · 100 %"
    assert out[8] == "07:02 Tesla taget ud · 100 %"


def test_a_short_window_keeps_its_minutes() -> None:
    """Never "00-00": the window is written with minutes."""
    start = datetime(2026, 11, 23, 0, 15, tzinfo=TZ)
    assert windows([[start.isoformat(), (start + timedelta(minutes=15)).isoformat()]], TZ) == f"00:15{DASH}00:30"
    assert windows([{"start": start, "end": start + timedelta(hours=2, minutes=25)}], TZ) == f"00:15{DASH}02:40"


def test_the_trip_limit_line() -> None:
    item = {"at": at(0), "kind": "car_limit", "vehicle": "Tesla", "limit": 100, "before": 80, "by": "trip"}
    assert line(item, lang="da", tz=TZ) == "Tesla grænse 80→100 % (tur)"
    back = {"at": at(5), "kind": "car_limit", "vehicle": "Tesla", "limit": 80, "by": "trip_over"}
    assert line(back, lang="en", tz=TZ) == "Tesla limit back to 80 % (trip over)"


def test_repeats_become_one_line() -> None:
    events = [{"at": at(i), "kind": "start_waits", "vehicle": "Tesla", "waits": 30 - i} for i in range(20)]
    events.append({"at": at(20), "kind": "unplugged", "vehicle": "Tesla", "soc": 55})
    out = lines(events, lang="da", tz=TZ)
    assert out[1] == f"21:14{DASH}21:33 Tesla venter på plads på forsyningen {TIMES}20"
    assert out[2] == "21:34 Tesla taget ud · 55 %"


def test_the_plan_says_why_it_changed() -> None:
    first = {"at": at(0), "kind": "plan", "vehicle": "Tesla", "target": 80, "segments": [[at(60), at(120)]]}
    second = {**first, "at": at(30), "target": 100, "deadline": at(600)}
    out = lines([first, second], lang="da", tz=TZ)
    assert out[2].endswith("· mål 80 %→100 % · afgang kl. 07:14")


def test_no_entity_ids_and_no_email() -> None:
    events = [
        {"at": at(0), "kind": "command", "entity": "switch.ok_charger_abc", "on": True},
        {
            "at": at(1),
            "kind": "command",
            "entity": "switch.ok_charger_abc",
            "on": False,
            "error": "switch.ok_charger_abc failed",
        },
        {
            "at": at(2),
            "kind": "plugged_note",
            "vehicle": "Tesla",
            "message": "Skriv til anna@example.com om sensor.tesla_battery",
        },
        {"at": at(3), "kind": "settings", "vehicle": "Tesla", "changes": {"soc_entity": "sensor.tesla_battery_level"}},
        {"at": at(4), "kind": "car_limit", "vehicle": "Tesla", "error": "number.tesla_charge_limit is read-only"},
    ]
    text = "\n".join(lines(events, lang="da", tz=TZ, names={"switch.ok_charger_abc": "OK-lader"}))
    assert "@" not in text and "example.com" not in text
    assert "switch." not in text and "sensor." not in text and "number." not in text
    assert "OK-lader start" in text and "OK-lader stop" in text
    assert clean("x@y.dk sensor.a_b") == "… …"


def test_only_the_last_48_hours() -> None:
    old = {"at": (EVENING - timedelta(hours=50)).isoformat(), "kind": "plugged_in", "vehicle": "Tesla", "soc": 10}
    new = {"at": at(0), "kind": "unplugged", "vehicle": "Tesla", "soc": 80}
    out = lines([old, new], lang="en", tz=TZ, now=EVENING + timedelta(minutes=5))
    assert out == ["— Sun 22/11 —", "21:14 Tesla unplugged · 80 %"]


def test_a_plan_error_and_a_removed_trip_are_said_in_words() -> None:
    plan = {"at": at(0), "kind": "plan", "vehicle": "EQB", "error": "limit_not_above_soc", "target": 65}
    assert line(plan, lang="da", tz=TZ) == "EQB plan: ingen (allerede ved målet)"
    trip = {"at": at(1), "kind": "trip", "vehicle": "EQB", "preset": None, "deadline": None}
    assert line(trip, lang="en", tz=TZ) == "EQB trip removed"


EVERY_KIND = [
    {"kind": "plug_states", "name": "Carport", "entity": "sensor.carport_status", "states": "charging"},
    {"kind": "plug_states", "name": "Carport", "entity": "sensor.carport_status"},
    {"kind": "plugged_in", "vehicle": "Tesla"},
    {"kind": "unplugged", "vehicle": "Tesla"},
    {"kind": "plan", "vehicle": "Tesla", "segments": []},
    {
        "kind": "plan",
        "vehicle": "Tesla",
        "segments": [{"start": "x", "end": "y"}, "bad", ["2026-11-22T22:00:00+01:00"]],
    },
    {"kind": "decision", "vehicle": "Tesla", "control": "charge", "reason": "planned"},
    {"kind": "decision", "vehicle": "Tesla", "control": "pause", "reason": "unplugged"},
    {"kind": "decision", "vehicle": "Tesla", "control": "released"},
    {"kind": "command", "vehicle": "guest", "on": True, "error": "timeout"},
    {"kind": "car_limit", "vehicle": "Tesla", "by": "trip", "limit": 100},
    {"kind": "car_limit", "vehicle": "Tesla", "limit": 90},
    {"kind": "trip", "vehicle": "Tesla", "deadline": "2026-11-23T07:00:00+01:00", "target": 90},
    {"kind": "trip_over", "vehicle": "Tesla"},
    {"kind": "guard", "reading": None},
    {"kind": "guard", "reading": 24.5, "limit": 25},
    {"kind": "guard_pause", "vehicle": "Tesla"},
    {"kind": "climate", "vehicle": "Tesla", "on": True},
    {"kind": "climate", "vehicle": "Tesla", "on": False, "error": "unavailable"},
    {"kind": "charger_plugged_in", "charger": "Carport"},
    {"kind": "late", "vehicle": "Tesla", "soc": 60, "target": 90},
    {"kind": "elsewhere", "vehicle": "Tesla"},
    {"kind": "elsewhere_ended", "vehicle": "Tesla"},
    {"kind": "charging_elsewhere", "vehicle": "Tesla"},
    {"kind": "outside_priced", "vehicle": "Tesla", "cost": 189, "how": "paid"},
    {"kind": "outside_added", "vehicle": "Tesla", "energy": 20},
    {"kind": "meter_still", "vehicle": "Tesla", "charger": "Carport"},
    {"kind": "current", "vehicle": "Tesla", "amps": 10, "error": "no"},
    {"kind": "current", "amps": None},
    {"kind": "current_outside", "amps": 40},
    {"kind": "current_unclamp", "amps": 16},
    {"kind": "settings", "changes": {"a": 1, "b": [1], "c": None, "d": "x", "e": True}},
    {"kind": "settings", "changes": {}},
    {"kind": "notification", "title": "Tesla i aften"},
    {"kind": "paired", "vehicle": "Tesla", "charger": "Carport"},
    {"kind": "asked_car", "vehicle": "Tesla"},
    {"kind": "week_plan", "vehicle": "Tesla", "target": 45},
    {"kind": "calendar", "vehicle": "Tesla", "departure": "2026-11-23T07:00:00+01:00", "target": 80},
    {"kind": "open_charger", "charger": "Carport"},
    {"kind": "heat_pump_held"},
    {"kind": "heat_pump_released"},
    {"kind": "guest_released"},
    {"kind": "guest_cleared"},
    {"kind": "selftest", "result": "ok (6/6)"},
    {"kind": "fix", "key": "car_limit"},
    {"kind": "house_includes", "value": True},
    {"kind": "house_includes", "value": False},
    {"kind": "insight_prices"},
    {"kind": "something_new", "vehicle": "Tesla"},
    {"kind": "something_else"},
    {"kind": "plugged_note", "vehicle": "Tesla"},
]


def test_every_kind_has_a_line_in_both_languages() -> None:
    for lang in ("da", "en"):
        events = [{"at": at(i), **item} for i, item in enumerate(EVERY_KIND)]
        events.append({"at": "not a time", "kind": "unplugged"})
        events.append({"kind": "unplugged"})
        out = lines(events, lang=lang, tz=TZ)
        text = "\n".join(out)
        assert "{" not in text and "None" not in text
        assert len(out) > 35
    assert line({"at": at(0), "kind": "insight_backfill"}, lang="da") is None
    assert line({"at": at(0), "kind": "settings", "changes": "x"}, lang="da") is None
    assert line({"at": "2026-11-22T21:00:00", "kind": "unplugged", "vehicle": "T"}, lang="xx") == "T unplugged"
    assert windows(None, TZ) == ""
