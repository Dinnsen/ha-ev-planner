"""Records the analysis harness's runs of the frozen model (revision 16) as fixtures for tests/test_identify.py.

    python3 sim/identify_record.py /home/claude/evp-analysis

Each run is the model's whole input (every feed, every advance, and HA's own clock while it was down) with the
profile, and a digest of everything the model concluded and did (its log, its actions, its snapshot and self-test at
the end). tests/test_identify.py replays the input through custom_components/ev_household_planner/identify.py and
compares the digest: the port is the model, unchanged. The households' numbers (P16/P17) are written beside them.
Not run by the tests; run again only when the model changes (it does not: it is frozen, D14).
"""

from __future__ import annotations

import dataclasses
import gzip
import hashlib
import json
from pathlib import Path
import sys

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "identify"


def _plain(value):
    if isinstance(value, float) and value in (float("inf"), float("-inf")):
        return "inf" if value > 0 else "-inf"
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, set):
        return sorted((_plain(v) for v in value), key=str)
    return value


def digest(model) -> dict:
    """What the model concluded and did, as one hash per part (and the sizes, to read a mismatch by)."""
    parts = {
        "log": model.log,
        "actions": model.actions,
        "snapshot": model.snapshot(),
        "selftest": model.selftest(),
    }
    out = {}
    for key, value in parts.items():
        text = json.dumps(_plain(value), sort_keys=True, default=str)
        out[key] = hashlib.sha256(text.encode()).hexdigest()[:20]
    out["n_log"] = len(model.log)
    out["n_actions"] = len(model.actions)
    out["kinds"] = dict(sorted(_count(e["kind"] for e in model.log).items()))
    return out


def _count(items):
    out = {}
    for item in items:
        out[item] = out.get(item, 0) + 1
    return out


def profile_of(p) -> dict:
    return {
        "sites": {k: dataclasses.asdict(v) for k, v in p.sites.items()},
        "cars": {k: dataclasses.asdict(v) for k, v in p.cars.items()},
        "chargers": {k: dataclasses.asdict(v) for k, v in p.chargers.items()},
    }


def main(analysis: str) -> None:
    sys.path.insert(0, analysis)
    import model as M

    md5 = hashlib.md5(Path(analysis, "model.py").read_bytes()).hexdigest()
    assert md5 == "bc2319c1ae96b41e5372888162c8d68c", md5
    runs: list = []
    Base = M.Model

    class Recording(Base):
        def __init__(self, profile):
            object.__setattr__(self, "_rec", {"profile": profile_of(profile), "ops": []})
            object.__setattr__(self, "_inside", 1)
            super().__init__(profile)
            object.__setattr__(self, "_inside", 0)
            runs.append(self)

        def __setattr__(self, name, value):
            if name == "now" and not self._inside:
                self._rec["ops"].append(["now", _plain(value)])
            object.__setattr__(self, name, value)

        def _wrap(name):
            def call(self, *args, **kw):
                outer = not self._inside
                if outer and name in ("feed", "advance"):
                    self._rec["ops"].append([name, *[_plain(a) for a in args], _plain(kw)])
                object.__setattr__(self, "_inside", self._inside + 1)
                try:
                    return getattr(Base, name)(self, *args, **kw)
                finally:
                    object.__setattr__(self, "_inside", self._inside - 1)

            return call

        feed = _wrap("feed")
        advance = _wrap("advance")
        snapshot = _wrap("snapshot")
        next_due = _wrap("next_due")
        selftest = _wrap("selftest")

    M.Model = Recording
    OUT.mkdir(parents=True, exist_ok=True)
    which = set(sys.argv[2:])

    # The households (redteam5_owner): nominal timing, seed 0, every family.
    import redteam5_owner as R5

    numbers = json.loads(Path(analysis, "redteam5_summary.json").read_text())
    for sc in R5.SCEN:
        if which and sc["id"] not in which:
            continue
        runs.clear()
        r, viol, _speed = R5.run_one(sc, "nominal", 0)
        m = r.m
        nu = R5.nuisance5(r)
        fixture = {
            "id": sc["id"],
            "kind": "household",
            "model_md5": md5,
            "profile": m._rec["profile"],
            "ops": m._rec["ops"],
            "digest": digest(m),
            "run": {
                "p16_s": nu["p16_s"],
                "p16_beyond_s": nu["p16_beyond_s"],
                "questions": nu["questions"],
                "violations": sorted({v["p"] for v in viol}),
            },
            "r16": {"p16": numbers["p16"].get(sc["id"]), "p17": numbers["p17"].get(sc["id"])},
        }
        path = OUT / f"{sc['id']}.json.gz"
        path.write_bytes(gzip.compress(json.dumps(fixture, separators=(",", ":")).encode(), 9))
        print(sc["id"], len(m._rec["ops"]), path.stat().st_size, flush=True)

    # The red teams' households (13, 14, 15): every variation at nominal timing, seed 0 (their failures included: the
    # model is frozen, these are its answers; PLAN.md §10 has the tests for what it should do instead).
    for name in ("redteam13", "redteam14", "redteam15"):
        if which and name not in which:
            continue
        mod = __import__(name)
        out_rt = []
        for sc in mod.SCEN:
            runs.clear()
            r, _viol, _speed = mod.run_one(sc, "nominal", 0)
            m = r.m
            if profile_of(m.p) != m._rec["profile"]:
                continue  # (the setup changed during the run: a car added or removed; not replayable from the start)
            out_rt.append({"id": sc["id"], "profile": m._rec["profile"], "ops": m._rec["ops"], "digest": digest(m)})
        path = OUT / f"{name}.json.gz"
        path.write_bytes(
            gzip.compress(json.dumps({"model_md5": md5, "runs": out_rt}, separators=(",", ":")).encode(), 9)
        )
        print(name, len(out_rt), path.stat().st_size, flush=True)

    # The written scenarios (sim_model): each base scenario at nominal timing, and every variation.
    if which and "sim" not in which:
        return
    import sim_model as S

    out = []
    for sc in S.SC_ALL:
        ex = S.parse_expect(sc["id"])
        if "skip" in ex:
            continue
        prof = S.build(sc)
        by = sc["expected"]["by_s"]
        cases = [("base", S.signals(sc, 1.0, prof), 1.0)] + [(n, vs, k) for n, vs, k in S.variations(sc, prof)]
        for name, sigs, k in cases:
            runs.clear()
            m, snaps = S.run(sc, sigs, prof, S.end_time(sc, k, prof))
            exp = S.check_expect(sc, m, snaps, ex, by, scale=k)
            mn = S.check_mustnot(sc, m, snaps, ex, prof, scale=k, vname=name if name != "base" else "")
            out.append(
                {
                    "id": f"{sc['id']}/{name}",
                    "profile": m._rec["profile"],
                    "ops": m._rec["ops"],
                    "digest": digest(m),
                    "reached": all(ok for _, ok, _, _ in exp),
                    "mustnot": len(mn),
                }
            )
    path = OUT / "sim_model.json.gz"
    path.write_bytes(gzip.compress(json.dumps({"model_md5": md5, "runs": out}, separators=(",", ":")).encode(), 9))
    print("sim", len(out), path.stat().st_size)


if __name__ == "__main__":
    main(sys.argv[1])
