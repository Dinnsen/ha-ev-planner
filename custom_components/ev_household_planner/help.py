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

import asyncio
from datetime import datetime, timedelta
import hashlib
import logging
import re
import secrets
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, HELP_ENDPOINT

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .household import Household

_LOGGER = logging.getLogger(__name__)
STORAGE_KEY = f"{DOMAIN}.{{entry_id}}.help"
# The packages sent: the newest ten, for their answers, kept 90 days.
SENT_KEPT = 10
SENT_FOR = timedelta(days=90)
SEND_TIMEOUT = 30
# The full log (a box to tick): the whole captured log and a week of events.
FULL_EVENTS = timedelta(days=7)

ISSUES = "https://github.com/Dinnsen/ha-ev-planner/issues/new"
# The code: four characters that cannot be mistaken for one another (no 0/O, 1/I).
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE = re.compile(rf"^EVP-[{ALPHABET}]{{4}}$")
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
    """A new GitHub issue on the bug report form, its fields filled in; the person opens it, reads it and sends it.

    The repo's issues use forms, so the fields are named by their ids (what, version, ha_version, logs): a plain
    ``body`` would land on the template chooser and be lost (2.5.0b81).
    """
    what = [f"**{code}**", "", message.strip() or "-"]
    if selftest:
        what += ["", "Test opsætning:", *[f"- {line}" for line in selftest]]
    what += ["", f"_Vedhæft {code}.json (og skærmbilledet), hvis du har dem._"]
    count = min(ISSUE_LINES, len(lines))
    while True:
        query = {
            "template": "bug_report.yml",
            "title": f"{code}: {message.strip()[:60] or 'Hjælp'}",
            "what": "\n".join(what),
            "version": str(versions.get("ev_planner") or ""),
            "ha_version": str(versions.get("home_assistant") or ""),
            "logs": "\n".join(lines[-count:]) if count else "",
        }
        url = f"{ISSUES}?{urlencode(query)}"
        if len(url) <= URL_MAX or count == 0:
            return url[:URL_MAX] if count == 0 else url
        count = max(0, count - 5)


async def async_help_bundle(
    hass: HomeAssistant, household: Household, message: str, now: datetime, full_log: bool = False
) -> dict[str, Any]:
    """The package, cleaned, its code and the GitHub link."""
    built = await _async_build(hass, household, message, now, full_log)
    return {
        "reference": built["reference"],
        "bundle": built["bundle"],
        "issue_url": issue_url(
            built["reference"], built["message"], built["versions"], built["lines"], built["selftest"]
        ),
    }


async def _async_build(
    hass: HomeAssistant, household: Household, message: str, now: datetime, full_log: bool, code: str | None = None
) -> dict[str, Any]:
    """The package, cleaned: its code, the package itself, and the parts the issue's summary is made of."""
    from homeassistant.const import __version__ as HA_VERSION
    from homeassistant.loader import async_get_integration

    from .events import LOG_CAPTURE
    from .support import _events, redact, timeline

    try:
        version = str((await async_get_integration(hass, DOMAIN)).version)
    except Exception:
        version = None
    code = code if code and CODE.match(code) else reference()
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
                "log": list(LOG_CAPTURE.lines) if full_log else list(LOG_CAPTURE.lines)[-LOG_LINES:],
                # Ticked "the full log": a week of events too (decisions, commands, the guard, pairing, messages).
                **({"events": _events(household.events.since(now - FULL_EVENTS))} if full_log else {}),
                # Insight's forecast (#47, 2.5.2b17): the correction, the newest day's miss and the coming days.
                **({"forecast": forecast} if (forecast := household.insight.forecast_log(now)) else {}),
                "full_log": full_log,
            }
        )
    )
    return {
        "reference": code,
        "bundle": bundle,
        "message": message,
        "versions": versions,
        "lines": lines,
        "selftest": scrub(selftest),
    }


def _failed(error: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key="help_send_failed", translation_placeholders={"error": error}
    )


