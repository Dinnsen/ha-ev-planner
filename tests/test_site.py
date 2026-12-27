"""The page "Sådan virker EV Planner" (docs/index.html, scripts/build_site.py) has a summary for every rule."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).parent.parent


def _site():
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_rule_has_its_summary_on_the_page() -> None:
    site = _site()
    found = site.rules()
    assert len(found) >= 40
    missing = [number for number, _title, _tests in found if number not in site.RULES]
    assert not missing, f"rules without a summary in scripts/build_site.py: {missing}"
    assert (ROOT / "docs" / "index.html").exists()
