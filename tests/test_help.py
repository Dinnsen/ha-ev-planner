"""Få hjælp: the help package has no names, e-mails, phone numbers or entity ids, and a code (2.5.0b78)."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs, urlparse

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import DOMAIN
from custom_components.ev_household_planner.help import ALPHABET, URL_MAX, Scrubber, issue_url, reference


def test_the_code_has_no_characters_that_look_alike() -> None:
    code = reference()
    assert code.startswith("EVP-") and len(code) == 8
    assert all(c in ALPHABET for c in code[4:])
    assert not set("0O1I") & set(ALPHABET)


def test_the_scrubber_takes_out_what_tells_who() -> None:
    scrub = Scrubber({"Tesla Model Y": "Bil 1", "Tesla": "Bil 2", "Anna": "Person 1"}, "salt")
    out = scrub(
        {
            "line": "Tesla Model Y at sensor.anna_soc, ring +45 12 34 56 78 or 12 34 56 78, mail anna@example.com",
            "list": ["switch.carport", ("Anna's car",)],
            "keep": [2.5, 7, None, True, "2.5.0b78 at 20:15, 1763924400 Annabelle"],
        }
    )
    text = json.dumps(out)
    assert "Tesla" not in text and "anna@" not in text and "12 34" not in text and "anna_soc" not in text
    assert out["line"].startswith("Bil 1 at sensor.#")
    assert "[nummer]" in out["line"] and "[e-mail]" in out["line"]
    assert out["list"][0] == scrub.entity("switch.carport") and out["list"][1] == ["Person 1's car"]
    assert out["keep"][:4] == [2.5, 7, None, True]
    assert out["keep"][4] == "2.5.0b78 at 20:15, 1763924400 Annabelle"  # a version, a time, a figure, another name
    # The same entity gives the same code in the same home, another in another.
    assert (
        scrub.entity("sensor.x") == Scrubber({}, "salt").entity("sensor.x") != Scrubber({}, "other").entity("sensor.x")
    )


def test_the_issue_link_is_filled_in_and_short_enough() -> None:
    url = issue_url(
        "EVP-7K3Q", "It does not charge", {"ev_planner": "2.5.0b78"}, [f"line {i}" for i in range(40)], ["fail: soc"]
    )
    query = parse_qs(urlparse(url).query)
    assert query["title"] == ["EVP-7K3Q: It does not charge"]
    body = query["body"][0]
    assert "**EVP-7K3Q**" in body and "line 39" in body and "line 14" not in body and "- fail: soc" in body
    long = issue_url("EVP-7K3Q", "", {}, ["x" * 900] * 40, [])
    assert len(long) <= URL_MAX
    assert "EVP-7K3Q%3A+Hj" in long
    # Nothing fits at all: cut, never longer.
    assert len(issue_url("EVP-7K3Q", "y" * 9000, {}, [], [])) == URL_MAX


async def test_the_package_over_websocket(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: Any
) -> None:
    household = init_integration.runtime_data
    hass.states.async_set("person.anna", "home", {"friendly_name": "Anna"})
    household.settings["phones"] = ["notify.mobile_app_annas_phone"]
    household.settings["payment_text"] = "MobilePay 12 34 56 78"
    household.selftest.last = {
        "checks": [{"key": "soc", "state": "warn", "name": "Tesla"}, {"key": "charger", "state": "ok"}]
    }
    client = await hass_ws_client(hass)
    await client.send_json(
        {"id": 1, "type": f"{DOMAIN}/help_bundle", "message": "Anna's Tesla does not charge, mail anna@example.com"}
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    result = msg["result"]
    assert result["reference"].startswith("EVP-") and result["bundle"]["reference"] == result["reference"]
    text = json.dumps(result)
    for name in [
        *(v.name for v in household.vehicles.values()),
        *(c.name for c in household.chargers.values()),
        "Anna",
        "anna@",
        "12 34 56 78",
        "MobilePay",
    ]:
        assert name not in text, name
    bundle = result["bundle"]
    assert bundle["message"].startswith("Person 1's Car 1 ")
    assert {"versions", "timeline", "cars", "settings", "selftest", "checks", "log"} <= set(bundle)
    assert "phones" not in bundle["settings"] and "payment_text" not in bundle["settings"]
    assert "warn: soc (Car 1)" in parse_qs(urlparse(result["issue_url"]).query)["body"][0]
