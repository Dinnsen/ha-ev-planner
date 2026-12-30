"""The page "EV Planner" (docs/index.html, scripts/build_site.py).

The page tells ordinary people what EV Planner is, in order (the night, what it does, Insight, try it, how it works,
peace of mind, get started); every rule has its plain summary; the calculator is mounted where its own files expect
it; the build copies the calculator and the app's frontend exactly and the same way each time; Insight's week comes
from the week plan itself; and nothing on the page can tell a real household: no names of people, cars or chargers,
no e-mail addresses or phone numbers, no jargon in the visible text.
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import importlib.util
from pathlib import Path
import re

ROOT = Path(__file__).parent.parent
TEMPLATE = ROOT / "scripts" / "site" / "template.html"
PAGE = ROOT / "docs" / "index.html"
DOCS = ROOT / "docs"

# Real cars and chargers that tie the page to a household (the calculator's own model lists are for the visitor to
# pick from: docs/lab/cars.json and docs/lab/chargers.json).
MODEL_LISTS = {"lab/cars.json", "lab/chargers.json"}
# People: testers, users and the developer's family, as the sha256 of the lowercase first name, so this file names
# no one.
PEOPLE_HASHES = {
    "19ea4ac2e1a53b1267fe5a61a3b6b81f760ce4223a25b495a5e2b6183da68717",
    "493a13b75abb7a42041db8ff4b43b63516d44c1126cdca488eac1fb0d41225ec",
    "77646f5a4f3166637627abe998e7a1470fe72d8b430f067dafa86263f1f23f94",
    "9a23b43ceb032a56d19f09727f1165dc8a0beee65fbdfaf0a9eb1b0b441748cc",
    "9f06bd0787ff7c435edf9c0585c5d4386831d96de86c4056610944653ed53252",
    "d3408659d97200f630432997e58ca9a17c548e93e490f17fb26652460c7ba693",
    "df59c257785d70706a411e70e123aff2844d6d57eb19f3a071afc8e019f5f2d8",
}


def _site():
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _text(page: str) -> str:
    """What a reader can see: the page without its scripts and styles."""
    return re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)


def _words(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Za-zÆØÅæøåÉé]+", text)}


def _models(text: str) -> list[str]:
    """The real households' cars and chargers named in ``text`` (by their hashes, see build_site.MODEL_HASHES)."""
    site = _site()
    return sorted(set(site.named(text, site.MODEL_HASHES)))


def _sha(word: str) -> str:
    return hashlib.sha256(word.encode("utf-8")).hexdigest()


def test_every_rule_has_its_summary_on_the_page() -> None:
    site = _site()
    found = site.rules()
    assert len(found) >= 40
    missing = [number for number, _title, _tests in found if number not in site.RULES]
    assert not missing, f"rules without a summary in scripts/build_site.py: {missing}"
    assert PAGE.exists()


def test_the_story_is_in_order() -> None:
    page = TEMPLATE.read_text(encoding="utf-8")
    order = [page.find(f'id="{s}"') for s in ("hero", "benefits", "insight", "lab", "how", "trust", "install")]
    assert -1 not in order, order
    assert order == sorted(order)
    # The old anchors still lead somewhere: links to the page from before keep working (the details open for them).
    for anchor in ("flow", "guard", "rules", "tests", "sim", "twins", "change"):
        assert f'id="{anchor}"' in page, anchor
    assert "function openFor(" in page
    # Every part of the nav goes to a section on the page.
    nav = re.search(r'<nav [^>]*id="nav">(.*?)</nav>', page, re.S)
    assert nav is not None
    for target in re.findall(r'href="#([\w-]+)"', nav.group(1)):
        assert f'id="{target}"' in page, target
    assert "<footer>" in page


