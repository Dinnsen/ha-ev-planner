"""Make the Lab's data and presets.

    python scripts/site/lab/engine/make_presets.py

Writes ``engine/data/prices.json`` (the example price profiles), ``engine/data/app-template.json`` (the app
preview's frame, from a frontend fixture without its personal details) and ``presets/*.json`` (each preset's
scenario with its Result from ``lab.run``). ``tests/test_site_lab.py`` checks that running it again changes nothing.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

ENGINE = Path(__file__).resolve().parent
LAB = ENGINE.parent
ROOT = ENGINE.parents[3]
DATA = ENGINE / "data"
PRESETS = LAB / "presets"
FIXTURE = ROOT / "tests_frontend" / "fixtures" / "shared-supply.json"

# ----------------------------------------------------------------------
# Prices: DKK per kWh as a household pays them (spot, grid tariff, fees, 25 % VAT), a quarter at a time from
# Monday 00:00. Examples with a typical shape, not market data.

VAT = 1.25
FEES = 0.12  # Energinet and the supplier's add-on (DKK/kWh before VAT); the electricity tax is near nil in 2026
# The grid tariff by hour (DKK/kWh before VAT), as the Danish grid companies' time tariffs: winter and summer.
TARIFF_WINTER = [0.15] * 6 + [0.45] * 11 + [1.35] * 4 + [0.45] * 3
TARIFF_SUMMER = [0.12] * 6 + [0.20] * 11 + [0.55] * 4 + [0.20] * 3


def _noise(index: int, seed: int) -> float:
    """-1 to 1, the same every time (a small hash, not random)."""
    value = (index * 2654435761 + seed * 40503) % 1000003
    return value / 1000003 * 2 - 1


def _profile(
    spot_by_hour: list[float], days: list[float], tariff: list[float], seed: int, wobble: float
) -> list[float]:
    out = []
    for day in range(7):
        for quarter in range(96):
            hour = quarter // 4
            spot = spot_by_hour[hour] * days[day] + wobble * _noise(day * 96 + quarter, seed)
            out.append(round((spot + tariff[hour] + FEES) * VAT, 4))
    return out


def prices() -> dict[str, Any]:
    winter_spot = [
        0.42,
        0.38,
        0.36,
        0.35,
        0.37,
        0.45,
        0.70,
        0.95,
        0.98,
        0.85,
        0.75,
        0.70,
        0.68,
        0.66,
        0.70,
        0.80,
        0.95,
        1.15,
        1.20,
        1.05,
        0.85,
        0.70,
        0.58,
        0.48,
    ]
    spring_spot = [
        0.55,
        0.50,
        0.48,
        0.47,
        0.50,
        0.58,
        0.75,
        0.85,
        0.65,
        0.40,
        0.22,
        0.12,
        0.08,
        0.10,
        0.18,
        0.35,
        0.60,
        0.85,
        0.95,
        0.90,
        0.80,
        0.70,
        0.62,
        0.58,
    ]
    flat = [round(1.60, 4)] * (7 * 96)
    spiky = []
    for index in range(7 * 96):
        day, quarter = divmod(index, 96)
        hour = quarter // 4
        base = winter_spot[hour] * (0.4, 1.6, 0.6, 1.9, 0.5, 1.2, 0.3)[day]
        jump = _noise(index, 7)
        if jump > 0.93:
            base += 2.5 * (jump - 0.9) * 20  # a short spike when the wind drops
        elif jump < -0.9:
            base -= 0.6  # a windy quarter below zero
        spiky.append(round((base + TARIFF_WINTER[hour] + FEES) * VAT, 4))
    return {
        "note": "Example prices (DKK/kWh incl. grid tariff, fees and VAT), not market data.",
        "start": "Monday 00:00, 15-minute quarters, 7 days; repeated after the week",
        "profiles": {
            "winter-dk1": {
                "title_da": "Vinter, Vestdanmark",
                "title_en": "Winter, West Denmark",
                "quarters": _profile(winter_spot, [1.0, 0.55, 1.25, 1.4, 0.8, 0.6, 0.45], TARIFF_WINTER, 1, 0.04),
            },
            "spring-dk2": {
                "title_da": "Forår, Østdanmark",
                "title_en": "Spring, East Denmark",
                "quarters": _profile(spring_spot, [1.0, 1.1, 0.9, 1.2, 1.0, 0.7, 0.5], TARIFF_SUMMER, 2, 0.03),
            },
            "flat": {"title_da": "Fast pris", "title_en": "Fixed price", "quarters": flat},
            "spiky": {"title_da": "Blæsende og urolig", "title_en": "Windy and volatile", "quarters": spiky},
        },
    }


# ----------------------------------------------------------------------
# The app preview's frame


def app_template() -> dict[str, Any]:
    """The panel state's frame from a fixture: every personal detail and every number of its own taken out."""
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    vehicle = fixture["vehicles"][0]
    charger = fixture["chargers"][0]
    for key in ("history", "months"):
        vehicle[key] = [] if key == "history" else {}
    vehicle["month"] = {"energy": 0, "cost": 0, "sessions": 0}
    vehicle["plan"] = None
    vehicle["settings"] = {**vehicle["settings"], "notify_targets": [], "reminder": False}
    guest = fixture["guest"]
    guest["history"] = []
    guest["inputs"] = {**guest["inputs"], "license_plate": ""}
    settings = {key: value for key, value in fixture["settings"].items() if key not in ("payment_text", "bill_price")}
    return {
        "entry_id": "lab",
        "title": "EV Planner",
        "now": None,
        "currency": fixture["currency"],
        "prices": [],
        "price_issue": None,
        "supply": None,
        "solar": None,
        "heat_pump": None,
        "home": None,
        "vehicles": [],
        "chargers": [],
        "sites": [],
        "guest": guest,
        "config": {
            "price_entity": "sensor.energi_data_service",
            "notify": [],
            "notify_names": {},
            "notify_all": [],
            "update_widgets": False,
        },
        "settings": settings,
        "vehicle_template": vehicle,
        "charger_template": charger,
    }


