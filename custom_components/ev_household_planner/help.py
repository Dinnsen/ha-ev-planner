"""Få hjælp (2.5.0b78, phase A): a small help package the household sends by itself.

Nothing leaves the house by itself. The app asks for the package, shows exactly
what is in it, and the person shares it, downloads it, or opens a GitHub issue
with a summary filled in (the issue tracker is public, so the summary is as
clean as the package). The package has no names (cars, chargers, places,
people), no e-mail addresses, no phone numbers and no location; entity ids are
short hashes, the same in each package from the same home. A reference code
(``EVP-7K3Q``) ties the package, the issue and the screenshot together.
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import re
import secrets
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .household import Household

ISSUES = "https://github.com/Dinnsen/ha-ev-planner/issues/new"
# The code: four characters that cannot be mistaken for one another (no 0/O, 1/I).
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MESSAGE_MAX = 2000
# A GitHub link filled in this far, at most (a browser takes longer ones, GitHub does not).
URL_MAX = 7000
LOG_LINES = 40
ISSUE_LINES = 25

DOMAINS = (
    "alarm_control_panel",
    "binary_sensor",
    "button",
    "calendar",
    "climate",
    "cover",
    "device_tracker",
    "event",
    "image",
    "input_boolean",
    "input_number",
    "input_select",
    "input_text",
    "light",
    "lock",
    "media_player",
    "notify",
    "number",
    "person",
    "select",
    "sensor",
    "switch",
    "text",
    "time",
    "update",
    "weather",
    "zone",
)
ENTITY = re.compile(rf"\b(?:{'|'.join(DOMAINS)})\.[a-z0-9_]+\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A phone number: "+45 12 34 56 78", "+4512345678", "12 34 56 78" (not a time stamp or a figure).
PHONE = re.compile(r"\+\d[\d ]{6,}\d|\b\d{2} \d{2} \d{2} \d{2}\b")
# The household's settings that may go into the package (not its phones, payment text, people or messages).
SETTINGS = (
    "language",
    "house",
    "weekplan_on",
    "price_add",
    "places",
    "house_includes_cars",
    "notify_enabled",
    "quiet_enabled",
    "quiet_from",
    "quiet_to",
    "insight",
    "insight_use",
    "insight_style",
)


def reference(choice: Any = secrets.choice) -> str:
    """A new reference code, ``EVP-`` and four characters."""
    return "EVP-" + "".join(choice(ALPHABET) for _ in range(4))


class Scrubber:
    """Takes names, e-mail addresses, phone numbers and entity ids out of a package, at any depth."""

    def __init__(self, names: dict[str, str], salt: str) -> None:
        # The longest first, so "Tesla Model Y" goes before "Tesla".
        self.names = sorted(((n, label) for n, label in names.items() if len(n.strip()) >= 2), key=lambda x: -len(x[0]))
        self.salt = salt

    def entity(self, entity_id: str) -> str:
        domain = entity_id.split(".", 1)[0]
        return f"{domain}.#{hashlib.sha256((self.salt + entity_id).encode()).hexdigest()[:6]}"

    def text(self, value: str) -> str:
        value = ENTITY.sub(lambda m: self.entity(m.group(0)), value)
        value = EMAIL.sub("[e-mail]", value)
        value = PHONE.sub("[nummer]", value)
        for name, label in self.names:
            value = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", label, value, flags=re.IGNORECASE)
        return value

    def __call__(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {self.text(str(key)): self(item) for key, item in value.items()}
        if isinstance(value, list | tuple | set):
            return [self(item) for item in value]
        if isinstance(value, datetime):
            return value.isoformat()
        if value is None or isinstance(value, int | float | bool):
            return value
        return self.text(str(value))


def names(hass: HomeAssistant, household: Household) -> dict[str, str]:
    """Every name the package must not have, and what it says instead."""
    danish = household._danish
    out: dict[str, str] = {}
    for i, vehicle in enumerate(household.vehicles.values(), 1):
        out[vehicle.name] = f"{'Bil' if danish else 'Car'} {i}"
    for i, charger in enumerate(household.chargers.values(), 1):
        out[charger.name] = f"{'Lader' if danish else 'Charger'} {i}"
    for i, site in enumerate(household.sites.values(), 1):
        if getattr(site, "name", None) and not getattr(site, "home", False):
            out[site.name] = f"{'Sted' if danish else 'Place'} {i}"
    if hass.config.location_name:
        out[hass.config.location_name] = "Hjem" if danish else "Home"
    people = [state.name for state in hass.states.async_all("person")]
    people += [str(p.get("name") or "") for p in household.settings.get("day_people") or [] if isinstance(p, dict)]
    for i, person in enumerate(dict.fromkeys(p for p in people if p), 1):
        out[person] = f"Person {i}"
    return out


def issue_url(code: str, message: str, versions: dict[str, Any], lines: list[str], selftest: list[str]) -> str:
    """A new GitHub issue with the summary filled in; the person opens it, reads it and sends it."""

    def body(count: int) -> str:
        parts = [
            f"**{code}**",
            "",
            message.strip() or "-",
            "",
            f"EV Planner {versions.get('ev_planner') or '?'} · Home Assistant {versions.get('home_assistant') or '?'}",
        ]
        if selftest:
            parts += ["", "Test opsætning:", *[f"- {line}" for line in selftest]]
        if count:
            parts += ["", "```", *lines[-count:], "```"]
        parts += ["", f"_Vedhæft {code}.json (og skærmbilledet), hvis du har dem._"]
        return "\n".join(parts)

    count = min(ISSUE_LINES, len(lines))
    while True:
        url = f"{ISSUES}?{urlencode({'title': f'{code}: {message.strip()[:60] or "Hjælp"}', 'body': body(count)})}"
        if len(url) <= URL_MAX or count == 0:
            return url[:URL_MAX] if count == 0 else url
        count = max(0, count - 5)


async def async_help_bundle(hass: HomeAssistant, household: Household, message: str, now: datetime) -> dict[str, Any]:
    """The package, cleaned, its code and the GitHub link."""
    from homeassistant.const import __version__ as HA_VERSION
    from homeassistant.loader import async_get_integration

    from .const import DOMAIN
    from .events import LOG_CAPTURE
    from .support import redact, timeline

    try:
        version = str((await async_get_integration(hass, DOMAIN)).version)
    except Exception:
        version = None
    code = reference()
    scrub = Scrubber(names(hass, household), household.config_entry.entry_id)
    message = scrub(str(message or "")[:MESSAGE_MAX])
    versions = {"ev_planner": version, "home_assistant": HA_VERSION}
    lines = scrub(timeline(hass, household, now))
    last = household.selftest.last or {}
    selftest = [
        f"{check.get('state')}: {check.get('key')}" + (f" ({check['name']})" if check.get("name") else "")
        for check in (last.get("checks") or [])
        if isinstance(check, dict) and check.get("state") != "ok"
    ]
    cars = [
        {
            "car": i,
            "capacity": vehicle.capacity,
            "capacity_learned": vehicle.capacity_learned,
            "mode": vehicle.mode,
            "target": vehicle.target,
            "soc": vehicle.soc,
            "connected": vehicle.connected,
            "figures": household.charging_figures(vehicle),
        }
        for i, vehicle in enumerate(household.vehicles.values(), 1)
    ]
    bundle = scrub(
        redact(
            {
                "reference": code,
                "made": now.replace(second=0, microsecond=0).isoformat(),
                "versions": versions,
                "language": "da" if household._danish else "en",
                "message": message,
                "timeline": lines,
                "cars": cars,
                "chargers": len(household.chargers),
                "settings": {key: household.settings.get(key) for key in SETTINGS if key in household.settings},
                "selftest": last,
                "checks": [item.get("id") for item in household.checks.shown(now)],
                "log": list(LOG_CAPTURE.lines)[-LOG_LINES:],
            }
        )
    )
    return {
        "reference": code,
        "bundle": bundle,
        "issue_url": issue_url(code, message, versions, lines, scrub(selftest)),
    }
