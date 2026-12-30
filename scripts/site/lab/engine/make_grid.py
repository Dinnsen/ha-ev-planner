"""Make the Lab's data and its grid of households, planned ahead by EV Planner's own code.

    python scripts/site/lab/engine/make_grid.py          # everything (about 12-13 minutes on two cores)
    python scripts/site/lab/engine/make_grid.py --data   # only data/prices.json and data/app-template.json

The page never plans anything itself: a visitor's choices (how many cars and chargers, the main fuse, a meter or
not, how much they drive, the battery tonight, the kind of car) are rounded to the nearest point of this grid, and
the page shows that point's Result, planned here by ``lab.run`` (the real planning modules) without and with
Insight. ``engine.js`` does the rounding (``snap``) and says what was rounded.

Writes:
- ``engine/data/prices.json``: the example price profiles (the grid uses "winter-dk1").
- ``engine/data/app-template.json``: the app preview's frame (the panel's state with neutral values only).
- ``grid/index.json``: the axes, what each value stands for, every key, and the examples.
- ``grid/shared.json``: what every Result has in common (tonight's prices and house, the app's frame).
- ``grid/<key>.json``: each Result, packed (``pack``; ``engine.js`` and ``unpack`` here undo it).

``tests/test_site_lab.py`` checks that the files are what this script makes.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Mapping
import copy
from datetime import datetime, timedelta
from itertools import product
import json
import multiprocessing
import os
from pathlib import Path
import re
import sys
import time
from typing import Any

ENGINE = Path(__file__).resolve().parent
LAB = ENGINE.parent
ROOT = ENGINE.parents[3]
DATA = ENGINE / "data"
GRID = LAB / "grid"
FIXTURE = ROOT / "tests_frontend" / "fixtures" / "shared-supply.json"
FORMAT = 2

# ----------------------------------------------------------------------
# Prices: DKK per kWh as a household pays them (spot, grid tariff, fees, 25 % VAT), a quarter at a time from
# Monday 00:00. Examples with a typical shape, not market data.

VAT = 1.25
FEES = 0.12  # Energinet and the supplier's add-on (DKK/kWh before VAT); the electricity tax is near nil in 2026
# The grid tariff by hour (DKK/kWh before VAT), as the Danish grid companies' time tariffs: winter and summer.
TARIFF_WINTER = [0.15] * 6 + [0.45] * 11 + [1.35] * 4 + [0.45] * 3
TARIFF_SUMMER = [0.12] * 6 + [0.20] * 11 + [0.55] * 4 + [0.20] * 3
WINTER_SPOT = [
    *(0.42, 0.38, 0.36, 0.35, 0.37, 0.45, 0.70, 0.95, 0.98, 0.85, 0.75, 0.70),
    *(0.68, 0.66, 0.70, 0.80, 0.95, 1.15, 1.20, 1.05, 0.85, 0.70, 0.58, 0.48),
]
SPRING_SPOT = [
    *(0.55, 0.50, 0.48, 0.47, 0.50, 0.58, 0.75, 0.85, 0.65, 0.40, 0.22, 0.12),
    *(0.08, 0.10, 0.18, 0.35, 0.60, 0.85, 0.95, 0.90, 0.80, 0.70, 0.62, 0.58),
]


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
    flat = [round(1.60, 4)] * (7 * 96)
    spiky = []
    for index in range(7 * 96):
        day, quarter = divmod(index, 96)
        hour = quarter // 4
        base = WINTER_SPOT[hour] * (0.4, 1.6, 0.6, 1.9, 0.5, 1.2, 0.3)[day]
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
                "quarters": _profile(WINTER_SPOT, [1.0, 0.55, 1.25, 1.4, 0.8, 0.6, 0.45], TARIFF_WINTER, 1, 0.04),
            },
            "spring-dk2": {
                "title_da": "Forår, Østdanmark",
                "title_en": "Spring, East Denmark",
                "quarters": _profile(SPRING_SPOT, [1.0, 1.1, 0.9, 1.2, 1.0, 0.7, 0.5], TARIFF_SUMMER, 2, 0.03),
            },
            "flat": {"title_da": "Fast pris", "title_en": "Fixed price", "quarters": flat},
            "spiky": {"title_da": "Blæsende og urolig", "title_en": "Windy and volatile", "quarters": spiky},
        },
    }


# ----------------------------------------------------------------------
# The app preview's frame


def app_template() -> dict[str, Any]:
    """The panel state's frame: the shape of a frontend fixture, every value neutral (nothing from a real home)."""
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    vehicle = copy.deepcopy(fixture["vehicles"][0])
    charger = copy.deepcopy(fixture["chargers"][0])
    vehicle.update(
        {
            "id": "a",
            "name": "Bil 1",
            "image": None,
            "image_original": None,
            "status": "planned",
            "reason": "waiting",
            "soc": 50,
            "target": 80,
            "capacity": 60,
            "power": 11,
            "charge_speed": 18,
            "charge_power": 11,
            "charger": {"id": "c1", "name": "Lader 1"},
            "deadline": None,
            "plan": None,
            "history": [],
            "months": {},
            "month": {"energy": 0, "cost": 0, "sessions": 0},
        }
    )
    vehicle["settings"] = {
        **vehicle["settings"],
        "notify_targets": [],
        "reminder": False,
        "body": "suv",
        "paint": "white",
        "spot": "auto",
        "day_targets": {},
        "schedule": {},
    }
    charger.update(
        {
            "id": "c1",
            "name": "Lader 1",
            "power": 11,
            "holder": None,
            "image": None,
            "image_original": None,
            "model": "other",
            "model_title": "Lader 1",
            "style": "box",
        }
    )
    guest = copy.deepcopy(fixture["guest"])
    guest["history"] = []
    guest["inputs"] = {**guest["inputs"], "license_plate": "", "battery_capacity": 60, "soc": 30}
    settings = {key: value for key, value in fixture["settings"].items() if key not in ("payment_text", "bill_price")}
    # The departures the panel offers, without any named place.
    settings["departures"] = [
        {key: value for key, value in item.items() if key != "name"}
        for item in settings.get("departures", [])
        if not item.get("name")
    ]
    settings["places"] = {}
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
# The grid

