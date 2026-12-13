"""Strømligning's price sensors (2.5.2b3).

Strømligning (MTrab/stromligning) gives the whole price as on the bill: the spot price, the grid's tariff, the tax and
the supplier's product. Its sensors that EV Planner reads:

- "Daily prices" (``daily_prices``, ``daily_prices_ex_vat``): today and tomorrow (``raw_today``, ``raw_tomorrow``),
  tomorrow a forecast while ``forecast_data`` is true (see prices.py).
- "Current price" (``current_price_vat``, ``current_price_ex_vat``): today's prices only, so no night: the settings
  check suggests the daily prices instead.
- "Forecasts" (``forecasts_vat`` and the others): the days after tomorrow, a sensor of its own beside the price.

They are told apart by their translation key in the entity registry, as the entity ids can be renamed.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

PLATFORM = "stromligning"
DAILY_KEYS = ("daily_prices", "daily_prices_ex_vat")
CURRENT_KEYS = ("current_price_vat", "current_price_ex_vat")


def _entry(hass: HomeAssistant, entity_id: str | None) -> er.RegistryEntry | None:
    if not entity_id:
        return None
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None or entry.platform != PLATFORM or not entry.config_entry_id:
        return None
    return entry


def _sibling(hass: HomeAssistant, entry: er.RegistryEntry, key: str) -> str | None:
    """The entity of the same Strømligning with this translation key, when it is enabled."""
    registry = er.async_get(hass)
    for other in er.async_entries_for_config_entry(registry, str(entry.config_entry_id)):
        if other.domain == "sensor" and other.translation_key == key and not other.disabled_by:
            return other.entity_id
    return None


def is_stromligning(hass: HomeAssistant, entity_id: str | None) -> bool:
    """Whether this sensor is one of Strømligning's."""
    return _entry(hass, entity_id) is not None


def daily_sensor(hass: HomeAssistant) -> str | None:
    """Strømligning's daily prices with VAT (the whole price, as on the bill), when it is set up and turned on."""
    registry = er.async_get(hass)
    for entry in hass.config_entries.async_entries(PLATFORM):
        if entry.disabled_by:
            continue
        for other in er.async_entries_for_config_entry(registry, entry.entry_id):
            if other.domain == "sensor" and other.translation_key == "daily_prices" and not other.disabled_by:
                return other.entity_id
    return None


def forecast_sibling(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """Strømligning's forecasts sensor beside this price sensor: with VAT or without, spot or the whole price."""
    entry = _entry(hass, entity_id)
    if entry is None:
        return None
    key = entry.translation_key or ""
    spot = "spotprice_" if "spotprice" in key else ""
    vat = "ex_vat" if "ex_vat" in key else "vat"
    return _sibling(hass, entry, f"forecasts_{spot}{vat}")


def current_only(hass: HomeAssistant, entity_id: str | None) -> tuple[bool, str | None]:
    """Whether this is Strømligning's current price (today only), and its daily prices to use instead, if any."""
    entry = _entry(hass, entity_id)
    if entry is None or entry.translation_key not in CURRENT_KEYS:
        return False, None
    daily = "daily_prices_ex_vat" if entry.translation_key == "current_price_ex_vat" else "daily_prices"
    return True, _sibling(hass, entry, daily)
