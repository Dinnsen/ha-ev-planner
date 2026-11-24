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
        "EVP-7K3Q",
        "It does not charge",
        {"ev_planner": "2.5.0b78", "home_assistant": "2026.11.2"},
        [f"line {i}" for i in range(40)],
        ["fail: soc"],
    )
    query = parse_qs(urlparse(url).query)
    assert query["template"] == ["bug_report.yml"]
    assert query["title"] == ["EVP-7K3Q: It does not charge"]
    assert query["version"] == ["2.5.0b78"] and query["ha_version"] == ["2026.11.2"]
    assert "**EVP-7K3Q**" in query["what"][0] and "- fail: soc" in query["what"][0]
    assert "line 39" in query["logs"][0] and "line 14" not in query["logs"][0]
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
    assert "warn: soc (Car 1)" in parse_qs(urlparse(result["issue_url"]).query)["what"][0]


ENDPOINT = "https://evp-help.example.workers.dev"


async def test_sending_and_the_answers(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: Any, aioclient_mock: Any
) -> None:
    """Phase B: the package goes to the Worker with a key; the answers come back with the same key."""
    from unittest.mock import patch

    household = init_integration.runtime_data
    client = await hass_ws_client(hass)
    # Not set up: says so.
    with patch("custom_components.ev_household_planner.help.HELP_ENDPOINT", ""):
        await client.send_json({"id": 1, "type": f"{DOMAIN}/help_send", "message": "x"})
        msg = await client.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "help_not_set_up"
    with patch("custom_components.ev_household_planner.help.HELP_ENDPOINT", ENDPOINT):
        assert household.help.ready
        aioclient_mock.post(f"{ENDPOINT}/report", json={"ok": True, "reference": "EVP-7K3Q", "issue": 4})
        await client.send_json(
            {
                "id": 2,
                "type": f"{DOMAIN}/help_send",
                "reference": "EVP-7K3Q",
                "message": "Tesla stops",
                "full_log": True,
                "image": {"type": "image/jpeg", "data": "AAAA"},
            }
        )
        msg = await client.receive_json()
        assert msg["success"], msg
        assert msg["result"] == {"reference": "EVP-7K3Q", "issue": 4}
        call = aioclient_mock.mock_calls[-1]
        sent = call[2] if isinstance(call[2], dict) else json.loads(call[2])
        assert sent["reference"] == "EVP-7K3Q" and len(sent["key"]) == 32 and sent["image"]["data"] == "AAAA"
        assert sent["full_log"] is True and "events" in sent["bundle"] and "Tesla" not in json.dumps(sent["bundle"])
        key = household.help.sent[0]["key"]
        aioclient_mock.get(
            f"{ENDPOINT}/reply",
            params={"reference": "EVP-7K3Q", "key": key},
            json={
                "reference": "EVP-7K3Q",
                "state": "open",
                "replies": [{"at": "2026-11-24T08:00:00Z", "text": "Try this"}],
            },
        )
        await client.send_json({"id": 3, "type": f"{DOMAIN}/help_replies"})
        msg = await client.receive_json()
        assert msg["success"]
        got = msg["result"]["sent"][0]
        assert got["reference"] == "EVP-7K3Q" and got["state"] == "open" and got["new"] == 1
        assert got["replies"][0]["text"] == "Try this" and "key" not in got
        # Seen: no longer new.
        assert (await household.help.async_replies())[0]["new"] == 0


async def test_sending_that_goes_wrong(
    hass: HomeAssistant, init_integration: MockConfigEntry, aioclient_mock: Any
) -> None:
    from unittest.mock import patch

    from homeassistant.exceptions import ServiceValidationError
    import pytest

    household = init_integration.runtime_data
    with patch("custom_components.ev_household_planner.help.HELP_ENDPOINT", ENDPOINT):
        aioclient_mock.post(f"{ENDPOINT}/report", status=429, json={"error": "too_many"})
        with pytest.raises(ServiceValidationError) as err:
            await household.help.async_send("x")
        assert err.value.translation_key == "help_too_many"
        aioclient_mock.clear_requests()
        aioclient_mock.post(f"{ENDPOINT}/report", status=502, json={"error": "github"})
        with pytest.raises(ServiceValidationError) as err:
            await household.help.async_send("x")
        assert err.value.translation_placeholders == {"error": "HTTP 502"}
        aioclient_mock.clear_requests()
        aioclient_mock.post(f"{ENDPOINT}/report", status=409, json={"error": "code_taken"})
        with pytest.raises(ServiceValidationError) as err:
            await household.help.async_send("x")
        assert err.value.translation_placeholders == {"error": "code"} and len(aioclient_mock.mock_calls) == 3
        aioclient_mock.clear_requests()
        aioclient_mock.post(f"{ENDPOINT}/report", exc=TimeoutError())
        with pytest.raises(ServiceValidationError):
            await household.help.async_send("x")
        # No answers, and the Worker away: the list is still there, without them.
        household.help.sent = [{"reference": "EVP-AAAA", "key": "k", "at": "2026-11-23T20:00:00+00:00", "seen": 0}]
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{ENDPOINT}/reply", status=404)
        from homeassistant.util import dt as dt_util

        now = dt_util.parse_datetime("2026-11-24T08:00:00+00:00")
        assert (await household.help.async_replies(now))[0]["state"] is None
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{ENDPOINT}/reply", exc=TimeoutError())
        assert (await household.help.async_replies(now))[0]["replies"] == []
        # Older than 90 days: gone from the list.
        assert await household.help.async_replies(now + __import__("datetime").timedelta(days=91)) == []
    # Not set up: the packages sent are listed without answers.
    with patch("custom_components.ev_household_planner.help.HELP_ENDPOINT", ""):
        assert (await household.help.async_replies(now))[0]["reference"] == "EVP-AAAA"
