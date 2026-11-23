"""Whether the house's meter counts the cars (2.5.0b77).

Pure Python, no Home Assistant. Most homes have one meter for everything: the
grid's power then rises by what a charger draws, and the house is the grid
minus the cars. Some have the charger on a meter of its own: then nothing is to
be taken off. EV Planner finds out by itself: when a charger starts or stops
(a step of 1.5 kW or more), the house's reading a minute before is compared
with the one two to four minutes after. Three steps that agree decide it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

# The house's meter counts the cars: "auto" (as learned, yes until then), "yes" or "no".
INCLUDES_AUTO = "auto"
INCLUDES_YES = "yes"
INCLUDES_NO = "no"
INCLUDES_OPTIONS = (INCLUDES_AUTO, INCLUDES_YES, INCLUDES_NO)

# A charger's step that counts (kW), how near the house's step must be to it (a share of it), and how many agree.
MIN_STEP_KW = 1.5
MATCH = 0.25
VOTES = 3
# The house's reading after a step: from two minutes on (the meters report at their own pace), at most four.
SETTLE = timedelta(minutes=2)
SETTLE_MAX = timedelta(minutes=4)
# The reading before a step: at most this old.
BEFORE_MAX = timedelta(minutes=2)


def vote(house_step: float, cars_step: float) -> bool | None:
    """What one step says: True (the house rose with the cars), False (it stayed), None (it says nothing)."""
    if abs(cars_step) < MIN_STEP_KW:
        return None
    if abs(house_step - cars_step) <= MATCH * abs(cars_step):
        return True
    if abs(house_step) <= MATCH * abs(cars_step):
        return False
    return None


def includes(chosen: Any, learned: bool | None) -> bool:
    """The house's meter counts the cars: as chosen, else as learned, else yes (the most common)."""
    if chosen == INCLUDES_YES:
        return True
    if chosen == INCLUDES_NO:
        return False
    return learned is not False


@dataclass(slots=True)
class MeterWatch:
    """Watches the chargers' steps against the house's meter, once a minute."""

    learned: bool | None = None
    votes: list[bool] = field(default_factory=list)
    # The last reading: when, the house (cars included, if it counts them) and the chargers.
    _last: tuple[datetime, float, float] | None = None
    # A step being watched: when, the house and the chargers before it, the chargers after it.
    _step: tuple[datetime, float, float, float] | None = None

    def add(self, now: datetime, house: float | None, cars: float | None) -> bool:
        """One reading; True when what is learned changed."""
        if house is None or cars is None:
            self._last = self._step = None
            return False
        changed = False
        if self._step is not None:
            at, house_before, cars_before, cars_after = self._step
            moved = abs(cars - cars_after) > 0.5 * abs(cars_after - cars_before)
            if moved or now - at > SETTLE_MAX:
                self._step = None  # the chargers moved again, or too late: this step says nothing
            elif now - at >= SETTLE:
                self._step = None
                found = vote(house - house_before, cars - cars_before)
                if found is not None:
                    changed = self._count(found)
        elif self._last is not None:
            when, house_last, cars_last = self._last
            if abs(cars - cars_last) >= MIN_STEP_KW and now - when <= BEFORE_MAX:
                self._step = (now, house_last, cars_last, cars)
        self._last = (now, house, cars)
        return changed

    def _count(self, found: bool) -> bool:
        self.votes = [*self.votes, found][-VOTES:]
        if len(self.votes) == VOTES and all(v == found for v in self.votes) and self.learned is not found:
            self.learned = found
            return True
        return False

    def to_store(self) -> dict[str, Any]:
        return {"learned": self.learned, "votes": list(self.votes)}

    def load(self, data: Any) -> None:
        if not isinstance(data, dict):
            return
        learned = data.get("learned")
        self.learned = learned if isinstance(learned, bool) else None
        votes = data.get("votes")
        self.votes = [v for v in votes if isinstance(v, bool)][-VOTES:] if isinstance(votes, list) else []
