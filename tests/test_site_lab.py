"""The Lab on EV Planner's page: its engine (scripts/site/lab/engine/lab.py) on every preset, its copies of the planning
modules, and its data being what the scripts make."""

from __future__ import annotations

from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import re
import sys
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "scripts" / "site" / "lab"
ENGINE = LAB / "engine"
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
make = _load("site_lab_make", ENGINE / "make_presets.py")

PRESETS = sorted(path for path in (LAB / "presets").glob("*.json") if path.name != "index.json")
# Presets where the week with Insight may cost more in kroner: it ends the week fuller (it looks 7 days ahead and
# charges for next Saturday's trip already), though at a lower price per kWh.
FULLER = {"weekend-trip"}


def _preset(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module", params=PRESETS, ids=[path.stem for path in PRESETS])
def preset(request: pytest.FixtureRequest) -> dict[str, Any]:
    data = _preset(request.param)
    data["fresh"] = lab.run(data["scenario"])
    return data


def test_there_are_presets_and_an_index() -> None:
    index = json.loads((LAB / "presets" / "index.json").read_text(encoding="utf-8"))
    assert 6 <= len(PRESETS) <= 10
    assert sorted(index["presets"]) == sorted(path.stem for path in PRESETS)
    for path in PRESETS:
        data = _preset(path)
        assert data["id"] == path.stem
        for key in ("title_da", "title_en", "blurb_da", "blurb_en"):
            assert isinstance(data[key], str) and 0 < len(data[key]) < 90


def test_the_result_has_the_contracts_shape(preset: dict[str, Any]) -> None:
    result, scenario = preset["fresh"], preset["scenario"]
    cars = [car["id"] for car in scenario["cars"]]
    assert result["fuse_a"] == scenario["supply"]["fuse_a"]
    start = datetime.fromisoformat(scenario["start"])
    # 15 minutes at a time, from the start to 10:00 the next morning.
    assert result["slots"][0]["t"] == start.isoformat()
    until = (start + timedelta(days=1)).replace(hour=10)
    assert len(result["slots"]) == (until - start) // timedelta(minutes=15)
    for slot in result["slots"]:
        assert set(slot) == {"t", "price", "house_a", "cars"}
        assert set(slot["cars"]) == set(cars)
    for vid in cars:
        night = result["tonight"][vid]
        assert {"start", "end", "kwh", "cost", "end_soc", "ready", "reason_da", "reason_en"} <= set(night)
        assert night["reason_da"] and night["reason_en"]
    for kind in ("without", "with"):
        week = result["week"][kind]
        assert len(week["days"]) == 7
        assert week["cost"] == pytest.approx(
            sum(car["cost"] for day in week["days"] for car in day["cars"].values()), abs=0.05
        )
        for day in week["days"]:
            assert set(day["cars"]) == set(cars)
            for car in day["cars"].values():
                assert {"kwh", "cost", "charges"} <= set(car)
                assert all(len(span) == 2 and span[0] < span[1] for span in car["charges"])
    assert result["peak_a"] == pytest.approx(
        max(slot["house_a"] + sum(slot["cars"].values()) for slot in result["slots"]), abs=0.15
    )
    assert all(set(note) == {"da", "en"} for note in result["notes"])
    # The app preview: the panel's state, as the frontend's fixtures have it.
    fixture = json.loads((ROOT / "tests_frontend" / "fixtures" / "shared-supply.json").read_text(encoding="utf-8"))
    app = result["app"]
    # (the panel's own state has the household's time zone, websocket.panel_state; the fixtures leave it out)
    assert set(app) == set(fixture) | {"time_zone"}
    assert app["time_zone"] == "Europe/Copenhagen"
    assert [vehicle["id"] for vehicle in app["vehicles"]] == cars
    assert set(app["vehicles"][0]) == set(fixture["vehicles"][0])
    assert set(app["chargers"][0]) == set(fixture["chargers"][0])
    assert app["now"] == scenario["start"]


def test_never_over_the_fuse_with_the_guard(preset: dict[str, Any]) -> None:
    result, supply = preset["fresh"], preset["scenario"]["supply"]
    if not (supply.get("guard") and supply.get("meter")):
        pytest.skip("no guard")
    assert result["guard"] is True
    for slot in result["slots"]:
        assert slot["house_a"] + sum(slot["cars"].values()) <= supply["fuse_a"] + 0.05, slot
    for kind in ("without", "with"):
        assert result["week"][kind]["peak_a"] <= supply["fuse_a"] + 0.05


def test_every_car_is_ready_and_never_short(preset: dict[str, Any]) -> None:
    result = preset["fresh"]
    for vid, night in result["tonight"].items():
        assert night["ready"], (vid, night)
    for kind in ("without", "with"):
        assert result["week"][kind]["short_kwh"] == {}, kind


def test_insight_costs_no_more_per_kwh_and_no_more_in_the_ordinary_week(preset: dict[str, Any]) -> None:
    week = preset["fresh"]["week"]
    assert week["with"]["avg_price"] <= week["without"]["avg_price"] + 1e-9
    if preset["id"] in FULLER:
        assert any(week["with"]["end_soc"][vid] > week["without"]["end_soc"][vid] for vid in week["with"]["end_soc"])
    else:
        assert week["with"]["cost"] <= week["without"]["cost"]


def test_the_presets_are_fresh(preset: dict[str, Any]) -> None:
    """Running make_presets.py again changes nothing (the page's numbers are the code's)."""
    assert preset["fresh"] == preset["result"]
    made = {item["id"]: item for item in make.presets()}[preset["id"]]
    assert {key: value for key, value in preset.items() if key not in ("result", "fresh")} == made


def test_the_data_is_fresh() -> None:
    assert json.loads((ENGINE / "data" / "prices.json").read_text(encoding="utf-8")) == make.prices()
    assert json.loads((ENGINE / "data" / "app-template.json").read_text(encoding="utf-8")) == make.app_template()
    for name, profile in make.prices()["profiles"].items():
        assert len(profile["quarters"]) == 7 * 96, name
        assert all(-2 < price < 10 for price in profile["quarters"]), name


def test_the_copies_are_the_released_modules() -> None:
    """The page runs exactly the released planning code: refresh with python scripts/site/lab/engine/bundle.py."""
    package = ENGINE / "py" / "evp"
    for name in bundle.MODULES:
        assert (package / name).read_bytes() == (CODE / name).read_bytes(), f"{name}: run bundle.py"
    assert (package / "__init__.py").read_text(encoding="utf-8") == bundle.INIT
    assert {path.name for path in package.glob("*.py")} == {"__init__.py", *bundle.MODULES}
    listing = json.loads((ENGINE / "py" / "manifest.json").read_text(encoding="utf-8"))
    assert listing == bundle.manifest()
    # Nothing the browser fetches begins with "_" (GitHub Pages leaves such files out).
    assert not [f for f in listing["files"] if any(part.startswith("_") for part in f.split("/"))]
    for path in listing["files"]:
        assert (ENGINE / path).is_file(), path
    # None of them reaches for Home Assistant.
    for name in bundle.MODULES:
        assert "homeassistant" not in (CODE / name).read_text(encoding="utf-8"), name


def test_the_cars_and_chargers() -> None:
    cars = json.loads((LAB / "cars.json").read_text(encoding="utf-8"))
    chargers = json.loads((LAB / "chargers.json").read_text(encoding="utf-8"))
    assert 18 <= len(cars) <= 30 and 10 <= len(chargers) <= 16
    assert len({car["id"] for car in cars}) == len(cars)
    for car in cars:
        assert {"id", "name", "capacity_kwh", "max_ac_kw", "phases", "kwh_per_100km", "note"} <= set(car)
        assert 10 <= car["capacity_kwh"] <= 110 and 3 <= car["max_ac_kw"] <= 22 and car["phases"] in (1, 3)
        assert 12 <= car["kwh_per_100km"] <= 25
    catalog = (CODE / "catalog.py").read_text(encoding="utf-8")
    for charger in chargers:
        assert {"id", "name", "max_kw", "phases", "current_control", "note"} <= set(charger)
        assert charger["catalog"] == "other" or f'ChargerModel("{charger["catalog"]}"' in catalog, charger["id"]
    scenario_models = {car.get("model") for path in PRESETS for car in _preset(path)["scenario"]["cars"]}
    assert scenario_models <= {car["id"] for car in cars}


def test_no_phone_numbers_or_email_addresses_in_the_lab() -> None:
    email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
    phone = re.compile(r"(?<![\d.])(?:\+45[ ]?)?\d{2}[ ]\d{2}[ ]\d{2}[ ]\d{2}(?![\d.])|(?<![\d.])\d{8}(?![\d.])")
    for path in [*LAB.glob("*.json"), *(LAB / "presets").glob("*.json"), *(ENGINE / "data").glob("*.json")]:
        text = path.read_text(encoding="utf-8")
        assert not email.search(text), path
        assert not phone.search(text), path


def test_it_never_breaks_on_odd_input() -> None:
    for scenario in (
        {},
        {"cars": [{}], "chargers": [{}]},
        {"start": "nonsense", "prices": [1.2] * 10, "supply": {"fuse_a": "x", "guard": True}, "cars": [{"soc": 101}]},
        {"prices": "nope", "cars": [{"soc": 95, "target": 80, "week": {"mon": 9999}}], "supply": {"fuse_a": 10}},
    ):
        result = lab.run(scenario)
        assert "week" in result and "app" in result
    assert json.loads(lab.run_json("{not json"))["error"]


def test_without_insight_tonight_is_rules_plan_vehicle() -> None:
    """One car, no shared limit: tonight is plan_vehicle's own plan, quarter for quarter."""
    scenario = _preset(LAB / "presets" / "one-car.json")["scenario"]
    scenario = {**scenario, "supply": {"fuse_a": 0}}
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


def _quarters(start: datetime, end: datetime) -> list[datetime]:
    out = []
    while start < end:
        out.append(start)
        start += timedelta(minutes=15)
    return out


def test_a_car_not_in_a_charger_does_not_charge() -> None:
    """The Lab's "Plugged into: none" (and a household without chargers): the car is home but never charges."""
    scenario = _preset(LAB / "presets" / "two-chargers-no-meter.json")["scenario"]
    scenario = {**scenario, "cars": [{**scenario["cars"][0], "charger": None}, *scenario["cars"][1:]]}
    result = lab.run(scenario)
    off = scenario["cars"][0]["id"]
    assert result["tonight"][off]["kwh"] == 0 and result["tonight"][off]["start"] is None
    assert not result["tonight"][off]["ready"]
    assert "lader" in result["tonight"][off]["reason_da"] and "plugged" in result["tonight"][off]["reason_en"]
    for kind in ("without", "with"):
        assert all(day["cars"][off]["kwh"] == 0 for day in result["week"][kind]["days"])
    assert all(slot["cars"][off] == 0 for slot in result["slots"])
    vehicle = next(v for v in result["app"]["vehicles"] if v["id"] == off)
    assert vehicle["status"] == "unplugged" and vehicle["connected"] is False and vehicle["charger"] is None
    # The other car still charges.
    other = scenario["cars"][1]["id"]
    assert result["tonight"][other]["kwh"] > 0
    # No chargers at all: nothing charges.
    bare = lab.run({**scenario, "chargers": []})
    assert all(night["kwh"] == 0 for night in bare["tonight"].values())


def test_danish_text_is_written_the_danish_way() -> None:
    scenario = _preset(LAB / "presets" / "one-car.json")["scenario"]
    result = lab.run({**scenario, "supply": {"fuse_a": 10, "phases": 3, "meter": False, "guard": False}})
    text = " ".join([*(n["da"] for n in result["notes"]), *(t["reason_da"] for t in result["tonight"].values())])
    assert not re.search(r"\d:\d\d|\d\.\d A", text), text