class Help:
    """Phase B: the package sent to EV Planner's own help (a Worker that files it in a private repo), and the answers.

    Nothing is sent but what the person has seen and sent with a tap. The package's key stays here; the Worker keeps
    only its hash, and gives the answers to whoever has the key.
    """

    def __init__(self, household: Household) -> None:
        self.household = household
        self.sent: list[dict[str, Any]] = []
        self._store: Store[dict[str, Any]] = Store(
            household.hass, 1, STORAGE_KEY.format(entry_id=household.config_entry.entry_id)
        )
        self._loaded = False

    @property
    def ready(self) -> bool:
        return bool(HELP_ENDPOINT)

    async def _async_load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        stored = await self._store.async_load() or {}
        self.sent = [item for item in stored.get("sent") or [] if isinstance(item, dict) and item.get("reference")]

    async def async_send(
        self,
        message: str,
        *,
        full_log: bool = False,
        image: dict[str, Any] | None = None,
        code: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Send the package (and the screenshot); its code and the issue's number. A code that is taken: a new one."""
        if not self.ready:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="help_not_set_up")
        await self._async_load()
        now = now or dt_util.now()
        hass = self.household.hass
        session = async_get_clientsession(hass)
        for attempt in range(3):
            # The code the person has seen, when there is one; another only when it is taken.
            built = await _async_build(hass, self.household, message, now, full_log, code if attempt == 0 else None)
            key = secrets.token_hex(16)
            payload = {
                "reference": built["reference"],
                "key": key,
                "bundle": built["bundle"],
                "selftest": built["selftest"],
                "full_log": full_log,
                **({"image": image} if image else {}),
            }
            try:
                async with asyncio.timeout(SEND_TIMEOUT):
                    response = await session.post(f"{HELP_ENDPOINT.rstrip('/')}/report", json=payload)
                    status = response.status
                    result = await response.json(content_type=None) if status < 500 else {}
            except Exception as err:  # the connection, the time, an answer that is not JSON
                raise _failed(str(err) or type(err).__name__) from err
            if status == 409:
                continue  # the code was taken: another
            if status == 429:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="help_too_many")
            if status >= 300 or not isinstance(result, dict) or not result.get("ok"):
                raise _failed(f"HTTP {status}")
            item = {
                "reference": built["reference"],
                "key": key,
                "at": now.isoformat(),
                "issue": result.get("issue"),
                "seen": 0,
            }
            self.sent = [item, *self.sent][:SENT_KEPT]
            await self._store.async_save({"sent": self.sent})
            self.household.events.add(now, "help_sent", reference=built["reference"], full_log=full_log)
            return {"reference": built["reference"], "issue": result.get("issue")}
        raise _failed("code")

    async def async_replies(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """The packages sent (the last 90 days), each with its state and the developer's answers, newest first."""
        await self._async_load()
        now = now or dt_util.now()
        kept = [
            item
            for item in self.sent
            if (when := dt_util.parse_datetime(str(item.get("at") or ""))) is not None and now - when <= SENT_FOR
        ]
        if not self.ready:
            return [{"reference": i["reference"], "at": i["at"], "state": None, "replies": [], "new": 0} for i in kept]
        session = async_get_clientsession(self.household.hass)

        async def one(item: dict[str, Any]) -> dict[str, Any]:
            out: dict[str, Any] = {
                "reference": item["reference"],
                "at": item["at"],
                "state": None,
                "replies": [],
                "new": 0,
            }
            try:
                async with asyncio.timeout(SEND_TIMEOUT):
                    response = await session.get(
                        f"{HELP_ENDPOINT.rstrip('/')}/reply",
                        params={"reference": item["reference"], "key": item["key"]},
                    )
                    if response.status != 200:
                        return out
                    data = await response.json(content_type=None)
            except Exception as err:  # an answer that does not come is no error in the app
                _LOGGER.debug("No answer for %s: %s", item["reference"], err)
                return out
            replies = [r for r in (data or {}).get("replies") or [] if isinstance(r, dict)]
            out.update(state=data.get("state"), replies=replies, new=max(0, len(replies) - int(item.get("seen") or 0)))
            return out

        found = list(await asyncio.gather(*(one(item) for item in kept)))
        changed = False
        for item, result in zip(kept, found, strict=True):
            if result["state"] is not None and len(result["replies"]) != int(item.get("seen") or 0):
                item["seen"] = len(result["replies"])
                changed = True
        if changed:
            await self._store.async_save({"sent": self.sent})
        return found

    async def async_remove(self) -> None:
        await self._store.async_remove()
