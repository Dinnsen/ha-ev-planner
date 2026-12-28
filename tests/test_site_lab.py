"""The Lab on EV Planner's page: its engine (scripts/site/lab/engine/lab.py), the grid of households it planned ahead
(make_grid.py -> scripts/site/lab/grid/), its copies of the planning modules, its data, and that nothing on it comes
from a real household."""

from __future__ import annotations

from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "scripts" / "site" / "lab"
ENGINE = LAB / "engine"
GRID = LAB / "grid"
CODE = ROOT / "custom_components" / "ev_household_planner"


def _load(name: str, path: Path) -> ModuleType:
    if str(ENGINE) not in sys.path:
        sys.path.insert(0, str(ENGINE))
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


lab = _load("site_lab_engine", ENGINE / "lab.py")
bundle = _load("site_lab_bundle", ENGINE / "bundle.py")
grid = _load("site_lab_grid", ENGINE / "make_grid.py")

INDEX = json.loads((GRID / "index.json").read_text(encoding="utf-8"))
SHARED = json.loads((GRID / "shared.json").read_text(encoding="utf-8"))
QUARTERS_TONIGHT = 72  # 16:00 to 10:00 the next morning


def _result(key: str) -> dict[str, Any]:
    return grid.unpack(json.loads((GRID / f"{key}.json").read_text(encoding="utf-8")), SHARED)


@pytest.fixture(scope="module")
def results() -> dict[str, dict[str, Any]]:
    return {key: _result(key) for key in INDEX["keys"]}


# ----------------------------------------------------------------------
# The grid


def test_the_grid_is_every_key_and_nothing_else() -> None:
    keys = grid.keys()
    assert INDEX["keys"] == keys
    assert 300 <= len(keys) <= 600
    assert len(set(keys)) == len(keys)
    files = {path.stem for path in GRID.glob("*.json")} - {"index", "shared"}
    assert files == set(keys)
    assert json.loads(json.dumps(grid.index(keys))) == INDEX
    for key in keys:
        point = grid.point_of(key)
        assert grid.key_of(point) == key
        assert point["chargers"] <= point["cars"]
        for axis, value in point.items():
            assert value in INDEX["axes"][axis], (key, axis)
    # The examples are keys of the grid, with plain titles.
    assert 3 <= len(INDEX["examples"]) <= 4
    for example in INDEX["examples"]:
        assert example["key"] in keys
        for text in (example["title"], example["blurb"]):
            assert set(text) == {"da", "en"} and all(0 < len(value) < 70 for value in text.values())


def test_every_result_has_tonight_and_the_week_without_and_with_insight(results: dict[str, dict[str, Any]]) -> None:
    for key, result in results.items():
        point = grid.point_of(key)
        cars = list(grid.CAR_IDS[: point["cars"]])
        assert result["key"] == key and result["setup"] == point
        assert result["fuse_a"] == point["fuse_a"] and result["guard"] is point["meter"]
        assert len(result["slots"]) == QUARTERS_TONIGHT
        assert result["slots"][0]["t"] == grid.START
        for slot in result["slots"]:
            assert set(slot) == {"t", "price", "house_a", "cars", "cars_with"}
            assert set(slot["cars"]) == set(slot["cars_with"]) == set(cars)
        for night in (result["tonight"], result["tonight_with"]):
            assert set(night) == set(cars)
            for car in night.values():
                assert {"start", "end", "kwh", "cost", "end_soc", "target", "deadline", "ready", "enough"} <= set(car)
                assert car["reason_da"] and car["reason_en"]
        for kind in ("without", "with"):
            week = result["week"][kind]
            assert len(week["days"]) == 7
            assert {"cost", "kwh", "avg_price", "end_soc", "short_kwh", "leaves", "peak_a"} <= set(week)
            assert week["cost"] == pytest.approx(
                sum(car["cost"] for day in week["days"] for car in day["cars"].values()), abs=0.05
            )
            for day in week["days"]:
                assert set(day["cars"]) == set(cars)
        assert set(result["saving"]) == {"kr", "per_kwh", "pct", "end_kwh"}
        assert result["saving"]["kr"] == pytest.approx(
            result["week"]["without"]["cost"] - result["week"]["with"]["cost"], abs=0.02
        )
        assert all(set(note) == {"da", "en"} for note in result["notes"])
        # Neutral names, in Danish and English.
        assert result["names"]["a"] == {"da": "Bil 1", "en": "Car 1"}
        assert result["names"]["c1"] == {"da": "Lader 1", "en": "Charger 1"}
        for app in (result["app"], result["app_with"]):
            assert [vehicle["id"] for vehicle in app["vehicles"]] == cars
            assert [vehicle["name"] for vehicle in app["vehicles"]] == [f"Bil {n + 1}" for n in range(len(cars))]
            assert app["now"] == grid.START


