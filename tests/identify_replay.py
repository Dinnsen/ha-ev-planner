"""Replays a recorded run of the frozen model through identify.py (tests/test_identify.py, sim/identify_record.py)."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

from custom_components.ev_household_planner import identify as I

FIXTURES = Path(__file__).parent / "fixtures" / "identify"
INF = float("inf")


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(gzip.decompress((FIXTURES / name).read_bytes()))
    return data


def _back(value: Any) -> Any:
    """JSON back to what the harness fed: infinities, and tuples (a power reading is ``(kW, phases)``)."""
    if value == "inf":
        return INF
    if value == "-inf":
        return -INF
    if isinstance(value, dict):
        return {k: _back(v) for k, v in value.items()}
    if isinstance(value, list):
        return tuple(_back(v) for v in value)
    return value


def _sensor(raw: dict[str, Any] | None) -> I.Sensor | None:
    return None if raw is None else I.Sensor(**{k: _back(v) for k, v in raw.items()})


def profile(raw: dict[str, Any]) -> I.Profile:
    sensors = {"plug", "charging", "power", "soc", "location", "status"}
    cars = {
        k: I.CarProfile(**{f: (_sensor(v) if f in sensors else _back(v)) for f, v in c.items()})
        for k, c in raw["cars"].items()
    }
    for car in cars.values():
        if isinstance(car.lever, tuple):  # (a dict stays a dict)
            car.lever = dict(car.lever)
    chargers = {
        k: I.ChargerProfile(**{f: (_sensor(v) if f in sensors else _back(v)) for f, v in c.items()})
        for k, c in raw["chargers"].items()
    }
    sites = {k: I.SiteProfile(**{f: _back(v) for f, v in s.items()}) for k, s in raw["sites"].items()}
    return I.Profile(sites=sites, cars=cars, chargers=chargers)


def replay(run: dict[str, Any]) -> I.Model:
    """Every feed and advance of the recorded run, in order, and HA's own clock where the harness moved it."""
    m = I.Model(profile(run["profile"]))
    for op in run["ops"]:
        kind = op[0]
        if kind == "now":
            m.now = _back(op[1])
        elif kind == "feed":
            args, kw = op[1:-1], op[-1]
            t, sig = _back(args[0]), _sig(args[1])
            m.feed(t, sig, *[_back(a) for a in args[2:]], **{k: _back(v) for k, v in kw.items()})
        elif kind == "advance":
            args, kw = op[1:-1], op[-1]
            m.advance(*[_back(a) for a in args], **{k: _back(v) for k, v in kw.items()})
    return m


def _sig(raw: dict[str, Any]) -> dict[str, Any]:
    sig = {k: _back(v) for k, v in raw.items()}
    if "items" in sig:
        sig["items"] = [_sig(item) if isinstance(item, dict) else item for item in raw["items"]]
    return sig


def _plain(value: Any) -> Any:
    if isinstance(value, float) and value in (INF, -INF):
        return "inf" if value > 0 else "-inf"
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, set):
        return sorted((_plain(v) for v in value), key=str)
    return value


def digest(model: I.Model) -> dict[str, Any]:
    """As sim/identify_record.py writes it."""
    parts = {"log": model.log, "actions": model.actions, "snapshot": model.snapshot(), "selftest": model.selftest()}
    out: dict[str, Any] = {}
    for key, value in parts.items():
        text = json.dumps(_plain(value), sort_keys=True, default=str)
        out[key] = hashlib.sha256(text.encode()).hexdigest()[:20]
    out["n_log"] = len(model.log)
    out["n_actions"] = len(model.actions)
    kinds: dict[str, int] = {}
    for e in model.log:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    out["kinds"] = dict(sorted(kinds.items()))
    return out
