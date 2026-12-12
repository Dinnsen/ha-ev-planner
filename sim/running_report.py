"""Before and after for the nights of running.py: python -m sim.running_report before.jsonl [after.jsonl]."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import sys


def load(path: str) -> dict[str, dict]:
    return {row["name"]: row for line in Path(path).read_text().splitlines() if (row := json.loads(line))}


def group(rows: dict[str, dict], key) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for name, row in rows.items():
        out[key(name)].append(row)
    return out


def line(rows: list[dict]) -> str:
    n = len(rows)
    late = sum(1 for r in rows if r["on_time"] is False)
    interrupted = sum(1 for r in rows if r["interruptions"])
    stops = sum(r["interruptions"] for r in rows)
    paused = sum(r["paused_minutes"] for r in rows)
    over = [r["over"] for r in rows if r["over"] is not None]
    cost = sum(r["cost"] for r in rows)
    commands = sum(r["commands"] for r in rows)
    moved = sum(1 for r in rows if any("moved" in v for v in r["violations"]))
    other = sum(1 for r in rows if any("moved" not in v for v in r["violations"]))
    mean_over = sum(over) / len(over) if over else 0.0
    return (
        f"{n:>3} | {interrupted:>3} | {stops:>4} | {paused:>5} | {late:>3} | {mean_over:>6.2f} | {cost:>8.2f} | "
        f"{commands:>4} | {moved:>3} | {other:>3}"
    )


HEAD = "  n | int | stop | pmin | late |  over% |     cost | cmds | mov | oth"


def main(paths: list[str]) -> None:
    sets = [(Path(p).stem, load(p)) for p in paths]
    for label, key in (
        ("all", lambda name: "all"),
        ("car", lambda name: name.split("-")[0]),
        ("mode", lambda name: name.split("-", 2)[2].rsplit("-x", 1)[0].split("-", 0)[0]),
        ("ratio", lambda name: name.split("-x")[1].split("-")[0]),
        ("prices", lambda name: name.split("-")[1]),
        ("report", lambda name: name.rsplit("-", 1)[1]),
    ):
        print(f"\n== by {label}")
        for title, rows in sets:
            print(f"-- {title}")
            print(f"{'':>24} {HEAD}")
            for group_key, items in sorted(group(rows, key).items()):
                print(f"{group_key:>24} {line(items)}")
    if len(sets) == 2:
        (a_title, a), (b_title, b) = sets
        print(f"\n== nights that differ ({a_title} -> {b_title})")
        for name in sorted(a):
            if name not in b:
                continue
            x, y = a[name], b[name]
            keys = ("interruptions", "paused_minutes", "on_time", "soc_at_deadline", "cost", "commands")
            if any(x[k] != y[k] for k in keys):
                print(
                    f"{name:>40}: stops {x['interruptions']}->{y['interruptions']}, "
                    f"paused {x['paused_minutes']}->{y['paused_minutes']} min, "
                    f"ready {x['soc_at_deadline']}->{y['soc_at_deadline']} %, "
                    f"cost {x['cost']:.2f}->{y['cost']:.2f}, cmds {x['commands']}->{y['commands']}"
                )
    for title, rows in sets:
        print(f"\n== worst nights, {title}")
        for name, row in sorted(rows.items(), key=lambda item: -item[1]["interruptions"])[:12]:
            print(f"{name:>40}: {row['interruptions']} stops, {row['paused_minutes']} min, "
                  f"ready {row['soc_at_deadline']} %, {'; '.join(row['changes_log'][:6])}")


if __name__ == "__main__":
    main(sys.argv[1:])