def test_the_app_has_the_panels_shape() -> None:
    fixture = json.loads((ROOT / "tests_frontend" / "fixtures" / "shared-supply.json").read_text(encoding="utf-8"))
    result = _result(INDEX["examples"][0]["key"])
    for app in (result["app"], result["app_with"]):
        # (the panel's own state has the household's time zone, websocket.panel_state; the fixtures leave it out)
        assert set(app) == set(fixture) | {"time_zone"}
        assert app["time_zone"] == "Europe/Copenhagen"
        assert set(app["vehicles"][0]) == set(fixture["vehicles"][0])
        assert set(app["chargers"][0]) == set(fixture["chargers"][0])


def test_the_guard_never_goes_over_the_fuse(results: dict[str, dict[str, Any]]) -> None:
    for key, result in results.items():
        if not result["guard"]:
            continue
        fuse = result["fuse_a"]
        for slot in result["slots"]:
            for cars in (slot["cars"], slot["cars_with"]):
                assert slot["house_a"] + sum(cars.values()) <= fuse + 0.05, (key, slot["t"])
        for kind in ("without", "with"):
            assert result["week"][kind]["peak_a"] <= fuse + 0.05, (key, kind)


def _night_of(moment: datetime) -> datetime | None:
    """The night (21:00-07:00) a moment is in, by its start; None in the day."""
    if moment.hour >= 21:
        return moment.replace(hour=21, minute=0)
    if moment.hour < 7:
        return (moment - timedelta(days=1)).replace(hour=21, minute=0)
    return None


def test_a_shared_charger_has_one_car_a_night_and_never_two_at_once(results: dict[str, dict[str, Any]]) -> None:
    """Plan rule 2: the cable is not moved in the night, and two cars at one charger never charge together."""
    checked = 0
    for key, result in results.items():
        point = grid.point_of(key)
        home = result["household"]
        for charger in home["chargers"]:
            sharing = [car["id"] for car in home["cars"] if car["charger"] == charger["id"]]
            if len(sharing) < 2:
                continue
            checked += 1
            for kind, field in (("without", "cars"), ("with", "cars_with")):
                for slot in result["slots"]:
                    assert sum(1 for vid in sharing if slot[field][vid] > 0) <= 1, (key, kind, slot["t"])
                nights: dict[datetime, set[str]] = {}
                for day in result["week"][kind]["days"]:
                    for vid in sharing:
                        for start, end in day["cars"][vid]["charges"]:
                            moment = datetime.fromisoformat(start)
                            while moment < datetime.fromisoformat(end):
                                night = _night_of(moment)
                                if night is not None:
                                    nights.setdefault(night, set()).add(vid)
                                moment += timedelta(minutes=15)
                assert all(len(cars) == 1 for cars in nights.values()), (key, kind, point)
    assert checked > 50


