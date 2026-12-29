"""Investigation probe (skipped unless PROBE_SHARED=1): two or three cars on ONE charger, a week through the real
integration, with and without Insight steering. The household moves the cable as a household would: it plugs in a
car that comes home to a free charger, moves the cable when EV Planner asks for another car (Insight's evening
question is answered "I'll plug it in", a plug-in reminder or "plug in X tonight" is followed), and otherwise leaves
the car that is plugged in. Prints cost per kWh, shortfalls, cable moves and the messages that asked.

    PROBE_SHARED=1 PROBE_CARS=2|3 PROBE_FUSE=25|16 PROBE_DRIVING=normal|much pytest tests/test_zz_probe_shared_charger.py -s
"""

from __future__ import annotations

from datetime import datetime, timedelta
import os
import re
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
import pytest

from custom_components.ev_household_planner.const import ACTION_SWAP_NIGHT
from custom_components.ev_household_planner.insight_model import STYLES

from .conftest import CARPORT, PRICE_ENTITY, carport_data, charger_sub, entry_with, move, settle, vehicle_sub

pytestmark = pytest.mark.skipif(not os.environ.get("PROBE_SHARED"), reason="investigation probe")

CARS = int(os.environ.get("PROBE_CARS", "2"))
FUSE = float(os.environ.get("PROBE_FUSE", "25"))
DRIVING = os.environ.get("PROBE_DRIVING", "normal")
SOC0 = float(os.environ.get("PROBE_SOC", "45"))
KM = {0: 45, 1: 45, 2: 45, 3: 45, 4: 60, 5: 25, 6: 35}
if DRIVING == "much":
    KM = {0: 80, 1: 80, 2: 80, 3: 80, 4: 80, 5: 200, 6: 30}
KWH_100 = 17.0
CAP = 60.0
IDS = ["car1", "car2", "car3"][:CARS]
NAMES = {vid: f"Bil {i + 1}" for i, vid in enumerate(IDS)}
LEAVE = {"car1": (7, 0), "car2": (7, 30), "car3": (8, 0)}
BACK = 16
STEP = timedelta(minutes=15)

# The lab's "winter-dk1" example prices (make_grid.prices): spot, grid tariff, fees, VAT, a quarter at a time.
TARIFF = [0.15] * 6 + [0.45] * 11 + [1.35] * 4 + [0.45] * 3
SPOT = [
    *(0.42, 0.38, 0.36, 0.35, 0.37, 0.45, 0.70, 0.95, 0.98, 0.85, 0.75, 0.70),
    *(0.68, 0.66, 0.70, 0.80, 0.95, 1.15, 1.20, 1.05, 0.85, 0.70, 0.58, 0.48),
]
DAYS = [1.0, 0.55, 1.25, 1.4, 0.8, 0.6, 0.45]


def _noise(index: int, seed: int) -> float:
    value = (index * 2654435761 + seed * 40503) % 1000003
    return value / 1000003 * 2 - 1


