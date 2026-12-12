"""Before and after for the low-price nights: python -m sim.lowprice_report before.jsonl after.jsonl."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import sys

DIMS = ("low", "insight", "cars", "soc", "mode", "prices")


def parts(name: str) -> dict[str, str]:
    low, insight, cars, soc, rest = name.split("-", 4)
    mode, prices = rest.rsplit("-", 1)
    return dict(zip(DIMS, (low, insight, cars, soc, mode, prices), strict=True))


def load(path: str) -> dict[str, dict]:
    return {row["name"]: row for line in Path(path).read_text().splitlines() if line.strip() and (row := json.loads(line))}


HEAD = "   n | late | stops | movN |      cost |      kWh | kr/kWh |  cmds | lowM | wrongM | steerLowM | lowKWh"


def figures(rows: list[dict]) -> str:
    cost = sum(r["cost"] for r in rows)
    energy = sum(r["energy"] for r in rows)
    return (
        f"{len(rows):>4} | {sum(1 for r in rows if not r['ready']):>4} | {sum(r['interruptions'] for r in rows):>5}"
        f" | {sum(1 for r in rows if r['moved']):>4} | {cost:>9.2f} | {energy:>8.1f} | {cost / energy if energy else 0:>6.3f}"
        f" | {sum(r['commands'] for r in rows):>5} | {sum(r['low'] for r in rows):>4} | {sum(r['low_wrong'] for r in rows):>6}"
        f" | {sum(r['low_steered'] for r in rows):>9} | {sum(r['low_kwh'] for r in rows):>6.1f}"
    )


def main(before_path: str, after_path: str) -> None:
    before, after = load(before_path), load(after_path)
    print(f"nights: before {len(before)}, after {len(after)}")
    for dim in ("all", *DIMS):
        print(f"\n== by {dim}\n{'':>10} {'':>6} {HEAD}")
        groups: dict[str, dict[str, list[dict]]] = defaultdict(lambda: {"before": [], "after": []})
        for label, rows in (("before", before), ("after", after)):
            for name, row in rows.items():
                groups["all" if dim == "all" else parts(name)[dim]][label].append(row)
        for key in sorted(groups):
            for label in ("before", "after"):
                print(f"{key:>10} {label:>6} {figures(groups[key][label])}")
    # What may differ: low price in bands (the owner's steps) and anything steered by the week plan.
    print("\n== nights that differ")
    unexpected, worse = [], []
    for name in sorted(before):
        if name not in after:
            continue
        a, b = before[name], after[name]
        keys = ("ready", "short", "interruptions", "moved", "cost", "commands", "low", "low_wrong", "low_steered")
        if any(a[k] != b[k] for k in keys):
            p = parts(name)
            line = (
                f"{name:>40}: ready {a['ready']}->{b['ready']} (short {a['short']}->{b['short']}),"
                f" stops {a['interruptions']}->{b['interruptions']}, moved {a['moved']}->{b['moved']},"
                f" cost {a['cost']:.2f}->{b['cost']:.2f}, kWh {a['energy']:.1f}->{b['energy']:.1f},"
                f" low {a['low']}->{b['low']} (wrong {a['low_wrong']}->{b['low_wrong']},"
                f" steered {a['low_steered']}->{b['low_steered']})"
            )
            print(line)
            if p["low"] in ("none",) or (p["low"] in ("one", "high") and p["insight"] != "steer"):
                unexpected.append(line)
            if (a["ready"] and not b["ready"]) or b["short"] > a["short"] + 0.5 or b["interruptions"] > a["interruptions"]:
                worse.append(line)
    print(f"\n== differ where nothing should change ({len(unexpected)})")
    print("\n".join(unexpected) or "none")
    print(f"\n== worse after: not ready, shorter or more stops ({len(worse)})")
    print("\n".join(worse) or "none")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