def test_the_calculator_is_mounted_and_the_page_works_without_it() -> None:
    page = TEMPLATE.read_text(encoding="utf-8")
    assert '<section id="lab"' in page
    assert '<div id="lab-root">' in page
    module = page[page.index('<script type="module">') :]
    # Loaded with import() inside try, so a missing calculator leaves its placeholder instead of breaking the page.
    assert 'import("./lab/engine/engine.js")' in module
    assert 'import("./lab/ui/lab.js")' in module
    assert 'createEngine({ base: "lab/" })' in module
    assert "mountLab(root, engine, { lang: lang(), theme:" in module
    assert "lab/ui/lab.css" in module
    assert "try {" in module and "catch (err)" in module
    assert 'id="labwait"' in page
    # No word of downloads, Python or a calculator that "could not be had" (the answers are ready beforehand).
    assert not re.search(r"Pyodide|jsdelivr|kunne ikke hentes|laboratori", page, re.I)


def test_both_languages_everywhere() -> None:
    page = TEMPLATE.read_text(encoding="utf-8")
    assert page.count('class="da"') == page.count('class="en"')
    assert 'id="data"' in page  # build_site.py fills it in


def test_plain_words() -> None:
    """No jargon where Mr and Mrs Denmark read; the details behind "Se detaljerne" and "?" may say a bit more."""
    page = _text(PAGE.read_text(encoding="utf-8"))
    text = re.sub(r"<[^>]+>", " ", page)
    for word in ("facit", "golden", "OCPP", "kombination", "frossen", "tvilling", "twin", "Pyodide", "JavaScript",
                 "Python", "linjer", "lines of"):  # fmt: skip
        assert word.lower() not in text.lower(), word
    outside = re.sub(r'<details class="more".*?</details>', "", page, flags=re.S)
    outside = re.sub(r'<div class="qa"[^>]*>.*?</div>', "", outside, flags=re.S)
    assert "simulator" not in re.sub(r"<[^>]+>", " ", outside).lower()


def test_no_email_or_phone_number_and_nothing_from_outside() -> None:
    for path in (TEMPLATE, PAGE):
        text = _text(path.read_text(encoding="utf-8"))
        assert not re.findall(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text), path
        assert not re.findall(r"\+\d{2}[\d ]{6,}|\b\d{2}(?: ?\d{2}){3}\b", text), path
        assert "mailto:" not in text and "tel:" not in text
    page = TEMPLATE.read_text(encoding="utf-8")
    # No fonts, styles or scripts from other sites: the page works offline from docs/.
    assert not re.findall(r'<(?:link|script|img)\b[^>]*(?:href|src)="(?:https?:)?//', page)
    assert "@import" not in page and "fonts.googleapis" not in page


def _built() -> dict[str, str]:
    """Every text file build_site.py writes into docs/: the page, the calculator and the app's frontend."""
    out = {"index.html": PAGE.read_text(encoding="utf-8")}
    for sub in ("lab", "app"):
        for p in (DOCS / sub).rglob("*"):
            if p.is_file() and p.suffix in {".html", ".js", ".mjs", ".css", ".json", ".py"}:
                out[p.relative_to(DOCS).as_posix()] = p.read_text(encoding="utf-8")
    return out


def _without_repo(text: str) -> str:
    """The repository's own address (and the Marketplace link to it) is the one place the owner's name may be."""
    text = re.sub(r"Dinnsen/ha-ev-planner|owner=Dinnsen|buymeacoffee\.com/dinnsen", "", text)
    return text


def test_no_household_can_be_told_from_the_page() -> None:
    """The page, its embedded data and its file names: no real car, charger, person or night (feedback, item 1)."""
    page = PAGE.read_text(encoding="utf-8")
    assert not _models(page), _models(page)
    assert "dinnsen" not in _without_repo(page).lower()
    assert not {_sha(w) for w in _words(page)} & PEOPLE_HASHES
    # The night's data: neutral keys, no names, no dates of the real nights.
    data = re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)
    assert data is not None
    assert not re.search(r"garage|gavl|lader\b|\"name\"|2026-12-2\d", data.group(1), re.I)
    assert not _site().named(data.group(1))
    # The data files the page is built from carry no names either.
    for p in (ROOT / "scripts" / "site" / "data").glob("*"):
        assert not re.search(r"garage|gavl", p.name + p.read_text(encoding="utf-8"), re.I), p
        assert not _site().named(p.name + " " + p.read_text(encoding="utf-8")), p