def test_the_grid_is_fresh() -> None:
    """make_grid.py again gives the same files: shared.json, and a sample of keys planned again (each layout)."""
    keys = grid.keys()
    sample = sorted(
        {example["key"] for example in INDEX["examples"]}
        | {next(key for key in keys if key.startswith(layout)) for layout in ("1-1", "2-1", "2-2", "3-1", "3-2")}
        | {"2-2-16-x-much-low-small", "1-1-16-m-little-high-large"}
    )
    fresh = grid.build(sample, processes=1)
    assert json.loads(json.dumps(grid.shared(grid.result_for(keys[0])))) == SHARED
    for key in sample:
        packed = json.loads(json.dumps(grid.pack(fresh[key], SHARED), ensure_ascii=False))
        assert packed == json.loads((GRID / f"{key}.json").read_text(encoding="utf-8")), f"{key}: run make_grid.py"


def test_pack_and_unpack() -> None:
    key = INDEX["examples"][1]["key"]
    result = json.loads(json.dumps(grid.result_for(key)))
    assert grid.unpack(grid.pack(result, SHARED), SHARED) == result
    assert grid.apply(
        {"a": 1, "b": {"c": 2, "d": 3}}, grid.delta({"b": {"c": 2, "e": 4}, "f": [1]}, {"a": 1, "b": {"c": 2, "d": 3}})
    ) == {
        "b": {"c": 2, "e": 4},
        "f": [1],
    }
    # Times on the week's quarters are "@n", anything else stays.
    start = datetime.fromisoformat(grid.START)
    assert grid._times({"t": grid.START, "u": ["2026-01-13T07:00:00+01:00"], "v": "07:00"}, start) == {
        "t": "@0",
        "u": ["@60"],
        "v": "07:00",
    }


def test_the_data_is_fresh() -> None:
    assert json.loads((ENGINE / "data" / "prices.json").read_text(encoding="utf-8")) == grid.prices()
    assert json.loads((ENGINE / "data" / "app-template.json").read_text(encoding="utf-8")) == grid.app_template()
    for name, profile in grid.prices()["profiles"].items():
        assert len(profile["quarters"]) == 7 * 96, name
        assert all(-2 < price < 10 for price in profile["quarters"]), name


def test_the_copies_are_the_released_modules() -> None:
    """The page runs exactly the released planning code: refresh with python scripts/site/lab/engine/bundle.py."""
    package = ENGINE / "py" / "evp"
    for name in bundle.MODULES:
        assert (package / name).read_bytes() == (CODE / name).read_bytes(), f"{name}: run bundle.py"
    assert (package / "__init__.py").read_text(encoding="utf-8") == bundle.INIT
    assert {path.name for path in package.glob("*.py")} == {"__init__.py", *bundle.MODULES}
    listing = json.loads((ENGINE / "py" / "files.json").read_text(encoding="utf-8"))
    assert listing == bundle.manifest()
    # Nothing the browser fetches begins with "_" (GitHub Pages leaves such files out).
    assert not [f for f in listing["files"] if any(part.startswith("_") for part in f.split("/"))]
    for path in listing["files"]:
        assert (ENGINE / path).is_file(), path
    for name in bundle.MODULES:
        assert "homeassistant" not in (CODE / name).read_text(encoding="utf-8"), name


# ----------------------------------------------------------------------
# Cars and chargers


def test_the_cars() -> None:
    cars = json.loads((LAB / "cars.json").read_text(encoding="utf-8"))
    assert len(cars) >= 120
    assert len({car["id"] for car in cars}) == len(cars)
    fields = {
        "id",
        "brand",
        "model",
        "variant",
        "name",
        "years",
        "year_from",
        "year_to",
        "capacity_kwh",
        "max_ac_kw",
        "phases",
        "kwh_per_100km",
        "note",
    }
    for car in cars:
        assert set(car) == fields, car["id"]
        assert 15 <= car["capacity_kwh"] <= 115 and 3 <= car["max_ac_kw"] <= 22 and car["phases"] in (1, 3), car["id"]
        assert 12 <= car["kwh_per_100km"] <= 25, car["id"]
        assert 2017 <= car["year_from"] <= 2026 and car["note"] == "ca."
        assert car["name"].startswith(car["brand"])
    # Variants, not one per model.
    model3 = [car for car in cars if car["brand"] == "Tesla" and car["model"] == "Model 3"]
    assert len(model3) >= 6 and len({car["variant"] for car in model3}) >= 4
    assert len({car["brand"] for car in cars}) >= 30
    assert any(car["brand"] == "Škoda" for car in cars)


