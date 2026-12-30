"""Copy the released planning modules into ``py/evp/`` for the Lab, so the page runs exactly the released code.

    python scripts/site/lab/engine/bundle.py

They are copied byte for byte (``tests/test_site_lab.py`` checks that they still are); the package gets an empty
``__init__.py`` of its own, since the integration's imports Home Assistant. ``py/files.json`` (not "manifest.json": HACS finds the integration by its only manifest) lists every file
the browser loads into Pyodide (paths relative to ``engine/``), and the packages: the browser writes each package's
``__init__.py`` itself, since GitHub Pages (Jekyll) does not publish a file whose name begins with "_".
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil

ENGINE = Path(__file__).resolve().parent
ROOT = ENGINE.parents[3]
CODE = ROOT / "custom_components" / "ev_household_planner"
PACKAGE = ENGINE / "py" / "evp"
# The pure modules the Lab plans with (none of them imports Home Assistant).
MODULES = ("planner.py", "rules.py", "supply.py", "weekplan.py", "quarters.py", "share.py")
INIT = '"""Copies of EV Planner\'s planning modules for the Lab (made by bundle.py; do not edit)."""\n'
# Besides the modules: the adapter and its data.
OWN = ("lab.py", "lab_app.py", "data/prices.json", "data/app-template.json")


def manifest() -> dict[str, list[str]]:
    return {"files": [*OWN, *(f"py/evp/{name}" for name in MODULES)], "packages": ["py/evp"]}


def bundle() -> list[Path]:
    """Write the copies and the manifest; the paths written."""
    if PACKAGE.exists():
        shutil.rmtree(PACKAGE)
    PACKAGE.mkdir(parents=True)
    written = []
    init = PACKAGE / "__init__.py"
    init.write_text(INIT, encoding="utf-8")
    written.append(init)
    for name in MODULES:
        target = PACKAGE / name
        target.write_bytes((CODE / name).read_bytes())
        written.append(target)
    listing = ENGINE / "py" / "files.json"
    listing.write_text(json.dumps(manifest(), indent=2) + "\n", encoding="utf-8")
    written.append(listing)
    return written


if __name__ == "__main__":
    for path in bundle():
        print(path.relative_to(ROOT))