START = "2026-01-12T16:00:00+01:00"  # a Monday in January, home from work
PRICES = "winter-dk1"
TARGET = 80
HOME = "16:00"
HOUSE = {"base_a": 3, "evening_a": 9, "heat_pump": False}  # a house with a typical evening peak, no heat pump
DEPARTURES = ("07:00", "07:30", "08:00")  # Bil 1, Bil 2, Bil 3
CHARGER = {"max_kw": 11, "phases": 3, "current_control": True}  # a wall charger on 3 x 16 A, its current can be set
CAR_IDS = ("a", "b", "c")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# Each axis's values, in order (the order is the distance snap() uses).
AXES: dict[str, list[Any]] = {
    "cars": [1, 2, 3],
    "chargers": [1, 2],
    "fuse_a": [16, 25, 35],
    "meter": [False, True],
    "driving": ["little", "normal", "much"],
    "soc": ["low", "half", "high"],
    "car": ["small", "medium", "large"],
}
# Fewer points where they change little (snap() rounds to them and says so):
# - one charger: a fuse over 25 A gives the same plans as 25 A (the grid's first build: 123 of 126 the same);
# - three cars: only the medium car, and a 25 or 35 A fuse.
ONLY: list[tuple[dict[str, Any], dict[str, tuple[Any, ...]]]] = [
    ({"chargers": 1}, {"fuse_a": (16, 25)}),
    ({"cars": 3}, {"car": ("medium",), "fuse_a": (25, 35)}),
]


def _allowed(point: Mapping[str, Any]) -> bool:
    for when, values in ONLY:
        if all(point[axis] == value for axis, value in when.items()) and any(
            point[axis] not in allowed for axis, allowed in values.items()
        ):
            return False
    return True


def _week(weekday: int, sat: int, sun: int) -> dict[str, int]:
    return {"mon": weekday, "tue": weekday, "wed": weekday, "thu": weekday, "fri": weekday, "sat": sat, "sun": sun}