def test_the_chargers() -> None:
    chargers = json.loads((LAB / "chargers.json").read_text(encoding="utf-8"))
    assert len(chargers) >= 30
    assert len({item["id"] for item in chargers}) == len(chargers)
    catalog = (CODE / "catalog.py").read_text(encoding="utf-8")
    for item in chargers:
        assert {"id", "brand", "name", "catalog", "max_kw", "phases", "current_control", "style", "note"} == set(item)
        assert item["catalog"] == "other" or f'ChargerModel("{item["catalog"]}"' in catalog, item["id"]
        assert 2 <= item["max_kw"] <= 22 and item["phases"] in (1, 3)
    names = {item["name"] for item in chargers}
    assert "Almindelig stikkontakt (2,3 kW)" in names and "Andet" in names


# ----------------------------------------------------------------------
# Nobody's home


PRIVATE = re.compile(r"\b(Frank|Elroq|Epiq|Škoda|Skoda|Christian|Anders)\b|Zaptec Go 2", re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<![\d.])(?:\+45[ ]?)?\d{2}[ ]\d{2}[ ]\d{2}[ ]\d{2}(?![\d.])|(?<![\d.@])\d{8}(?![\d.])")
PLATE = re.compile(r"\b[A-ZÆØÅ]{2}[ ]?\d{2}[ ]?\d{3}\b")


def _public_files() -> list[Path]:
    """Every file of the Lab's engine and data on the page, except the two catalogues (cars.json, chargers.json)."""
    files = [*GRID.glob("*.json"), *(ENGINE / "data").glob("*.json")]
    files += [
        ENGINE / name
        for name in ("engine.js", "core.js", "worker.js", "lab.py", "lab_app.py", "make_grid.py", "bundle.py")
    ]
    return files


def test_nothing_identifies_a_real_household() -> None:
    for path in _public_files():
        text = path.read_text(encoding="utf-8")
        found = PRIVATE.search(text)
        assert not found, (path.name, found.group(0) if found else None)
        assert not EMAIL.search(text), path.name
        assert not PHONE.search(text), path.name
        assert not PLATE.search(text), path.name
    # The catalogues name cars and chargers, never a home; no e-mail or phone number anywhere.
    for name in ("cars.json", "chargers.json"):
        text = (LAB / name).read_text(encoding="utf-8")
        assert not EMAIL.search(text) and not PHONE.search(text) and not PLATE.search(text), name
        assert not re.search(r"\b(Frank|Christian|Anders)\b", text), name
    template = json.loads((ENGINE / "data" / "app-template.json").read_text(encoding="utf-8"))
    assert template["guest"]["inputs"]["license_plate"] == ""
    assert not any(item.get("name") for item in template["settings"]["departures"])
    assert template["vehicle_template"]["name"] == "Bil 1" and template["charger_template"]["name"] == "Lader 1"


def test_plain_words() -> None:
    """The notes and reasons are for anyone: no jargon, Danish written the Danish way."""
    jargon = re.compile(r"ugeplan|facit|golden|OCPP|simulat|solver|tvilling|week plan", re.IGNORECASE)
    for key in [example["key"] for example in INDEX["examples"]] + [
        "2-1-16-x-much-low-small",
        "3-2-25-m-much-low-medium",
    ]:
        result = _result(key)
        texts = [*(n["da"] for n in result["notes"]), *(n["en"] for n in result["notes"])]
        for night in (result["tonight"], result["tonight_with"]):
            texts += [car["reason_da"] for car in night.values()] + [car["reason_en"] for car in night.values()]
        for text in texts:
            assert not jargon.search(text), text
        danish = " ".join([n["da"] for n in result["notes"]] + [c["reason_da"] for c in result["tonight"].values()])
        assert not re.search(r"\d:\d\d|\d\.\d A", danish), danish


