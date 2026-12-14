"""Before and after for the scenario nights: python -m sim.scenario_report before.jsonl after.jsonl"""

from __future__ import annotations

import json
import sys
from collections import defaultdict


def load(path: str) -> dict[str, dict]:
    return {row["name"]: row for row in map(json.loads, open(path, encoding="utf-8"))}


def main() -> None:
    before, after = load(sys.argv[1]), load(sys.argv[2])
    groups: dict[str, list[str]] = defaultdict(list)
    for name in after:
        parts = name.split("-")
        key = "-".join(parts[:4]) if parts[0] == "preheat" else "-".join(parts[:3])
        groups[key].append(name)
    keys = ("interruptions", "commands", "battery_heat", "grid_heat", "limits_sent", "cost", "over_fuse")
    print(f"{'group':>40} | n | ready b/a | " + " | ".join(f"{k} b->a" for k in keys))
    for key in sorted(groups):
        names = groups[key]
        b = [before.get(n, {}) for n in names]
        a = [after[n] for n in names]
        ready = f"{sum(1 for r in b if r.get('ready'))}/{sum(1 for r in a if r['ready'])}"
        cells = []
        for k in keys:
            sb = sum(r.get(k, 0) or 0 for r in b)
            sa = sum(r.get(k, 0) or 0 for r in a)
            cells.append(f"{sb:.2f}->{sa:.2f}" if isinstance(sa, float) else f"{sb}->{sa}")
        print(f"{key:>40} | {len(names)} | {ready} | " + " | ".join(cells))
    print("\n== each night")
    for name in sorted(after):
        b, a = before.get(name, {}), after[name]
        print(
            f"{name:>44}: stops {b.get('interruptions')}->{a['interruptions']}, cmds {b.get('commands')}->{a['commands']},"
            f" battery heat {b.get('battery_heat')}->{a['battery_heat']} kWh, grid heat {b.get('grid_heat')}->{a['grid_heat']},"
            f" at 07 {b.get('at_deadline')}->{a['at_deadline']}, end {b.get('final_soc')}->{a['final_soc']},"
            f" limits {b.get('limits_sent')}->{a['limits_sent']}, cost {b.get('cost')}->{a['cost']}"
        )


if __name__ == "__main__":
    main()
