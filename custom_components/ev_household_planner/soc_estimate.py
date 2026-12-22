"""The car's charge level estimated between late readings (GitHub #52, 2.5.2b33; rule 40).

A car whose level comes late (VW Group's EU Data Act: 15 minutes to hours old) would charge past its target before the
reading shows it. While it charges, EV Planner counts what its charger gives (the charger's energy meter, else its
power, else the car's power). A level that comes refers to a moment before it came: the reading's own time, when it has
one, else when it came less the sensor's delay (learned from the charges, else the integration's). The estimate is
that level and what the charger gave since that moment, into the battery at the efficiency, over the battery's size.
It is shown as "ca." and used to stop at the target, and a new reading puts it right.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
import statistics
from typing import Any

from homeassistant.core import State
from homeassistant.util import dt as dt_util

# The level is estimated when the reading's moment is at least this old (s) and its delay longer; below that the
# reading is as good as live.
EST_AFTER_S = 300.0
# And when the charger gave at least this much since it (kWh).
EST_LEAST_KWH = 0.1
# What is kept of the charger's count (s), and the most a delay is believed to be (s).
LOG_KEEP_S = 12 * 3600.0
MOST_LAG_S = 6 * 3600.0
# Only a level that comes this late (s: as learned, else its integration's) is estimated; one sooner is as good as
# live (a car that reports each per cent within minutes). VW Group's EU Data Act always.
LATE_S = 600.0
LATE_PLATFORMS = ("cupra_eu_data_act",)
# The delays learned from the charges: the newest this many, their middle one used.
LAGS_KEPT = 5
# A reading's own time, as integrations write it in its attributes.
TIME_ATTRIBUTES = ("data_timestamp", "timestamp", "measured_at", "last_updated", "updated_at", "last_update", "time")


def reading_time(state: State | None, arrived: datetime) -> datetime | None:
    """The moment a reading refers to, when the reading says it (an attribute with a time no later than now)."""
    if state is None:
        return None
    for key in TIME_ATTRIBUTES:
        raw = state.attributes.get(key)
        moment = raw if isinstance(raw, datetime) else dt_util.parse_datetime(str(raw)) if raw else None
        if moment is None:
            continue
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt_util.get_default_time_zone())
        if moment <= arrived and (arrived - moment).total_seconds() <= MOST_LAG_S:
            return moment
    return None


@dataclass(slots=True)
class SocEstimate:
    """The charger's count while the car is plugged in, the last reading and its moment, and the learned delay."""

    kwh: float = 0.0
    log: list[tuple[float, float]] = field(default_factory=list)  # (epoch, kWh so far)
    ref: tuple[float, float, float] | None = None  # (level, its moment, kWh at that moment)
    arrived: float | None = None
    # Where a charge began from a level that stood still: (level, kWh then), for learning the delay.
    anchor: tuple[float, float] | None = None
    lags: list[float] = field(default_factory=list)
    value: float | None = None
    counting: bool = False  # the charger's count is there (a meter or a power)

    @property
    def lag(self) -> float | None:
        """The delay learned from the charges (s), or None."""
        return statistics.median(self.lags) if self.lags else None

    def add(self, t: float, kwh: float, since: float | None = None) -> None:
        """What the charger gave from ``since`` (the last count) to ``t``."""
        if kwh < 0:
            return
        if not self.log or (since is not None and since > self.log[-1][0]):
            self.log.append((since if since is not None and since < t else t - 60.0, self.kwh))
        if kwh > 0 and self.anchor is None and self.ref is not None and self.kwh - self.ref[2] < 1e-6:
            # A charge begins while the level stood still: what the readings rise from.
            self.anchor = (self.ref[0], self.kwh)
        self.kwh += kwh
        self.counting = True
        self.log.append((t, self.kwh))
        cut = t - LOG_KEEP_S
        while len(self.log) > 2 and self.log[0][0] < cut:
            del self.log[0]

    def at(self, t: float) -> float:
        """The count at moment ``t`` (between two minutes: in proportion)."""
        if not self.log or t >= self.log[-1][0]:
            return self.kwh
        if t <= self.log[0][0]:
            return self.log[0][1]
        times = [item[0] for item in self.log]
        i = bisect_left(times, t)
        (t0, k0), (t1, k1) = self.log[i - 1], self.log[i]
        return k0 + (k1 - k0) * ((t - t0) / (t1 - t0) if t1 > t0 else 1.0)

    def when(self, kwh: float) -> float | None:
        """The moment the count reached ``kwh`` (None: not in what is kept)."""
        prev: tuple[float, float] | None = None
        for t, k in self.log:
            if k >= kwh:
                if prev is None or k <= prev[1]:
                    return t
                return prev[0] + (t - prev[0]) * (kwh - prev[1]) / (k - prev[1])
            prev = (t, k)
        return None

    def reading(
        self, level: float, arrived: float, moment: float | None, table_lag: float, capacity: float, efficiency: float
    ) -> None:
        """A new level, and the moment it refers to: its own time when it has one; else when it came less the learned
        (else the integration's) delay, but no later than when what the charger gave would have brought the level
        there (an old reading that comes again moves nothing back). A reading after the charger stopped, from after
        the last of it, is the level as it is. A level that rose since a charge began from one that stood still
        teaches the delay."""
        prev = self.ref
        charging = (
            bool(self.log)
            and arrived - self.log[-1][0] <= 180
            and len(self.log) > 1
            and (self.log[-1][1] > self.log[-2][1])
        )
        if self.anchor is not None and capacity > 0 and moment is None and charging:
            start, start_kwh = self.anchor
            if level > start:
                reached = self.when(start_kwh + (level - start) * capacity / (100 * efficiency))
                if reached is not None and 0 <= arrived - reached <= MOST_LAG_S:
                    self.lags = [*self.lags, arrived - reached][-LAGS_KEPT:]
                # Only the first rise of a charge: later ones carry the efficiency's error with them.
                self.anchor = None
        if moment is None:
            moment = arrived - (self.lag if self.lag is not None else table_lag)
            still = self.at(moment) >= self.kwh - 1e-6  # nothing given since: the level as it is
            if prev is not None and capacity > 0 and not still:
                if level <= prev[0]:
                    implied = prev[1]
                else:
                    reached = self.when(prev[2] + (level - prev[0]) * capacity / (100 * efficiency))
                    implied = reached if reached is not None else moment
                moment = max(prev[1], min(moment, implied))
                if level < prev[0]:
                    level = prev[0]
        self.ref = (level, moment, self.at(moment))
        self.arrived = arrived
        if self.kwh - self.ref[2] < 1e-6:
            # Nothing given since its moment: the level stands; the next charge rises from it.
            self.anchor = None

    def late(self, table_lag: float, platform: str | None = None) -> bool:
        """The level comes late enough to be estimated: as learned, else as its integration has it."""
        lag = self.lag if self.lag is not None else table_lag
        return lag >= LATE_S or platform in LATE_PLATFORMS

    def estimate(
        self,
        now: float,
        capacity: float,
        efficiency: float,
        table_lag: float,
        limit: float | None = None,
        *,
        late: bool = True,
    ) -> float | None:
        """The level now, or None when the reading is as good as live (or there is nothing to count by); never over
        the car's own limit (it stops there)."""
        self.value = None
        if self.ref is None or not self.counting or capacity <= 0 or not late:
            return None
        level, moment, kwh = self.ref
        given = self.kwh - kwh
        lag = self.lag if self.lag is not None else table_lag
        if given < EST_LEAST_KWH or now - moment < max(EST_AFTER_S, lag):
            return None
        top = 100.0 if limit is None or not 0 < limit <= 100 else max(level, limit)
        self.value = min(top, level + given * efficiency / capacity * 100)
        return self.value

    def unplugged(self) -> None:
        """The cable is out: the count starts over (the learned delay is kept)."""
        self.kwh, self.log, self.ref, self.arrived, self.anchor, self.value, self.counting = (
            0.0,
            [],
            None,
            None,
            None,
            None,
            False,
        )

    def to_dict(self) -> dict[str, Any]:
        return {"lags": [round(lag, 1) for lag in self.lags]}

    @classmethod
    def from_dict(cls, data: Any) -> SocEstimate:
        if not isinstance(data, Mapping):
            return cls()
        lags = [float(v) for v in data.get("lags") or [] if isinstance(v, int | float) and 0 <= v <= MOST_LAG_S]
        return cls(lags=lags[-LAGS_KEPT:])