QUARTERS = [
    round((SPOT[q // 4] * DAYS[d] + 0.04 * _noise(d * 96 + q, 1) + TARIFF[q // 4] + 0.12) * 1.25, 4)
    for d in range(7)
    for q in range(96)
]


def price_at(local: datetime) -> float:
    base = local.weekday() * 96 + local.hour * 4
    return round(sum(QUARTERS[(base + i) % len(QUARTERS)] for i in range(4)) / 4, 4)


def publish(hass: HomeAssistant, now: datetime) -> None:
    local = dt_util.as_local(now)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)

    def rows(start: datetime, hours: int) -> list[dict[str, Any]]:
        return [
            {"hour": (start + timedelta(hours=h)).isoformat(), "price": price_at(start + timedelta(hours=h))}
            for h in range(hours)
        ]

    tomorrow = local.hour >= 13
    published = 48 if tomorrow else 24
    hass.states.async_set(
        PRICE_ENTITY,
        str(price_at(local)),
        {
            "raw_today": rows(midnight, 24),
            "raw_tomorrow": rows(midnight + timedelta(days=1), 24) if tomorrow else [],
            "forecast": rows(midnight + timedelta(hours=published), 24 * 7),
        },
    )


def home(vid: str, local: datetime) -> bool:
    h, m = LEAVE[vid]
    leave = local.replace(hour=h, minute=m, second=0, microsecond=0)
    back = local.replace(hour=BACK, minute=0, second=0, microsecond=0)
    return not (leave <= local < back)


def car_data(vid: str) -> dict[str, Any]:
    return {
        "battery_capacity": CAP,
        "charge_power": 11.0,
        "soc_entity": f"sensor.{vid}_battery",
        "connected_entity": f"binary_sensor.{vid}_cable",
        "charging_entity": f"binary_sensor.{vid}_charging",
        "home_entity": f"device_tracker.{vid}",
        "current_entity": f"input_number.{vid}_amps",
        "control": "car",
        "control_entity": f"switch.{vid}_charge",
        "charger": CARPORT,
        "imported_speed": 11 * 0.92 / CAP * 100,
    }


ASK = re.compile(r"(?:Plug in|plug|Remember to plug) (Bil \d)|(Bil \d) is at [\d.]+ % and not plugged in")


@pytest.mark.fights_allowed
@pytest.mark.parametrize("steer", [False, True])
async def test_probe(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, steer: bool) -> None:
    soc = dict.fromkeys(IDS, SOC0)
    switch_on = {f"switch.{vid}_charge": False for vid in IDS}
    amps = dict.fromkeys(IDS, 16.0)
    cable: dict[str, str | None] = {"c": IDS[0]}
    sent: list[tuple[datetime, dict[str, Any]]] = []

    def sensors() -> None:
        local = dt_util.as_local(dt_util.now())
        for vid in IDS:
            hass.states.async_set(f"sensor.{vid}_battery", str(round(soc[vid], 1)), {"unit_of_measurement": "%"})
            hass.states.async_set(f"binary_sensor.{vid}_cable", "on" if cable["c"] == vid else "off")
            hass.states.async_set(f"device_tracker.{vid}", "home" if home(vid, local) else "not_home")
            hass.states.async_set(f"switch.{vid}_charge", "on" if switch_on[f"switch.{vid}_charge"] else "off")

    async def record(call: ServiceCall) -> None:
        entity = call.data["entity_id"]
        vid = entity.split(".")[1].removesuffix("_amps")
        amps[vid] = float(call.data["value"])
        hass.states.async_set(entity, str(call.data["value"]), {"min": 0, "max": 16})

    async def switch(_household: Any, entity: str, on: bool, **_k: Any) -> str | None:
        if entity in switch_on:
            switch_on[entity] = on
            hass.states.async_set(entity, "on" if on else "off")
        return None

    async def phone(call: ServiceCall) -> None:
        sent.append((dt_util.now(), dict(call.data)))

    hass.services.async_register("input_number", "set_value", record)
    hass.services.async_register("notify", "mobile_app_phone", phone)
    for vid in IDS:
        hass.states.async_set(f"input_number.{vid}_amps", "16", {"min": 0, "max": 16})
        hass.states.async_set(f"binary_sensor.{vid}_charging", "off")
    publish(hass, now)
    sensors()
    options: dict[str, Any] = {"notify_services": ["notify.mobile_app_phone"]}
    if FUSE:
        options.update({"supply_limit": FUSE, "supply_phases": "3", "supply_reserve": 6, "supply_margin": 1})
    entry = entry_with(
        charger_sub(carport_data(power=11.0)),
        *(vehicle_sub(vid, NAMES[vid], car_data(vid)) for vid in IDS),
        options=options,
    )
    entry.add_to_hass(hass)
    patcher = patch("custom_components.ev_household_planner.household.Household._async_switch", switch)
    patcher.start()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    insight = household.insight
    today = dt_util.as_local(now).date()
    for vid in IDS:
        insight.data["days"][vid] = {
            (today - timedelta(days=ago)).isoformat(): {
                "km": None,
                "used": KM[(today - timedelta(days=ago)).weekday()] * KWH_100 / 100,
                "charged": 5.0,
                "temp": None,
                "out": None,
            }
            for ago in range(1, 41)
        }
        # Its trips from home: the hours it is home are learned (as after 40 days).
        for ago in range(1, 41):
            day = dt_util.as_local(now) - timedelta(days=ago)
            h, m = LEAVE[vid]
            out = day.replace(hour=h, minute=m, second=0, microsecond=0)
            back = day.replace(hour=BACK, minute=0, second=0, microsecond=0)
            for start, end, origin, place in (
                (out, out + timedelta(minutes=30), "home", "not_home"),
                (back - timedelta(minutes=30), back, "not_home", "home"),
            ):
                insight.data["trips"].append(
                    {
                        "vehicle": vid,
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                        "from": origin,
                        "to": place,
                        "km": KM[day.weekday()] / 2,
                    }
                )
        h, m = LEAVE[vid]
        await household.async_set_vehicle(
            vid,
            {
                "target_soc": 80,
                "ready_by": f"{h:02d}:{m:02d}",
                "use_ready_by": True,
                "reminder": True,
                "reminder_time": "18:00",
            },
        )
    await household.async_update_settings(
        {
            "insight": True,
            "insight_use": steer,
            "insight_notify": os.environ.get("PROBE_NOTIFY", "1") == "1",
            "phones": ["notify.mobile_app_phone"],
        }
    )
    insight._styles = (today, list(STYLES))
    await settle(hass, freezer)

    cost = dict.fromkeys(IDS, 0.0)
    kwh = dict.fromkeys(IDS, 0.0)
    short = dict.fromkeys(IDS, 0.0)
    leaves: dict[str, list[float]] = {vid: [] for vid in IDS}
    moves: list[str] = []
    asks: list[str] = []
    seen = 0
    moment = now
    end = now + timedelta(days=7)
    was_home = dict.fromkeys(IDS, True)
    while moment < end:
        local = dt_util.as_local(moment)
        price = price_at(local)
        arrived = []
        for vid in IDS:
            here = home(vid, local)
            if was_home[vid] and not here:
                leaves[vid].append(round(soc[vid], 1))
                if cable["c"] == vid:
                    cable["c"] = None
            if here and not was_home[vid]:
                used = KM[local.weekday()] * KWH_100 / 100 / CAP * 100
                if used > soc[vid]:
                    short[vid] += (used - soc[vid]) / 100 * CAP
                soc[vid] = max(0.0, soc[vid] - used)
                arrived.append(vid)
            was_home[vid] = here
        if cable["c"] is None and arrived:
            # The car that comes home to a free charger is plugged in; together, the emptier one (a household looks
            # at the batteries), or with PROBE_HABIT=1 always the first car.
            cable["c"] = arrived[0] if os.environ.get("PROBE_HABIT") else min(arrived, key=lambda vid: soc[vid])
        # What EV Planner asked since the last quarter: the household does it.
        for at, data in sent[seen:]:
            text = str(data.get("message"))
            actions = ((data.get("data") or {}).get("actions")) or []
            names = [a or b for a, b in ASK.findall(text)]
            swap = [a["action"] for a in actions if str(a.get("action", "")).startswith(ACTION_SWAP_NIGHT)]
            wanted = None
            if swap:
                wanted = swap[0].removeprefix(f"{ACTION_SWAP_NIGHT}_")
            elif names:
                wanted = next((vid for vid, name in NAMES.items() if name == names[0]), None)
            line = f"{dt_util.as_local(at):%a %H:%M} {text}" + (
                f" [{', '.join(a.get('title', '') for a in actions)}]" if actions else ""
            )
            if swap and os.environ.get("PROBE_IGNORE"):
                wanted = None  # the household does not answer the question
            if wanted is not None:
                asks.append(line)
                if wanted in IDS and home(wanted, local) and cable["c"] != wanted:
                    moves.append(f"{local:%a %H:%M} {NAMES.get(cable['c'] or '', '-')} -> {NAMES[wanted]}")
                    cable["c"] = wanted
                    if swap:
                        hass.bus.async_fire("mobile_app_notification_action", {"action": swap[0]})
        seen = len(sent)
        for vid in IDS:
            draw = amps[vid] if home(vid, local) and cable["c"] == vid and switch_on[f"switch.{vid}_charge"] else 0.0
            if draw < 6 or soc[vid] >= 100 - 0.05:
                draw = 0.0
            e = draw * 3 * 230 / 1000 * 0.25 * 0.92
            e = min(e, max(0.0, (100 - soc[vid]) / 100 * CAP))
            soc[vid] += e / CAP * 100
            kwh[vid] += e
            cost[vid] += e * price
            hass.states.async_set(f"binary_sensor.{vid}_charging", "on" if e > 0 else "off")
        if os.environ.get("PROBE_TRACE") and (local.hour, local.minute) in ((16, 15), (19, 45), (21, 15)):
            cars = (insight.week or {}).get("cars") or {}
            if (local.hour, local.minute) == (16, 15) and local.weekday() == 1:
                print("HOME", {NAMES[v]: insight.home_hours(v, moment) is not None for v in IDS})
            print(
                f"\n{local:%a %H:%M} cable={NAMES.get(cable['c'] or '', '-')} soc={ {NAMES[v]: round(soc[v]) for v in IDS} }"
            )
            for vid in IDS:
                car = cars.get(vid) or {}
                charges = [
                    (c.get("start", "")[5:16], c.get("end", "")[11:16], round(float(c.get("kwh") or 0), 1))
                    for c in car.get("charges") or []
                ][:4]
                print(f"   {NAMES[vid]} target={car.get('target')} charges={charges}")
        moment += STEP
        publish(hass, moment)
        sensors()
        await move(hass, freezer, moment)
    if os.environ.get("PROBE_EVENTS"):
        from collections import Counter

        print("\nEVENTS", household.notifier.services, Counter(str(i.get("kind")) for i in household.events.items))
        for item in household.events.items:
            if "notification" in str(item.get("kind")) or "insight" in str(item.get("kind")):
                print("  ", item)
    total = sum(cost.values())
    energy = sum(kwh.values())
    print(
        f"\nPROBE cars={CARS} fuse={FUSE} driving={DRIVING} steer={steer} ignore={bool(os.environ.get('PROBE_IGNORE'))} "
        f"notify={os.environ.get('PROBE_NOTIFY', '1')}: cost {total:.2f} kWh {energy:.1f} "
        f"avg {total / max(energy, 1e-9):.3f} sent {len(sent)} short {sum(short.values()):.1f} "
        f"{ {NAMES[k]: round(v, 1) for k, v in short.items()} } moves {len(moves)} asks {len(asks)}\n"
        f"  per car { {NAMES[k]: (round(kwh[k], 1), round(cost[k] / max(kwh[k], 1e-9), 3)) for k in kwh} }\n"
        f"  leaves { {NAMES[k]: v for k, v in leaves.items()} }\n  moves {moves}\n  asks:\n    " + "\n    ".join(asks)
    )
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    patcher.stop()
