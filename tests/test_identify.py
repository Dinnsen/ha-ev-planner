"""The new car recognition's model (2.5.2b32): identify.py is the frozen model of the analysis, revision 16, unchanged.

The analysis ran the model against 140 written scenarios with 2100 variations (sim_model) and against the owner's and
the testers' households for 7-14 days each (redteam5_owner: O01-O05, Frank F40/F41, PalleRaa P10, MTrab M30/M32). Each
of those runs is recorded in tests/fixtures/identify (sim/identify_record.py): every reading the model got, and a digest
of everything it concluded and did. Here identify.py gets the same readings and must conclude and do exactly the same,
so the numbers the plan was approved on (PLAN.md §1) are identify.py's. Pure Python: no Home Assistant.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from custom_components.ev_household_planner import identify

from .identify_replay import FIXTURES, digest, load, replay

FROZEN_MD5 = "bc2319c1ae96b41e5372888162c8d68c"
HOUSEHOLDS = ("O01", "O02", "O03", "O04", "O05", "F40", "F41", "P10", "M30", "M32")
# The plan's numbers for each household (revision 16, PLAN.md §1): hands-off minutes a day (P16), mean of the clean runs.
R16_P16 = {
    "O01": 1.22,
    "O02": 1.13,
    "O03": 4.35,
    "O04": 1.86,
    "O05": 1.59,
    "F40": 0.33,
    "F41": 0.7,
    "P10": 0.91,
    "M30": 0.44,
    "M32": 0.69,
}


def test_identify_is_the_frozen_model_unchanged() -> None:
    source = Path(identify.__file__).read_bytes()
    assert hashlib.md5(source).hexdigest() == FROZEN_MD5


@pytest.mark.parametrize("family", HOUSEHOLDS)
def test_every_household_concludes_as_simulated(family: str) -> None:
    run = load(f"{family}.json.gz")
    assert run["model_md5"] == FROZEN_MD5
    model = replay(run)
    assert digest(model) == run["digest"]
    # Never a question (D12), and the plan's numbers are the ones this run belongs to.
    assert not [a for a in model.actions if a["kind"] in ("ask", "repost")]
    assert run["run"]["questions"] == 0
    assert run["r16"]["p16"]["min_per_day"] == R16_P16[family]


def test_every_scenario_concludes_as_simulated() -> None:
    data = load("sim_model.json.gz")
    assert data["model_md5"] == FROZEN_MD5
    runs = data["runs"]
    base = [run for run in runs if run["id"].endswith("/base")]
    # 139 written scenarios, 138 as expected (G08 differs on purpose, the plan's open point 12), no must-not in any.
    assert len(base) == 139
    assert [run["id"] for run in base if not run["reached"]] == ["G08/base"]
    assert sum(run["mustnot"] for run in base) == 0
    # And in the variations, the 6 the plan names (§1), no more.
    assert sum(1 for run in runs if not run["id"].endswith("/base") and run["mustnot"]) == 6
    for run in runs:
        model = replay(run)
        assert digest(model) == run["digest"], run["id"]
        assert not [a for a in model.actions if a["kind"] == "ask"], run["id"]


ANALYSIS = Path("/home/claude/evp-analysis")


@pytest.mark.skipif(not (ANALYSIS / "redteam5_owner.py").exists(), reason="the analysis is only where it was made")
def test_the_households_numbers_with_identify_in_the_harness() -> None:
    """Where the analysis is at hand: its harness itself, with identify.py in place of model.py, gives r16's P16."""
    import importlib
    import sys

    sys.path.insert(0, str(ANALYSIS))
    try:
        harness = importlib.import_module("redteam5_owner")
        rt = importlib.import_module("redteam")
        saved = rt.M
        rt.M = identify
        try:
            for sc in harness.SCEN:
                if sc["id"] not in ("M30", "P10"):
                    continue
                r, _viol, _speed = harness.run_one(sc, "nominal", 0)
                run = load(f"{sc['id']}.json.gz")
                assert harness.nuisance5(r)["p16_s"] == run["run"]["p16_s"]
        finally:
            rt.M = saved
    finally:
        sys.path.remove(str(ANALYSIS))


def test_the_fixtures_are_there() -> None:
    assert {path.name for path in FIXTURES.glob("*.json.gz")} >= {f"{f}.json.gz" for f in HOUSEHOLDS}


def test_the_last_red_team_concludes_as_simulated() -> None:
    """Red team 15 (PLAN.md §10), every variation at nominal timing: the frozen model's answers, failures included (the
    adapter's tests for R1, R8 and R11 are in tests/test_identify_ha.py)."""
    data = load("redteam15.json.gz")
    assert data["model_md5"] == FROZEN_MD5
    assert len(data["runs"]) >= 200
    for run in data["runs"]:
        model = replay(run)
        assert digest(model) == run["digest"], run["id"]
        assert not [a for a in model.actions if a["kind"] == "ask"], run["id"]
