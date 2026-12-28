"""Insight vælger beskederne (2.5.0b83): fewer messages, each worth reading, inside the household's own hours.

Only when the household has chosen it in the message centre ("Insight vælger"), with Insight on. Otherwise every
message goes as it always has (PLANREGLER.md, rule 0).

The messages are of three kinds:

- **To answer** (which car is at the charger, which car should have the night, plug in when it is needed): sent at
  once, with their buttons. Not held.
- **Something is wrong** (a problem, or a departure that will not be reached): sent at once; a departure at risk also
  in the quiet hours.
- **To know** (plugged in, the evening's status, charged, the morning's receipt): held and said once, for the whole
  household in one message: "I aften" when the cars have come home and been plugged in (a quarter of an hour after
  the last), at the latest half an hour before the night starts; "I nat" in the morning, when the charges are done.
  Each replaces the one before it (one tag), so the phone never shows two about the same evening.

Live notifications while a car charges are never touched. Nothing is sent outside the household's own hours
(``messages_from`` to ``messages_to``) but what is wrong. At most three messages to know a day.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .const import ACTION_FEWER
from .rules import parse_hhmm

if TYPE_CHECKING:
    from .household import Household

BY_SELF = "self"
BY_INSIGHT = "insight"
BY_OPTIONS = (BY_SELF, BY_INSIGHT)

# The kinds held and said together: in the evening, and in the morning.
EVENING_KINDS = ("plug", "evening")
MORNING_KINDS = ("done", "receipt")
HELD = (*EVENING_KINDS, *MORNING_KINDS)

TAG_EVENING = "evp_summary_evening"
TAG_MORNING = "evp_summary_morning"
TAGS = {TAG_EVENING: "evening", TAG_MORNING: "morning"}
FEWER = ("evening", "morning")
# Swiped away this often in a fortnight, never with "Færre": Insight asks whether fewer would be better.
SWIPED_DAYS = 14
SWIPED_ASK = 5
SETTLE = timedelta(minutes=15)
MORNING_SETTLE = timedelta(minutes=10)
BEFORE_NIGHT = timedelta(minutes=30)
BUDGET = 3
LOG = 40


@dataclass(slots=True)
class Held:
    """A message held to be said together with the others."""

    kind: str
    key: str
    title: str
    message: str
    at: datetime


@dataclass(slots=True)
class Curator:
    household: Household
    evening: dict[str, Held] = field(default_factory=dict)
    morning: dict[str, Held] = field(default_factory=dict)
    log: list[dict[str, Any]] = field(default_factory=list)
    sent_evening: str | None = None
    budget: dict[str, int] = field(default_factory=dict)
    swiped: dict[str, list[str]] = field(default_factory=dict)

    # ------------------------------------------------------------------ settings

    @property
    def active(self) -> bool:
        settings = self.household.settings
        return settings.get("messages_by") == BY_INSIGHT and bool(settings.get("insight"))

    def hours(self) -> tuple[time, time]:
        settings = self.household.settings
        return (
            parse_hhmm(settings.get("messages_from")) or time(7),
            parse_hhmm(settings.get("messages_to")) or time(21, 30),
        )

    def inside(self, now: datetime) -> bool:
        start, end = self.hours()
        moment = dt_util.as_local(now).time()
        return start <= moment < end if start < end else (moment >= start or moment < end)

    @property
    def fewer(self) -> set[str]:
        """The messages the household wants only when there is something to do (2.5.0b85)."""
        raw = self.household.settings.get("messages_fewer")
        return {str(item) for item in raw if item in FEWER} if isinstance(raw, list) else set()

    def coming_home(self, now: datetime, until: datetime) -> datetime | None:
        """The latest a car that is out is usually back, before ``until``: "I aften" waits for it (2.5.0b85)."""
        latest = None
        for vehicle in self.household.vehicles.values():
            if vehicle.home_entity is None or vehicle.home is not False:
                continue
            back = self.household.insight._back(vehicle, now)
            if back is not None and now - SETTLE < back < until and (latest is None or back > latest):
                latest = back
        return latest

    def swipe(self, tag: str, now: datetime) -> None:
        """A summary swiped away on the phone (Android says so): counted, to ask about fewer."""
        which = TAGS.get(tag)
        if which is None:
            return
        since = (dt_util.as_local(now).date() - timedelta(days=SWIPED_DAYS)).isoformat()
        day = dt_util.as_local(now).date().isoformat()
        self.swiped[which] = [d for d in self.swiped.get(which, []) if d > since] + [day]
        self.household.async_save()

    def suggest(self, now: datetime) -> list[str]:
        """The summaries swiped away often and never made fewer: the message centre asks."""
        since = (dt_util.as_local(now).date() - timedelta(days=SWIPED_DAYS)).isoformat()
        fewer = self.fewer
        return [
            which
            for which in FEWER
            if which not in fewer and sum(d > since for d in self.swiped.get(which, [])) >= SWIPED_ASK
        ]

    def night_start(self, now: datetime) -> datetime:
        """When tonight's night (the cable is not moved) starts; without one, the end of the household's hours."""
        insight = self.household.insight
        local = dt_util.as_local(now)
        if self.household.settings.get("insight_window"):
            hour = insight.window[0]
            return local.replace(hour=hour, minute=0, second=0, microsecond=0)
        end = self.hours()[1]
        return local.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)

    # ------------------------------------------------------------------ taking messages

    def take(self, kind: str | None, key: str | None, title: str, message: str, now: datetime | None = None) -> bool:
        """A message on its way: True when it is held to be said together (not sent now)."""
        if not self.active or kind not in HELD:
            return False
        now = now or dt_util.now()
        item = Held(kind, key or "", title, message, now)
        if kind in MORNING_KINDS:
            self.morning[f"{kind}:{key}"] = item
        else:
            self.evening[f"{kind}:{key}"] = item
        self.note(now, "held", kind=kind, title=title)
        return True

    def note(self, now: datetime, what: str, **data: Any) -> None:
        self.log = [*self.log, {"at": now.isoformat(), "what": what, **data}][-LOG:]
        self.household.async_save()

    def _spend(self, now: datetime) -> bool:
        day = dt_util.as_local(now).date().isoformat()
        used = self.budget.get(day, 0)
        if used >= BUDGET:
            return False
        self.budget = {day: used + 1}
        return True

    # ------------------------------------------------------------------ saying it

    def evening_due(self, now: datetime) -> bool:
        local = dt_util.as_local(now)
        today = local.date().isoformat()
        if not self.inside(now):
            return False
        cutoff = self.night_start(now) - BEFORE_NIGHT
        if self.sent_evening == today:
            # Said already: again only for what came after it (a car plugged in later), settled.
            return bool(self.evening) and max(item.at for item in self.evening.values()) + SETTLE <= now
        if local >= cutoff:
            return True
        if not self.evening or max(item.at for item in self.evening.values()) + SETTLE > now:
            return False
        # A car on its way home, as it usually is by now: wait for it, so it is in the same message.
        back = self.coming_home(now, cutoff)
        return back is None or now >= back + SETTLE

    def morning_due(self, now: datetime) -> bool:
        return (
            bool(self.morning)
            and self.inside(now)
            and max(item.at for item in self.morning.values()) + MORNING_SETTLE <= now
        )

    async def async_tick(self, now: datetime) -> None:
        if not self.active:
            self.evening.clear()
            self.morning.clear()
            return
        household = self.household
        today = dt_util.as_local(now).date()
        if self.evening and not self.inside(now):
            # After the household's hours: the evening has passed, and what was held for it is told by the morning.
            self.evening.clear()
        self.evening = {k: v for k, v in self.evening.items() if dt_util.as_local(v.at).date() == today}
        if self.morning_due(now):
            todo = household.curated_tomorrow_lines(now)
            lines = [f"{item.title}: {item.message}" for item in self.morning.values()] + todo
            self.morning.clear()
            title = household.text("summary_morning_title")
            if "morning" in self.fewer and not todo:
                # Only when there is something to do (Færre af denne slags).
                self.note(now, "skipped", title=title, why="fewer")
            else:
                await self._send(now, TAG_MORNING, title, lines, "mdi:weather-sunset-up")
        if self.evening_due(now):
            local = dt_util.as_local(now)
            self.evening.clear()
            again = self.sent_evening == local.date().isoformat()
            self.sent_evening = local.date().isoformat()
            lines = household.curated_evening_lines(now)
            title = household.text("summary_evening_title")
            if not lines:
                self.note(now, "skipped", title=title, why="nothing")
                return
            if "evening" in self.fewer and not household.curated_tomorrow_lines(now):
                # Only when a car is to be plugged in for tonight (Færre af denne slags).
                self.note(now, "skipped", title=title, why="fewer")
                return
            # Only a car to put in the charger is in it (2.5.2b42): the plug is its icon.
            await self._send(now, TAG_EVENING, title, lines, "mdi:ev-plug-type2", again=again)

    async def _send(
        self, now: datetime, tag: str, title: str, lines: Iterable[str], icon: str, *, again: bool = False
    ) -> None:
        body = "\n".join(line for line in lines if line)
        if not body:
            return
        if not again and not self._spend(now):
            self.note(now, "skipped", title=title, why="budget")
            return
        self.note(now, "sent", title=title, message=body)
        which = TAGS[tag]
        actions = (
            None
            if which in self.fewer
            else [{"action": f"{ACTION_FEWER}_{which}", "title": self.household.text("summary_fewer")}]
        )
        await self.household.notifier.send(
            title=title, message=body, tag=tag, icon=icon, color="#5B5BD6", actions=actions, curated=True
        )

    async def async_fewer(self, which: str, now: datetime) -> None:
        """ "Færre af denne slags": this summary only when there is something to do."""
        if which not in FEWER or which in self.fewer:
            return
        self.note(now, "fewer", title=self.household.text(f"summary_{which}_title"))
        await self.household.async_update_settings({"messages_fewer": sorted(self.fewer | {which})})

    def to_store(self) -> dict[str, Any]:
        return {"sent_evening": self.sent_evening, "budget": self.budget, "log": self.log[-LOG:], "swiped": self.swiped}

    def load(self, data: Mapping[str, Any] | None) -> None:
        if not isinstance(data, Mapping):
            return
        sent = data.get("sent_evening")
        self.sent_evening = sent if isinstance(sent, str) else None
        budget = data.get("budget")
        self.budget = {str(k): int(v) for k, v in budget.items()} if isinstance(budget, Mapping) else {}
        swiped = data.get("swiped")
        self.swiped = (
            {str(k): [str(d) for d in v if isinstance(d, str)] for k, v in swiped.items() if isinstance(v, list)}
            if isinstance(swiped, Mapping)
            else {}
        )
        log = data.get("log")
        self.log = [item for item in log if isinstance(item, dict)][-LOG:] if isinstance(log, list) else []
