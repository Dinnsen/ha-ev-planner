"""Insight vælger beskederne (2.5.0b83): fewer messages, each worth reading, inside the household's own hours."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.util import dt as dt_util
import pytest

from custom_components.ev_household_planner.curator import SWIPED_ASK, TAG_EVENING, TAG_MORNING, Curator
from custom_components.ev_household_planner.notifications import Notifier, tag_for

DAY = datetime(2026, 11, 23, tzinfo=UTC)


@pytest.fixture(autouse=True)
def utc() -> Any:
    """The household's own times in UTC here, whatever the test environment's time zone."""
    before = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(UTC)
    yield
    dt_util.set_default_time_zone(before)


def at(hour: int, minute: int = 0, day: int = 0) -> datetime:
    return DAY + timedelta(days=day, hours=hour, minutes=minute)


class Sent:
    """What reached the phone."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, domain: str, service: str, data: dict[str, Any], blocking: bool = False) -> None:
        self.calls.append(data)

    @property
    def titles(self) -> list[str]:
        return [str(call["title"]) for call in self.calls]


def home(by: str = "insight", insight: bool = True, **settings: Any) -> tuple[SimpleNamespace, Sent]:
    """A household with two cars, its phone and the curator."""
    sent = Sent()
    hass = MagicMock()
    hass.services.has_service.return_value = True
    hass.services.async_call = sent
    household = SimpleNamespace(
        settings={"messages_by": by, "insight": insight, "messages_from": "07:00", "messages_to": "21:30", **settings},
        insight=SimpleNamespace(window=(20, 7), _back=lambda vehicle, now: None),
        vehicles={},
        async_save=MagicMock(),
        text=lambda key, **_: {"summary_evening_title": "I aften", "summary_morning_title": "I nat"}.get(key, key),
        curated_evening_lines=lambda now: ["Tesla: 54 % · sidder i", "Mercedes: 70 % · sidder i"],
        curated_tomorrow_lines=lambda now: [],
    )
    household.curator = Curator(household)  # type: ignore[arg-type]

    async def update(changes: dict[str, Any]) -> None:
        household.settings.update(changes)

    household.async_update_settings = update
    household.notifier = Notifier(
        hass,
        ["notify.mobile_app_phone"],
        curate=lambda kind, key, title, message: household.curator.take(kind, key, title, message),
    )
    return household, sent


async def say(household: SimpleNamespace, kind: str, key: str, title: str, **kw: Any) -> None:
    await household.notifier.send(title=title, message=title, tag=tag_for(kind, key), icon="mdi:car", **kw)


async def test_yesterdays_five_messages_become_three(freezer: FrozenDateTimeFactory) -> None:
    """Two cars plugged in, Insight's question, the evening's status and a charge done: 5 messages before, 3 now."""

    async def day(household: SimpleNamespace) -> None:
        freezer.move_to(at(17, 10))
        await say(household, "plug", "tesla", "Tesla sat i")
        freezer.move_to(at(18, 5))
        await say(household, "plug", "mercedes", "Mercedes sat i")
        freezer.move_to(at(18, 30))
        await household.curator.async_tick(at(18, 30))
        # Insight's question needs an answer: it goes at once, also with Insight choosing.
        freezer.move_to(at(19, 30))
        await household.notifier.send(title="Læring", message="?", tag="ev_household_planner_insight", icon="x")
        if not household.curator.active:
            # With Insight choosing, the evening's status is the "I aften" already said.
            await say(household, "evening", "tesla", "Aftenstatus")
        freezer.move_to(at(3, 30, 1))
        await say(household, "done", "tesla", "Tesla ladet")
        for minute in range(0, 30, 5):
            await household.curator.async_tick(at(7, minute, 1))

    before, sent_before = home(by="self")
    await day(before)
    assert len(sent_before.calls) == 5

    after, sent_after = home()
    await day(after)
    assert sent_after.titles == ["I aften", "Læring", "I nat"]
    evening = sent_after.calls[0]
    assert evening["data"]["tag"] == TAG_EVENING
    assert "Tesla: 54 %" in evening["message"] and "Mercedes" in evening["message"]
    assert sent_after.calls[2]["data"]["tag"] == TAG_MORNING
    assert "Tesla ladet" in sent_after.calls[2]["message"]
    whats = [item["what"] for item in after.curator.log]
    assert whats.count("sent") == 2 and whats.count("held") == 3