# ----------------------------------------------------------------------
# The presets

MONDAY = "2026-01-12T16:00:00+01:00"
WORK_WEEK = {"mon": 45, "tue": 45, "wed": 45, "thu": 45, "fri": 60, "sat": 20, "sun": 40}


def _zaptec(cid: str, name: str) -> dict[str, Any]:
    return {"id": cid, "name": name, "model": "zaptec_go", "max_kw": 11, "phases": 3, "current_control": True}


def presets() -> list[dict[str, Any]]:
    elroq = {"id": "a", "name": "Elroq", "model": "skoda-elroq-85", "capacity_kwh": 77, "max_ac_kw": 11, "phases": 3}
    model_y = {
        "id": "b",
        "name": "Model Y",
        "model": "tesla-model-y-lr",
        "capacity_kwh": 75,
        "max_ac_kw": 11,
        "phases": 3,
    }
    zoe = {"id": "b", "name": "Zoe", "model": "renault-zoe-r135", "capacity_kwh": 52, "max_ac_kw": 22, "phases": 3}
    ev3 = {"id": "b", "name": "EV3", "model": "kia-ev3-81", "capacity_kwh": 78, "max_ac_kw": 11, "phases": 3}
    house = {"base_a": 3, "evening_a": 9, "heat_pump": False}
    return [
        {
            "id": "one-car",
            "title_da": "Én bil, en almindelig aften",
            "title_en": "One car, an ordinary evening",
            "blurb_da": "Hjem kl. 16 med 38 %, klar kl. 7.",
            "blurb_en": "Home at 16 with 38 %, ready at 7.",
            "scenario": {
                "start": MONDAY,
                "insight": False,
                "prices": "winter-dk1",
                "house": house,
                "supply": {"fuse_a": 25, "phases": 3, "meter": False, "guard": False},
                "chargers": [_zaptec("c1", "Carport")],
                "cars": [{**elroq, "soc": 38, "target": 80, "departure": "07:00", "charger": "c1", "week": WORK_WEEK}],
            },
        },
        {
            "id": "two-cars-heat-pump",
            "title_da": "To biler, én 25 A-sikring og varmepumpe",
            "title_en": "Two cars, one 25 A fuse and a heat pump",
            "blurb_da": "Måler og vagt deler strømmen, huset først.",
            "blurb_en": "A meter and the guard share the current, the house first.",
            "scenario": {
                "start": MONDAY,
                "insight": False,
                "prices": "winter-dk1",
                "house": {"base_a": 4, "evening_a": 11, "heat_pump": True},
                "supply": {"fuse_a": 25, "phases": 3, "meter": True, "guard": True},
                "chargers": [_zaptec("c1", "Carport"), _zaptec("c2", "Indkørsel")],
                "cars": [
                    {**elroq, "soc": 30, "target": 80, "departure": "07:00", "charger": "c1", "week": WORK_WEEK},
                    {
                        **model_y,
                        "soc": 25,
                        "target": 80,
                        "departure": "07:30",
                        "charger": "c2",
                        "week": {"mon": 70, "tue": 70, "wed": 70, "thu": 70, "fri": 70, "sat": 30, "sun": 30},
                    },
                ],
            },
        },
        {
            "id": "two-chargers-no-meter",
            "title_da": "To biler, to ladere, ingen måler",
            "title_en": "Two cars, two chargers, no meter",
            "blurb_da": "Uden måler regner planen med en fast reserve til huset.",
            "blurb_en": "Without a meter the plan keeps a fixed reserve for the house.",
            "scenario": {
                "start": MONDAY,
                "insight": False,
                "prices": "winter-dk1",
                "house": {"base_a": 3, "evening_a": 10, "heat_pump": False},
                "supply": {"fuse_a": 25, "phases": 3, "meter": False, "guard": False},
                "chargers": [
                    _zaptec("c1", "Carport"),
                    {
                        "id": "c2",
                        "name": "Garage",
                        "model": "easee_home",
                        "max_kw": 11,
                        "phases": 3,
                        "current_control": True,
                    },
                ],
                "cars": [
                    {**elroq, "soc": 35, "target": 80, "departure": "07:00", "charger": "c1", "week": WORK_WEEK},
                    {
                        **zoe,
                        "soc": 40,
                        "target": 90,
                        "departure": "08:00",
                        "charger": "c2",
                        "week": {"mon": 30, "tue": 30, "wed": 30, "thu": 30, "fri": 30, "sat": 10, "sun": 10},
                    },
                ],
            },
        },
        {
            "id": "busy-household",
            "title_da": "En travl husstand med Insight",
            "title_en": "A busy household with Insight",
            "blurb_da": "To biler, måler og vagt; ugeplanen vælger ugens billigste nætter.",
            "blurb_en": "Two cars, a meter and the guard; the week plan picks the week's cheapest nights.",
            "scenario": {
                "start": MONDAY,
                "insight": True,
                "prices": "winter-dk1",
                "house": {"base_a": 4, "evening_a": 10, "heat_pump": True},
                "supply": {"fuse_a": 25, "phases": 3, "meter": True, "guard": True},
                "chargers": [_zaptec("c1", "Carport"), _zaptec("c2", "Indkørsel")],
                "cars": [
                    {
                        **elroq,
                        "soc": 45,
                        "target": 80,
                        "departure": "07:00",
                        "charger": "c1",
                        "week": {"mon": 60, "tue": 60, "wed": 60, "thu": 60, "fri": 120, "sat": 30, "sun": 200},
                    },
                    {
                        **ev3,
                        "soc": 55,
                        "target": 80,
                        "departure": "07:45",
                        "charger": "c2",
                        "week": {"mon": 35, "tue": 35, "wed": 35, "thu": 35, "fri": 35, "sat": 15, "sun": 0},
                    },
                ],
            },
        },
        {
            "id": "weekend-trip",
            "title_da": "Weekendtur: Fast lørdag 100 %",
            "title_en": "Weekend trip: Fast Saturday 100 %",
            "blurb_da": "Lørdag skal bilen være fuld kl. 9 til 280 km.",
            "blurb_en": "On Saturday the car must be full at 9 for 280 km.",
            "scenario": {
                "start": MONDAY,
                "insight": True,
                "prices": "winter-dk1",
                "house": house,
                "supply": {"fuse_a": 25, "phases": 3, "meter": True, "guard": True},
                "chargers": [_zaptec("c1", "Carport")],
                "cars": [
                    {
                        **elroq,
                        "soc": 50,
                        "target": 80,
                        "departure": "07:00",
                        "charger": "c1",
                        "fast": {"sat": 100},
                        "week": {"mon": 40, "tue": 40, "wed": 40, "thu": 40, "fri": 40, "sat": 280, "sun": 0},
                    }
                ],
            },
        },
        {
            "id": "cold-night",
            "title_da": "Kold nat, højt husforbrug",
            "title_en": "Cold night, high house load",
            "blurb_da": "Varmepumpe og aftenspidser: vagten skruer bilerne ned i tide.",
            "blurb_en": "Heat pump and evening peaks: the guard turns the cars down in time.",
            "scenario": {
                "start": MONDAY,
                "insight": False,
                "prices": "spiky",
                "house": {"base_a": 7, "evening_a": 16, "heat_pump": True},
                "supply": {"fuse_a": 25, "phases": 3, "meter": True, "guard": True},
                "chargers": [_zaptec("c1", "Carport"), _zaptec("c2", "Indkørsel")],
                "cars": [
                    {**elroq, "soc": 20, "target": 80, "departure": "06:30", "charger": "c1", "week": WORK_WEEK},
                    {**model_y, "soc": 30, "target": 80, "departure": "07:00", "charger": "c2", "week": WORK_WEEK},
                ],
            },
        },
        {
            "id": "spring-week",
            "title_da": "Forårsuge uden solceller",
            "title_en": "A spring week without solar panels",
            "blurb_da": "Billigst midt på dagen: Insight lader i weekendens middagstimer.",
            "blurb_en": "Cheapest at midday: Insight charges in the weekend's noon hours.",
            "scenario": {
                "start": "2026-04-13T16:00:00+02:00",
                "insight": True,
                "prices": "spring-dk2",
                "house": {"base_a": 2, "evening_a": 7, "heat_pump": False},
                "supply": {"fuse_a": 25, "phases": 3, "meter": True, "guard": False},
                "chargers": [_zaptec("c1", "Carport")],
                "cars": [{**elroq, "soc": 60, "target": 80, "departure": "07:30", "charger": "c1", "week": WORK_WEEK}],
            },
        },
        {
            "id": "small-fuse",
            "title_da": "Lille sikring: 16 A",
            "title_en": "Small fuse: 16 A",
            "blurb_da": "Lidt plads om aftenen: planen lader om natten, når huset er stille.",
            "blurb_en": "Little room in the evening: the plan charges at night, when the house is quiet.",
            "scenario": {
                "start": MONDAY,
                "insight": False,
                "prices": "winter-dk1",
                "house": {"base_a": 3, "evening_a": 10, "heat_pump": False},
                "supply": {"fuse_a": 16, "phases": 3, "meter": True, "guard": True},
                "chargers": [
                    {
                        "id": "c1",
                        "name": "Carport",
                        "model": "easee_home",
                        "max_kw": 11,
                        "phases": 3,
                        "current_control": True,
                    }
                ],
                "cars": [{**zoe, "soc": 25, "target": 85, "departure": "07:00", "charger": "c1", "week": WORK_WEEK}],
            },
        },
    ]


def write(path: Path, data: Any, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if compact
        else json.dumps(data, ensure_ascii=False, indent=1)
    )
    path.write_text(text + "\n", encoding="utf-8")


def main() -> None:
    write(DATA / "prices.json", prices(), compact=True)
    write(DATA / "app-template.json", app_template())
    sys.path.insert(0, str(ENGINE))
    import lab

    lab._DATA.clear()
    for old in PRESETS.glob("*.json"):
        old.unlink()
    order = []
    for preset in presets():
        result = lab.run(preset["scenario"])
        write(PRESETS / f"{preset['id']}.json", {**preset, "result": result}, compact=True)
        order.append(preset["id"])
        week = result["week"]
        print(
            f"{preset['id']:24} without {week['without']['cost']:7.2f} kr  with {week['with']['cost']:7.2f} kr  "
            f"peak {result['peak_a']:5.1f} A"
        )
    write(PRESETS / "index.json", {"presets": order})


if __name__ == "__main__":
    main()