def test_no_person_is_named_anywhere_in_the_built_files() -> None:
    for name, text in _built().items():
        assert "dinnsen" not in _without_repo(text).lower(), name
        assert not {_sha(w) for w in _words(text)} & PEOPLE_HASHES, name


def test_no_preset_or_default_is_a_real_households_car() -> None:
    """The calculator lists real models for the visitor to pick from; nothing else in it (presets, defaults, the
    app's state) names one as a household's own. The product's own code (app/) is not the page's."""
    found = {
        name: _models(text)
        for name, text in _built().items()
        if name.startswith("lab/") and name not in MODEL_LISTS
        and _models(text)
    }  # fmt: skip
    assert not found, found


def test_the_page_is_built() -> None:
    page = PAGE.read_text(encoding="utf-8")
    assert not re.findall(r"\{\{\w+\}\}", page)
    assert 'id="lab-root"' in page


def test_anonymise_leaves_no_name_or_date() -> None:
    site = _site()
    night = {
        "start": "2026-12-26T17:00:00+01:00", "step": 30, "fuse": 25.0, "log": ["26/12 18:16:30 Garagelader: 16 -> 0 A"],
        "chargers": {"garage": "Garagelader", "gavl": "Gavllader"},
        "cars": {"bil-x": {"name": "Bil X", "charger": "garage"}, "bil-y": {"name": "Bil Y", "charger": "gavl"}},
        "draw": {"bil-x": [0, 1], "bil-y": [1, 0]}, "set": {"garage": [0, 16], "gavl": [16, 0]},
        "soc": {"bil-x": [30, 31], "bil-y": [50, 51]}, "plugged": {"bil-x": [1, 1], "bil-y": [1, 1]},
    }  # fmt: skip
    events = [{"i": 0, "kind": "plug", "car": "bil-y"}, {"i": 1, "kind": "amps", "charger": "gavl"}]
    out = site.anonymise(night, events)
    text = repr(out) + repr(events)
    assert not re.search(r"bil-x|bil-y|bil x|bil y|garage|gavl|2026-12", text, re.I), text
    assert out["start"] == site.NEUTRAL_DAY + "T17:00:00+01:00"
    assert out["cars"] == {"a": {"n": 1, "charger": "c1"}, "b": {"n": 2, "charger": "c2"}}
    assert out["draw"] == {"a": [0, 1], "b": [1, 0]} and out["set"] == {"c1": [0, 16], "c2": [16, 0]}
    assert events == [{"i": 0, "kind": "plug", "car": "b"}, {"i": 1, "kind": "amps", "charger": "c2"}]
    assert "log" not in out


def test_comments_name_no_one_but_the_code_is_the_same() -> None:
    site = _site()
    hashes = frozenset({site._sha("testperson"), site._sha("anden")})
    code = 'const a = "Testperson"; // as Testperson saw it\n/* Anden #62:\n   Testperson\'s idea */\nlet b = 1;'
    out = site.unnamed(code, hashes)
    assert out.splitlines()[0] == 'const a = "Testperson"; // as a tester saw it'
    assert "Anden" not in out and "Testperson's" not in out and "a tester's idea" in out
    assert out.splitlines()[-1] == "let b = 1;"


def test_insights_week_comes_from_the_week_plan() -> None:
    """The Insight section's two weeks: the same power both ways, fewer nights and less money with Insight."""
    example = _site().insight_example()
    total = example["total"]
    assert abs(total["without"]["kwh"] - total["with"]["kwh"]) < 0.5
    assert total["with"]["cost"] < total["without"]["cost"]
    assert total["saved"] == round(total["without"]["cost"] - total["with"]["cost"])
    for car in example["cars"]:
        assert all(v > 0 for v in car["without"][1:6])  # every night it is home, without Insight
        assert sum(v > 0 for v in car["with"]) < sum(v > 0 for v in car["without"])
    assert len(example["price"]) == 7