# ----------------------------------------------------------------------
# lab.run itself


def test_it_never_breaks_on_odd_input() -> None:
    for scenario in (
        {},
        {"cars": [{}], "chargers": [{}]},
        {"start": "nonsense", "prices": [1.2] * 10, "supply": {"fuse_a": "x", "guard": True}, "cars": [{"soc": 101}]},
        {"prices": "nope", "cars": [{"soc": 95, "target": 80, "week": {"mon": 9999}}], "supply": {"fuse_a": 10}},
    ):
        result = lab.run(scenario)
        assert "week" in result and "app" in result and "app_with" in result and "tonight_with" in result
    assert json.loads(lab.run_json("{not json"))["error"]


def _quarters(start: datetime, end: datetime) -> list[datetime]:
    out = []
    while start < end:
        out.append(start)
        start += timedelta(minutes=15)
    return out


def test_without_insight_tonight_is_rules_plan_vehicle() -> None:
    """One car, no shared limit: tonight is plan_vehicle's own plan, quarter for quarter."""
    scenario = {**grid.scenario("1-1-25-m-normal-half-medium"), "supply": {"fuse_a": 0}}
    result = lab.run(scenario)
    sc = lab.parse(scenario)
    car = sc.cars[0]
    plan = lab.rules.plan_vehicle(
        lab._known(sc, sc.start),
        lab.rules.Car(soc=car.soc, target=car.target, capacity=car.capacity, power=car.power),
        lab.rules.Rules(),
        sc.start,
        deadline=lab.rules.next_deadline(sc.start, default=car.departure, use_default=True, schedule={}),
    )
    charged = [slot["t"] for slot in result["slots"] if slot["cars"]["a"] > 0]
    planned = [
        moment.isoformat() for segment in plan.segments for moment in _quarters(segment["start"], segment["end"])
    ]
    assert charged == planned
    # The car stops at its target inside the last quarter, which the plan counts in full.
    assert result["tonight"]["a"]["kwh"] == pytest.approx(plan.battery_energy, abs=0.1)
    assert plan.cost - 1.0 <= result["tonight"]["a"]["cost"] <= plan.cost + 0.01


def test_a_car_not_in_a_charger_does_not_charge() -> None:
    """A car home but in no charger never charges (and a household without chargers charges nothing)."""
    scenario = grid.scenario("2-2-25-x-normal-half-medium")
    scenario = {**scenario, "cars": [{**scenario["cars"][0], "charger": None}, *scenario["cars"][1:]]}
    result = lab.run(scenario)
    for night in (result["tonight"], result["tonight_with"]):
        assert night["a"]["kwh"] == 0 and night["a"]["start"] is None and not night["a"]["ready"]
        assert "lader" in night["a"]["reason_da"] and "plugged" in night["a"]["reason_en"]
    assert result["tonight"]["b"]["kwh"] > 0
    for kind in ("without", "with"):
        assert all(day["cars"]["a"]["kwh"] == 0 for day in result["week"][kind]["days"])
    assert all(slot["cars"]["a"] == 0 and slot["cars_with"]["a"] == 0 for slot in result["slots"])
    for app in (result["app"], result["app_with"]):
        vehicle = next(v for v in app["vehicles"] if v["id"] == "a")
        assert vehicle["status"] == "unplugged" and vehicle["connected"] is False and vehicle["charger"] is None
    bare = lab.run({**scenario, "chargers": []})
    assert all(night["kwh"] == 0 for night in bare["tonight"].values())