async def test_jeg_vaelger_selv_is_unchanged(freezer: FrozenDateTimeFactory) -> None:
    """Without "Insight vælger", and without Insight, every message goes as it always has (rule 0)."""
    for household, sent in (home(by="self"), home(insight=False)):
        freezer.move_to(at(17))
        await say(household, "plug", "tesla", "Tesla sat i")
        await household.curator.async_tick(at(21, 5))
        assert sent.titles == ["Tesla sat i"]
        assert household.curator.log == []


async def test_live_answers_and_problems_are_never_held(freezer: FrozenDateTimeFactory) -> None:
    household, sent = home()
    freezer.move_to(at(23))
    for kind in ("live", "pair", "problem", "short", "reminder"):
        await say(household, kind, "tesla", kind)
    assert sent.titles == ["live", "pair", "problem", "short", "reminder"]
    assert household.curator.log == []


async def test_nothing_outside_the_households_hours() -> None:
    household, sent = home()
    household.curator.take("plug", "tesla", "Tesla sat i", "x", at(22))
    household.curator.take("done", "tesla", "Tesla ladet", "x", at(3, 0, 1))
    for hour in (22, 23, 3, 5, 6):
        await household.curator.async_tick(at(hour, 50) if hour > 6 else at(hour, 50, 1))
    assert sent.calls == []
    # The morning's message waits for the household's morning.
    await household.curator.async_tick(at(7, 0, 1))
    assert sent.titles == ["I nat"]


async def test_the_evening_comes_before_the_night_at_the_latest() -> None:
    """With nothing new it still says the evening once, half an hour before the night (20:00) starts."""
    household, sent = home(insight_window=True)
    await household.curator.async_tick(at(19, 0))
    assert sent.calls == []
    await household.curator.async_tick(at(19, 30))
    await household.curator.async_tick(at(19, 45))
    assert sent.titles == ["I aften"]


async def test_a_car_plugged_in_later_replaces_the_evening() -> None:
    household, sent = home()
    household.curator.take("plug", "tesla", "Tesla", "x", at(17))
    await household.curator.async_tick(at(17, 20))
    household.curator.take("plug", "mercedes", "Mercedes", "x", at(20))
    await household.curator.async_tick(at(20, 5))
    assert len(sent.calls) == 1
    await household.curator.async_tick(at(20, 20))
    # Said again with the same tag: the phone shows the newest only.
    assert [call["data"]["tag"] for call in sent.calls] == [TAG_EVENING, TAG_EVENING]


async def test_at_most_three_a_day() -> None:
    household, sent = home()
    for hour in (8, 10, 12, 14):
        household.curator.take("done", "tesla", "Tesla", "x", at(hour))
        await household.curator.async_tick(at(hour, 15))
    assert len(sent.calls) == 3
    assert household.curator.log[-1]["why"] == "budget"


async def test_nothing_new_in_the_evening_is_left_out() -> None:
    household, sent = home()
    household.curated_evening_lines = lambda now: []
    await household.curator.async_tick(at(21, 5))
    assert sent.calls == []
    assert household.curator.log[-1] == {
        "at": at(21, 5).isoformat(),
        "what": "skipped",
        "title": "I aften",
        "why": "nothing",
    }


async def test_turning_it_off_lets_go_of_what_is_held() -> None:
    household, sent = home()
    household.curator.take("plug", "tesla", "Tesla", "x", at(17))
    household.settings["messages_by"] = "self"
    await household.curator.async_tick(at(17, 30))
    assert not household.curator.evening and sent.calls == []


def test_kept_across_restarts() -> None:
    household, _ = home()
    curator = household.curator
    curator.take("plug", "tesla", "Tesla", "x", at(17))
    curator.sent_evening = "2026-11-23"
    curator.budget = {"2026-11-23": 2}
    again = Curator(household)  # type: ignore[arg-type]
    again.load(curator.to_store())
    assert again.sent_evening == "2026-11-23" and again.budget == {"2026-11-23": 2}
    assert again.log == curator.log
    again.load(None)
    again.load({"sent_evening": 3, "budget": [], "log": "x"})
    assert again.sent_evening is None and again.budget == {} and again.log == []


