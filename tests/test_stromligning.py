"""Strømligning's sensors: its forecast for the days after tomorrow, for the week plan only (2.5.2b3)."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.stromligning import current_only, forecast_sibling


def _rows(start: datetime, hours: range, key: str, price: float) -> list[dict]:
    return [
        {
            key: price + hour / 100,
            "start": (start + timedelta(hours=hour)).isoformat(),
            "end": (start + timedelta(hours=hour + 1)).isoformat(),
        }
        for hour in hours
    ]


async def test_stromlignings_later_forecast_reaches_only_the_week_plan(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """With Strømligning's daily prices as the price sensor, its forecasts sensor (with VAT, as the price) adds the
    days after tomorrow for Insight's week plan. The car's own planner reads the price sensor alone, as before (rule
    0). A sensor of another Strømligning, or one turned off, is not read."""
    strom = MockConfigEntry(domain="stromligning")
    strom.add_to_hass(hass)
    registry = er.async_get(hass)
    daily = registry.async_get_or_create(
        "sensor", "stromligning", "home_daily_prices", config_entry=strom, translation_key="daily_prices"
    ).entity_id
    forecasts = registry.async_get_or_create(
        "sensor", "stromligning", "home_forecasts_vat", config_entry=strom, translation_key="forecasts_vat"
    ).entity_id
    registry.async_get_or_create(
        "sensor", "stromligning", "home_forecasts_ex_vat", config_entry=strom, translation_key="forecasts_ex_vat"
    )
    start = dt_util.start_of_local_day()
    hass.states.async_set(
        daily,
        "2.0",
        {"raw_today": _rows(start, range(24), "value", 2.0), "raw_tomorrow": _rows(start, range(24, 48), "value", 2.0)},
    )
    hass.states.async_set(forecasts, start.isoformat(), {"prices": _rows(start, range(48, 120), "price", 1.0)})
    assert forecast_sibling(hass, daily) == forecasts
    assert current_only(hass, daily) == (False, None)

    entry = init_integration
    hass.config_entries.async_update_entry(entry, data={**entry.data, "price_entity": daily})
    await hass.async_block_till_done()
    household = entry.runtime_data
    now = dt_util.now()

    own = household.price_slots(now)
    week = household.price_slots(now, week=True)
    assert len(own) == 48 and not any(slot.forecast for slot in own)
    assert len(week) == 120 and all(slot.forecast for slot in week[48:])
    assert week[:48] == own

    # Turned off: not read.
    registry.async_update_entity(forecasts, disabled_by=er.RegistryEntryDisabler.USER)
    assert forecast_sibling(hass, daily) is None
    # Another integration's price sensor has none.
    assert forecast_sibling(hass, "sensor.energi_data_service") is None
