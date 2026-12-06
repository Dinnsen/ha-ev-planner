"""GitHub #49: a one-phase plug-in hybrid behind a 25 A fuse with the guard on, a meter on each phase."""

from __future__ import annotations

from datetime import date, datetime

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from . import sim49
from .sim49 import SupplyCar, SupplyNight, run_supply_night


def quiet(local: datetime) -> tuple[float, float, float]:
    # Fridge and freezer cycling, standby: well under the fuse on every phase.
    fridge = 1.2 if local.minute % 20 < 8 else 0.0
    return (2.5 + fridge, 2.0, 1.8)


def water_heater_on(phase: int):
    def house(local: datetime) -> tuple[float, float, float]:
        base = list(quiet(local))
        if local.hour in (2, 3) or (local.hour == 4 and local.minute < 30):
            base[phase] += 9.0  # a water heater or a dryer in the night
        return (base[0], base[1], base[2])
    return house


def car(**kw) -> SupplyCar:
    return SupplyCar("a", 9, 100, capacity=6.8, max_amps=16, phases=1, phase=0, settings={"continuous": True, "join_period": True, "phases": 1}, **kw)


NIGHTS = [
    SupplyNight("49-quiet-house", date(2026, 11, 30), [car()], fuse=25, limit=25, house=lambda l: 0, house3=quiet,
                equalizer=False, guard=True, plug_in="19:45", ready_by="06:00", step=30),
    SupplyNight("49-night-load-same-phase", date(2026, 11, 30), [car()], fuse=25, limit=25, house=lambda l: 0,
                house3=water_heater_on(0), equalizer=False, guard=True, plug_in="19:45", ready_by="06:00", step=30),
    SupplyNight("49-night-load-other-phase", date(2026, 11, 30), [car()], fuse=25, limit=25, house=lambda l: 0,
                house3=water_heater_on(1), equalizer=False, guard=True, plug_in="19:45", ready_by="06:00", step=30),
]


@pytest.mark.parametrize("night", NIGHTS, ids=[n.name for n in NIGHTS])
async def test_49(hass: HomeAssistant, freezer: FrozenDateTimeFactory, night: SupplyNight) -> None:
    run = await run_supply_night(hass, freezer, night)
    last = sim49.LAST
    out = [f"#49 {night.name}: soc {run.soc_at_deadline} stops {run.stops} guard {run.guard_events} over {run.over_fuse} min"
           f" (worst {run.peak_over} A) starts {last['starts']}"]
    out += [f"  {line}" for line in last["flips"][:14]]
    out += [f"  ev {e[:200]}" for e in last["events"] if "'guard" in e or "start_waits" in e][:8]
    raise AssertionError(" | ".join(out))