DRIVING: dict[str, dict[str, Any]] = {
    "little": {
        "km": _week(20, 10, 10),
        "da": "Lidt",
        "en": "A little",
        "about_da": "ca. 20 km om dagen",
        "about_en": "about 20 km a day",
    },
    "normal": {
        "km": {**_week(45, 25, 35), "fri": 60},
        "da": "Normalt",
        "en": "Normal",
        "about_da": "ca. 45 km om dagen",
        "about_en": "about 45 km a day",
    },
    "much": {
        "km": {**_week(80, 200, 30)},
        "da": "Meget",
        "en": "A lot",
        "about_da": "ca. 80 km om dagen og en tur på 200 km lørdag",
        "about_en": "about 80 km a day and a 200 km trip on Saturday",
    },
}
SOC: dict[str, dict[str, Any]] = {
    "low": {"pct": 20, "da": "Lavt", "en": "Low"},
    "half": {"pct": 45, "da": "Halvt", "en": "Half"},
    "high": {"pct": 70, "da": "Højt", "en": "High"},
}
# A kind of car: its battery and how fast it charges at home (a 1-phase car gets 16 A on one phase: 3.7 kW).
CARS: dict[str, dict[str, Any]] = {
    "small": {
        "capacity_kwh": 45,
        "max_ac_kw": 7.4,
        "phases": 1,
        "power_kw": 3.7,
        "kwh_per_100km": 16,
        "da": "Lille bil, lader langsomt",
        "en": "Small car, charges slowly",
        "about_da": "45 kWh batteri, ca. 3,7 kW hjemme",
        "about_en": "45 kWh battery, about 3.7 kW at home",
    },
    "medium": {
        "capacity_kwh": 60,
        "max_ac_kw": 11,
        "phases": 3,
        "power_kw": 11,
        "kwh_per_100km": 17,
        "da": "Mellemstor bil",
        "en": "Medium car",
        "about_da": "60 kWh batteri, 11 kW hjemme",
        "about_en": "60 kWh battery, 11 kW at home",
    },
    "large": {
        "capacity_kwh": 80,
        "max_ac_kw": 11,
        "phases": 3,
        "power_kw": 11,
        "kwh_per_100km": 19,
        "da": "Stor bil",
        "en": "Large car",
        "about_da": "80 kWh batteri, 11 kW hjemme",
        "about_en": "80 kWh battery, 11 kW at home",
    },
}

EXAMPLES = [
    {
        "id": "one-car",
        "key": "1-1-25-m-normal-half-medium",
        "title": {"da": "Én bil, en almindelig uge", "en": "One car, an ordinary week"},
        "blurb": {
            "da": "Hjem kl. 16 med halvt batteri, klar kl. 7.",
            "en": "Home at 4 pm with half a battery, ready at 7.",
        },
    },
    {
        "id": "two-chargers",
        "key": "2-2-25-m-normal-half-medium",
        "title": {"da": "To biler, to ladere", "en": "Two cars, two chargers"},
        "blurb": {
            "da": "Bilerne deler hovedsikringen, huset først.",
            "en": "The cars share the main fuse, the house first.",
        },
    },
    {
        "id": "one-charger",
        "key": "2-1-25-m-normal-half-medium",
        "title": {"da": "To biler, én lader", "en": "Two cars, one charger"},
        "blurb": {
            "da": "Planen siger, hvilken bil der skal i laderen og hvornår.",
            "en": "The plan says which car goes in the charger, and when.",
        },
    },
    {
        "id": "much-driving",
        "key": "1-1-25-m-much-low-large",
        "title": {"da": "Meget kørsel", "en": "A lot of driving"},
        "blurb": {"da": "80 km om dagen og en lang tur lørdag.", "en": "80 km a day and a long trip on Saturday."},
    },
]


def key_of(point: Mapping[str, Any]) -> str:
    """'2-1-25-m-normal-half-medium': cars, chargers, fuse, meter (m) or not (x), driving, battery tonight, car."""
    return "-".join(
        [
            str(point["cars"]),
            str(point["chargers"]),
            str(point["fuse_a"]),
            "m" if point["meter"] else "x",
            point["driving"],
            point["soc"],
            point["car"],
        ]
    )


def point_of(key: str) -> dict[str, Any]:
    cars, chargers, fuse, meter, driving, soc, car = key.split("-")
    return {
        "cars": int(cars),
        "chargers": int(chargers),
        "fuse_a": int(fuse),
        "meter": meter == "m",
        "driving": driving,
        "soc": soc,
        "car": car,
    }


def points() -> Iterator[dict[str, Any]]:
    names = list(AXES)
    for values in product(*AXES.values()):
        point = dict(zip(names, values, strict=True))
        if point["chargers"] > point["cars"]:
            continue
        if not _allowed(point):
            continue
        yield point