def test_the_car_waiting_for_a_shared_charger_says_so() -> None:
    result = _result("2-1-25-m-normal-half-medium")
    waiting = result["tonight_with"]["b"]
    assert waiting["kwh"] == 0 and "Lader 1" in waiting["reason_da"] and "Bil 1" in waiting["reason_da"]
    app = result["app_with"]
    assert next(c for c in app["chargers"] if c["id"] == "c1")["holder"] == "Bil 1"
    assert next(v for v in app["vehicles"] if v["id"] == "b")["connected"] is False


# ----------------------------------------------------------------------
# engine.js's snap(), run in node


NODE = shutil.which("node")
SNAP = """
import { createEngine } from %s;
import { readFileSync } from "node:fs";
const lab = %s;
const engine = await createEngine({ base: "lab/", fetch: async (url) => {
  const text = readFileSync(lab + "/" + String(url).slice(4), "utf8");
  return { ok: true, status: 200, text: async () => text };
}});
const cases = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify(cases.map((setup) => engine.snap(setup))));
"""


@pytest.mark.skipif(NODE is None, reason="no node")
def test_snap_rounds_a_household_to_the_grid() -> None:
    cases = [
        # A typical car (model null) on an ordinary charger, 25 A with a meter: exact.
        {
            "cars": [{"model": None}],
            "chargers": [{"model": None}],
            "fuse_a": 25,
            "meter": True,
            "driving": "normal",
            "soc": "half",
        },
        # A Model 3 Long Range: a large car.
        {
            "cars": [{"model": "tesla-model-3-long-range-awd-2024"}],
            "chargers": [{"model": "easee_home"}],
            "fuse_a": 25,
            "meter": True,
        },
        # A Leaf on one phase, a small fuse of 20 A: the slow small car, 16 A.
        {
            "cars": [{"model": "nissan-leaf-40-kwh-2018"}],
            "chargers": [{"model": "zaptec_go"}],
            "fuse_a": 20,
            "meter": False,
        },
        # One car and two chargers: one charger.
        {"cars": [{"model": None}], "chargers": [{"model": None}, {"model": None}], "fuse_a": 35, "meter": True},
        # Three cars on a 16 A fuse: 25 A and the medium car.
        {
            "cars": [{"model": None}] * 3,
            "chargers": [{"model": None}] * 2,
            "fuse_a": 16,
            "meter": True,
            "soc": 22,
            "week": {"mon": 80, "tue": 80, "wed": 80, "thu": 80, "fri": 80, "sat": 200, "sun": 40},
        },
        # Junk.
        {"cars": "x", "chargers": None, "fuse_a": "big"},
    ]
    out = subprocess.run(
        [NODE, "--input-type=module", "-e", SNAP % (json.dumps((ENGINE / "engine.js").as_uri()), json.dumps(str(LAB)))],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    snaps = json.loads(out.stdout)
    keys = set(INDEX["keys"])
    assert all(snap["key"] in keys for snap in snaps)
    typical, model3, leaf, two_chargers, three, junk = snaps
    assert typical["key"] == "1-1-25-m-normal-half-medium" and typical["exact"] and typical["notes"] == []
    assert model3["point"]["car"] == "large"
    assert leaf["point"]["car"] == "small" and leaf["point"]["fuse_a"] == 16 and not leaf["point"]["meter"]
    assert any("20 A" in note["da"] for note in leaf["notes"])
    assert two_chargers["point"]["chargers"] == 1 and two_chargers["point"]["fuse_a"] == 25
    assert any("én lader" in note["da"].lower() for note in two_chargers["notes"])
    assert three["point"] == {
        "cars": 3,
        "chargers": 2,
        "fuse_a": 25,
        "meter": True,
        "driving": "much",
        "soc": "low",
        "car": "medium",
    }
    assert junk["key"] and junk["notes"]
    for snap in snaps:
        assert all(set(note) == {"da", "en"} for note in snap["notes"])
