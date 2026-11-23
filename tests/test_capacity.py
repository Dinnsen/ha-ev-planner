"""The battery's size learned from charges: the estimate, and the finding that suggests it."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from typing import Any

from custom_components.ev_household_planner.checks import check_capacity
from custom_components.ev_household_planner.learning import capacity_estimate

NOW = datetime(2026, 11, 23, 20, 0)


def charge(start: float, end: float, kwh: float, source: str = "meter", **extra: Any) -> dict[str, Any]:
    return {"start_soc": start, "end_soc": end, "energy": kwh, "source": source, **extra}


def test_exact_charges_give_the_battery() -> None:
    # 72 kWh: 50 % is 36 kWh into the battery, 40 kWh from the charger at 90 %.
    history = [charge(20, 70, 40.0) for _ in range(5)]
    assert capacity_estimate(history) == (72.0, 5)


def test_noise_is_taken_out_by_the_median() -> None:
    history = [
        charge(20, 70, 40.0),
        charge(30, 80, 41.0),
        charge(10, 60, 39.0),
        charge(20, 70, 60.0),
        charge(20, 70, 40.5),
    ]
    kwh, count = capacity_estimate(history) or (0.0, 0)
    assert count == 5 and 71.0 <= kwh <= 73.5


def test_only_the_newest_five_and_only_charges_that_count() -> None:
    newest = [charge(20, 70, 40.0) for _ in range(5)]
    older = [charge(20, 70, 30.0) for _ in range(5)]
    assert capacity_estimate(newest + older) == (72.0, 5)
    ignored = [
        charge(50, 60, 9.0),  # less than 20 % rise
        charge(20, 70, 40.0, source="time"),  # energy from the time at an assumed power
        charge(20, 70, 40.0, source="soc"),  # energy from the level itself
        charge(20, 70, 40.0, elsewhere=True),  # charged away
        charge(20, 70, 0.0),  # nothing counted
        {"start_soc": None, "end_soc": 70, "energy": 40, "source": "meter"},
        "not a charge",
    ]
    assert capacity_estimate(ignored) is None  # type: ignore[arg-type]


def car(learned: tuple[float, int] | None, capacity: float = 80.0, from_car: float | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        vehicle_id="tesla", name="Tesla", capacity=capacity, capacity_from_car=from_car, capacity_learned=learned
    )


def test_the_finding_suggests_and_never_sets() -> None:
    found = check_capacity(SimpleNamespace(), car((72.0, 5)), NOW)  # type: ignore[arg-type]
    assert found[0]["key"] == "capacity"
    assert found[0]["vars"]["kwh"] == 72 and found[0]["vars"]["have"] == 80 and found[0]["vars"]["n"] == 5
    assert found[0]["fix"] == {"kind": "vehicle", "changes": {"capacity": 72.0}}
    # 72 against 77 is 6.5 % off: close enough. Too few charges, close enough, or the car says its own size: nothing.
    assert check_capacity(SimpleNamespace(), car((72.0, 5), capacity=77.0), NOW) == []  # type: ignore[arg-type]
    assert check_capacity(SimpleNamespace(), car((72.0, 2)), NOW) == []  # type: ignore[arg-type]
    assert check_capacity(SimpleNamespace(), car((74.0, 5)), NOW) == []  # type: ignore[arg-type]
    assert check_capacity(SimpleNamespace(), car((72.0, 5), from_car=75.0), NOW) == []  # type: ignore[arg-type]
    assert check_capacity(SimpleNamespace(), car(None), NOW) == []  # type: ignore[arg-type]


def test_a_hidden_finding_comes_back_only_when_the_estimate_moves_more_than_five_percent() -> None:
    from custom_components.ev_household_planner.checks import fingerprint

    a = check_capacity(SimpleNamespace(), car((72.0, 5)), NOW)[0]  # type: ignore[arg-type]
    b = check_capacity(SimpleNamespace(), car((72.4, 5)), NOW)[0]  # type: ignore[arg-type]
    c = check_capacity(SimpleNamespace(), car((66.0, 5)), NOW)[0]  # type: ignore[arg-type]
    assert fingerprint(a) == fingerprint(b)
    assert fingerprint(a) != fingerprint(c)


def test_the_cars_capacity_takes_the_chosen_one() -> None:
    from custom_components.ev_household_planner.vehicle import Vehicle

    vehicle = Vehicle("tesla", "Tesla", {"battery_capacity": 77.0}, {"capacity": 72.0})
    assert vehicle.capacity == 72.0
    vehicle.settings["capacity"] = None
    assert vehicle.capacity == 77.0
    vehicle.capacity_from_car = 75.0
    assert vehicle.capacity == 75.0
    vehicle.history = [charge(20, 70, 40.0)]
    assert vehicle.capacity_learned == (72.0, 1)