def keys() -> list[str]:
    return [key_of(point) for point in points()]


def _charger_of(index: int, chargers: int) -> str:
    """Bil 1 and Bil 3 in Lader 1, Bil 2 in Lader 2 when there are two."""
    return "c2" if chargers == 2 and index == 1 else "c1"


def household(point: Mapping[str, Any]) -> dict[str, Any]:
    """The point's household, as the page describes it."""
    kind = CARS[point["car"]]
    km = DRIVING[point["driving"]]["km"]
    cars = []
    for index in range(point["cars"]):
        cars.append(
            {
                "id": CAR_IDS[index],
                "name": {"da": f"Bil {index + 1}", "en": f"Car {index + 1}"},
                "capacity_kwh": kind["capacity_kwh"],
                "max_ac_kw": kind["max_ac_kw"],
                "phases": kind["phases"],
                "power_kw": kind["power_kw"],
                "kwh_per_100km": kind["kwh_per_100km"],
                "soc": SOC[point["soc"]]["pct"],
                "target": TARGET,
                "departure": DEPARTURES[index],
                "home": HOME,
                "charger": _charger_of(index, point["chargers"]),
                "km": dict(km),
            }
        )
    chargers = [
        {"id": f"c{index + 1}", "name": {"da": f"Lader {index + 1}", "en": f"Charger {index + 1}"}, **CHARGER}
        for index in range(point["chargers"])
    ]
    return {
        "cars": cars,
        "chargers": chargers,
        "fuse_a": point["fuse_a"],
        "meter": point["meter"],
        "house": dict(HOUSE),
        "prices": PRICES,
    }


def scenario(key: str) -> dict[str, Any]:
    """The scenario lab.run plans for a key."""
    home = household(point_of(key))
    return {
        "start": START,
        "prices": home["prices"],
        "house": home["house"],
        "supply": {"fuse_a": home["fuse_a"], "phases": 3, "meter": home["meter"], "guard": home["meter"]},
        "chargers": [
            {
                "id": item["id"],
                "name": item["name"]["da"],
                "max_kw": item["max_kw"],
                "phases": item["phases"],
                "current_control": item["current_control"],
            }
            for item in home["chargers"]
        ],
        "cars": [
            {
                "id": car["id"],
                "name": car["name"]["da"],
                "name_en": car["name"]["en"],
                "capacity_kwh": car["capacity_kwh"],
                "max_ac_kw": car["max_ac_kw"],
                "phases": car["phases"],
                "kwh_per_100km": car["kwh_per_100km"],
                "soc": car["soc"],
                "target": car["target"],
                "departure": car["departure"],
                "home": car["home"],
                "charger": car["charger"],
                "week": car["km"],
            }
            for car in home["cars"]
        ],
    }


def _lab() -> Any:
    if str(ENGINE) not in sys.path:
        sys.path.insert(0, str(ENGINE))
    import lab

    return lab


def result_for(key: str) -> dict[str, Any]:
    """The full Result for a key, as engine.result(key) gives it (Danish names in the app)."""
    point = point_of(key)
    home = household(point)
    result = _lab().run(scenario(key))
    names = {car["id"]: car["name"] for car in home["cars"]}
    names.update({item["id"]: item["name"] for item in home["chargers"]})
    return {"key": key, "setup": point, "household": home, "names": names, **result}


# ----------------------------------------------------------------------
# Packing: what every Result shares goes to shared.json once; times on the week's quarters become "@n".

TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:00[+-]\d\d:\d\d$")
QUARTER = timedelta(minutes=15)
DELETED = "$del"


def delta(value: Any, base: Any) -> Any:
    """What ``value`` has that ``base`` has not (dicts compared key by key; anything else whole)."""
    if not (isinstance(value, dict) and isinstance(base, dict)):
        return value
    out: dict[str, Any] = {}
    for key, item in value.items():
        if key not in base:
            out[key] = item
        elif item != base[key]:
            out[key] = delta(item, base[key])
    gone = [key for key in base if key not in value]
    if gone:
        out[DELETED] = gone
    return out


