"""Build the page "EV Planner" (docs/index.html, served by GitHub Pages) from the repository itself.

    python scripts/build_site.py

The text is in scripts/site/template.html. From here come the night at the top (a twin's evening, run minute by minute
in the simulator on this version, sim/test_twins.py), the rules in handoff/PLANREGLER.md (each with a sentence of our
own below, in Danish and English), and how many tests, simulated nights and releases there are. Run it with each beta,
so the page says what the version is.

No household can be told from the page: the twins are built from real homes, so their cars, chargers and dates are
replaced by neutral ones (anonymise) before anything is written, and tests/test_site.py looks for names in docs/.

It also copies the lab (scripts/site/lab/ -> docs/lab/) and the app's own frontend (-> docs/app/frontend/), for the
lab's app preview. The build is deterministic: the same commit gives the same files (the date is the commit's, not
today's).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
import hashlib
import html
import importlib.util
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
DATA = ROOT / "scripts" / "site" / "data"  # nights recorded on older versions (before each fix), already anonymous
# The page's nights by its own names, and the simulator's twin each comes from (sim/twins.py; never shown).
NIGHTS = {
    "evening": "two-cars-ordinary-evening",
    "back-and-forth": "two-cars-26-december",
    "full-car-gives-room": "both-charge-now",
    "day-target-above-limit": "sunday-90",
}
OUT = ROOT / "docs" / "index.html"
LAB = ROOT / "scripts" / "site" / "lab"  # the calculator: engine (JS + the grid planned ahead), UI, cars, chargers
FRONTEND = ROOT / "custom_components" / "ev_household_planner" / "frontend"
CODE = ROOT / "custom_components" / "ev_household_planner"
REPO = "https://github.com/Dinnsen/ha-ev-planner"

# Each rule in a sentence, in our own words (the rules file has the history, names and dates: not for a public page).
RULES: dict[str, tuple[str, str]] = {
    "0": (
        "Slår I ikke Insight til, lader bilerne præcis som før, og en opdatering sletter aldrig jeres indstillinger.",
        "If you do not turn Insight on, the cars charge exactly as before, and an update never deletes your settings.",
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
        "En prisprognose uden selve strømprisen bruges ikke, som var den en pris.",
        "A price forecast without the power price itself is not used as if it were a price.",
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
        "Den fælles plan regner med, hvor mange faser hver bil faktisk lader på.",
        "The joint plan counts how many phases each car actually charges on.",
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
        "Ved EV Planner ikke, om en bil er der, gætter den ikke på \u201dingen bil\u201d.",
        "If EV Planner does not know whether a car is there, it does not guess \u201cno car\u201d.",
    ),
    "32": (
        "Hvor mange faser bilen lader på, læres af rigtige ladninger, ikke af en tilfældig måling.",
        "How many phases the car charges on is learned from real charges, not a stray reading.",
    ),
    "33": (
        "En pause er en pause: laderen sættes ikke på en måde, der afslutter ladningen.",
        "A pause is a pause: the charger is not set in a way that ends the session.",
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
        "Starter laderen ikke, når den får besked, prøver EV Planner igen, til den gør.",
        "If the charger does not do what it was told, EV Planner tries again until it does.",
    ),
    "37": (
        "Den nye måde at kende bilerne fra hinanden på kører ved siden af og slår sig aldrig selv til.",
        "The new way of telling the cars apart runs alongside and never turns itself on.",
    ),
    "38": (
        "En bil, der lader langsomt (under 4 kW), regnes på den ene fase, den faktisk bruger.",
        "A car that charges slowly (under 4 kW) is counted on the one phase it actually uses.",
    ),
    "39": (
        "Bilens og laderens rigtige grænse planlægges med, ikke papirets.",
        "The car's and charger's real limit is planned with, not the paper one.",
    ),
    "40": (
        "Bilens niveau skønnes mellem sene målinger.",
        "The car's level is estimated between late readings.",
    ),
    "41": (
        "Bag en fælles sikring regner ugeplanen hver bil ved den del, den kan få, og sender ikke flere kommandoer end "
        "nødvendigt.",
        "Behind a shared fuse the week plan counts each car at the share it can have, and sends no more commands than "
        "needed.",
    ),
    "42": (
        "En ugedag, der er set nok gange, læres af sine egne dage.",
        "A weekday seen often enough is learned from its own days.",
    ),
}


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


def _copy_tree(files: list[tuple[Path, Path]], target: Path, public: bool = False) -> list[Path]:
    """Replace ``target`` with exactly ``files`` ((source, path under target)), bytes only, in a fixed order.

    ``public``: the app's own code, where a comment may name the person a fault was found with: on the page that
    name becomes "a tester" (comments only; the code itself is copied byte for byte)."""
    if target.exists():
        shutil.rmtree(target)
    written = []
    for source, rel in sorted(files, key=lambda f: f[1].as_posix()):
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if public and source.suffix in {".js", ".mjs", ".css", ".html"}:
            data = unnamed(data.decode("utf-8")).encode("utf-8")
        dest.write_bytes(data)
        written.append(dest)
    return written


# People who must not be named on the page (testers, users who reported a fault, the developer's family), and the
# cars and chargers of the homes the twins come from: the sha256 of the lowercase words, so this file names no one.
PEOPLE_HASHES = frozenset(
    {
        "19ea4ac2e1a53b1267fe5a61a3b6b81f760ce4223a25b495a5e2b6183da68717",
        "493a13b75abb7a42041db8ff4b43b63516d44c1126cdca488eac1fb0d41225ec",
        "77646f5a4f3166637627abe998e7a1470fe72d8b430f067dafa86263f1f23f94",
        "9a23b43ceb032a56d19f09727f1165dc8a0beee65fbdfaf0a9eb1b0b441748cc",
        "9f06bd0787ff7c435edf9c0585c5d4386831d96de86c4056610944653ed53252",
        "d3408659d97200f630432997e58ca9a17c548e93e490f17fb26652460c7ba693",
        "df59c257785d70706a411e70e123aff2844d6d57eb19f3a071afc8e019f5f2d8",
    }
)
MODEL_HASHES = frozenset(
    {
        "b19c48f824224c87c35b7a7f8b305e4cfe7ea82a9e8d2b6853f31087d7f61051",
        "c99cf54d6b75aa90407ee61a1735d2af3e25cdcdbb20ab137734c0088c044dd7",
        "40ce0a19d06437ad28227e460947070516962241f1887206e50944a466337cba",
        "9c4569379694d6a1265f6ef7b0e994b4a50e2a77c64c16d28134196c46fe5df8",
        "a2f4e6a5803b75c4eb5d423a874c121b6d39eaa344285ff8feb9349516ab30d9",
        "917ebb3396b2ff2e27b75e3fe421b1edc07b998f74350472f3abc5c6620a68db",
        "7358bd4ec877e1b622397ab4f9706b76680348a2886bfc0a675ed0555085d0ea",
        "4916cd020c5a43a688e9be332332a67275e5d2a6ad24e4391abddcf618d31812",
        "a63f0dfe98cc2a03a21873a3ab0d209eae44045e3810b79a104d42783e2ca194",
    }
)
WORD = re.compile(r"[A-Za-zÆØÅæøåÉéŠšČčŽž0-9]+")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def named(text: str, hashes: frozenset[str] = PEOPLE_HASHES | MODEL_HASHES, longest: int = 3) -> list[str]:
    """The words, or runs of up to ``longest`` words, in ``text`` whose lowercase sha256 is one of ``hashes``."""
    words = [word.lower() for word in WORD.findall(text)]
    return [
        " ".join(words[i : i + n])
        for n in range(1, longest + 1)
        for i in range(len(words) - n + 1)
        if _sha(" ".join(words[i : i + n])) in hashes
    ]


def _no_one(text: str, hashes: frozenset[str]) -> str:
    def swap(found: re.Match[str]) -> str:
        word = found.group(0)
        base, own = (word[:-2], True) if word.endswith("'s") else (word, False)
        if _sha(base.lower()) not in hashes:
            return word
        return "a tester's" if own else "a tester"

    return re.sub(r"[A-Za-zÆØÅæøåÉé]+(?:'s)?", swap, text)


def unnamed(code: str, hashes: frozenset[str] = PEOPLE_HASHES) -> str:
    """``code`` with every person in a comment replaced by "a tester": whole comment lines and blocks, and the part
    of a line after " // "."""
    out, block = [], False
    for line in code.split("\n"):
        bare = line.strip()
        if block or bare.startswith(("//", "/*", "*")):
            line = _no_one(line, hashes)
        elif " // " in line:
            code_part, _, note = line.rpartition(" // ")
            line = code_part + " // " + _no_one(note, hashes)
        if "/*" in bare and "*/" not in bare.split("/*")[-1]:
            block = True
        if "*/" in bare:
            block = "/*" in bare.split("*/")[-1]
        out.append(line)
    return "\n".join(out)


# In the source, not on the page: the Lab's build scripts, its development page with the stand-in engine, and the
# planning code it was made with. The page's answers were planned ahead (engine/make_grid.py -> lab/grid/), so the
# browser needs no Python; the calculator offers no "live" mode, and the Python (whose comments are the developer's
# own) stays in the repository. A path ending in "/" leaves out everything under it.
LAB_SOURCE_ONLY = {
    "engine/bundle.py",
    "engine/make_grid.py",
    "engine/lab.py",
    "engine/lab_app.py",
    "engine/worker.js",
    "engine/py/",
    "engine/data/",
    "ui/dev.html",
    "ui/mock-engine-v2.js",
    "ui/mock-app.json",
}


def _left_out(rel: str, leave: frozenset[str] | set[str]) -> bool:
    return rel in leave or any(item.endswith("/") and rel.startswith(item) for item in leave)


def _tree(base: Path, leave: frozenset[str] | set[str] = frozenset()) -> list[tuple[Path, Path]]:
    """The files under ``base`` as GitHub Pages publishes them: no caches, and nothing whose name begins with "_" or
    "." (Jekyll leaves those out; the Lab's engine writes the one it needs, ``__init__.py``, itself)."""
    skip = {"__pycache__", ".pytest_cache", "node_modules"}
    found = []
    for p in base.rglob("*"):
        rel = p.relative_to(base)
        if not p.is_file() or skip & set(rel.parts) or p.suffix in {".pyc", ".pyo"}:
            continue
        if any(part.startswith(("_", ".")) for part in rel.parts) or _left_out(rel.as_posix(), leave):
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
    written += _copy_tree(app, docs / "app", public=True)
    return written


def both(da: str, en: str, tag: str = "span") -> str:
    return f'<{tag} class="da">{da}</{tag}><{tag} class="en">{en}</{tag}>'


def number(value: int) -> str:
    """1.234 in Danish, 1,234 in English."""
    return both(f"{value:,}".replace(",", "."), f"{value:,}")


def twin_nights() -> dict[str, dict[str, Any]]:
    """The twins' nights on this version, recorded by the simulator (sim/test_twins.py, TWIN_TRACE_DIR), by the
    page's own names for them."""
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(
            [sys.executable, "-m", "pytest", "sim/test_twins.py", "-q", "-p", "no:cacheprovider",
             "-k", " or ".join(f"test_twin[{twin}]" for twin in NIGHTS.values())],
            cwd=ROOT, env=os.environ | {"TWIN_TRACE_DIR": out}, capture_output=True, timeout=900, check=False,
        )  # fmt: skip
        found = {p.stem: json.loads(p.read_text()) for p in Path(out).glob("*.json")}
    if missing := [twin for twin in NIGHTS.values() if twin not in found]:
        raise SystemExit(f"The simulator recorded no night for {missing}: run it in the test environment")
    return {name: found[twin] for name, twin in NIGHTS.items()}


def old_night(name: str) -> dict[str, Any]:
    """A night recorded on the version that had the fault (scripts/site/data, already anonymous)."""
    path = next(DATA.glob(f"*-{name}.json"))
    return json.loads(path.read_text())


# The page names no household: the twins are built from real homes' support packages, so their cars, chargers and
# dates are replaced by "Bil 1", "Lader 1" and a neutral Monday before anything reaches the page.
NEUTRAL_DAY = "2026-01-12"  # a winter Monday, the same UTC offset as the twins' December nights
CAR_FIELDS = ("draw", "soc", "plugged", "soc_end")
CHARGER_FIELDS = ("set", "commands")
KEEP = ("version", "step", "fuse", "price", "house", "parts")


def anonymise(night: dict[str, Any], events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The night with neutral keys: the cars "a", "b" (shown as Bil 1, Bil 2), their chargers "c1", "c2" (Lader 1,
    Lader 2), no names, no log and a start on NEUTRAL_DAY at the same time of day. ``events`` are remapped too."""
    raw_cars = night["cars"]
    pairs = (
        [(key, car["charger"]) for key, car in raw_cars.items()]
        if isinstance(raw_cars, dict)
        else list(zip(raw_cars, night["chargers"], strict=False))  # recorded nights: each car at its charger, in order
    )
    car_key = {key: "abcdefgh"[i] for i, (key, _ch) in enumerate(pairs)}
    order = [ch for _key, ch in pairs] + [ch for ch in night["chargers"] if ch not in {c for _k, c in pairs}]
    ch_key = {ch: f"c{i + 1}" for i, ch in enumerate(order)}
    out: dict[str, Any] = {k: night[k] for k in KEEP if k in night}
    if "start" in night:
        out["start"] = NEUTRAL_DAY + night["start"][10:]
    out["cars"] = {car_key[key]: {"n": i + 1, "charger": ch_key[ch]} for i, (key, ch) in enumerate(pairs)}
    out["chargers"] = {ch_key[ch]: i + 1 for i, ch in enumerate(order)}
    for field in CAR_FIELDS:
        if field in night:
            out[field] = {car_key[k]: v for k, v in night[field].items() if k in car_key}
    for field in CHARGER_FIELDS:
        if field in night:
            out[field] = {ch_key[k]: v for k, v in night[field].items() if k in ch_key}
    for e in events or []:
        if "car" in e:
            e["car"] = car_key[e["car"]]
        if "charger" in e:
            e["charger"] = ch_key[e["charger"]]
    return out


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
            continue
        merged.append(e)
    return merged


KW_PER_A = 0.69  # three phases at 230 V


def prices_paid(night: dict[str, Any]) -> dict[str, float]:
    """What the night's charging cost a kWh, and what the same kWh would have cost had each car charged at full speed
    from the moment it was plugged in (the price strip's "with" and "without" planning)."""
    hours = night["step"] / 3600
    kwh = paid = at_once = 0.0
    for key in night["cars"]:
        draw, price = night["draw"][key], night["price"]
        got = sum(a * KW_PER_A * hours for a in draw)
        paid += sum(a * KW_PER_A * hours * p for a, p in zip(draw, price, strict=False))
        rate = max(draw) * KW_PER_A * hours
        left, i = got, night["plugged"][key].index(1)
        while left > 1e-9 and i < len(price):
            take = min(rate, left)
            at_once += take * price[i]
            left -= take
            i += 1
        kwh += got
    return {"kwh": round(kwh, 1), "paid": round(paid / kwh, 2), "at_once": round(at_once / kwh, 2),
            "saved": round(at_once - paid)}  # fmt: skip


# Insight's week, worked out by the week plan itself (weekplan.py) for two example cars and an example winter week:
# without Insight each car is filled to 80 % every night it is home (``always``, the plan before Insight), with it
# the week plan puts the same driving on the cheapest nights, with a busy day and the reserve first.
EXAMPLE_START = datetime(2026, 1, 12, 16, tzinfo=timezone(timedelta(hours=1)))  # a Monday afternoon
EXAMPLE_NIGHTS = (1.0, 0.72, 1.12, 0.68, 1.08, 0.9, 0.62, 1.0)  # how dear each night is (from Monday evening)
EXAMPLE_CARS = (
    # (capacity kWh, km each weekday Monday first, away on weekdays, away on weekend days)
    (77.0, (60, 60, 60, 60, 80, 20, 220), (7, 16), {6: (10, 18)}),
    (58.0, (25, 25, 25, 25, 25, 60, 10), (8, 15), {5: (10, 14)}),
)
KWH_PER_KM = 0.18
RESERVE = 0.10  # the reserve at Insight's default step of how careful (insight_model.STYLES[DEFAULT_STYLE])


def _example_price(moment: datetime) -> float:
    """kr/kWh: dear in the evening and morning, cheap at night, some nights cheaper than others (an example)."""
    night = EXAMPLE_NIGHTS[min(7, ((moment - timedelta(hours=12)).date() - EXAMPLE_START.date()).days)]
    hour = moment.hour
    if 16 <= hour < 21:
        return 2.1
    if 21 <= hour < 24:
        return round(1.15 * night + 0.15, 2)
    if hour < 6:
        return round(0.75 * night, 2)
    return 1.7 if hour < 9 else 1.25


def insight_example() -> dict[str, Any]:
    """Each car's kWh each night of the week without and with Insight, the nights' price and what it all cost."""
    spec = importlib.util.spec_from_file_location("evp_weekplan", CODE / "weekplan.py")
    assert spec is not None and spec.loader is not None
    wp = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = wp  # its dataclasses look themselves up there
    spec.loader.exec_module(wp)
    moments = [EXAMPLE_START + timedelta(hours=i) for i in range(wp.HOURS)]
    hours = [wp.Hour(m, _example_price(m)) for m in moments]
    day_of = [(m.date() - EXAMPLE_START.date()).days for m in moments]
    night_of = [((m - timedelta(hours=12)).date() - EXAMPLE_START.date()).days for m in moments]
    cars, totals = [], {"without": [0.0, 0.0], "with": [0.0, 0.0]}
    for capacity, km, (leave, back), weekend in EXAMPLE_CARS:
        used = [k * KWH_PER_KM for k in km]

        def home(m: datetime, leave: int = leave, back: int = back, weekend: dict = weekend) -> bool:
            away = (leave, back) if m.weekday() < 5 else weekend.get(m.weekday())
            return not (away and away[0] <= m.hour < away[1])

        days = [(EXAMPLE_START + timedelta(days=n)).weekday() for n in range(8)]
        out: dict[str, Any] = {"km": list(km)}
        for name, always in (("without", True), ("with", False)):
            car = wp.WeekCar(
                vehicle_id="car", capacity=capacity, soc=0.45 * capacity, power=11.0, minimum=0.2 * capacity,
                preferred=[0.8 * capacity] * wp.HOURS, hard=[used[d] * 1.15 for d in days],
                typical=[used[d] for d in days], reserve=RESERVE * capacity, home=[home(m) for m in moments],
                fill=always,
            )  # fmt: skip
            week = wp.plan_week([car], hours, day_of, always=always)["car"]
            out[name] = [round(sum(week.charge[i] for i in range(wp.HOURS) if night_of[i] == n), 1) for n in range(7)]
            totals[name][0] += sum(week.charge)
            totals[name][1] += sum(c * h.price for c, h in zip(week.charge, hours, strict=True))
        cars.append(out)
    price = [min(h.price for h, n in zip(hours, night_of, strict=True) if n == night) for night in range(7)]
    total = {
        name: {"kwh": round(kwh, 1), "cost": round(cost, 1), "avg": round(cost / kwh, 2)}
        for name, (kwh, cost) in totals.items()
    }
    saved = total["without"]["cost"] - total["with"]["cost"]
    total["saved"] = round(saved)
    total["pct"] = round(saved / total["without"]["cost"] * 100)
    return {"cars": cars, "price": price, "total": total}


def grid_summary() -> dict[str, int]:
    """How Insight did in the calculator's households (the grid EV Planner's planning code worked out ahead,
    scripts/site/lab/grid): cheaper, about the same, or dearer per kWh for the same power, as the calculator tells each
    one (lab.js, saving()), and how many of the dearer ones have two chargers. The page's words about Insight say no
    more than this."""
    grid = LAB / "grid"
    keys = json.loads((grid / "index.json").read_text(encoding="utf-8"))["keys"]
    out = {"homes": len(keys), "cheaper": 0, "same": 0, "dearer": 0, "dearer_two_chargers": 0, "shorter": 0}
    for key in keys:
        result = json.loads((grid / f"{key}.json").read_text(encoding="utf-8"))
        without, with_ = result["week"]["without"], result["week"]["with"]
        per_kwh = result["saving"]["per_kwh"]
        kr = per_kwh * with_["kwh"]
        # A car leaves with less than it needs, more with Insight than without (half a kWh or more in the week).
        out["shorter"] += sum(with_["short_kwh"].values()) >= sum(without["short_kwh"].values()) + 0.5
        pct = per_kwh / without["avg_price"] * 100 if without["avg_price"] else 0.0
        if kr >= 1 and pct >= 0.5:
            out["cheaper"] += 1
        elif kr <= -1 and pct <= -0.5:
            out["dearer"] += 1
            out["dearer_two_chargers"] += result["setup"]["chargers"] == 2
        else:
            out["same"] += 1
    return out


def grid_rest(homes: dict[str, int]) -> tuple[str, str]:
    """The rest of the page's sentence on the calculator's homes (Danish, English), after "cheaper in N of M typical
    homes": about the same and dearer in how many, and "mostly in homes with two cars on a charger each" only while
    that is so. A count of none is left out."""
    same, dearer = homes["same"], homes["dearer"]
    shorter = homes.get("shorter", 0)
    # Honest about the cars too (30/12): where a car leaves with too little more often with Insight, the page says so.
    tail_da = (
        f". I {shorter} af hjemmene mangler en bil dog mere ved afgang end uden Insight: hjem med flere biler på én "
        "lader, der kører meget"
        if shorter
        else ""
    )
    tail_en = (
        f". In {shorter} of the homes a car leaves with more missing than without Insight: homes with several cars on one "
        "charger that drive a lot"
        if shorter
        else ""
    )
    if not dearer:
        if same:
            return f" og cirka det samme i {same}{tail_da}", f" and about the same in {same}{tail_en}"
        return tail_da, tail_en
    da, en = f", cirka det samme i {same} og dyrere i {dearer}", f", about the same in {same} and dearer in {dearer}"
    if homes["dearer_two_chargers"] > dearer / 2:
        da, en = (
            f"{da}, mest i hjem med to biler på hver sin lader",
            f"{en}, mostly in homes with two cars on a charger each",
        )
    return da + tail_da, en + tail_en


READY_BY = "06:00"  # the evening twin's ready-by time (sim/twins.py)


def page_data() -> dict[str, Any]:
    now = twin_nights()
    raw = now["evening"]
    n = 60 // raw["step"]  # a point a minute
    found = events(raw, n)
    money = prices_paid(raw)
    hero = anonymise(raw, found)
    fight_old, fight_new = old_night("back-and-forth"), anonymise(now["back-and-forth"])
    idle_old, idle_new = old_night("full-car-gives-room"), anonymise(now["full-car-gives-room"])
    sun_old, sun_new = old_night("day-target-above-limit"), anonymise(now["day-target-above-limit"])

    def window(night: dict[str, Any], key: str, minutes: int) -> list[float]:
        """The first ``minutes`` after the car was plugged in, every step."""
        car = next(k for k, c in night["cars"].items() if c["charger"] == key)
        first = night["plugged"][car].index(1)
        return night["set"][key][first : first + minutes * 60 // night["step"]]

    return {
        "insight": insight_example(),
        "hero": {
            "start": hero["start"],
            "minutes": n * hero["step"] // 60,
            "fuse": hero["fuse"],
            "ready": READY_BY,
            "chargers": hero["chargers"],
            "cars": hero["cars"],
            "price": every(hero["price"], n),
            "house": every(hero["house"], n),
            "parts": {k: every(v, n) for k, v in (hero.get("parts") or {}).items()},
            "set": {k: every(v, n) for k, v in hero["set"].items()},
            "draw": {k: every(v, n) for k, v in hero["draw"].items()},
            "soc": {k: every(v, n) for k, v in hero["soc"].items()},
            "plugged": {k: every(v, n) for k, v in hero["plugged"].items()},
            "events": found,
            "money": money,
        },
        "fight": {
            "old": {"version": fight_old["version"], "commands": sum(fight_old["commands"].values()),
                    "lane": window(fight_old, "c1", 40)},
            "new": {"commands": sum(fight_new["commands"].values()), "lane": window(fight_new, "c1", 40)},
        },
        "idle": {
            "old": {"version": idle_old["version"], "most": max(idle_old["draw"]["a"]),
                    "draw": every(idle_old["draw"]["a"], 4), "other": every(idle_old["draw"]["b"], 4)},
            "new": {"most": max(idle_new["draw"]["a"]), "draw": every(idle_new["draw"]["a"], 4),
                    "other": every(idle_new["draw"]["b"], 4)},
        },
        "sunday": {
            "old": {"version": sun_old["version"], "soc": every(sun_old["soc"]["a"], 4), "end": sun_old["soc_end"]["a"]},
            "new": {"soc": every(sun_new["soc"]["a"], 4), "end": sun_new["soc_end"]["a"]},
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
    if not tests:  # no pytest here: count the test functions instead
        files = sorted((ROOT / "tests").glob("test_*.py"))
        tests = [f"{p.name}::x" for p in files for _ in re.finditer(r"^(async )?def test_", p.read_text(), re.M)]
    frontend = sum(
        len(re.findall(r'^\s*test\("', p.read_text(encoding="utf-8"), re.M))
        for p in (ROOT / "tests_frontend").glob("*.test.mjs")
    )
    releases = len(re.findall(r"^## \[", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M))
    # (A known fault kept as an expected failure is not a night of its own.)
    sim_runs = sum(1 for t in sims if "::test_twin_starts" not in t)

    # The rules, each in a sentence of our own (the titles in PLANREGLER.md are for the developers).
    rows = [
        f'<li><span class="rn">{html.escape(n)}</span><p>{both(html.escape(da), html.escape(en))}</p></li>'
        for n, _title, _count in the_rules
        for da, en in [RULES.get(n, (_title, _title))]
    ]

    homes = grid_summary()
    values = {
        "grid_homes": str(homes["homes"]),
        "grid_cheaper": str(homes["cheaper"]),
        "grid_same": str(homes["same"]),
        "grid_dearer": str(homes["dearer"]),
        "grid_rest_da": grid_rest(homes)[0],
        "grid_rest_en": grid_rest(homes)[1],
        "version": manifest["version"],
        "built": built_on(),
        "ha_min": ".".join(json.loads((ROOT / "hacs.json").read_text())["homeassistant"].split(".")[:2]),
        "repo": REPO,
        "rules_count": str(len(the_rules)),
        "tests_n": number(len(tests) + frontend),
        "sim_runs": str(sim_runs),
        "releases": str(releases),
        "rules_html": "\n".join(rows),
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
