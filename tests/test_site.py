"""The page "Sådan virker EV Planner" (docs/index.html, scripts/build_site.py).

Every rule has its summary on the page; the page has its story in order (the night, the lab, inside, trust, releases,
install); the lab is mounted where the lab's own files expect it; the build copies the lab and the app's frontend
exactly and the same way each time; and the page shows no e-mail addresses or phone numbers.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import re

ROOT = Path(__file__).parent.parent
TEMPLATE = ROOT / "scripts" / "site" / "template.html"
PAGE = ROOT / "docs" / "index.html"


def _site():
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _text(page: str) -> str:
    """What a reader can see: the page without its scripts and styles."""
    return re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)


def test_every_rule_has_its_summary_on_the_page() -> None:
    site = _site()
    found = site.rules()
    assert len(found) >= 40
    missing = [number for number, _title, _tests in found if number not in site.RULES]
    assert not missing, f"rules without a summary in scripts/build_site.py: {missing}"
    assert PAGE.exists()


def test_the_story_is_in_order() -> None:
    page = TEMPLATE.read_text(encoding="utf-8")
    order = [page.find(f'id="{section}"') for section in ("hero", "lab", "inside", "trust", "change", "install")]
    assert -1 not in order, order
    assert order == sorted(order)
    # The old anchors still lead somewhere: links to the page from before keep working.
    for anchor in ("flow", "guard", "rules", "tests", "sim", "twins", "change"):
        assert f'id="{anchor}"' in page, anchor
    # Every part of the nav goes to a section on the page.
    nav = re.search(r'<nav [^>]*id="nav">(.*?)</nav>', page, re.S)
    assert nav is not None
    for target in re.findall(r'href="#([\w-]+)"', nav.group(1)):
        assert f'id="{target}"' in page, target
    assert "<footer>" in page


def test_the_lab_is_mounted_and_the_page_works_without_it() -> None:
    page = TEMPLATE.read_text(encoding="utf-8")
    assert '<section id="lab"' in page
    assert '<div id="lab-root">' in page
    module = page[page.index('<script type="module">') :]
    # Loaded with import() inside try, so a missing lab leaves a placeholder instead of breaking the page.
    assert 'import("./lab/engine/engine.js")' in module
    assert 'import("./lab/ui/lab.js")' in module
    # The presets at once, the live engine in the background (createEngine with wait: false).
    assert 'createEngine({ base: "lab/", wait: false' in module
    assert "mountLab(root, engine" in module
    assert "lab/ui/lab.css" in module
    assert "try {" in module and "catch (err)" in module
    assert 'id="labwait"' in page


def test_both_languages_everywhere() -> None:
    page = TEMPLATE.read_text(encoding="utf-8")
    assert page.count('class="da"') == page.count('class="en"')
    # The data the page draws from keeps its shape (build_site.py fills these in).
    for script in ('id="data"', 'id="rulesdata"', 'id="simdata"'):
        assert script in page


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


def test_the_page_is_built() -> None:
    page = PAGE.read_text(encoding="utf-8")
    assert not re.findall(r"\{\{\w+\}\}", page)
    assert 'id="lab-root"' in page


def test_copy_assets_is_exact_and_repeatable(tmp_path: Path) -> None:
    site = _site()
    first = {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in site.copy_assets(tmp_path)}
    (tmp_path / "app" / "stale.js").write_text("left over")
    second = {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in site.copy_assets(tmp_path)}
    assert first == second
    assert not (tmp_path / "app" / "stale.js").exists()
    # The app's frontend, where the lab's phone (lab/ui/app.js) loads it from.
    for name in sorted(p.name for p in site.FRONTEND.glob("*.js")):
        assert f"app/frontend/{name}" in first
    assert {k.split("/")[1] for k in first if k.startswith("app/")} == {"frontend"}
    app_js = (site.LAB / "ui" / "app.js").read_text(encoding="utf-8")
    assert '"../../app/frontend/"' in app_js
    # The lab, file for file, when it is there: not its build scripts or the development page with test numbers.
    if site.LAB.is_dir():
        lab = sorted(p.relative_to(site.LAB).as_posix() for p, _rel in site._tree(site.LAB, site.LAB_SOURCE_ONLY))
        assert lab == sorted(k.removeprefix("lab/") for k in first if k.startswith("lab/"))
        assert "lab/ui/lab.js" in first and "lab/engine/engine.js" in first
        assert not [k for k in first if "mock" in k or k.endswith(("dev.html", "bundle.py", "make_presets.py"))]
    # GitHub Pages (Jekyll) leaves out files whose names begin with "_" or ".": none is needed.
    assert not [k for k in first if any(part.startswith(("_", ".")) for part in k.split("/"))]
    assert not [k for k in first if "__pycache__" in k or k.endswith(".pyc")]


def test_the_date_is_the_commits(monkeypatch) -> None:
    site = _site()
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    assert site.built_on() == "2026-01-01"