def apply(base: Any, change: Any) -> Any:
    """``delta`` undone: ``apply(base, delta(value, base)) == value``."""
    if not (isinstance(base, dict) and isinstance(change, dict)):
        return copy.deepcopy(change)
    out = copy.deepcopy(base)
    for key, item in change.items():
        if key == DELETED:
            for gone in item:
                out.pop(gone, None)
        elif isinstance(item, dict) and isinstance(out.get(key), dict):
            out[key] = apply(out[key], item)
        else:
            out[key] = copy.deepcopy(item)
    return out


def _times(value: Any, start: datetime, back: bool = False) -> Any:
    """Every time on a quarter of the week as "@n" (n quarters from the start), or back."""
    if isinstance(value, dict):
        return {key: _times(item, start, back) for key, item in value.items()}
    if isinstance(value, list):
        return [_times(item, start, back) for item in value]
    if isinstance(value, str):
        if back and value.startswith("@") and value[1:].lstrip("-").isdigit():
            return (start + QUARTER * int(value[1:])).isoformat()
        if not back and TIME.match(value):
            moment = datetime.fromisoformat(value)
            steps, rest = divmod(moment - start, QUARTER)
            if not rest and moment.utcoffset() == start.utcoffset() and moment.isoformat() == value:
                return f"@{steps}"
    return value


def _app_base(template: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in template.items() if key not in ("vehicle_template", "charger_template")}


def shared(first: Mapping[str, Any]) -> dict[str, Any]:
    """What every Result has in common, from the first one (pack() checks that each really has it)."""
    template = app_template()
    return {
        "format": FORMAT,
        "start": first["start"],
        "slots": {
            "price": [slot["price"] for slot in first["slots"]],
            "house_a": [slot["house_a"] for slot in first["slots"]],
        },
        "app": {
            **_app_base(template),
            "prices": first["app"]["prices"],
            "time_zone": first["app"]["time_zone"],
        },
        "vehicle": template["vehicle_template"],
        "charger": template["charger_template"],
    }


def _pack_app(app: Mapping[str, Any], common: Mapping[str, Any]) -> dict[str, Any]:
    rest = {key: value for key, value in app.items() if key not in ("vehicles", "chargers")}
    return {
        "vehicles": [delta(item, common["vehicle"]) for item in app["vehicles"]],
        "chargers": [delta(item, common["charger"]) for item in app["chargers"]],
        "rest": delta(rest, common["app"]),
    }


def _unpack_app(packed: Mapping[str, Any], common: Mapping[str, Any]) -> dict[str, Any]:
    app = apply(common["app"], packed["rest"])
    app["vehicles"] = [apply(common["vehicle"], item) for item in packed["vehicles"]]
    app["chargers"] = [apply(common["charger"], item) for item in packed["chargers"]]
    return app


def pack(result: Mapping[str, Any], common: Mapping[str, Any]) -> dict[str, Any]:
    """A Result without what ``common`` (shared.json) has, its times as "@n"."""
    slots = result["slots"]
    if (
        result["start"] != common["start"]
        or [slot["price"] for slot in slots] != common["slots"]["price"]
        or [slot["house_a"] for slot in slots] != common["slots"]["house_a"]
    ):
        raise ValueError(f"{result.get('key')}: not the shared night")
    vids = list(slots[0]["cars"]) if slots else []
    body = {key: value for key, value in result.items() if key not in ("slots", "app", "app_with")}
    body["slots"] = {
        "cars": {vid: [slot["cars"][vid] for slot in slots] for vid in vids},
        "cars_with": {vid: [slot["cars_with"][vid] for slot in slots] for vid in vids},
    }
    body["app"] = _pack_app(result["app"], common)
    body["app_with"] = _pack_app(result["app_with"], common)
    return _times(body, datetime.fromisoformat(common["start"]))


def unpack(packed: Mapping[str, Any], common: Mapping[str, Any]) -> dict[str, Any]:
    """``pack`` undone (engine.js does the same in the browser)."""
    start = datetime.fromisoformat(common["start"])
    body = _times(dict(packed), start, back=True)
    cars, cars_with = body["slots"]["cars"], body["slots"]["cars_with"]
    body["slots"] = [
        {
            "t": (start + QUARTER * index).isoformat(),
            "price": price,
            "house_a": house,
            "cars": {vid: values[index] for vid, values in cars.items()},
            "cars_with": {vid: values[index] for vid, values in cars_with.items()},
        }
        for index, (price, house) in enumerate(zip(common["slots"]["price"], common["slots"]["house_a"], strict=True))
    ]
    app_common = _times(common, start, back=True)
    body["app"] = _unpack_app(body["app"], app_common)
    body["app_with"] = _unpack_app(body["app_with"], app_common)
    return body