def test_copy_assets_is_exact_and_repeatable(tmp_path: Path) -> None:
    site = _site()
    first = {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in site.copy_assets(tmp_path)}
    (tmp_path / "app" / "stale.js").write_text("left over")
    second = {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in site.copy_assets(tmp_path)}
    assert first == second
    assert not (tmp_path / "app" / "stale.js").exists()
    # The app's frontend, where the calculator's phone (lab/ui/app.js) loads it from.
    for name in sorted(p.name for p in site.FRONTEND.glob("*.js")):
        assert f"app/frontend/{name}" in first
    assert {k.split("/")[1] for k in first if k.startswith("app/")} == {"frontend"}
    # The calculator, file for file, when it is there: not its build scripts or the development page.
    if site.LAB.is_dir():
        lab = sorted(p.relative_to(site.LAB).as_posix() for p, _rel in site._tree(site.LAB, site.LAB_SOURCE_ONLY))
        assert lab == sorted(k.removeprefix("lab/") for k in first if k.startswith("lab/"))
        assert "lab/ui/lab.js" in first and "lab/engine/engine.js" in first
        assert not [k for k in first if "mock" in k or k.endswith(("dev.html", "bundle.py", "make_grid.py"))]
        # The answers are planned ahead: no Python on the page (nor the planning code's comments).
        assert not [k for k in first if k.endswith(".py") or k.startswith(("lab/engine/py/", "lab/engine/data/"))]
        assert "lab/grid/index.json" in first and "lab/grid/shared.json" in first
    # GitHub Pages (Jekyll) leaves out files whose names begin with "_" or ".": none is needed.
    assert not [k for k in first if any(part.startswith(("_", ".")) for part in k.split("/"))]
    assert not [k for k in first if "__pycache__" in k or k.endswith(".pyc")]


def test_the_date_is_the_commits(monkeypatch) -> None:
    site = _site()
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    assert site.built_on() == "2026-01-01"
    assert datetime.fromisoformat(site.NEUTRAL_DAY + "T00:00:00").weekday() == 0  # a Monday, like the twin's night


def test_what_the_page_says_about_insight_is_what_the_calculator_shows() -> None:
    """Insight does not save in every home: the page says how many of the calculator's homes it is cheaper, about the
    same and dearer in, counted from the grid itself, and "mostly in homes with two chargers" only while that is so."""
    homes = _site().grid_summary()
    assert homes["cheaper"] + homes["same"] + homes["dearer"] == homes["homes"] > 100
    page = PAGE.read_text(encoding="utf-8")
    rest_da, rest_en = _site().grid_rest(homes)
    assert (
        f"I beregneren herunder er Insight billigere i {homes['cheaper']} af {homes['homes']} typiske hjem{rest_da}."
        in page
    )
    assert f"Insight is cheaper in {homes['cheaper']} of {homes['homes']} typical homes{rest_en}." in page
    # "Mostly in homes with two chargers" only while that is so, and no count of dearer homes when there are none.
    mostly = homes["dearer"] > 0 and homes["dearer_two_chargers"] > homes["dearer"] / 2
    assert ("mest i hjem med to biler" in rest_da) == mostly
    assert ("dyrere i" in rest_da) == (homes["dearer"] > 0)
    # Honest about the cars too: where a car leaves with too little more often with Insight, the page says how often.
    assert (f"I {homes['shorter']} af hjemmene mangler en bil dog mere ved afgang" in rest_da) == (homes["shorter"] > 0)
    text = re.sub(r"<[^>]+>", " ", _text(page)).lower()
    for claim in ("sparer altid", "altid billigere", "always saves", "always cheaper", "lader jer ikke stå uden strøm"):
        assert claim not in text, claim
