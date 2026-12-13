"""Before and after for the system nights: python -m sim.system_report before.jsonl after.jsonl."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import sys

DIMS = ("supply", "cars", "insight", "current", "mode", "speed", "prices")


def parts(name: str) -> dict[str, str]:
    supply, cars, insight, current, rest = name.split("-", 4)
    mode, rest = rest.rsplit("-x", 1)
    speed, prices = rest.split("-", 1)
    return dict(zip(DIMS, (supply, cars, insight, current, mode, speed, prices), strict=True))


def load(path: str) -> dict[str, dict]:
    return {
        row["name"]: row for line in Path(path).read_text().splitlines() if line.strip() and (row := json.loads(line))
    }


def figures(rows: list[dict]) -> str:
    return (
        f"{len(rows):>4} | {sum(1 for r in rows if not r['ready']):>4} | {sum(1 for r in rows if r['interruptions']):>4}"
        f" | {sum(r['interruptions'] for r in rows):>5} | {sum(1 for r in rows if r['moved']):>4}"
        f" | {sum(r['cost'] for r in rows):>9.2f} | {sum(r['commands'] for r in rows):>5}"
        f" | {sum(1 for r in rows if r['over_limit']):>4} | {sum(r['over_fuse'] for r in rows):>5}"
        f" | {max((r['longest_over'] for r in rows), default=0):>4} | {sum(1 for r in rows if r['steered']):>5}"
    )


HEAD = "   n | late | intN | stops | movN |      cost |  cmds | ovrL | fuseM | lngM | steeN"


def main(before_path: str, after_path: str) -> None:
    before, after = load(before_path), load(after_path)
    print(f"nights: before {len(before)}, after {len(after)}")
    for dim in ("all", *DIMS):
        print(f"\n== by {dim}\n{'':>22} {'':>6} {HEAD}")
        groups: dict[str, dict[str, list[dict]]] = defaultdict(lambda: {"before": [], "after": []})
        for label, rows in (("before", before), ("after", after)):
            for name, row in rows.items():
                groups["all" if dim == "all" else parts(name)[dim]][label].append(row)
        for key in sorted(groups):
            for label in ("before", "after"):
                print(f"{key:>22} {label:>6} {figures(groups[key][label])}")
    print("\n== nights that differ")
    worse = []
    for name in sorted(before):
        if name not in after:
            continue
        a, b = before[name], after[name]
        keys = ("ready", "short", "interruptions", "moved", "cost", "commands", "over_limit", "over_fuse")
        if any(a[k] != b[k] for k in keys):
            line = (
                f"{name:>48}: stops {a['interruptions']}->{b['interruptions']}, moved {a['moved']}->{b['moved']},"
                f" ready {a['ready']}->{b['ready']} (short {a['short']}->{b['short']}),"
                f" cost {a['cost']:.2f}->{b['cost']:.2f}, cmds {a['commands']}->{b['commands']},"
                f" over limit {a['over_limit']}->{b['over_limit']}, over fuse {a['over_fuse']}->{b['over_fuse']} min"
            )
            print(line)
            if (
                b["interruptions"] > a["interruptions"]
                or (a["ready"] and not b["ready"])
                or b["short"] > a["short"] + 0.5
                or b["over_limit"] > a["over_limit"]
                or b["over_fuse"] > a["over_fuse"]
                or b["cost"] > a["cost"] * 1.05 + 1
            ):
                worse.append(line)
    print(f"\n== worse after ({len(worse)})")
    print("\n".join(worse) or "none")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