# ----------------------------------------------------------------------
# Writing


def write(path: Path, data: Any, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if compact
        else json.dumps(data, ensure_ascii=False, indent=1)
    )
    path.write_text(text + "\n", encoding="utf-8")


def _values(table: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    out = {}
    for name, item in table.items():
        value = {key: v for key, v in item.items() if key not in ("da", "en", "about_da", "about_en")}
        value["label"] = {"da": item["da"], "en": item["en"]}
        if "about_da" in item:
            value["about"] = {"da": item["about_da"], "en": item["about_en"]}
        out[name] = value
    return out


def index(all_keys: list[str]) -> dict[str, Any]:
    profile = prices()["profiles"][PRICES]
    return {
        "format": FORMAT,
        "about": "EV Planner's own planning code ran on every household here ahead of time (make_grid.py); "
        "engine.js rounds a visitor's household to the nearest key.",
        "key": "<cars>-<chargers>-<fuse_a>-<m: meter | x: none>-<driving>-<soc>-<car>",
        "axes": AXES,
        "values": {
            "driving": _values(DRIVING),
            "soc": _values(SOC),
            "car": _values(CARS),
        },
        "only": [{"when": when, "values": {axis: list(v) for axis, v in values.items()}} for when, values in ONLY],
        "household": {
            "start": START,
            "prices": PRICES,
            "prices_title": {"da": profile["title_da"], "en": profile["title_en"]},
            "house": HOUSE,
            "target": TARGET,
            "home": HOME,
            "departures": list(DEPARTURES),
            "charger": CHARGER,
        },
        "keys": all_keys,
        "examples": EXAMPLES,
    }


def _one(key: str) -> tuple[str, dict[str, Any], float]:
    began = time.process_time()
    result = result_for(key)
    return key, result, time.process_time() - began


def _cost(key: str) -> int:
    """Slower first: three cars take about four times one."""
    point = point_of(key)
    return -(point["cars"] * 2 + point["chargers"])


CPU: dict[str, float] = {}  # the CPU seconds each key took in the last build


def build(only: list[str] | None = None, processes: int | None = None) -> dict[str, dict[str, Any]]:
    """Plan every key (or ``only`` those): {key: full Result}."""
    wanted = sorted(only if only is not None else keys(), key=_cost)
    processes = processes or os.cpu_count() or 1
    out = {}
    if processes == 1 or len(wanted) < 4:
        done: Iterator[tuple[str, dict[str, Any], float]] = map(_one, wanted)
        for key, result, cpu in done:
            out[key], CPU[key] = result, cpu
        return out
    with multiprocessing.get_context("spawn").Pool(processes) as pool:
        for key, result, cpu in pool.imap_unordered(_one, wanted, chunksize=2):
            out[key], CPU[key] = result, cpu
    return out


def write_data() -> None:
    write(DATA / "prices.json", prices(), compact=True)
    write(DATA / "app-template.json", app_template())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", action="store_true", help="only the data files, not the grid")
    parser.add_argument("--processes", type=int, default=None)
    args = parser.parse_args()
    write_data()
    if args.data:
        return
    _lab()._DATA.clear()
    all_keys = keys()
    began = time.perf_counter()
    results = build(all_keys, args.processes)
    took = time.perf_counter() - began
    common = shared(results[all_keys[0]])
    for old in GRID.glob("*.json"):
        old.unlink()
    write(GRID / "shared.json", common, compact=True)
    size = 0
    for key in all_keys:
        write(GRID / f"{key}.json", pack(results[key], common), compact=True)
        size += (GRID / f"{key}.json").stat().st_size
    write(GRID / "index.json", index(all_keys))
    print(
        f"{len(all_keys)} households in {took:.0f} s ({sum(CPU.values()):.0f} CPU s); "
        f"{size / 1024:.0f} KiB, {size / len(all_keys) / 1024:.1f} KiB each"
    )
    for example in EXAMPLES:
        result = results[example["key"]]
        week = result["week"]
        print(
            f"{example['id']:14} without {week['without']['cost']:7.2f} kr  with {week['with']['cost']:7.2f} kr  "
            f"saving {result['saving']}"
        )


if __name__ == "__main__":
    main()
