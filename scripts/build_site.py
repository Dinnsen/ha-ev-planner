"""Build the page "Sådan virker EV Planner" (docs/index.html, served by GitHub Pages) from the repository itself.

    python scripts/build_site.py

The text is in scripts/site/template.html; the numbers and lists come from here: the rules in handoff/PLANREGLER.md
(each with a short summary below, in Danish and English), the tests and simulator runs pytest collects, the
releases in CHANGELOG.md and the code's size. Run it with each beta, so the page says what the version is.

It also copies the lab (scripts/site/lab/ -> docs/lab/) and the app's own frontend (-> docs/app/frontend/), for the
lab's app preview. The build is deterministic: the same commit
gives the same files (the date is the commit's, not today's).
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "scripts" / "site" / "template.html"
DATA = ROOT / "scripts" / "site" / "data"  # nights recorded on older versions (the twins, before each fix)
NIGHTS = ("frank-ordinary-evening", "frank-26-december", "frank-both-charge-now", "frank-sunday-90")
OUT = ROOT / "docs" / "index.html"
LAB = ROOT / "scripts" / "site" / "lab"  # the lab: engine (Python adapter + JS loader), UI, cars, chargers, presets
FRONTEND = ROOT / "custom_components" / "ev_household_planner" / "frontend"
CODE = ROOT / "custom_components" / "ev_household_planner"
REPO = "https://github.com/Dinnsen/ha-ev-planner"

# Each rule in a sentence, in our own words (the rules file has the history, names and dates: not for a public page).
RULES: dict[str, tuple[str, str]] = {
    "0": (
        "En husstand uden Insights ugeplan planlægges præcis som før; ingen ny version sletter indstillinger eller planer.",
        "A household without Insight's week plan is planned exactly as before; no new version deletes settings or plans.",
    ),
    "1": (
        "Når ugeplanen styrer, er den den eneste plan: bilens egen plan og appen viser det samme.",
        "When the week plan steers, it is the only plan: the car's own plan and the app show the same.",
    ),
    "2": (
        "Ved en delt lader har bilen, der står i laderen, laderen.",
        "At a shared charger, the car that is in the charger has the charger.",
    ),
    "3": (
        "Ingen ladetid vises i timer, hvor ladningen ikke kan ske.",
        "No charging time is shown in hours where the charge cannot happen.",
    ),
    "4": (
        "Krav før ønsker: minimum ved afgang, så faste mål og ture, så ugens øvrige ønsker.",
        "Needs before wishes: the minimum at departure, then fixed targets and trips, then the week's other wishes.",
    ),
    "5": (
        "Forside, ugeplan, bilens side og beskeder fortæller det samme om næste ladning.",
        "The front page, week plan, car page and messages tell the same about the next charge.",
    ),
    "6": (
        "Ny plan inden for et minut, når en bil kommer, kører, sættes i eller tages ud, eller et mål ændres.",
        "A new plan within a minute when a car arrives, leaves, is plugged in or out, or a target changes.",
    ),
    "7": (
        "Når Insight vælger beskederne, kommer færre og samlede beskeder inden for husstandens egne tider.",
        "When Insight chooses the messages, fewer and grouped messages come within the household's own hours.",
    ),
    "8": (
        "Hvor bilen faktisk er, går forud for det mønster, Insight har lært.",
        "Where the car actually is comes before the pattern Insight has learned.",
    ),
    "9": (
        "Dagens kørsel tælles én gang: en tur senere i dag skal kun have resten.",
        "Today's driving is counted once: a trip later today only needs the rest.",
    ),
    "10": (
        "Kun kendte afgange: klar-tid, tur, kalender eller et klart mønster.",
        "Only known departures: a ready-by time, a trip, the calendar or a clear pattern.",
    ),
    "11": (
        "Bilens egen grænse er et loft; EV Planner løfter den kun for en tur, et dagsmål eller lav pris, og sætter den tilbage.",
        "The car's own limit is a ceiling; EV Planner raises it only for a trip, a day target or a low price, and puts it back.",
    ),
    "12": (
        "Før Insight kender bilens dage, er kun det, man selv har sat, et krav.",
        "Until Insight knows the car's days, only what was set by hand is a need.",
    ),
    "13": (
        "En bil på Pause eller slukket planlægges ikke.",
        "A car on Pause or turned off is not planned.",
    ),
    "14": (
        "\u201dLad straks\u201d ved lavt batteri er en regel i ugeplanen, ikke et lag ovenpå.",
        "\u201cCharge at once\u201d on a low battery is a rule in the week plan, not a layer on top.",
    ),
    "15": (
        "En periode, der er gået i gang, køres færdig; en ny plan gælder fra næste periode.",
        "A period that has begun runs to its end; a new plan applies from the next period.",
    ),
    "16": (
        "Hver dag er Insights, uden afgang, eller en afgang man selv har sat.",
        "Each day is Insight's, without a departure, or a departure set by hand.",
    ),
    "18": (
        "\u201dLad ved lav pris\u201d i trin: jo lavere pris, jo højere niveau.",
        "\u201cCharge at a low price\u201d in steps: the lower the price, the higher the level.",
    ),
    "19": (
        "Prisprognosen fra husstandens prissensor rettes med det, Insight har lært.",
        "The price forecast from the household's price sensor is corrected with what Insight has learned.",
    ),
    "19c": (
        "En prognose, der kun er tariffer, planlægges der ikke på som var den en pris.",
        "A forecast that is only tariffs is not planned on as if it were a price.",
    ),
    "20": (
        "Lige og ulige uger kan have hver sit mønster.",
        "Even and odd weeks can have a pattern each.",
    ),
    "21": (
        "En fuld opladning hver N. dag må ske dagen før, når det er billigere.",
        "A full charge every N days may happen the day before when that is cheaper.",
    ),
    "22": (
        "En ændring i bilens egen app bliver næste afgangs mål.",
        "A change in the car's own app becomes the next departure's target.",
    ),
    "23": (
        "En ladning i gang stoppes ikke af den fælles plan for forsyningen.",
        "A charge under way is not stopped by the joint plan for the supply.",
    ),
    "24": (
        "Den fælles plan regner hver bil på de faser, den faktisk lader på.",
        "The joint plan counts each car on the phases it actually charges on.",
    ),
    "25": (
        "En bil, der skal lade i ét stræk, lades i ét stræk, også i den fælles plan, så langt grænsen tillader.",
        "A car set to charge in one go is charged in one go, also in the joint plan, as far as the limit allows.",
    ),
    "26": (
        "Varme fra laderen, mens bilen forvarmer, så batteriet ikke tømmes.",
        "Heat from the charger while the car preheats, so the battery is not drained.",
    ),
    "27": (
        "En lader kan holdes, til EV Planner ved, hvilken bil der er sat i.",
        "A charger can be held until EV Planner knows which car is plugged in.",
    ),
    "28": (
        "\u201dUde\u201d et øjeblik, mens bilen er sat i, er ikke ude.",
        "\u201cAway\u201d for a moment while the car is plugged in is not away.",
    ),
    "29": (
        "En bil i ét stræk, der er begyndt og har lidt tilbage, lader færdig først.",
        "A car in one go that has begun and has little left finishes first.",
    ),
    "30": (
        "Bilen er ved sit mål omkring afgangen.",
        "The car is at its target around the departure.",
    ),
    "31": (
        "Ukendt er ukendt: en sensor, der ikke ved, tolkes ikke som \u201dingen bil\u201d.",
        "Unknown is unknown: a sensor that does not know is not read as \u201cno car\u201d.",
    ),
    "32": (
        "Bilens faser læres af laderens egne starter, ikke af en tilfældig måling.",
        "The car's phases are learned from the charger's own starts, not a stray reading.",
    ),
    "33": (
        "Et stop, der afslutter ladningen, bruges ikke som pause: der pauses med 0 A.",
        "A stop that ends the session is not used as a pause: the pause is 0 A.",
    ),
    "34": (
        "Hvilken bil og hvor afgøres af sensorerne, uden at spørge.",
        "Which car and where is decided by the sensors, without asking.",
    ),
    "35": (
        "I tvivl holder EV Planner fingrene væk og siger hvorfor.",
        "In doubt, EV Planner keeps its hands off and says why.",
    ),
    "36": (
        "Det, EV Planner vil med et håndtag, sendes igen, til det står der.",
        "What EV Planner wants of a lever is sent again until it stands.",
    ),
    "37": (
        "Den nye bil-genkendelse kører ved siden af og slår sig aldrig selv til.",
        "The new car recognition runs alongside and never turns itself on.",
    ),
    "38": (
        "En bil under 4 kW lader på én fase.",
        "A car under 4 kW charges on one phase.",
    ),
    "39": (
        "Bilens og laderens rigtige grænse planlægges med, ikke papirets.",
        "The car's and charger's real limit is planned with, not the paper one.",
    ),
    "40": (
        "Bilens niveau skønnes mellem sene målinger.",
        "The car's level is estimated between late readings.",
    ),
}

# Test files by what they test, for the page's overview (a file that fits nothing counts under "the rest").
AREAS: list[tuple[str, str, str]] = [
    ("Planlægning og regler", "Planning and rules",
     r"rules|plan|weekplan|insight|trips|departure|quarters|calendar|mornings|limits|day_limit|modes|prices|"
     r"stromligning|holding|preheat|capacity|soc_estimate|progress|learning|phases|calibration|freeze"),
    ("Fælles forsyning og vagten", "Shared supply and the guard",
     r"supply|idle_share|pause|command_matrix|finish_begun|house_meter|meter|weather_heat|easee"),
    ("Genkendelse: hvilken bil, hvilken lader", "Recognition: which car, which charger",
     r"pairing|identify|connected_car|fixed_charger|guard_recognition|places|away|outside|car_side|tesla"),
    ("Styring og kvittering", "Control and verifying",
     r"control|sessions|restart|hand_back|paused_by_switch|solar|home"),
    ("Opsætning, tjek og hjælp", "Setup, checks and help",
     r"config_flow|checks|selftest|catalog|help|support|timeline|migration|upgrade|settings_kept|init|hacs"),
    ("App, beskeder og gæst", "App, messages and guest",
     r"websocket|panel|notifications|curator|messages|guest|api|layout|frontend"),
]  # fmt: skip


def collect(path: str) -> list[str]:
    """The test ids pytest collects (an empty list if pytest cannot run here)."""
    try:
        out = subprocess.run(
            [sys.executable, "-m", "pytest", path, "--collect-only", "-q", "-p", "no:cacheprovider"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [line for line in out.splitlines() if "::" in line]


def rules() -> list[tuple[str, str, int]]:
    """(number, title, tests) of each rule in handoff/PLANREGLER.md."""
    text = (ROOT / "handoff" / "PLANREGLER.md").read_text(encoding="utf-8")
    found = []
    for section in re.split(r"^## ", text, flags=re.M)[1:]:
        title = section.splitlines()[0]
        if not (match := re.match(r"Regel (\w+) [\u2013-] (.+)", title)):
            continue
        found.append((match.group(1), match.group(2).strip(), len(re.findall(r"Test: `", section))))
    return found


def built_on() -> str:
    """The day of the commit the page is built from (SOURCE_DATE_EPOCH wins), so a build can be repeated exactly."""
    if epoch := os.environ.get("SOURCE_DATE_EPOCH"):
        return datetime.fromtimestamp(int(epoch), UTC).strftime("%Y-%m-%d")
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%cI"], cwd=ROOT, capture_output=True, text=True, timeout=30, check=True
        ).stdout.strip()
        return datetime.fromisoformat(out).astimezone(UTC).strftime("%Y-%m-%d")
    except (OSError, ValueError, subprocess.SubprocessError):
        return datetime.now(UTC).strftime("%Y-%m-%d")


def _copy_tree(files: list[tuple[Path, Path]], target: Path) -> list[Path]:
    """Replace ``target`` with exactly ``files`` ((source, path under target)), bytes only, in a fixed order."""
    if target.exists():
        shutil.rmtree(target)
    written = []
    for source, rel in sorted(files, key=lambda f: f[1].as_posix()):
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())
        written.append(dest)
    return written


# In the source, not on the page: the Lab's build scripts and its development page with the stand-in engine.
LAB_SOURCE_ONLY = {"engine/bundle.py", "engine/make_presets.py", "ui/dev.html", "ui/mock-engine.js", "ui/mock-app.json"}


def _tree(base: Path, leave: frozenset[str] | set[str] = frozenset()) -> list[tuple[Path, Path]]:
    """The files under ``base`` as GitHub Pages publishes them: no caches, and nothing whose name begins with "_" or
    "." (Jekyll leaves those out; the Lab's engine writes the one it needs, ``__init__.py``, itself)."""
    skip = {"__pycache__", ".pytest_cache", "node_modules"}
    found = []
    for p in base.rglob("*"):
        rel = p.relative_to(base)
        if not p.is_file() or skip & set(rel.parts) or p.suffix in {".pyc", ".pyo"}:
            continue
        if any(part.startswith(("_", ".")) for part in rel.parts) or rel.as_posix() in leave:
            continue
        found.append((p, rel))
    return found


def copy_assets(docs: Path | None = None) -> list[Path]:
    """The lab into docs/lab/, and the app's frontend into docs/app/frontend/ (for the lab's app preview).

    The lab's phone (lab/ui/app.html) loads the panel from ../../app/frontend/ and gives it a stand-in Home Assistant
    of its own; the panel finds its pictures (cars/) next to itself.
    """
    docs = docs or ROOT / "docs"
    written = _copy_tree(_tree(LAB, LAB_SOURCE_ONLY), docs / "lab") if LAB.is_dir() else []
    if not LAB.is_dir() and (docs / "lab").exists():
        shutil.rmtree(docs / "lab")
    app = [(p, Path("frontend") / rel) for p, rel in _tree(FRONTEND)]
    written += _copy_tree(app, docs / "app")
    return written


def lines(pattern: str) -> int:
    return sum(len(p.read_text(encoding="utf-8").splitlines()) for p in CODE.rglob(pattern))


def both(da: str, en: str, tag: str = "span") -> str:
    return f'<{tag} class="da">{da}</{tag}><{tag} class="en">{en}</{tag}>'


def number(value: int) -> str:
    """1.234 in Danish, 1,234 in English."""
    return both(f"{value:,}".replace(",", "."), f"{value:,}")


def twin_nights() -> dict[str, dict[str, Any]]:
    """The twins' nights on this version, recorded by the simulator (sim/test_twins.py, TWIN_TRACE_DIR)."""
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(
            [sys.executable, "-m", "pytest", "sim/test_twins.py", "-q", "-p", "no:cacheprovider",
             "-k", " or ".join(f"test_twin[{name}]" for name in NIGHTS)],
            cwd=ROOT, env=os.environ | {"TWIN_TRACE_DIR": out}, capture_output=True, timeout=900, check=False,
        )  # fmt: skip
        found = {p.stem: json.loads(p.read_text()) for p in Path(out).glob("*.json")}
    if missing := [name for name in NIGHTS if name not in found]:
        raise SystemExit(f"The simulator recorded no night for {missing}: run it in the test environment")
    return found


def old_night(name: str) -> dict[str, Any]:
    path = next(DATA.glob(f"*-{name}.json"))
    return json.loads(path.read_text())


def every(series: list[float], n: int) -> list[float]:
    return series[::n]


def events(night: dict[str, Any], n: int) -> list[dict[str, Any]]:
    """What happened in the night, for the page's captions (each at its point in the night, ``n`` steps a point)."""
    start = datetime.fromisoformat(night["start"])
    names = {name: key for key, name in night["chargers"].items()}
    cars = {car["name"]: key for key, car in night["cars"].items()}
    out: list[dict[str, Any]] = []
    for key in night["cars"]:
        plugged = night["plugged"][key]
        if 1 in plugged:
            out.append({"i": plugged.index(1) // n, "kind": "plug", "car": key})
    for line in night["log"]:
        match = re.match(r"(\d+)/(\d+) (\d+):(\d+):(\d+) (.+?): (?:limit )?([\d.]+) -> ([\d.]+) (A|%)", line)
        if not match:
            continue
        day, month, hour, minute, second, who, before, after, unit = match.groups()
        moment = start.replace(month=int(month), day=int(day), hour=int(hour), minute=int(minute), second=int(second))
        i = max(0, int((moment - start).total_seconds() // night["step"])) // n
        if unit == "A" and who in names:
            out.append({"i": i, "kind": "amps", "charger": names[who], "from": float(before), "to": float(after)})
        elif unit == "%" and who in cars:
            out.append({"i": i, "kind": "limit", "car": cars[who], "from": float(before), "to": float(after)})
    # The charger answers a moment before the car's cable sensor: what it does then belongs after the plug-in.
    plugs = {e["car"]: e["i"] for e in out if e["kind"] == "plug"}
    for e in out:
        car = next((k for k, c in night["cars"].items() if c["charger"] == e.get("charger")), None)
        if e["kind"] == "amps" and car in plugs and 0 <= plugs[car] - e["i"] <= 2:
            e["i"] = plugs[car]
    out.sort(key=lambda e: (e["i"], e["kind"] != "plug"))
    # A start sent as two commands in one step (0 -> 16 -> 10 A) is shown as one: what the car got.
    merged: list[dict[str, Any]] = []
    for e in out:
        last = merged[-1] if merged else None
        if (
            last
            and e["kind"] == "amps"
            and last["kind"] == "amps"
            and last["charger"] == e["charger"]
            and last["i"] == e["i"]
        ):
            last["to"] = e["to"]
            last["twice"] = True
            continue
        merged.append(e)
    return merged


def page_data() -> dict[str, Any]:
    now = twin_nights()
    hero = now["frank-ordinary-evening"]
    n = 2  # a point a minute
    fight_old, fight_new = old_night("frank-26-december"), now["frank-26-december"]
    idle_old, idle_new = old_night("frank-both-charge-now"), now["frank-both-charge-now"]
    sun_old, sun_new = old_night("frank-sunday-90"), now["frank-sunday-90"]

    def window(night: dict[str, Any], key: str, minutes: int) -> list[float]:
        """The first ``minutes`` after the car was plugged in, every step."""
        car = next(k for k, c in night["cars"].items() if c["charger"] == key)
        first = night["plugged"][car].index(1)
        return night["set"][key][first : first + minutes * 60 // night["step"]]

    return {
        "hero": {
            "start": hero["start"],
            "minutes": n * hero["step"] // 60,
            "fuse": hero["fuse"],
            "chargers": hero["chargers"],
            "cars": hero["cars"],
            "price": every(hero["price"], n),
            "house": every(hero["house"], n),
            "parts": {k: every(v, n) for k, v in (hero.get("parts") or {}).items()},
            "set": {k: every(v, n) for k, v in hero["set"].items()},
            "draw": {k: every(v, n) for k, v in hero["draw"].items()},
            "soc": {k: every(v, n) for k, v in hero["soc"].items()},
            "plugged": {k: every(v, n) for k, v in hero["plugged"].items()},
            "events": events(hero, n),
        },
        "fight": {
            "old": {"version": fight_old["version"], "commands": sum(fight_old["commands"].values()),
                    "garage": window(fight_old, "garage", 40)},
            "new": {"commands": sum(fight_new["commands"].values()), "garage": window(fight_new, "garage", 40)},
            "step": hero["step"],
        },
        "idle": {
            "old": {"version": idle_old["version"], "elroq": max(idle_old["draw"]["elroq"]),
"draw": every(idle_old["draw"]["elroq"], 4),
                    "epiq": every(idle_old["draw"]["epiq"], 4)},
            "new": {"elroq": max(idle_new["draw"]["elroq"]), "draw": every(idle_new["draw"]["elroq"], 4), "epiq": every(idle_new["draw"]["epiq"], 4)},
        },
        "sunday": {
            "old": {"version": sun_old["version"], "soc": every(sun_old["soc"]["elroq"], 4),
                    "end": sun_old["soc_end"]["elroq"]},
            "new": {"soc": every(sun_new["soc"]["elroq"], 4), "end": sun_new["soc_end"]["elroq"]},
        },
    }  # fmt: skip


def build() -> str:
    manifest = json.loads((CODE / "manifest.json").read_text())
    the_rules = rules()
    missing = [n for n, _t, _c in the_rules if n not in RULES]
    if missing:
        print(f"No summary for rule {', '.join(missing)}: add it to RULES in scripts/build_site.py", file=sys.stderr)
    tests = collect("tests")
    sims = collect("sim")
    files = sorted((ROOT / "tests").glob("test_*.py"))
    if not tests:  # no pytest here: count the test functions instead
        tests = [f"{p.name}::x" for p in files for _ in re.finditer(r"^(async )?def test_", p.read_text(), re.M)]
    frontend = sum(
        len(re.findall(r'^\s*test\("', p.read_text(encoding="utf-8"), re.M))
        for p in (ROOT / "tests_frontend").glob("*.test.mjs")
    )
    releases = len(re.findall(r"^## \[", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M))
    golden = json.loads((ROOT / "tests" / "golden" / "without_insight.json").read_text())
    matrix = sum(1 for t in tests if "test_command_matrix" in t)

    # The rules, each with its summary and how many tests watch it.
    rows = []
    for n, title, count in the_rules:
        da, en = RULES.get(n, (title, title))
        rows.append(
            f'<li><span class="rn">{html.escape(n)}</span><div><b>{html.escape(title)}</b>'
            f"<p>{both(html.escape(da), html.escape(en))}</p></div>"
            f'<span class="rt" title="tests">{count}</span></li>'
        )
    rule_tests = sum(c for _n, _t, c in the_rules)

    # The tests by area.
    by_file = Counter(t.split("::", 1)[0].rsplit("/", 1)[-1].removesuffix(".py").removeprefix("test_") for t in tests)
    areas = Counter()
    for name, count in by_file.items():
        area = next((i for i, (_d, _e, p) in enumerate(AREAS) if re.search(p, name)), len(AREAS))
        areas[area] += count
    biggest = max(areas.values()) if areas else 1
    bars = []
    for i, (da, en, _p) in enumerate([*AREAS, ("Resten", "The rest", "")]):
        if areas[i]:
            width = round(areas[i] / biggest * 100)
            bars.append(
                f'<div class="bar"><span class="bl">{both(da, en)}</span><span class="bv">{areas[i]}</span>'
                f'<span class="bt"><i style="width:{width}%"></i></span></div>'
            )

    # The simulator's runs by kind.
    kinds = {
        "test_nights": ("Én bil, en nat", "One car, one night"),
        "test_supply_nights": ("To biler bag én sikring", "Two cars behind one fuse"),
        "test_place_nights": ("Flere steder", "Several places"),
        "test_solar_days": ("Sol og husbatteri", "Sun and home battery"),
        "test_weather_nights": ("Vejr og varmepumpe", "Weather and heat pump"),
        "test_twins": ("Tvillinger af rigtige husstande", "Twins of real households"),
    }
    # (A known fault kept as an expected failure is not a night of its own.)
    sim_count = Counter(
        t.split("::", 1)[0].rsplit("/", 1)[-1].removesuffix(".py") for t in sims if "::test_twin_starts" not in t
    )
    sim_rows = "".join(
        f'<div class="bar"><span class="bl">{both(*kinds[k])}</span><span class="bt"><i style="width:'
        f'{round(sim_count[k] / max(sim_count.values()) * 100)}%"></i></span><span class="bv">{sim_count[k]}</span></div>'
        for k in kinds
        if sim_count.get(k)
    )

    values = {
        "version": manifest["version"],
        "built": built_on(),
        "ha_min": ".".join(json.loads((ROOT / "hacs.json").read_text())["homeassistant"].split(".")[:2]),
        "repo": REPO,
        "rules_count": str(len(the_rules)),
        "rule_tests": str(rule_tests),
        "tests": number(len(tests)),
        "tests_n": str(len(tests)),
        "py_n": str(lines("*.py")),
        "test_files": str(len(files)),
        "frontend_tests": str(frontend),
        "sim_runs": str(sum(sim_count.values())),
        "twins": str(sim_count.get("test_twins", 0)),
        "matrix": str(matrix or 60),
        "golden": str(len(golden)),
        "releases": str(releases),
        "py_lines": number(lines("*.py")),
        "js_lines": number(lines("*.js")),
        "modules": str(len(list(CODE.glob("*.py")))),
        "rules_html": "\n".join(rows),
        "tests_html": "\n".join(bars),
        "sim_html": sim_rows,
        "sim_kinds": json.dumps([[*kinds[k], sim_count[k]] for k in kinds if sim_count.get(k)], ensure_ascii=False),
        "rules_json": json.dumps(
            [{"n": n, "title": t, "da": RULES.get(n, (t, t))[0], "en": RULES.get(n, (t, t))[1], "tests": c}
             for n, t, c in the_rules], ensure_ascii=False,
        ).replace("</", "<\\/"),
        "data_json": json.dumps(page_data(), separators=(",", ":")).replace("</", "<\\/"),
    }  # fmt: skip
    page = TEMPLATE.read_text(encoding="utf-8")
    for key, value in values.items():
        page = page.replace("{{" + key + "}}", value)
    if left := re.findall(r"\{\{\w+\}\}", page):
        raise SystemExit(f"Not filled in: {sorted(set(left))}")
    return page


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}")
    copied = copy_assets()
    print(f"Copied {len(copied)} files into docs/lab and docs/app")
