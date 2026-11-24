"""Every rule in handoff/PLANREGLER.md has its test, and the test is there (2.5.0b82).

A rule without a test, or a test that was renamed or removed, fails here: the rules cannot quietly lose their guard.
"""

from __future__ import annotations

from pathlib import Path
import re

ROOT = Path(__file__).parent.parent
RULES = ROOT / "handoff" / "PLANREGLER.md"
PY = re.compile(r"Test: `(tests/[\w/]+\.py)::(\w+)`")
JS = re.compile(r"Test: `(tests_frontend/[\w/.]+\.mjs)` \u2013 \"([^\"]+)\"")


def test_every_rule_has_a_test_and_every_test_is_there() -> None:
    text = RULES.read_text(encoding="utf-8")
    sections = re.split(r"^## ", text, flags=re.M)[1:]
    rules = [section for section in sections if section.startswith("Regel")]
    assert len(rules) >= 7
    for section in rules:
        title = section.splitlines()[0]
        assert PY.search(section) or JS.search(section), f"{title}: no test"
    for path, name in PY.findall(text):
        source = (ROOT / path).read_text(encoding="utf-8")
        assert re.search(rf"^(async )?def {name}\(", source, re.M), f"{path}::{name} is gone"
    for path, name in JS.findall(text):
        source = (ROOT / path).read_text(encoding="utf-8")
        assert f'test("{name}' in source, f"{path}: {name} is gone"