async def test_fewer_like_this_only_when_there_is_something_to_do() -> None:
    """2.5.0b85: "Færre af denne slags" on "I aften" and "I nat": then only when a car is to be plugged in, or there
    is something to do today."""
    household, sent = home()
    household.curator.take("plug", "tesla", "Tesla", "x", at(17))
    await household.curator.async_tick(at(17, 20))
    assert sent.calls[-1]["data"]["actions"] == [{"action": "EV_PLANNER_FEWER_evening", "title": "summary_fewer"}]
    await household.curator.async_fewer("evening", at(17, 25))
    await household.curator.async_fewer("evening", at(17, 26))  # once is enough
    await household.curator.async_fewer("nonsense", at(17, 26))
    assert household.settings["messages_fewer"] == ["evening"]
    assert [item["what"] for item in household.curator.log].count("fewer") == 1

    # The next evening: nothing to plug in, so nothing said.
    household.curator.take("plug", "tesla", "Tesla", "x", at(17, 0, 1))
    await household.curator.async_tick(at(17, 20, 1))
    assert len(sent.calls) == 1 and household.curator.log[-1]["why"] == "fewer"
    # A car to plug in for tonight: said, without the button.
    household.curated_tomorrow_lines = lambda now: ["Sæt Mercedes i, den lader 01-06"]
    household.curator.take("plug", "tesla", "Tesla", "x", at(17, 0, 2))
    await household.curator.async_tick(at(17, 20, 2))
    assert len(sent.calls) == 2 and "actions" not in sent.calls[-1]["data"]

    # The morning: only with something to do today.
    household.settings["messages_fewer"] = ["morning"]
    household.curated_tomorrow_lines = lambda now: []
    household.curator.take("done", "tesla", "Tesla ladet", "x", at(3, 0, 3))
    await household.curator.async_tick(at(7, 0, 3))
    assert len(sent.calls) == 2 and household.curator.log[-1]["why"] == "fewer"


async def test_i_aften_waits_for_a_car_on_its_way_home() -> None:
    """2.5.0b85: the other car is usually back at 17.40, so "I aften" waits for it instead of coming twice."""
    household, sent = home()
    out = SimpleNamespace(home_entity="device_tracker.mercedes", home=False)
    household.vehicles = {"mercedes": out}
    household.insight._back = lambda vehicle, now: at(17, 40)
    household.curator.take("plug", "tesla", "Tesla", "x", at(17))
    await household.curator.async_tick(at(17, 20))
    await household.curator.async_tick(at(17, 50))
    assert sent.calls == []
    await household.curator.async_tick(at(17, 55))
    assert sent.titles == ["I aften"]
    # Usually back just before the night: at the latest half an hour before the night it is said anyway.
    household2, sent2 = home(insight_window=True)
    household2.vehicles = {"mercedes": out}
    household2.insight._back = lambda vehicle, now: at(19, 20)
    household2.curator.take("plug", "tesla", "Tesla", "x", at(17))
    await household2.curator.async_tick(at(18))
    assert sent2.calls == []
    await household2.curator.async_tick(at(19, 30))
    assert sent2.titles == ["I aften"]


def test_swiped_away_often_asks_about_fewer() -> None:
    household, _ = home()
    curator = household.curator
    for day in range(SWIPED_ASK):
        curator.swipe(TAG_EVENING, at(21, 0, day))
    curator.swipe("evp_live_tesla", at(21))  # not a summary
    assert curator.suggest(at(22, 0, SWIPED_ASK)) == ["evening"]
    # Long ago, or fewer already: not asked.
    assert curator.suggest(at(22, 0, 40)) == []
    household.settings["messages_fewer"] = ["evening"]
    assert curator.suggest(at(22, 0, SWIPED_ASK)) == []
    again = Curator(household)  # type: ignore[arg-type]
    again.load(curator.to_store())
    assert again.swiped == curator.swiped
