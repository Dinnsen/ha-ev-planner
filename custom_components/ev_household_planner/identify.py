"""EV Planner: reference model for "where is the car, is it plugged, does energy flow, who is at which charger,
may EVP start/stop it".

Pure Python, deterministic, no Home Assistant imports. See model_spec.md for the rules; every rule below carries the
rule id of model_onepage.md ([R1], [W3], [N1] ...). History: model_before_revision.py (first red team),
model_before_simplify.py, model_before_revision2.py, model_before_d7.py, model_before_revision3.py,
model_before_revision4.py (D8-D11), model_before_revision6.py (the question-based model, last version with questions).

Revision 6 (owner decision D12, 16/12): EV Planner never asks "which car?" or "where?". It decides by itself from the
sensors and the setup (the D12 defaults, rules N1-N4), corrects itself from evidence (N5), and where it cannot know it
keeps its hands off the uncertain car and charger and shows why (log kind 'hands_off'). The only human input left is a
manual correction on the charger's page in the panel (rule N6), modelled as the 'answer' signal with 'panel': True.

Revision 7 (red team 6, root causes A-F and Z21; model_before_revision7.py is the version before; still 35 rules):
  A  N1's car side is only an assumption (CarSession.by == 'assumed', shown "probably", never acted on) until its
     charger shows the energy the car says it draws (_charger_side: confirmed) or shows a car (the charger decides).
  B  at a place with other charge points a fit proves nothing while a silent household car may be the one (_default);
     W1 also excludes by polled power held over two reports (_held); an older "not charging" is waited for and the
     idle-while-flowing evidence is remembered for the plug-in (_idle_while_flowing, N5).
  C  a car whose location is unknown now (or newest elsewhere) is no "here" after the location's lag (_default).
  D  D5's suspension counts once the car's "unplugged" has lasted SETTLE; D5's end at a charger without a plug entity
     keeps EVP's pause until the charger is decided again (keep_off, A5), at most until the "unplugged" held lag+SETTLE.
  E  K3 (_late_change) not where a charge point EVP does not see can explain the plug-in, nor while the charger's
     energy never stopped; the reopened window starts at that car's plug-in.
  F  a suspended pairing whose car cannot confirm it keeps the plan's lever at most the car's lag + SETTLE (_owner_ends).
  Z21 several cars and chargers at one place: the one consistent assignment decides (_joint, N1).
  Also: the car assumed in a charger when it shows a car has told for that plug-in (A3, never held); where another
  charge point is declared, an exact plug-in is no proof while a silent household car may be the one (W3).

Revision 7b (17/12; model_before_revision7b.py is the version before; still 35 rules): D12's own-lever clause restored.
  N1/A1  a car that reports plugged in itself (a sensor that also says so while not charging), whose own location says
     it is at a household place, and that may still be in an EVP charger there that cannot confirm it yet (the charger
     it is assumed in, its own pairing while not confirmed, or a charger there that shows a car and is still deciding,
     whose plug-in its own plug-in edge fits) follows its plan through its OWN lever at once (may_control ->
     ("car", "own_lever"), _own_lever_ok, _own_lever_at): a resumable stop, never a probe, never the charger's lever.
     Its charger side stays what it was (an assumption is shown "probably", not firm; the charger side decides).
  A  the assumption is no longer confirmed by the charger's energy while EVP's own lever has stopped that car (its
     "charging" is then from before the stop took effect); the charger side decides (N1-N5).
  D8 a start or stop through a car's own lever, sent while it may be in a charger (own_cmds), is EVP's own at that
     charger (_evp_caused): the energy after it is no new car (K3).
  Accepted risk (owner, D12): such a car on a neighbour's charger inside its home geofence is stopped there by its own
  plan (harness marker D12a, red team 6 Z19).

Revision 8 (17/12; model_before_revision8.py is the version before; still 35 rules, A1/A5/W1 reworded):
  A1/A5  a charger that shows a car EVP has not decided yet, where every household car that may be the one in it
     (_plan_candidates) has the plan "pause" and the D12 defaults rule a guest out (_no_guest: a candidate that reports
     told its plug-in at a place without a declared other charge point, or every candidate reports nothing and no
     reporting car may be plugged in there), follows that plan by the charger's own pausing lever (_plan_all_step,
     reason 'plan(all)'); never a stop that ends the session, never a start, never against someone else (A4). Its owner
     (all_for) ends when the charger is decided, the session ends, a candidate's plan changes or a guest becomes
     possible; then the lever is given back unless a decided car's plan or the hold takes it over. Not while a
     candidate that reports has its own pausing lever: it follows its plan by that lever, and its stop is N5's evidence.
  W1/N4  the power comparison has had its chance when the car's own change to drawing and the charger's energy both lie
     in the charger's plug-in window, at the same moment and power (_pending): no wait for the car's lag.

Revision 9 (red team 7, R1-R15; model_before_revision9.py is the version before; still 35 rules, none added):
  A5 (R4)  the pause kept after D5 (keep_off) ends, at the latest, when the plan of the car it was kept for, or of any
     household car that may be in that charger, no longer says "pause": a kept pause always yields to the plan's charge.
  W1 (R1)  a hint ("another plug-in moment") never shadows a fact (power, a reported "unplugged"); a live power
     difference is waited for until each side counts for the plug-in.  (R2) a push power with a lag above SETTLE holds
     once its silence counts (lag + SETTLE).  (R13) revision 8's shortcut ("the comparison has had its chance") before
     the slower sensor's lag only for a live car power or when the car's own plug-in fits the charger's too.
  K3/N1 (R3)  at a charger that cannot see a change of car, a household car's plug-in clearly after the session's is
     taken (K3 reopening, N1 default) only with a sign at the charger: energy that started again since, not by EVP, or
     EVP itself holds the charger off (then no energy can show). Revision 7 E's guard now holds for every re-decision.
  N1 (R7)  elimination (_joint) remembers every energy start a car reported since its plug-in (EVP's own stop no longer
     hides one).
  A1 (R5)  _no_guest skips a reporting car that is firmly in another household charger.  (R6) a candidate's own lever
     counts only if A1 could ever let EVP use it (own location, not a phone; a plug state of its own).  (R14) a LATE
     charger whose session shows no car now cannot confirm a returning car yet: its own lever may act.
  W3 (R8)  a card of car x counts neither for x nor against the others while x's own live plug sensor says "not
     plugged" (until its lag + SETTLE has passed the card waits; then the car's own report beats the card).
  N4 (R11) a decided "guest/unknown" label stays while the defaults cannot take an exact plug-in (only a card replaces it).

Revision 13 (red team 11, roots A-N; model_before_revision13.py is the version before; still 35 rules, none added):
  R1 (A)   a car's own value back after its entity's own unavailability counts from its return (Reading.of_car); a
     power/charging value back less than SETTLE ago cannot rule the car out yet (N4), and a "not charging" new since the
     gap waits for the charger's report SETTLE after it (N5).   R4 (B) a plug state derived from a charging state is
     unknown while that is.   K2 (F) a pairing whose car's own cable entities are all unknown now (_mute) yields to
     another household car's own plug-in there; (C) not while another energy-only charger here could still show it, or
     N1 assumes it there; (K) a silent car's ended pairing is decided again before a lever is given back.   K3 (G) a
     dormant session's gap counts as a guest's does (never HA's restart; after a loss only with a change of energy);
     (M) a live "no car" during a guest's/allowed/undecided session, then "car", is a sign however short.   N4 (L) a
     charging state unknown while the car's power is known lets the car tell.   A3 (N) a plug-in from before the car's
     latest "unplugged" tells nothing.   P3 self-test car_silent (24 h, self-test only).

Revision 14 (red team 12, roots A-I; model_before_revision14.py is the version before; still 35 rules, none added):
  W3 (A-C) a card is a hint that never overrides or pre-empts a car's own report (_card_doubted): it waits while its
     car's newest location says elsewhere (lag + 2 x SETTLE); it does not count while its car's own plug-in fits
     another open charger's and not this one's, nor while another car's own plug-in fits this one's and no other's,
     nor against another car's exact plug-in here. An unmapped card names no household car (no "foreign by card", no
     exclusion); at the decision time it rules out for N1 only a reporting car whose own plug-in is another moment.
  K2 (D)   _mute: a car whose cable entities are unknown now and whose power does not show it drawing cannot confirm
     its pairing; such a pairing (K2's "cannot confirm by itself") also ends at the car's own stable location, new since
     the pairing, that says it is not at that place (the charger waits for a sign of a new car, K3).
  K3/A3 (E) the told car carries over to the session re-opened by an energy restart (D7a), as after a gap, while it is
     still plugged in by the same plug-in.
  N5 (F)   a car's power or charging reading counts for "charges elsewhere" from its first report after it was unknown,
     also after HA's restart (max(first1, since)).
  N1/A1 (G) _may_show_later: no single-candidate default and no pause for every candidate while another charger at the
     place has not said "no car" by a report seen after the car's plug-in; _joint needs that "no car" seen after.
  N1 (H)   the elimination decides once the car it gives this charger has had its own chance; another car's pending
     location (taken both ways) or power comparison is not waited for; N5's "not charging" evidence that a push
     source's silence completes gets an evaluation then (_after); A3/N1 (_fits_plugin) an energy start of the car since
     its plug-in that fitted stays a fit (EVP's own pause no longer undoes it).
  I is not changed (a second refresh was tried and measured; see revision14_results.md).

Revision 15 (red team 13, roots A, A2, B1, B2, C, D, E, F, G, I; model_before_revision15.py is the version before; still
35 rules, none added):
  K4 (A, A2) the lever state EVP wants is a standing intention (_back, _reissue_step): a charger, or a car whose own
     lever EVP uses (its lever entity back from "unavailable"; else its cable entities back from all unknown), that is
     back gets again every command that may not have reached it, both directions; also a charger whose relay state still
     shows the state from before the command once it had its time; at most 3 re-sends, then the finding command_lost.
  D8/A6 (B1, B2) a guard step that does not lift 0 A (nor EVP's own pause on that lever) is no EVP start; a command for a car that has reported "unplugged"
     starts nothing of it (left_cmds).   C1/S2 (D) an energy-first session starts after the plug entity's own "no car"
     (_no_car_bound).   A3 (E) a W1 fact ends "told".   K1 (G) a new cable value cut by "unknown" stands after SETTLE
     (Reading.cut).   N1 (C) a charger unknown now cannot show a car (the car is assumed there).   N4 (I) the car-side
     confirmation waits while a power/charging sensor is unknown; P3 entity_unknown.
  N5/W1/A1/N1 (F) evidence is taken at every evaluation (also from energy that just stopped, _idle_until_stop) and
     remembered for the car's plug-in; a car that drew live before the charger's live "no car" is not in it; a car's
     power that held through EVP's charger command counts; the first own-lever stop of a live car waits (bounded) for
     its evidence, one car at a time (_evidence_due); the defaults do not take a paused car with its own pausing lever
     before that lever stopped it and the stop had its time, unless its exact plug-in fits (_default); L3 keeps the
     place shown while the location is unknown.

Use:
    m = Model(profile)
    m.feed(t, signal)          # one reading, command result, panel correction or restart
    m.advance(t)               # let time pass to t (timers are derived from the sensors' lags)
    m.snapshot()               # conclusions now, per car and per charger
    m.log                      # every conclusion with the signal it came from
    m.actions                  # what EVP did (command, hold, refresh)

Signals (dicts):
    {'k': 'car', 'id': X, 's': 'plug'|'charging'|'power'|'soc'|'location'|'dc', 'v': value,
     'obs_from': t (optional: a refresh answered, value observed after this), 'observed_at': t (optional: stale data)}
        plug: True/False/None; charging: 'charging'|'idle'|'withheld'|'disconnected'|'v2l'|None;
        power: (kW, phases or None) or None; soc: float or None; location: site id | 'away' | None; dc: True/False/None
    {'k': 'poll', 'id': X, 'items': [car signals]}            # one poll of a polled car
    {'k': 'charger', 'id': C, 's': 'plug'|'power'|'flow'|'identity'|'lever', 'v': value}
        plug: True/False/None/'maybe'; power: (kW, phases or None)/None; flow: True/False/None (status word);
        identity: car id | 'unknown_card' | None; lever: 'on'|'off' (state of the charger's own on/off, e.g. a relay)
    {'k': 'meter', 'id': S, 'v': (phases, amps) | 'quiet' | None}
    {'k': 'plan', 'id': X, 'v': 'charge'|'pause'|None}       # what the planner wants for car X
    {'k': 'guard', 'id': C, 'v': amps | None}                  # supply guard sets / lifts a limit (EVP's own lever)
    {'k': 'answer', 'charger': C, 'v': v, 'panel': True}      # [N6] a manual correction on the charger's page:
                                                               # a car id, 'guest', 'allow' or 'none' (no car here)
                                                               # (the old form {'q': 'which:C:...'} is still read)
    {'k': 'restart'}                                           # HA restart: every reading unknown, memory kept
    {'k': 'late', 'since': t}                                  # EVP's own timer fired late: HA stalled since t (C2)
    {'k': 'pair', 'car': X, 'charger': C}                      # restored pairing from storage (before a restart)
"""
from __future__ import annotations

from dataclasses import dataclass, field

# --- the only constants (S0). Everything else comes from the sensors' own lag. ---
SETTLE = 30.0       # s: a plug-in needs this long before a car or an EVSE shows it (refresh delay, ramp-up)
FLOW_KW = 0.5       # kW: energy flows
TRICKLE_KW = 0.1    # kW: below this nothing flows; between: trickle (12 V top-up, standby)
MATCH_TOL = 0.25    # power of car and charger agree within 25 % (used only to EXCLUDE a car, never as evidence)
INF = float("inf")
STUCK_S = 6 * 3600.0  # s: self-test only (D7): a charger that says "car" this long with no energy and none of our cars
                      # is reported ("check the status sensor"). It changes nothing EVP decides (no model timer, T1).
SILENT_S = 24 * 3600.0  # s: self-test only (revision 13, F): a car whose own entities have all been unknown this long is
                        # reported ("removed or sold?"). It changes nothing EVP decides (no model timer, T1).

# Owner decisions still in force (decisions.md):
#   D4: with "Hold the charger until the car is known" on, the hold starts as soon as no household car can still
#     identify the car by its own plug-in (a live car's lag + SETTLE after the charger's plug-in).
#   D5: at a charger whose live plug entity saw no unplug, a car's "unplugged" only suspends the pairing until the car
#     says "plugged" again (or something speaks against it); without such a plug entity it ends the pairing.
#   D7/D7a: "No car here" (now a panel correction, D6) ends the session with no car; a status stuck at "car" is a
#     self-test finding (selftest()). Where the charger cannot see a change, a new sign of a car starts a new plug-in.
#   D8/D8a: EVP's own stop and start of a socket that cannot see cars (plan, guard, solar, a restart) is no stop: the car
#     charging after it is the same car (accepted risk: a car swapped or gone while EVP held the socket off).
#   D9: during a gap of its charger the pairing is "not confirmed" (lever kept); back, it is confirmed again at once
#     when nothing shows a change (K5).
#   D10: a correction in the panel; a car's own later report that it is elsewhere wins over a correction naming it.
#   D2: a SoC rise only labels the charger "probably <car>".
#   D12 (revision 6) replaces the questions of D1, D3, D7 and D11: the defaults N1-N4 of model_onepage.md decide, the
#     evidence (N5) corrects, and where neither can, EVP keeps its hands off (shown, not asked). N3's setting "Only our
#     cars use this charger" is gone (D1 does what it did), and so is D11's special case (D1 covers it).


def _live(sen):
    """[P1/P3] A sensor is live when it pushes changes and its lag is at most SETTLE; anything slower counts as polled."""
    return bool(sen is not None and sen.push and sen.lag <= SETTLE)


def _narrow(sen, e):
    """[C2] A plug-in window is exact ("narrow") when a live sensor saw the change (no gap before it)."""
    return bool(_live(sen) and e[0] > -INF and e[1] - e[0] <= sen.lag + SETTLE)


@dataclass
class Sensor:
    lag: float = 5.0        # s: a change reaches HA within this (worst case of the integration's modes)
    push: bool = True       # the integration pushes changes (iot_class *_push): silence means "unchanged"


@dataclass
class CarProfile:
    id: str
    plug: Sensor | None = None
    plug_only_with_energy: bool = False      # car says "plugged" only while energy flows (some Stellantis)
    charging: Sensor | None = None
    power: Sensor | None = None
    soc: Sensor | None = None                # None: manual SoC (never evidence)
    location: Sensor | None = None
    location_proxy: bool = False             # a person's phone, not the car: never evidence
    location_home: str | None = None         # [R5] a binary "at home" entity (Teslemetry located_at_home): it names only
                                             # this site; its "away" means "not at <site>", nothing about other places
    dc: bool = False                         # the car says DC / fast charger
    refresh_s: float | None = None           # a refresh button answers within this
    lever: dict | None = None                # {'start': bool, 'stop': bool, 'stop_effect': 'pause'|'limit'|'unreliable'}


@dataclass
class ChargerProfile:
    id: str
    site: str
    plug: Sensor | None = None               # plug/status entity, mapped to car / no car / unknown / maybe
    power: Sensor | None = None
    status_flow: bool = False                # a status word says "charging" (no power entity)
    pause: str | None = None                 # 'resumable' | 'ends' (ends the session) | 'cut' (relay) | None
    start: bool = False
    latency: float = 10.0                    # s: a command takes effect within this
    identity: bool = False                   # RFID card / token mapped to cars
    budget: tuple | None = None              # (pauses, window s) the lever accepts
    status: Sensor | None = None             # a status word (charging / not charging) without plug or power entity
    hold_unknown: bool = False               # setting "Hold the charger until the car is known" (A3)
    open_place: bool = False                 # setting: anyone may charge here, never held


@dataclass
class SiteProfile:
    id: str
    meter: str | None = None                 # 'per_phase' | 'total' | None
    meter_lag: float = 5.0
    all_behind_meter: bool = False           # declaration: every EVSE at this place is behind the meter
    other_charge_points: bool = False        # [N1] setup: the household also charges here on a charge point EVP does
                                             # not see (a granny cable, a second wallbox): "plugged in here" alone
                                             # then places no car in an EVP charger (its own plug-in must fit)
    meter_signed: bool = False               # the meter tells import from export (signed), or the place cannot
                                             # export (no PV): only then can "no step" mean "not our supply" (F9)


@dataclass
class Profile:
    sites: dict
    cars: dict
    chargers: dict


# ----------------------------------------------------------------------------------------------------------------
# S1. Readings: every signal becomes (value, observed interval). Unknown is unknown, never a value.
# ----------------------------------------------------------------------------------------------------------------
class Reading:
    def __init__(self, lag=5.0, push=True, sampled=False):
        self.lag, self.push, self.sampled = lag, push, sampled
        self.value = None          # value now (None = unknown now)
        self.known = None          # last known value (kept through unknown)
        self.obs0 = -INF           # last report of the known value: observed somewhere in [obs0, obs1]
        self.obs1 = -INF
        self.first1 = -INF         # first report time of the current known value
        self.edge = None           # (w0, w1): the change to the current known value happened in here
        self.gap = False           # was unknown since the last known report
        self.stale = False         # last report carried an old data timestamp
        self.since = -INF          # available (known) since
        self.unk_at = -INF         # [R1] became unknown at (an entity, not HA, went away)
        self.ret_at = -INF         # [R1] first report after it was unknown (revision 3: SETTLE counts from here)
        self.restored_before = -INF  # [R1] HA restarted then: a data time before it is a restored (old) state
        self.data_t = -INF         # [R1] newest data time this entity has reported
        self.pending = None        # [R1] a value seen within SETTLE after unknown: unknown until then
        self.arr = -INF            # [R1] when the latest report arrived (its data time may be old)
        self.prev = None           # the known value before the latest change (revision 9: a power step, K3)
        self.prev_first1 = -INF    # its first report (revision 10, R3: a difference that held before a command)
        self.of_car = False        # [R1] revision 13: a car's own entity (set by the model)
        self.keep_cut = False      # [K1] revision 15 (G): a car's cable entity: a new value cut by "unknown" stands
        self.cut = None            # [K1] (report time, state) of such a value, restored SETTLE after its report
        self.pend_derived = False  # [R1] revision 16 (C7): the held-back value is a derived plug state
        self.woke_edge = False     # [C2] revision 16 (C3): the current edge was bounded by a wake report (not exact)
        self.woke = False          # [C2] revision 16 (C3): set by the model before a car's report: its cable entity was
                                   # unknown while the car's own lever entity stayed available (asleep, not away)

    def update(self, t, v, obs_from=None, observed_at=None, lag=None, late=None, derived=False):
        # [R1-R3]; late: HA itself was late since then (C2, revision 3: the report may have waited in its queue)
        lag = self.lag if lag is None else lag
        if v is None:
            if self.keep_cut and self.cut is None:
                # [K1/R1] revision 15 (G): a new value of the car's cable entity (held back by R1, or younger than
                # SETTLE) that is followed only by "unknown" (the car falls asleep) is its newest real report: nothing
                # contradicted it, so it stands once SETTLE has passed since it was reported (settle())
                if self.pending is not None:
                    p_, self.pending = self.pending, None
                    ua, self.unk_at = self.unk_at, -INF
                    self.update(p_[0], p_[1], p_[2], p_[3], lag=p_[4])
                    self.unk_at = ua
                    self.cut = (p_[0], self._state())
                elif self.value is not None and self.prev is not None and self.value != self.prev and \
                        t - self.first1 < SETTLE:
                    self.cut = (self.first1, self._state())
            if self.value is not None:
                self.gap = True
                self.unk_at = t
            self.value = None
            self.pending = None
            return False
        self.cut = None                       # (a report: nothing is restored)
        if self.unk_at > -INF and self.ret_at < self.unk_at:
            self.ret_at = t                   # [R1] the entity is back (revision 3, F5: SETTLE counts from its return)
        if self.unk_at > -INF and t < self.ret_at + SETTLE and v != self.known:
            # [R1] right after the entity was unknown (a reload: a template's default; a status replay after a WiFi
            # loss) a new value is not yet one
            self.pending = (t, v, obs_from, observed_at, lag)
            self.pend_derived = derived
            return False
        if not (derived and self.pending is not None and not self.pend_derived):
            self.pending = None               # (revision 16, C7: a value held back from the entity's own report is
                                              # cleared only by a report of that entity, never by a plug state derived
                                              # from the car's power or charging state, which may describe an earlier
                                              # moment; it settles as reported)
        self.arr = t
        if observed_at is not None and observed_at > t:
            observed_at = None                # [R1] a data time in the future (a clock or DST error) is the report time
        if observed_at is not None:
            prev, self.data_t = self.data_t, max(self.data_t, observed_at)
            if observed_at <= prev and v == self.value and observed_at > self.restored_before:
                return False                  # [R3] the same data again (a duplicate): it never makes a value older
            if observed_at >= t - lag - SETTLE and observed_at > prev and observed_at > self.restored_before:
                observed_at = None            # [R1] revision 3 (F7): data is old only when its time is not newer than
                                              # the entity's previous data, more than lag + SETTLE before it arrived,
                                              # or from before HA's restart (a restored state); else the report time
                                              # counts (a cloud clock a little behind)
        end = observed_at if observed_at is not None else t
        start = observed_at - lag if observed_at is not None else (obs_from if obs_from is not None else end - lag)
        start = min(start, end)
        if late is not None and observed_at is None:
            start = min(start, late - lag)    # [C2] it may have been observed any time since HA fell behind
        changed = self.known is not None and v != self.known
        if changed:
            self.prev, self.prev_first1 = self.known, self.first1
        if self.known is None or changed:
            w1 = end
            if self.known is None:
                w0 = -INF
            elif (self.gap and not self.woke) or not self.push:
                w0 = self.obs0                # the old value was seen somewhere in its report's window
                                              # (revision 16, C3: not for a live car that was asleep, not away: a
                                              # car's cable does not change without waking it, and a live car reports
                                              # the change within its lag once awake, cars.md 2.2)
            else:
                w0 = max(self.obs0, end - lag)  # a live source reports a change within its lag
                if late is not None and observed_at is None:
                    w0 = max(self.obs0, min(w0, late - lag))   # [C2] unless HA was late: then since it fell behind
            self.edge = (w0, w1)
            self.woke_edge = bool(self.gap and self.woke and self.push and self.known is not None)
            # (revision 16, C3: a window bounded by the wake is no moment a sensor saw: never an exact plug-in, C2)
            self.first1 = end
        elif self.gap and self.unk_at > -INF and observed_at is None and self.of_car:
            # [R1] revision 13 (A): a car's same value back after the entity's own unavailability (a software update,
            # a cloud gap) is a new observation: it counts from its return, nothing from before the gap is current
            # (an HA restart is no unavailability of the entity: D8; a charger's return is K5's, D9; revision 14, F:
            # N5 counts a car's energy reading from its first report after HA's restart, _charges_elsewhere)
            self.first1 = end
        elif not self.gap and observed_at is None and not self.stale:
            start = max(start, self.obs0)     # F14: a re-report never moves the observation start backwards
            per = end - self.obs1
            if self.sampled and self.push and SETTLE <= per <= self.lag:
                # [R2/W1] revision 10 (R7): a push power that re-sends its unchanged value every `per` s (a sample,
                # OCPP MeterValues) reports a change within its lag, so a sample is at most lag - per old when it
                # arrives (doubled for the jitter of the arrival times)
                start = max(start, end - 2.0 * (self.lag - per))
        if self.value is None:
            self.since = t
        self.value, self.known = v, v
        self.obs0, self.obs1 = start, end
        self.gap = False
        self.stale = observed_at is not None
        return changed

    def settle(self, now):
        """[R1] A value held since the entity came back becomes the value SETTLE after it was unknown."""
        if self.pending is not None and now >= self.ret_at + SETTLE:
            p, self.pending, self.unk_at = self.pending, None, -INF
            self.update(*p[:4], lag=p[4])
        if self.cut is not None and self.value is None and now >= self.cut[0] + SETTLE:
            # [K1] revision 15 (G): the newest real report, followed only by "unknown", stands
            for k, v in self.cut[1].items():
                setattr(self, k, v)
            self.cut, self.gap, self.unk_at, self.since = None, False, -INF, now

    def _state(self):
        return {k: getattr(self, k) for k in ("value", "known", "obs0", "obs1", "first1", "edge", "prev",
                                              "prev_first1", "stale", "arr", "data_t")}

    def sure_since(self, now):
        """[R2] Latest instant at which the current value is certain."""
        if self.value is None:
            return -INF
        if self.push and not self.stale and self.since <= self.obs1:
            return max(self.obs0, now - self.lag - SETTLE + 1e-6)   # (1e-6: due times are computed the other way)
        return self.obs0

    def after(self, t_event, now):
        """[R2] S1 freshness rule: the value counts for an event only if it was observed after the event."""
        return self.value is not None and self.sure_since(now) >= t_event

    def reported_after(self, t_event):
        """Observed after the event by a report (not only by the silence of a push source): a hard fact."""
        return self.value is not None and not self.stale and self.obs0 >= t_event

    def stable(self, now):
        return self.value is not None and now - self.first1 >= SETTLE


# ----------------------------------------------------------------------------------------------------------------
# Session records
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class ChargerSession:
    start: float                     # latest time the plug-in can have been (the charger's first report of it)
    edge: tuple                      # (w0, w1): the plug-in happened in here
    occupant: str | None = None      # car id | 'foreign' | 'guest' | 'allowed' | None (unknown)
    firm: bool = False
    by: str = ""
    provisional: str | None = None
    excluded: dict = field(default_factory=dict)
    decide_at: float | None = None   # [N4] when every household car that could be here has had its chance to report
    hands_off: bool = False          # [N4] past decide_at and still not decided: EVP keeps its hands off (shown why)
    not_here: set = field(default_factory=set)   # [N5] cars the evidence placed elsewhere during this plug-in
    restored: bool = False
    occupied: bool = True            # False while only 'maybe' (OCPP Preparing)
    refreshed: bool = False
    nohold_logged: bool = False
    told: str | None = None          # [A3] a household car said "plugged" at this plug-in (kept over restarts)
    told_by: str = ""                # [A3] revision 11: 'assumed' (N1), else the car's own report (key)
    narrow: bool = True              # the charger's plug-in window is narrow (live sensor, no gap)
    dormant: bool = False            # S3: its car left, the charger still shows a car (no new plug-in seen)
    left_at: float = -INF            # S3: earliest time its car can have left
    by_flow: bool = False            # opened by energy, not by the plug entity
    confirmed_at: float = -INF       # S3: the pairing was made or confirmed by the car at this time
    paired_at: float = -INF          # [K2] the pairing was made then (a resume after a gap does not move it)
    gone_at: float = -INF            # S3: by then its car was certainly out (its "unplugged" report)
    suspended: float | None = None   # [K2] not acted on since (a gap, or a car's "unplugged" the charger did not see)
    sus_by: str = ""                 # 'gap' | 'car' | 'stop'
    sus_refreshed: float | None = None   # [N4] the suspension its car was asked to refresh for (revision 3, F10)
    sus_from: float = -INF           # [K2] D9: a report counts for the suspension when seen after this (the gap's start)
    ans_unsure: bool = False         # [N6] D10: corrected in the panel to a car that did not say "plugged" then
    contradiction_logged: bool = False
    plan_all_off: bool = False       # [A4] revision 8: someone else switched it on after EVP's plan-of-all pause
    panel_out: str | None = None     # [N6] revision 10: the household car a panel correction replaced
    ruled_out: set = field(default_factory=set)  # [W1] revision 10: cars a power fact ruled out for this plug-in
    before: dict = field(default_factory=dict)   # [K3] revision 10: after a gap, car -> its plug-in (CarSession) from
                                                 # before the gap, which the guest's session had ruled out


@dataclass
class CarSession:
    start: float                     # first report that the cable is in
    edge: tuple
    at: str | None = None            # charger id | 'other' | 'v2l' | None
    place: str | None = None         # site id | 'away' | None
    firm: bool = False
    by: str = ""
    manual: bool = False             # someone else started/stopped it: EVP leaves it until the cable is out
    obs0: float = -INF               # observation start of the report that showed the cable in
    narrow: bool = False             # its plug-in window is narrow (live sensor, no gap)
    not_at: set = field(default_factory=set)   # [N5] chargers the evidence says it is not in (this plug-in)
    elsewhere_at: float = INF        # [A3] D7: an answer or the meter placed it at another supply point then


class Model:
    def __init__(self, profile: Profile):
        self.p = profile
        self.now = -INF
        self.r = {}                  # (dev, sensor) -> Reading
        for x, cp in profile.cars.items():
            for s, sen in (("plug", cp.plug or cp.charging), ("charging", cp.charging), ("power", cp.power),
                           ("soc", cp.soc), ("location", cp.location), ("dc", cp.charging or cp.plug),
                           ("plug_own", cp.plug)):
                self.r[(x, s)] = Reading(sen.lag, sen.push, s == "power") if sen else Reading(INF, False)
                self.r[(x, s)].of_car = True
                self.r[(x, s)].keep_cut = s in ("plug", "plug_own", "charging") and sen is not None
            self.r[(x, "lever")] = Reading(SETTLE, True)          # [K4] revision 15: the car's own lever entity
            self.r[(x, "lever")].of_car = True                    # (its availability: "unavailable" = None)
        for c, ch in profile.chargers.items():
            for s, sen in (("plug", ch.plug), ("power", ch.power), ("flow", ch.plug or ch.power or ch.status),
                           ("identity", ch.plug), ("lever", Sensor(ch.latency, True))):
                self.r[(c, s)] = Reading(sen.lag, sen.push, s == "power") if sen else Reading(INF, False)
        self.meter = {s: {"steps": [], "since": INF, "up": False} for s, sp in profile.sites.items()}
        self.soc_hist = {x: [] for x in profile.cars}
        self.chs: dict[str, ChargerSession | None] = {c: None for c in profile.chargers}
        self.cars: dict[str, CarSession | None] = {x: None for x in profile.cars}
        self.unplugged_at = {x: -INF for x in profile.cars}        # derived from the paired charger's unplug
        self.plan = {x: None for x in profile.cars}
        self.sent = {}                                            # lever key -> last value sent
        self.cmds = []                                            # (t, key, value, reason, car)
        self.own_cmds = []                                        # revision 7b: (t, car, value, charger) a car's own
                                                                  # lever, sent while it is assumed in that charger
        self.paused_for = {}                                      # lever key -> car id EVP paused for
        self.pause_log = {c: [] for c in profile.chargers}
        self.log = []
        self.actions = []
        self.flow_start = {c: None for c in profile.chargers}
        self.flow_since = {c: None for c in profile.chargers}
        self.restart_flow = {c: -INF for c in profile.chargers}  # [K3] energy started again after a reported stop    # [K1] energy reported without any break since
        self.known_since = {c: -INF for c in profile.chargers}   # S3: the charger came back from unknown at
        self.gap_from = {c: (-INF, -INF) for c in profile.chargers}  # [K2] (went unknown at, known_since before)
        self.off_seen = {c: -INF for c in profile.chargers}      # S7: last report of no energy
        self.uncommanded = {c: [] for c in profile.chargers}
        self.guard = {}
        self.holding = set()                                      # chargers EVP holds off (rule 27, D1)
        self.refreshed_at = {}                                    # car -> last refresh (Q5)
        self.unsure = set()                                       # lever keys the device may have forgotten (K4)
        self.restart_at = -INF
        self.wake = set()
        self.chg_raw = {x: None for x in profile.cars}            # last charging word (for V2L)
        self.late = (-INF, -INF)                                  # [C2] (HA late since, until): reports are wide
        self.resent_hold = {}                                     # [K4] charger -> the energy start a hold was re-sent for
        self.gap_start = {c: -INF for c in profile.chargers}     # [K2] D9: the charger (or HA) went unknown at
        self.flow_before_gap = {c: None for c in profile.chargers}   # [K2] D9: its energy just before that
        self.keep_off = {}                                        # [A5] revision 7 (D): charger -> (car, its "unplugged")
                                                                  # whose pause EVP keeps until decided again (D5)
        self.all_for = {}                                         # [A1/A5] revision 8: charger -> (session, candidates)
                                                                  # paused for the same plan of every candidate car
        self.drew = {x: [] for x in profile.cars}                 # [N1] revision 9 (R7): a car's own energy starts
                                                                  # (edges of its change to drawing), kept for its plug-in
        self.gone_at = {}                                         # [K4] revision 15 (A, A2): device -> when its
                                                                  # entities went unknown (a charger's gap, a car's cloud)
        self.reissue = set()                                      # [K4] lever keys whose last command may not have
                                                                  # reached the device: sent again now it is back
        self.reissued = {}                                        # [K4] key -> (value, re-sends of that command)
        self.findings = {}                                        # [P3] runtime findings the model itself raises
        self.lever_away = set()                                   # [K4] cars whose own lever entity is unavailable
        self.ids = set(profile.cars)                              # [K2] revision 16 (C6): every car ever configured
        self.lever_unav_at = {}                                   # [C2] revision 16 (C3): car -> its lever entity's
                                                                  # latest "unavailable" (its integration away)
        self.back_at = {}                                         # [K4] device -> when it was last back (revision 15)
        self.left_cmds = set()                                    # [D8] (t, key) of commands sent for a car that
                                                                  # had reported "unplugged" (revision 15, B2)

    # ------------------------------------------------------------------ logging
    def _log(self, kind, **f):
        e = {"t": self.now, "kind": kind}
        e.update(f)
        self.log.append(e)

    def _act(self, kind, **f):
        e = {"t": self.now, "kind": kind}
        e.update(f)
        self.actions.append(e)
        self._log(kind, **f)

    # ------------------------------------------------------------------ input
    def feed(self, t, sig, evaluate=True):
        self.advance(t, inclusive=False)      # what arrives at t is evaluated together with what is due at t
        k = sig["k"]
        if k == "poll":                       # one poll of a polled car: several values, one observation
            for it in sig["items"]:
                self._feed_car(t, it, implied=False)
            self._implied(t, sig["items"][0]["id"], sig["items"])
        elif k == "car":
            self._feed_car(t, sig)
        elif k == "charger":
            self._feed_charger(t, sig)
        elif k == "meter":
            m = self.meter[sig["id"]]
            v = sig["v"]
            if v is None:
                m["up"] = False
                m["since"] = INF
            else:
                if not m["up"] and m["since"] == INF:
                    m["since"] = t
                m["up"] = True
                if v != "quiet":
                    lag = self.p.sites[sig["id"]].meter_lag
                    m["steps"].append((t - lag, t, v[0], v[1]))
        elif k == "plan":
            self.plan[sig["id"]] = sig["v"]
        elif k == "guard":
            # [A6] the supply guard is EVP: its current is EVP's own command (energy it lets flow is no override), and
            # it only ever lowers a current: a pause or hold EVP holds on the same lever is sent again
            was = self.guard.get(sig["id"])
            self.guard[sig["id"]] = sig["v"]
            self._act("command", target=sig["id"], lever="current", value=sig["v"], reason="guard", car=None)
            # [D8, A6] revision 15 (B1): the guard only lowers a current; a step that lowers or keeps a current that
            # flows starts nothing (no EVP start, K3 sees the next car's energy start); only its 0 A is EVP's stop, and
            # its step up from 0 A (or lifting a 0 A limit) EVP's start
            on = was == 0 or self.sent.get((sig["id"], "pause")) == "off"
            # (... or while EVP holds a pause there: the guard may have written over it, A6, and the energy after it
            # is EVP's own)
            self.cmds.append((t, (sig["id"], "guard"), "off" if sig["v"] == 0 else "on" if on else "step",
                              "guard", None))
            self._resend(sig["id"])
        elif k == "answer":
            # [N6] a manual correction on the charger's page in the panel (the old question id form is still read)
            c = sig.get("charger") or (sig.get("q") or "::").split(":")[1]
            if c in self.p.chargers:
                self._panel(c, sig["v"])
        elif k == "restart":
            self.restart_at = t
            for c in self.chs:
                if self.known_since[c] < INF:
                    self.gap_start[c] = t     # [K2] D8/D9: a restart is a gap like a WiFi loss
                    self.flow_before_gap[c] = self._ch_flow(c)
            for x in self.p.cars:
                if self._car_gone(x) is False:
                    self.gone_at[x] = t       # [K4] revision 15: HA's restart is a gap of every device
            for rd in self.r.values():
                rd.update(t, None)
                rd.unk_at = -INF              # (an HA restart is no entity reload: R1 does not hold values back)
                rd.restored_before = t
                rd.cut = None                 # (nothing from before HA's restart is restored: R1)
            for m in self.meter.values():
                m["up"] = False               # back with its next report; steps while EVP was down are unknown
            for c, s in self.chs.items():
                self.known_since[c] = INF     # every charger is unknown until its next report
                self.gap_from[c] = (-INF, -INF)   # (an HA restart is always a gap: K2)
                self.flow_since[c] = None
                if s is not None:
                    s.restored = True
            self._log("restart")
        elif k == "late":
            # [C2] revision 3 (F6): EVP's own timer fired late (HA stalled since sig['since']): reports that arrive within
            # SETTLE from now may have waited in HA's queue, so their plug-in moments are wide
            self.late = (sig["since"], t + SETTLE)
            self._log("late", since=sig["since"])
        elif k == "pair":
            self._seed_pair(t, sig["car"], sig["charger"])
        if evaluate:
            self._evaluate()

    def _implied(self, t, x, items):
        """[R3] A poll of a polled car re-reports every value it did not change (HA last_reported): S1."""
        cp = self.p.cars[x]
        if (cp.plug or cp.charging or Sensor()).push or all(it.get("observed_at") is not None for it in items):
            return                                # a live car, or a poll that carries only old data
        done = {it["s"] for it in items} | ({"plug"} if any(it["s"] == "charging" for it in items) else set())
        of = next((it.get("obs_from") for it in items if it.get("obs_from") is not None), None)
        for s2 in ("plug", "plug_own", "charging", "power", "location", "dc"):
            if s2 == "plug_own" and "plug" in {it["s"] for it in items}:
                continue
            r2 = self.r[(x, s2)]
            if s2 in done or r2.value is None or r2.stale or r2.lag == INF:
                continue
            r2.update(t, r2.value, None if s2 == "location" else of, None)

    def _draws(self, x):
        """The car's own charging state or power says it draws energy now (non-stale), and the edge of that report."""
        chg, pw = self.r[(x, "charging")], self.r[(x, "power")]
        if chg.value is True and not chg.stale:
            return chg.edge
        if pw.value is not None and not pw.stale and pw.value[0] >= FLOW_KW:
            return pw.edge
        return None

    def _feed_car(self, t, sig, implied=True):
        # [R4]
        x, s, v = sig["id"], sig["s"], sig["v"]
        before = self._draws(x)
        gone = self._car_gone(x)
        if s == "lever":
            self._car_lever(x)
        self._feed_car_(t, sig, implied)
        e = self._draws(x)
        if before is None and e:
            self.drew[x] = self.drew.get(x, [])[-7:] + [e]      # [N1] revision 9 (R7): its latest energy starts
        if s == "lever":
            # [K4] revision 15 (A2): the car's own lever entity (its charge switch) unavailable: its integration is
            # away (a car asleep keeps it available); available again: a command may not have reached it
            if v is None:
                self.gone_at[x] = t
                self.lever_away.add(x)
                self.lever_unav_at[x] = t
            elif x in self.lever_away:
                self.lever_away.discard(x)
                self._back(x, self.gone_at.get(x, -INF))
        elif gone is False and self._car_gone(x):
            self.gone_at[x] = t                               # [K4] revision 15 (A2): the car's entities are unknown
        elif gone and self._car_gone(x) is False and sig.get("observed_at") is None and \
                self._car_lever(x).value is None and x not in self.lever_away:
            self._back(x, self.gone_at.get(x, -INF))          # [K4] ... and back: a command may not have reached it
                                                              # (where its lever entity reports, that one decides)

    def _car_lever(self, x):
        """[K4] The car's own lever entity reading (created for a car added to the setup later)."""
        rd = self.r.get((x, "lever"))
        if rd is None:
            rd = self.r[(x, "lever")] = Reading(SETTLE, True)
            rd.of_car = True
        return rd

    def _car_gone(self, x):
        """[K4] Revision 15 (A2): every one of the car's own cable and power entities is unknown (its cloud is away,
        or it sleeps); None for a car that has none of them (it reports nothing)."""
        cp = self.p.cars[x]
        rds = [self.r[(x, k)] for k, sen in (("plug_own", cp.plug), ("charging", cp.charging), ("power", cp.power))
               if sen is not None]
        if not rds:
            return None
        return all(rd.value is None for rd in rds)

    def _feed_car_(self, t, sig, implied=True):
        x, s, v = sig["id"], sig["s"], sig["v"]
        lt = self.late[0] if t <= self.late[1] else None
        cp = self.p.cars[x]
        of, oa = sig.get("obs_from"), sig.get("observed_at")
        rd = self.r[(x, s)]
        if cp.lever is not None and v is not None:
            # [C2] revision 16 (C3): a live car whose cable entities were unknown while its own lever entity stayed
            # available was asleep, not away: its first report after that is its wake report, and a change it shows
            # happened within the sensor's lag before it (a plug-in wakes the car); away (its lever entity
            # "unavailable" since its entities went unknown), the change may lie anywhere in the gap
            for k in ("plug", "plug_own", "charging", "power"):
                r_ = self.r[(x, k)]
                r_.woke = _live(Sensor(r_.lag, r_.push)) and x not in self.lever_away and \
                    self.lever_unav_at.get(x, -INF) < r_.unk_at
        if s == "plug":
            if v is False and cp.plug_only_with_energy:
                v = None                                  # its "unplugged" says nothing (spec S1, C08)
            self.r[(x, "plug")].update(t, v, of, oa, lag=(cp.plug or cp.charging).lag, late=lt)
            self.r[(x, "plug_own")].update(t, v, of, oa, late=lt)
        elif s == "charging":
            chg = {"charging": True, "idle": False, "withheld": False, "disconnected": False, "v2l": False}.get(v)
            self.r[(x, "charging")].update(t, chg, of, oa, late=lt)
            plug = {"charging": True, "withheld": True, "v2l": True, "disconnected": False}.get(v)
            if oa is None and plug is not None:     # "disconnected" is a cable state too: the newer report wins
                self.r[(x, "plug")].update(t, plug, of, oa, lag=cp.charging.lag, late=lt, derived=cp.plug is not None)
            elif v is None and cp.plug is None:
                # [R4] revision 13 (B): a plug state derived from the charging state is unknown while its source is
                # (the plug-in after the gap may lie anywhere in it)
                self.r[(x, "plug")].update(t, None, of, oa, late=lt)
            if oa is None and v is not None:
                self.chg_raw[x] = v
        elif s == "power":
            rd.update(t, v, of, oa, late=lt)
            if v is not None and oa is None and v[0] >= FLOW_KW:
                self.r[(x, "plug")].update(t, True, of, None, lag=cp.power.lag, late=lt,
                                           derived=bool(cp.plug or cp.charging))   # energy flows into it: plugged
        elif s == "soc":
            rd.update(t, v, of, oa, late=lt)
            if v is not None and oa is None:
                self.soc_hist[x].append((rd.obs0, t, v))
        else:
            rd.update(t, v, of, oa, late=lt)
        if implied:
            self._implied(t, x, [sig])

    def _feed_charger(self, t, sig):
        c, s, v = sig["id"], sig["s"], sig["v"]
        lt = self.late[0] if t <= self.late[1] else None
        oa = sig.get("observed_at")
        rd = self.r[(c, s)]
        if s in ("plug", "power", "flow") and v is None and self.r[(c, s)].value is not None:
            if self.known_since[c] < INF:
                self.gap_from[c] = (t, self.known_since[c])
                self.gap_start[c] = t                        # [K2] D9: reports from now on cover the gap
                self.flow_before_gap[c] = self._ch_flow(c)
            self.known_since[c] = INF                        # unknown now: back at its next report (S3)
        if s in ("plug", "power", "flow") and v is not None and self.known_since[c] == INF and oa is None:
            self.known_since[c] = t                          # (restored old data is not the charger coming back)
            g0, before = self.gap_from[c]
            ch = self.p.chargers[c]
            back = all(self.r[(c, k)].value is not None for k in ("plug", "power") if k != s and getattr(ch, k))
            if back and t - g0 < self._gap_lag(c):
                self.known_since[c] = before                 # [K2] revision 3: a gap shorter than the charger's lag
                                                             # hides nothing its lag does not already hide: no gap
            self._resend(c)                                  # [K4] it may have forgotten EVP's last command
            self._back(c, self.gap_start[c])                 # [K4] revision 15 (A): ... or never got it
        if s == "plug" and v is True and self.r[(c, "plug")].value is False and self.chs[c] is not None and \
                t - self.r[(c, "plug")].first1 < SETTLE and self.known_since[c] < INF:
            # [K2] revision 3 (F5): a "no car" that did not last SETTLE (a status replay after a reboot or a reconnect)
            # is a gap of the charger, not the end of its session; shorter than its lag it is nothing
            if t - self.r[(c, "plug")].first1 >= self._gap_lag(c):
                self.known_since[c] = t
                self.gap_start[c] = self.r[(c, "plug")].first1   # [K2] D9: the gap began with that "no car"
                self.flow_before_gap[c] = self._ch_flow(c)
        if s in ("power", "flow"):
            before = self._ch_flow(c)
            # how long the charger was certainly delivering nothing before this report (a live source's silence
            # counts after its lag + SETTLE): an override needs EVP's pause to have been SEEN taking effect (F3)
            off_until = self._energy_reading(c).sure_since(t) if before is False else -INF
            rd.update(t, v, None, oa, late=lt)
            after = self._ch_flow(c)
            if after is True and before is not True and oa is None:
                self.flow_start[c] = t
                if before is not None:
                    self.restart_flow[c] = t          # energy after a reported stop (not after unknown)
                if not self._evp_caused(c, t, "on"):
                    self.uncommanded[c].append((t, max(off_until, self.off_seen[c] if before is False else -INF)))
            if after is True and oa is None:
                self.flow_since[c] = self.flow_since[c] if before is True and self.flow_since[c] is not None else t
            elif after is not True:
                self.flow_since[c] = None     # any break, EVP's own pause included
            if after is False:
                self.off_seen[c] = t
        else:
            rd.update(t, v, None, oa, late=lt)

    def _seed_pair(self, t, x, c):
        e = (t, t)
        self.chs[c] = ChargerSession(start=t, edge=e, occupant=x, firm=True, by="restored", confirmed_at=t, paired_at=t)
        self.cars[x] = CarSession(start=t, edge=e, at=c, place=self.p.chargers[c].site, firm=True, by="restored")
        self._log("match", charger=c, car=x, by="restored", firm=True)

    # ------------------------------------------------------------------ time
    def next_due(self):
        due = []
        for c, s in self.chs.items():
            if s is None:
                continue
            if s.decide_at is not None and not s.firm:
                due.append(s.decide_at)
        # a push reading settles its lag after a plug-in: look again then
        lags = sorted(set(rd.lag for rd in self.r.values() if rd.push and rd.lag != INF))
        for c, s in self.chs.items():
            if s is not None and not s.firm:
                due.extend(s.start + l + SETTLE for l in lags)
        for x, cs in self.cars.items():
            if cs is not None and not cs.firm:
                due.extend(cs.start + l + SETTLE for l in lags)
        for rd in self.r.values():
            if rd.value is not None and rd.lag != INF:
                due.append(rd.first1 + SETTLE)
                if rd.push:
                    due.append(rd.obs1 + rd.lag + SETTLE)
        due.extend(self.wake)
        due.extend(g0 + self._gap_lag(c) for c, (g0, _) in self.gap_from.items()
                   if c in self.p.chargers and self.known_since[c] == INF)
        due.extend(rd.ret_at + SETTLE for rd in self.r.values() if rd.pending is not None)
        due.extend(rd.cut[0] + SETTLE for rd in self.r.values() if rd.cut is not None and rd.value is None)
        due = [d for d in due if d > self.now]
        return min(due) if due else None

    def advance(self, t, inclusive=True):
        while True:
            d = self.next_due()
            if d is None or d > t or (d == t and not inclusive):
                break
            self.now = d
            self._evaluate()
        self.now = max(self.now, t)

    # ------------------------------------------------------------------ helpers
    def _ch_flow(self, c):
        """[R6] S6: energy at the charger: True / 'trickle' / 'export' / False / None."""
        rd = self._energy_reading(c)         # the newest of power and status word decides (S6)
        if rd is self.r[(c, "flow")] or rd.value is None:
            return rd.value
        kw = rd.value[0]
        return "export" if kw <= -FLOW_KW else True if kw >= FLOW_KW else "trickle" if kw >= TRICKLE_KW else False

    def _energy_reading(self, c):
        """The reading that gave the charger's energy now (power or status word)."""
        pw, fr = self.r[(c, "power")], self.r[(c, "flow")]
        if fr.value is not None and (pw.value is None or fr.obs1 > pw.obs1):
            return fr
        return pw

    def _gap_lag(self, c):
        """[K2] The charger's lag: how long a change of its car can stay unseen anyway (plug entity, else energy)."""
        ch = self.p.chargers[c]
        return (ch.plug or ch.power or ch.status or Sensor(0.0)).lag

    def _energy_lag(self, c):
        """How late the charger's energy can show: its power sensor's lag, else its status word's (60 s if unknown)."""
        ch = self.p.chargers[c]
        return ch.power.lag if ch.power else ch.status.lag if ch.status else 60.0

    def _evp_caused(self, c, t, direction):
        ch = self.p.chargers[c]
        lag = self._energy_lag(c)
        for (tc, key, val, reason, car) in self.cmds:
            if (tc, key) in self.left_cmds and direction == "on":
                continue                      # [D8] revision 15 (B2): a give-back for a car that had left
            if key[0] == c and t - (ch.latency + lag + SETTLE) <= tc <= t:
                if (direction == "on") == (val in ("on", "resume")):
                    return True
        for (tc, x, val, c2) in self.own_cmds:
            # [D8] revision 7b: EVP's own start or stop of a car assumed in this charger, through the car's own lever,
            # is EVP's too (+ SETTLE for the car's own command to reach the car)
            if c2 == c and t - (ch.latency + lag + 2 * SETTLE) <= tc <= t:
                if (direction == "on") == (val in ("on", "resume")):
                    return True
        return False

    def _occ(self, c):
        """[C1] S2: is a car in the socket? True / False / None, and whether a plug-in may have started ('maybe').
        Of the plug entity and the energy, the NEWER report decides (F6): energy reported after the plug entity's
        "no car" means a car is in; an energy value older than "no car" never keeps a car in."""
        ch = self.p.chargers[c]
        flow = self._ch_flow(c)
        if ch.plug is not None:
            prd = self.r[(c, "plug")]
            v = prd.value
            if flow is True and (v is not False or self._energy_reading(c).obs1 > prd.obs1):
                return True, False
            if v == "maybe":
                return None, True
            return v, False
        if flow is True:
            return True, False
        return None, False                  # 0 W says nothing without a plug sensor (relay off, car full)

    def _car_plug(self, x):
        """S5: is the car's cable in? Own sensor, or the unplug of its charger, whichever is newer."""
        rd = self.r[(x, "plug")]
        if rd.stale:
            return None                      # S1: old data is unknown, not a value
        polled = not (rd.push and rd.lag <= SETTLE)
        if rd.value is not None and (rd.obs0 if rd.value and polled else rd.obs1) >= self.unplugged_at[x]:
            return rd.value                  # (a polled "plugged" only if surely observed after its charger's unplug)
        if self.unplugged_at[x] > -INF and (rd.value is None or rd.obs1 < self.unplugged_at[x]):
            return False
        return None if rd.value else rd.value   # "plugged" that may predate its charger's unplug: unknown

    def _x_site(self, x, t_event, obs0=None):
        """[R5] Location of car x as seen after t_event (S1), or None. obs0: the plug-in's own observation start: a
        location from the same poll (or later) describes the plug-in too, since a plugged car does not move."""
        cp = self.p.cars[x]
        if cp.location is None or cp.location_proxy:
            return None
        rd = self.r[(x, "location")]
        if rd.stale or not rd.stable(self.now):
            return None                       # a flicker is not a place (rule 28, without its own timer)
        if rd.after(t_event, self.now) or (obs0 is not None and rd.value is not None and rd.sure_since(self.now) >= obs0):
            if cp.location_home and rd.value == "away":
                return "!" + cp.location_home  # [R5] F7: a binary "at home" entity's "away" means only "not at home"
            return rd.value
        return None

    def _loc_conflict(self, x, site, target):
        """[R5] A location `site` (from _x_site) speaks against place `target`: another place, or "not at <target>"."""
        if site is None:
            return False
        if site.startswith("!"):
            return site[1:] == target
        return site != target

    def _power_match(self, a, b):
        if a is None or b is None:
            return None
        ka, pa = a
        kb, pb = b
        if pa and pb and pa != pb:
            return False
        hi = max(abs(ka), abs(kb), 1e-9)
        return abs(ka - kb) / hi <= MATCH_TOL

    def _car_edge(self, x):
        """[C2] S4: the car's own plug-in window, and whether it is narrow (a live sensor without a gap, within its lag
        + SETTLE). Only the car's own plug sensor gives it; a car without one: its charging start (ENERGY-ONLY).
        A plug-in derived from the car's power or charging state is no plug-in edge for a car with a plug sensor
        (it is a charging start: a timer, R20, R22)."""
        cp = self.p.cars[x]
        cs = self.cars[x]
        rd = self.r[(x, "plug_own")] if cp.plug is not None else self.r[(x, "plug")]
        if cs is None or rd.value is not True or rd.stale or not rd.edge:
            return None, False
        e = rd.edge if cp.plug is not None and not self._blip_end(rd, cs) else cs.edge
        comb = self.r[(x, "plug")]
        if cp.plug is not None and comb.edge and comb.value is True and not self._blip_end(comb, cs) and \
                (comb.first1 < e[0] or comb.first1 > rd.first1):
            e = comb.edge                     # its charging or power showed the plug-in first (the plug report came
                                              # late), or showed a newer one (the plug sensor's own change was lost)
        # an unknown start (-inf: it was unknown before) still competes: it may have come in at the same time
        woke = (e == rd.edge and rd.woke_edge) or (e == comb.edge and comb.woke_edge)
        return e, _narrow(rd, e) and not woke  # (revision 16, C3: a wake-bounded window is not exact)

    def _young_unplug(self, x):
        """[K1] Revision 11: car x's live "unplugged", younger than SETTLE, while its plug-in (CarSession) is kept."""
        cp, rd = self.p.cars[x], self.r[(x, "plug")]
        if self.cars[x] is None or rd.value is not False or rd.stale or not _live(cp.plug or cp.charging) or \
                self.now >= rd.first1 + SETTLE:
            return False
        self.wake.add(rd.first1 + SETTLE)
        return True

    def _blip_end(self, rd, cs):
        """[K1, C2] Revision 11 (Q1): the reading's newest "plugged" ends an "unplugged" shorter than SETTLE seen during
        the car's session: a blip, no plug-in moment (the session's own plug-in moment stands)."""
        return bool(rd.prev is False and rd.value is True and rd.prev_first1 >= cs.start and
                    rd.first1 - rd.prev_first1 < SETTLE)

    def _in_v2l(self, x):
        """The car's port powers something (V2L): its charging word says so, or its own power is negative."""
        pw = self.r[(x, "power")]
        return self.chg_raw[x] == "v2l" or (pw.value is not None and not pw.stale and pw.value[0] <= -FLOW_KW)

    def _live_unbroken(self, c, s):
        """The charger's plug entity is live and was never unknown during this session."""
        ch = self.p.chargers[c]
        return bool(ch.plug and ch.plug.push and self.known_since[c] <= s.start)

    # ------------------------------------------------------------------ S3-S4 charger side
    def _exclusion(self, c, s, x):
        """[W1, N1] S4: why car x cannot be the car in charger c, and whether that is a fact: (why, fact) or (None, None).
        A fact (card, DC, V2L, firmly elsewhere, power differs, a REPORTED "unplugged") removes the car everywhere it
        matters (waits, holds, refreshes); a hint (a location elsewhere, a live sensor's silence, another moment of
        plug-in) only keeps the car from being matched without asking."""
        ch = self.p.chargers[c]
        t_in = s.start
        if s.occupant == x:
            return None, None
        if x in s.ruled_out:
            return "power_mismatch", True     # (revision 10, R8: a power fact is remembered for this plug-in)
        if ch.identity:
            idr = self.r[(c, "identity")]
            if idr.value in self.p.cars and idr.after(t_in - 1, self.now) and idr.value != x and \
                    not self._card_doubted(s, idr.value):
                return "card", True           # (revision 14: an unmapped card says nothing about the household cars)
        if self.r[(x, "dc")].value is True and self.r[(x, "dc")].after(t_in, self.now):
            return "dc", True
        if self._in_v2l(x) and self._ch_flow(c) != "export":
            return "v2l", True                             # F5.4: its port powers something else (V2L)
        for c2, s2 in self.chs.items():
            if c2 != c and s2 is not None and s2.firm and s2.occupant == x:
                return "at_other", True                    # firmly in another household charger in HA
        # F4.3: a different plug-in: the two windows do not overlap and both sides were watched live throughout
        e, narrow = self._car_edge(x)
        other_event = None
        if e is not None and narrow and s.edge and s.edge[0] > -INF and self._live_unbroken(c, s):
            a0, a1 = s.edge
            b0, b1 = e
            if b1 + SETTLE < a0 - SETTLE or b0 - SETTLE > a1 + SETTLE:
                # another moment: a hint (a cable may go into the car first; a stream may stall), and a fact when that
                # moment is another household charger's plug-in. Revision 9 (R1): a hint never shadows a fact below
                # (power, a reported "unplugged"): it is returned only when none of them holds
                if self._coincides_elsewhere(c, x, SETTLE):
                    return "other_event", True
                other_event = ("other_event", False)
        # revision 15 (F): the car drew energy (its own live report) clearly before this charger's live plug entity
        # last said "no car", and its own live plug sensor has said "plugged" without a break since: it was drawing at
        # another charge point then and has not been unplugged since (a car draws only from the EVSE it is in)
        cs = self.cars[x]
        prd_x = self.r[(x, "plug_own")]
        cpx = self.p.cars[x]
        if cs is not None and s.edge and s.edge[0] > -INF and ch.plug is not None and _live(ch.plug) and \
                _live(cpx.plug) and prd_x.value is True and not prd_x.stale and not prd_x.gap and \
                self.known_since[c] <= s.start:
            for e in self.drew.get(x, []):
                if e and e[0] > -INF and e[1] >= cs.start - SETTLE and e[1] + SETTLE < s.edge[0] and \
                        prd_x.first1 <= e[1]:
                    return "drawing_elsewhere", True
        # readings that have differed for SETTLE (a polled value holds only at its poll instant: two polls never show
        # the same moment, and EVP's own current changes in between); a polled difference says nothing
        cr, xr = self.r[(c, "power")], self.r[(x, "power")]
        if self.p.cars[x].power and ch.power and self._together(cr, xr) and \
                cr.after(t_in, self.now) and xr.after(t_in, self.now) and self._held(cr) and self._held(xr) and \
                cr.obs1 >= self.known_since[c]:
            # (revision 12, C10: the charger's power counts only by a report since the charger's last return (K5): a
            # sample from before a WiFi loss is not "unchanged"; its next sample is waited for)
            if xr.value[0] >= FLOW_KW and cr.value[0] >= FLOW_KW and self._power_match(cr.value, xr.value) is False:
                last = max([tc for (tc, key, _, _, _) in self.cmds if key[0] == c], default=-INF)
                if last + ch.latency < cr.first1 and (last + ch.latency < xr.first1 or (
                        xr.after(last + ch.latency + SETTLE, self.now) and xr.first1 <= last + ch.latency)):
                    # (revision 15, F: the car's own value that held unchanged through EVP's command at the charger
                    # and SETTLE after it, while the charger's changed, counts too: EVP's command did not reach it;
                    # revision 16 (C4): also one that began within the command's latency and held SETTLE after it)
                    s.ruled_out.add(x)        # (revision 10, R8: remembered for this plug-in, as N5: EVP's own lever
                    return "power_mismatch", True   # stopping the car later shows nothing new; revision 7 (B): also
                                                    # polled power, held over two reports)
            if xr.value[0] >= FLOW_KW and cr.prev is not None and cr.prev[0] >= FLOW_KW and _live(ch.power) and \
                    self._power_match(cr.prev, xr.value) is False:
                # revision 10 (R3): the charger's previous live value differed from the car's (unchanged) value for
                # SETTLE after the plug-in, before any EVP command (the guard's later current changes neither side)
                a = max(cr.prev_first1, t_in)
                b = min([cr.edge[0] if cr.edge else cr.first1] +
                        [tc for (tc, key, _, _, _) in self.cmds if key[0] == c and tc >= a - ch.latency])
                if b - a >= SETTLE and xr.first1 <= a:
                    s.ruled_out.add(x)        # (remembered for this plug-in: later values no longer show it)
                    return "power_mismatch", True
        rd = self.r[(x, "plug")]
        silent = rd.value is False and not rd.stale and rd.after(t_in, self.now) and not self._young_unplug(x)
        # (revision 11, K1: a live "unplugged" of a car whose plug-in is kept through it counts once it has stood
        # SETTLE; a shorter one, contradicted, changes nothing shown; nothing is decided meanwhile, N4)
        if silent and rd.reported_after(t_in):
            return "plug_off", True                          # it reported "unplugged" after the plug-in: a fact
        if other_event:
            return other_event
        # F5.2: a location elsewhere (stable, seen after the plug-in) is a conflict even against a coincident
        # plug-in: the car is not matched by it
        site = self._x_site(x, t_in)
        if site is not None and self._loc_conflict(x, site, ch.site):
            why = "away" if site in ("away",) or site.startswith("!") else "other_place"
            return why, False                                # a location is a prior, never a fact
        cs = self.cars[x]
        if cs is not None and cs.firm and cs.at in ("other", "v2l"):
            return "car_side_place", False                   # a place from the meter or the panel (N1)
        if silent:
            return "plug_off", False                         # a live sensor's silence: a hint
        return None, None

    def _card_doubted(self, s, x):
        """[W3] Revision 9 (R8): the card of household car x counts neither for x nor against the others while x's own
        live plug (or charging) sensor says "not plugged": until x has had its chance to report this plug-in (its lag
        + SETTLE, R2) the card waits, and after that the car's own live report beats the card."""
        if x not in self.p.cars:
            return False
        if x in s.not_here:
            return True                       # revision 12 (C1): its own report has spoken against it (D10: no flip)
        if any(s2 is not None and s2 is not s and s2.firm and s2.occupant == x for s2 in self.chs.values()):
            return True                       # revision 10 (R5): its car is firmly in another charger (W1): the card
                                              # cannot name the car here, and rules no other car out
        cp = self.p.cars[x]
        rd = self.r[(x, "plug")]
        # revision 12 (C1): a card names a person, not a car. For every car that reports (live or polled) the card
        # waits for the car's own plug state: it counts only while that says "plugged"; the car's own "not plugged"
        # reported after the plug-in (held SETTLE), or its own location elsewhere seen after it, wins over the card for
        # this plug-in (D10: a car's own later report that it is elsewhere wins; remembered, no flip back)
        c = next((c2 for c2, s2 in self.chs.items() if s2 is s), None)
        site = self._x_site(x, s.start)
        if (rd.value is False and not rd.stale and rd.reported_after(s.start) and self.now >= rd.first1 + SETTLE) or \
                (c is not None and site is not None and self._loc_conflict(x, site, self.p.chargers[c].site)):
            s.not_here.add(x)
            return True
        if self._reports(x) and (rd.value is None or rd.value is False and not rd.stale):
            return True
        # revision 14 (A-C): a card is a hint that never overrides or pre-empts a car's own report. It waits while the
        # named car's own newest location says elsewhere and has not yet been seen after the plug-in (at most its lag +
        # 2 x SETTLE, as N4); it does not count while the named car's own plug-in fits another charger's open plug-in and not this
        # one's, nor while another car's own plug-in fits this one's and no other's, nor against another car's own
        # exact plug-in here (revision 11's Q8, now for every car)
        lr = self.r[(x, "location")]
        last = None if lr.value is None or lr.stale or not lr.stable(self.now) else \
            ("!" + cp.location_home if cp.location_home and lr.value == "away" else lr.value)
        if cp.location is not None and not cp.location_proxy and site is None and c is not None and \
                self._loc_conflict(x, last, self.p.chargers[c].site) and \
                self.now < s.start + cp.location.lag + 2 * SETTLE:
            self.wake.add(s.start + cp.location.lag + 2 * SETTLE)
            return True
        others = [s2 for c2, s2 in self.chs.items() if c2 != c and s2 is not None and not s2.firm and not s2.dormant
                  and s2.occupied]

        def fits(s1, cy):                     # the car's own plug-in (kept while it sleeps) and this plug-in overlap
            return bool(s1.edge and cy.edge) and s1.edge[0] <= cy.edge[1] and cy.edge[0] <= s1.edge[1]
        cx = self.cars[x]
        if cx is not None and not fits(s, cx) and any(fits(s2, cx) for s2 in others):
            return True
        for y in self.p.cars:
            cy = self.cars[y]
            if y == x or cy is None or (self._car_plug(y) is False and not self._young_unplug(y)) or y in s.not_here or \
                    (c is not None and self._firm_elsewhere(c, y)):
                continue
            sy = self._x_site(y, s.start)
            if c is not None and sy is not None and self._loc_conflict(y, sy, self.p.chargers[c].site):
                continue
            if fits(s, cy) and (not any(fits(s2, cy) for s2 in others) or (self._car_edge(y)[1] and s.narrow)):
                return True
        return False
        # (revision 10, R5: also while its own live sensor is unknown, e.g. a sleeping car: a car plugged in wakes and
        # reports; until it has said "plugged" the card counts neither for it nor against the others)

    def _held(self, rd):
        """[W1] revision 7 (B): a power value that has held: a live one for SETTLE, any other over two reports at
        least SETTLE apart (one poll or sample alone may catch a ramp)."""
        if rd.push and rd.lag <= SETTLE:
            return self.now - rd.first1 >= SETTLE
        if rd.push and not rd.stale and self.now - rd.first1 >= SETTLE and self.now - rd.obs1 >= rd.lag + SETTLE:
            return True                       # revision 9 (R2): a push source with a lag above SETTLE reports only
                                              # changes: its silence for its lag + SETTLE is "unchanged" (R2)
        return rd.obs1 >= rd.first1 + SETTLE

    def _together(self, a, b):
        """Two readings that describe the same moment: both known now, observation windows overlap (live ones
        extend to now)."""
        if a.value is None or b.value is None or a.stale or b.stale:
            return False
        a1 = self.now if a.push else a.obs1
        b1 = self.now if b.push else b.obs1
        return a.obs0 <= b1 and b.obs0 <= a1

    def _coincide(self, s, cs, x, margin=0.0):
        """The car's plug-in and the charger's plug-in windows overlap (S4 edge); with a margin: they are within
        it of each other (a report a little later than its lag: a competitor, never evidence)."""
        e, _ = self._car_edge(x)
        if e is None or s is None or not s.edge:
            return False
        a0, a1 = s.edge
        b0, b1 = e
        return a0 - margin <= b1 and b0 <= a1 + margin

    def _evidence(self, c, s, x):
        """[W3, N4] S4: evidence that car x is the car in charger c: 'identity' / 'edge' (both windows narrow) make it
        firm; 'wide' (a coincidence of a wide window) and 'soc_rise' only label it "probably x" (F5.1, F8)."""
        ch = self.p.chargers[c]
        if ch.identity:
            idr = self.r[(c, "identity")]
            if idr.value == x and idr.after(s.start - 1, self.now) and not self._card_doubted(s, x):
                return "identity"
        cs = self.cars[x]
        if self._coincide(s, cs, x):
            e, narrow = self._car_edge(x)
            if s.edge[0] == -INF or e[0] == -INF:
                return "near"                 # a plug-in time that is not known at all: it competes, never decides
            return "edge" if (s.narrow and narrow) else "wide"
        if self._coincide(s, cs, x, SETTLE):
            return "near"                     # a late report can explain the gap: it competes, it never decides
        cp = self.p.cars[x]
        if cp.plug is None and cp.charging is None and self._ch_flow(c) is True:
            hist = [h for h in self.soc_hist[x] if h[0] >= s.start]
            if hist:
                before = [h for h in self.soc_hist[x] if h[1] <= s.start]
                base = before[-1][2] if before else (hist[0][2] if len(hist) > 1 else None)
                if base is not None and hist[-1][2] > base:
                    return "soc_rise"
        return None

    def _candidates(self, c, s):
        out, ev = [], {}
        now_excluded = {}
        for x in self.p.cars:
            why, kind = self._exclusion(c, s, x)
            if not kind and self.cars[x] is not None and s.before.get(x) is self.cars[x]:
                why, kind = "before_gap", True   # [K3] revision 10 (R17): after a gap, the plug-in of that car the
                                                 # guest's session had ruled out (from before the gap) stays out
            if why:
                now_excluded[x] = (why, kind)
                if s.excluded.get(x) != (why, kind):
                    self._log("excluded", car=x, charger=c, why=why, fact=kind)
                continue
            out.append(x)
            e = self._evidence(c, s, x)
            if e:
                ev[x] = e
        s.excluded = now_excluded             # what excludes a car now, not what once did
        return out, ev

    def _pending(self, c, s, x, strict=False, loc=True):
        """[W3] A firm match waits until every reading that could still exclude car x has had its chance (F5.5: a firm
        match is never revisited): the car's location (a conflict, F5.2) and the comparison of its power with the
        charger's (another car charging elsewhere at the same moment, R33). Returns None (nothing left that could
        exclude it), a time to wait until, or INF: blocked (the car says it draws energy, but its power or the
        charger's has not shown it: no firm match; the defaults decide at their time, N4). loc=False: only W1's facts
        (revision 10, R1: what plan(all) waits for)."""
        cp, ch = self.p.cars[x], self.p.chargers[c]
        if self._sensor_unknown(x):
            return INF                        # [N4] revision 11 (Q12): a sensor that could rule it out is unknown now
        until = []
        if self._young_unplug(x):
            until.append(self.r[(x, "plug")].first1 + SETTLE)   # (revision 11, K1: a blip is waited out)
        if loc and cp.location is not None and not cp.location_proxy:
            lr = self.r[(x, "location")]
            if lr.value is not None and not lr.stale and not (lr.after(s.start, self.now) and lr.stable(self.now)):
                until.append(s.start + cp.location.lag + 2 * SETTLE)
        if cp.power is not None and ch.power is not None:
            xr, xc, cr = self.r[(x, "power")], self.r[(x, "charging")], self.r[(c, "power")]
            ks = self.known_since[c]
            if s.start < ks < INF and self.gap_start[c] != self.restart_at and (cr.value is None or cr.obs1 < ks) and \
                    self.now < ks + ch.power.lag + SETTLE + 1.0:
                until.append(ks + ch.power.lag + SETTLE)   # revision 16 (C2): a charger back from a loss of its own
                # (not HA's restart) during this plug-in: its power since its return is waited for, its lag + SETTLE
                # (W1 and N5 may rule the car out)
            if strict and ((xr.value is None and _live(cp.power)) or (cr.value is None and _live(ch.power))):
                # [N1] revision 6: for a default, a live power reading that has not come yet is waited for, within its
                # lag + SETTLE (it may rule the car out)
                if self.now < s.start + max(cp.power.lag, ch.power.lag) + SETTLE + 1.0:
                    until.append(s.start + max(cp.power.lag, ch.power.lag) + SETTLE)
            elif xr.value is not None and cr.value is not None:
                bound = s.start + max(cp.power.lag, ch.power.lag) + SETTLE
                xd = xr.value[0] >= FLOW_KW if xr.after(s.start, self.now) else None
                if xd is False and xc.value is True and xc.after(s.start, self.now):
                    xd = None                 # its charging state says it draws: its power reading is behind
                cd = cr.value[0] >= FLOW_KW if (cr.after(s.start, self.now) or
                                                (cr.value[0] >= FLOW_KW and cr.obs1 >= s.start)) else None
                if (xd is None or cd is None) and xd is not False and cd is not False and \
                        xr.value[0] >= FLOW_KW and cr.value[0] >= FLOW_KW and not xr.stale and not cr.stale and \
                        xr.edge and xr.edge[1] >= s.edge[0] and cr.obs1 >= s.edge[0] and \
                        self._together(xr, cr) and self._power_match(cr.value, xr.value) is not False and \
                        (_live(cp.power) or self._coincide(s, self.cars[x], x, SETTLE)):
                    xd = cd = True            # revision 8: the car's own change to drawing (an edge it reported) and
                                              # the charger's energy both lie in the charger's plug-in window, at the
                                              # same moment and the same power: the comparison has had its chance
                                              # (W1 could only rule the car out by a later change). Revision 9 (R13):
                                              # before the slower sensor's lag only when the car's power is live or
                                              # its own plug-in fits this one too (a timer's start alone is no fit)
                if xd is None or cd is None:
                    if self.now < bound + 1.0:
                        until.append(bound)
                    else:
                        return INF
                elif xd != cd:
                    return INF                # one side draws, the other shows nothing: not one and the same
                elif xd and self._power_match(cr.value, xr.value) is False:
                    until.append(max(r.first1 + SETTLE + (0.0 if _live(sen) else sen.lag)
                                     for r, sen in ((cr, ch.power), (xr, cp.power))))
                    until.extend(s.start + sen.lag + SETTLE for r, sen in ((cr, ch.power), (xr, cp.power))
                                 if r.push and not r.after(s.start, self.now))
                    # (revision 9, R1: and until each side counts for this plug-in, W1's fact needs both)
                    # (revision 3, F4: a live difference becomes a fact once it has lasted SETTLE; revision 7, B: a
                    # polled one once its next report has shown it again)
        until = [u for u in until if self.now < u + 1.0]
        return max(until) + 1.0 if until else None

    def _power_differs(self, c, s, x):
        """[W1] Car x's and charger c's power, both seen after the plug-in and each SETTLE after the other's value began
        (the same moment, not a late poll), say one draws while the other does not."""
        xr, cr = self.r[(x, "power")], self.r[(c, "power")]
        if xr.value is None or cr.value is None or xr.stale or cr.stale or not xr.after(s.start, self.now):
            return False
        if not (xr.after(cr.first1 + SETTLE, self.now) and cr.after(xr.first1 + SETTLE, self.now)):
            return False
        return (xr.value[0] >= FLOW_KW) != (cr.value[0] >= FLOW_KW)

    def _may_still_report(self, y, s):
        """[W3, D4] Candidate y has a plug (or charging) sensor that has not spoken for this plug-in: not since the
        plug-in, and not by a change inside the charger's plug-in window (revision 6: a car that reported its plug-in a
        moment before the charger did has spoken). Unknown is not spoken: a car whose sensor is unavailable can still
        be the one."""
        cp = self.p.cars[y]
        if cp.plug is None and cp.charging is None:
            return False                      # it can never tell: it does not block evidence for another car
        rd = self.r[(y, "charging")] if cp.plug is None else self.r[(y, "plug")]
        if rd.after(s.start, self.now):
            return False
        return not (rd.value is not None and not rd.stale and s.edge and s.edge[0] > -INF and rd.first1 >= s.edge[0])

    def _evidence_bound(self, x, s):
        """S4: by when car x has had its chance to report the plug-in: its lag after the latest plug-in time (and
        SETTLE more for a push car, whose silence counts only then). Now, for a car without plug/charging sensor."""
        cp = self.p.cars[x]
        sen = cp.plug or cp.charging
        if sen is None:
            return s.start
        b = s.start + sen.lag
        if sen.push:
            b += SETTLE
        return b

    def _decide_time(self, c, s):
        """[N4] One decision time for every case: when every household car that could be here (no fact against it) has
        reported for this plug-in (SETTLE more after one that said "plugged": energy may still show) or its lag has
        passed, and its location, if it has one, has been seen after the plug-in or could have been. Never earlier:
        "no candidate left" is no reason to decide at once (F1)."""
        ts = [s.start]
        only = self._only_place_car(c, s)
        for x, cp in self.p.cars.items():
            if s.excluded.get(x, (None, None))[1]:
                continue                      # a fact excludes it: nothing to wait for
            if only is not None and x != only:
                continue                      # revision 12 (C4): the place's only charge point holds the car that
                                              # says it draws there: another car's report is not waited for (N1)
            if cp.plug is not None or cp.charging is not None:
                if not self._may_still_report(x, s):
                    rd = self.r[(x, "plug")]
                    ts.append(min(rd.obs1 + (SETTLE if self._car_plug(x) else 0.0), self._evidence_bound(x, s)))
                else:
                    ts.append(self._evidence_bound(x, s))
            if cp.location is not None and not cp.location_proxy:
                lr = self.r[(x, "location")]
                if lr.value is not None and not lr.stale and not (lr.after(s.start, self.now) and lr.stable(self.now)):
                    ts.append(s.start + cp.location.lag + 2 * SETTLE)
            if self._young_unplug(x):
                ts.append(self.r[(x, "plug")].first1 + SETTLE)   # (revision 11, K1: a blip is waited out)
        return max(ts)

    def _only_place_car(self, c, s):
        """[N1, N4] Revision 12 (C4): charger c is the only charge point at its place (no other EVP charger there, no
        other charge point declared) and delivers energy, and exactly one household car says "plugged" now: one that
        reports, whose own location says this place, which says it draws energy (its own charging state or power, an
        energy start that fits this plug-in) and which no fact or evidence rules out here. Then it is the car in c by
        elimination (one charge point holds one car); the other cars' lags are not waited for. Returns it, or None."""
        site = self.p.chargers[c].site
        if self.p.sites[site].other_charge_points or self._ch_flow(c) is not True or \
                any(c2 != c and ch2.site == site for c2, ch2 in self.p.chargers.items()):
            return None
        xs = [x for x in self.p.cars if self._reports(x) and self.cars[x] is not None and self._car_plug(x) is True]
        if len(xs) != 1:
            return None
        x = xs[0]
        cs, e = self.cars[x], self._draws(x)
        if s.excluded.get(x, (None, None))[1] or x in s.not_here or c in cs.not_at or self._sensor_unknown(x) or \
                self._x_site(x, cs.start, cs.obs0) != site or not e or not s.edge or s.edge[0] == -INF:
            return None
        if not (e[1] >= cs.edge[0] and s.edge[0] - SETTLE <= e[1] and e[0] <= max(s.edge[1], s.start) + SETTLE):
            return None                       # its own energy start does not fit this plug-in
        if any(c2 != c and s2 is not None and not s2.firm and not s2.dormant and s2.occupied and
               not s2.excluded.get(x, (None, None))[1] and self._coincide(s2, cs, x, SETTLE)
               for c2, s2 in self.chs.items()):
            return None                       # another charger (wherever its setup puts it) shows a car whose plug-in
                                              # its own plug-in fits: the setup's "only place" is not certain
        return x

    def _reports(self, x):
        """The car has a plug or charging sensor: it can say "plugged in" itself (N1); otherwise it reports nothing."""
        cp = self.p.cars[x]
        return cp.plug is not None or cp.charging is not None

    def _after(self, rd, t):
        """[R2] rd.after(t); when a push source's silence will make it so, look again then (revision 14: no evidence
        is left unseen for want of an evaluation)."""
        if rd.after(t, self.now):
            return True
        if rd.push and rd.value is not None and not rd.stale and rd.lag < INF:
            w = max(t, rd.obs0) + rd.lag + SETTLE + 1e-3
            if w > self.now:
                self.wake.add(w)
        return False

    def _idle_while_flowing(self, c, x):
        """[N5] The charger delivers energy while car x (which reports) says it does not charge, by a report seen SETTLE
        after the energy began: x is not the car drawing at c. Used only for a decision (N1-N3): after a pairing, a car
        that says idle while its charger draws is preconditioning its cabin, not another car."""
        if self._ch_flow(c) is not True:
            return False
        er = self._energy_reading(c)
        chg, pw = self.r[(x, "charging")], self.r[(x, "power")]
        if (chg.value is True and not chg.stale) or (pw.value is not None and not pw.stale and pw.value[0] >= FLOW_KW):
            return False
        due = None
        last_cmd = max([tc for (tc, key, _, _, _) in self.cmds if key[0] == c], default=-INF)
        s = self.chs[c]                       # (revision 10: and never before this plug-in, a reopened session)
        own = max([tc + SETTLE for (tc, y, val, c2) in self.own_cmds if y == x], default=-INF)
        since = max(er.first1, last_cmd + self.p.chargers[c].latency, s.start if s is not None else -INF, own)
        # (revision 10: EVP's own stop or start of car x through its own lever: its "not charging" from before it, or
        # caused by it, is EVP's own, D8)
        # (revision 7: EVP's own pause or hold makes
        for r in (chg, pw):                   # an earlier "not charging" outdated, as in _charges_elsewhere)
            idle = r.value is False if r is chg else (r.value is not None and r.value[0] < TRICKLE_KW)
            if idle and not r.stale and self._after(r, since + SETTLE) and \
                    self._after(er, max(r.first1, since) + SETTLE):
                return True               # each side seen SETTLE after the other's state began (no late report)
            if idle and not r.stale and r.lag < INF:
                # revision 7 (B, Z40): its newest word says "not charging" from before the energy began: it is waited
                # for until a report since could have said "charging" (its lag after, + SETTLE for a push source)
                due = max(due or -INF, since + SETTLE + r.lag + (SETTLE if r.push else 0.0) + 1.0)
                if r.first1 > since and r.unk_at > -INF and r.ret_at == r.first1:
                    # (revision 13, A: its "not charging" is a new observation since it came back from its gap: the
                    # charger's report seen SETTLE after it is waited for: a push source's silence after its lag +
                    # SETTLE, a polled one's next report, observed after it, within twice its lag)
                    due = max(due, r.first1 + SETTLE + er.lag + (SETTLE if er.push else er.lag) + 1.0)
                if own > -INF and own >= since - 1e-6:
                    # (revision 15, F: after EVP's own-lever stop of x, the charger's report seen SETTLE after x's
                    # "not charging" is waited for too: that stop is N5's evidence, D12)
                    due = max(due, max(r.first1, since) + SETTLE + er.lag + (SETTLE if er.push else er.lag) + 1.0)
        return "wait" if due is not None and self.now < due and self.wake.add(due) is None else False

    def _idle_until_stop(self, c, s, x):
        """[N5] Revision 15 (F): the same evidence as _idle_while_flowing, looked at when the charger's energy has just
        stopped: its live power reports a change within its lag, so it delivered at least until the start of that
        change's window; car x said it does not charge from SETTLE before that (each side seen SETTLE after the other
        began, from this plug-in and after EVP's own lever on x): x is not the car that was drawing at c."""
        er = self.r[(c, "power")]
        if self._ch_flow(c) is True or self._energy_reading(c) is not er or er.stale or er.value is None or \
                er.prev is None or er.prev[0] < FLOW_KW or not er.edge or er.value[0] >= FLOW_KW:
            return False
        until = er.edge[0]
        chg, pw = self.r[(x, "charging")], self.r[(x, "power")]
        last_cmd = max([tc for (tc, key, _, _, _) in self.cmds if key[0] == c], default=-INF)
        own = max([tc + SETTLE for (tc, y, val, c2) in self.own_cmds if y == x], default=-INF)
        since = max(er.prev_first1, last_cmd + self.p.chargers[c].latency, s.start, own)
        wait = None
        for r in (chg, pw):
            idle = r.value is False if r is chg else (r.value is not None and r.value[0] < TRICKLE_KW)
            if idle and not r.stale and until >= max(r.first1, since) + SETTLE:
                if r.after(since + SETTLE, self.now):
                    return True
                if r.push and r.lag < INF:
                    wait = max(wait or -INF, since + SETTLE + r.lag + SETTLE + 1e-3)   # (its silence counts then)
        if wait is not None and self.now < wait:
            self.wake.add(wait)
            return "wait"
        return False

    def _another_charger_for(self, c, e):
        """Another EVP charger at charger c's place could hold a car plugged in within window e: it holds no household
        car firmly and has not said "no car" by a report seen after that plug-in."""
        site = self.p.chargers[c].site
        for c2, ch2 in self.p.chargers.items():
            s2 = self.chs[c2]
            if c2 == c or ch2.site != site or (s2 is not None and s2.firm and s2.occupant in self.p.cars):
                continue
            if s2 is None and ch2.plug is not None and self.r[(c2, "plug")].value is False and \
                    self.r[(c2, "plug")].after(e[1], self.now):
                continue
            return True
        return False

    def _contested(self, c, s, x):
        """[N1] Car x could equally be the car in another charger that shows an unidentified car: its own plug-in does
        not fit c's better than that charger's. Then neither takes it by default (hands off until evidence decides)."""
        mine = self._coincide(s, self.cars[x], x, SETTLE)
        for c2, s2 in self.chs.items():
            if c2 == c or s2 is None or s2.firm or s2.dormant or not s2.occupied or \
                    s2.excluded.get(x, (None, None))[1] or x in s2.not_here:
                continue
            if self._occ(c2)[0] is not True:
                continue
            theirs = self._coincide(s2, self.cars[x], x, SETTLE)
            if not (mine and not theirs):
                return True
        return self._may_show_later(c, x)

    def _may_show_later(self, c, x):
        """[N1, A1] Revision 14 (G): another charger at charger c's place, with no session open, whose plug entity has
        not said "no car" by a report seen after car x's own plug-in, may still show x (its next poll): x is not taken
        into c by default, nor paused there for every candidate, until it has (as K2's newcomer and N1's elimination
        already wait)."""
        cx = self.cars[x]
        if cx is None:
            return False
        site = self.p.chargers[c].site
        return any(c2 != c and ch2.site == site and self.chs[c2] is None and ch2.plug is not None and
                   not self.r[(c2, "plug")].after(cx.edge[1], self.now) for c2, ch2 in self.p.chargers.items())

    def _joint(self, c, s, extra=()):
        """[N1] revision 7 (Z21): several household cars that report plugged in at this place and several chargers
        here that show an unidentified car: each car is in one charger whose plug-in its own plug-in fits (nothing
        rules it out there), each charger holds one car at most. If every such assignment gives charger c the same
        car, it is that car (elimination: a car that fits only another charger leaves this one to the other car).
        Only where no charge point EVP does not see is declared and no other charger here can still show a car."""
        site = self.p.chargers[c].site
        if self.p.sites[site].other_charge_points:
            return None
        X = []
        for x in self.p.cars:
            cx = self.cars[x]
            if not self._reports(x) or cx is None or cx.firm or self._car_plug(x) is not True:
                continue
            loc = self._x_site(x, cx.start, cx.obs0)
            if x not in extra and (loc is None or self._loc_conflict(x, loc, site)):
                continue                      # (only a car whose own location says it is here; revision 14: or one
            X.append(x)                       # whose location is still due, taken as here: H)
        K = []
        for k, sk in self.chs.items():
            if self.p.chargers[k].site != site or (sk is not None and sk.firm and sk.occupant in self.p.cars):
                continue
            if sk is None or sk.dormant or not sk.occupied or sk.firm or self._occ(k)[0] is not True:
                if sk is None and self.p.chargers[k].plug is not None and self.r[(k, "plug")].value is False and \
                        all(self.r[(k, "plug")].after(self.cars[x].edge[1], self.now) for x in X):
                    continue                  # it says "no car", seen after their plug-ins: it holds none of them
                return None                   # another charger here may still show one of the cars: no elimination
            K.append(k)

        def fits(k, x):
            sk, cx = self.chs[k], self.cars[x]
            if sk.excluded.get(x, (None, None))[1] or x in sk.not_here or k in cx.not_at:
                return False
            if self._coincide(sk, cx, x, SETTLE):
                return True                   # its own plug-in fits; or, where the charger's car showed only by its
            if not sk.by_flow or not sk.edge or sk.edge[0] == -INF:   # energy, its own energy start fits that
                return False
            # revision 9 (R7): every energy start it reported since its plug-in counts, also one that EVP's own
            # lever (or the car itself) has stopped since (remembered for the plug-in, as N5 remembers)
            return any(e[1] >= cx.edge[0] and sk.edge[0] - SETTLE <= e[1] and e[0] <= sk.edge[1] + SETTLE
                       for e in self.drew.get(x, []) if e)
        if any(not any(fits(k, x) for k in K) for x in X):
            return None                       # a car that fits none of them: it is somewhere else (cannot eliminate)
        got = set()

        def assign(i, used):
            if i == len(X):
                got.add(next((x for x, k in used.items() if k == c), None))
                return
            for k in K:
                if k not in used.values() and fits(k, X[i]):
                    used[X[i]] = k
                    assign(i + 1, used)
                    del used[X[i]]
        assign(0, {})
        return got.pop() if len(got) == 1 and None not in got else None

    def _default(self, c, s):
        """[N1] Revision 15 (F): D12's "until then it follows its plan via its own lever ... and not via a charger it may
        not be at": a household car the defaults would take, whose plan says pause and that has its own pausing lever
        A1 may use, is not taken (by the charger's lever) before that own lever has stopped it for this plug-in; its
        stop then shows N5's evidence (the charger still delivering: it is not the car in it)."""
        who = self._default_(c, s)
        if who in self.p.cars and self.cars[who] is not None and self._car_edge(who)[1] and s.narrow and \
                self._coincide(s, self.cars[who], who, SETTLE):
            return who                        # (its own exact plug-in fits this one: it is the car it says it is)
        if who in self.p.cars and self.plan.get(who) == "pause" and self._own_pause(who) and \
                self.sent.get((who, "car")) != "off" and self._own_lever_ok(who) and \
                not any(y == who and v == "off" and tc >= s.start for (tc, y, v, _) in self.own_cmds):
            return "wait"
        if who in self.p.cars:
            offs = [tc for (tc, y, v, _) in self.own_cmds if y == who and v == "off" and tc >= s.start]
            cp = self.p.cars[who]
            lives = [sen.lag for sen in (cp.charging, cp.power) if sen is not None and _live(sen)]
            if offs and lives:                # (a polled car's stop shows at its next poll: N5 waits for that itself)
                due = max(offs) + 3 * SETTLE + max(lives) + self._energy_lag(c) + 1.0   # (and the charger's report)
                if self.now < due:            # (its stop has not yet shown what it shows: N5, then decide)
                    self.wake.add(due)
                    return "wait"
        return who

    def _default_(self, c, s):
        """[N1-N3] D12: who is in charger c when nothing identifies the car exactly. A household car that reports
        plugged in (and nothing places elsewhere) is the car in it (N1); with several, the one whose own plug-in fits
        and the others' do not. With none, a car that reports nothing (no plug or charging sensor, or its plug state is
        unknown now) is the car in it when it is the only one (N2). With none of either, it is a guest or an unknown car
        (N3): never controlled as a household car. A car whose own plug-in fits this charger's while its location says
        it is elsewhere is a conflict the sensors cannot settle (F5.2): hands off. Returns a car id, 'foreign', 'wait'
        (a reading that may still rule a candidate out is due) or None (hands off: the sensors cannot tell)."""
        R, B, U, locwait, late = [], [], [], [], []
        other = self.p.sites[self.p.chargers[c].site].other_charge_points
        idr = self.r[(c, "identity")]
        stranger = self.p.chargers[c].identity and idr.value is not None and idr.value not in self.p.cars and \
            idr.after(s.start - 1, self.now)
        for x in self.p.cars:
            why, fact = s.excluded.get(x, (None, None))
            cs = self.cars[x]
            if fact or x in s.not_here or (cs is not None and c in cs.not_at):
                continue                      # a fact, or the evidence (N5)
            if stranger and self._reports(x) and self._car_plug(x) is True and cs is not None and \
                    not self._coincide(s, cs, x, SETTLE):
                continue                      # [W3] revision 14 (A, W21d): an unmapped card is only a hint; it never
                                              # overrides a car's own report: it says nothing about a car whose own
                                              # plug-in fits this one, nor about one that cannot report; a car whose
                                              # own plug-in is another moment is then not taken for it (N1)
            e = cs.edge if cs is not None else (self.r[(x, "plug")].edge if self.r[(x, "plug")].value else None)
            if e is not None and s.edge and e[0] > s.edge[1] + SETTLE and (
                    (other or self._another_charger_for(c, e)) if self._live_unbroken(c, s) else
                    not self._new_car_sign(c, e[0], x)):
                if not self._live_unbroken(c, s) and not other and self._reports(x) and \
                        self._car_plug(x) is True and not any(self._loc_conflict(x, l, self.p.chargers[c].site) for l in
                                                              (self._x_site(x, e[0]), self._x_site(x, -INF))):
                    late.append(x)            # (revision 16: at a charger that cannot see a change it is no sign of
                                              # a new car, but it may be the car now in it: N2 does not take a car
                                              # that reports nothing while it may be)
                continue                      # its plug-in came clearly after this one, which a live plug entity saw,
                                              # and another charge point here can explain it; or (revision 9, R3) at a
                                              # charger that cannot see a change, nothing at the charger shows a new
                                              # car since (K3: "plugged in here" alone is no sign)
            if other and self._reports(x):
                if not (e is not None and s.edge and -INF < s.edge[0] and s.edge[0] - SETTLE <= e[1] and
                        e[0] <= max(s.edge[1], s.start) + SETTLE):
                    continue                  # a charge point EVP does not see is here: its plug-in must fit this one

            site_c = self.p.chargers[c].site
            locs = [self._x_site(x, s.start)] + ([self._x_site(x, cs.start, cs.obs0)] if cs is not None else [])
            if why == "car_side_place" or any(self._loc_conflict(x, l, site_c) for l in locs):
                if why != "car_side_place" and self._car_plug(x) is True and self._coincide(s, cs, x, SETTLE):
                    return None               # its own plug-in fits, its location says elsewhere: cannot tell
                continue                      # elsewhere by its location, the meter or the panel
            plug = self._car_plug(x) if self._reports(x) else None
            if plug is True and cs is None:
                return "wait"                 # (its car side has not seen the plug-in yet: next pass, K3 first)
            if plug is True and (self.p.cars[x].location is None or self.p.cars[x].location_proxy):
                U.append(x)                   # no location of its own: not known to be at a household place (N4)
                continue
            if plug is True:
                cpx = self.p.cars[x]
                lr = self.r[(x, "location")]
                t_loc = cs.start + (cpx.location.lag if cpx.location else 0.0) + 2 * SETTLE
                if lr.known is not None and self._x_site(x, cs.start, cs.obs0) is None and self.now < t_loc:
                    self.wake.add(t_loc)
                    locwait.append(x)         # its location since its own plug-in may still place it elsewhere:
                    continue                  # waited for, unless it cannot change the decision (below)
                if (lr.value is None and lr.known is not None) or lr.stale or \
                        self._x_site(x, -INF) is not None and self._loc_conflict(x, self._x_site(x, -INF), site_c):
                    U.append(x)               # [N1/N4] revision 7 (C): its location is unknown now (it went unknown, or
                    continue                  # old data) or its newest word is elsewhere: no "here" after its lag,
                                              # hands off until it tells
            idle = self._idle_while_flowing(c, x) if plug is True else False
            if idle is False and plug is True:
                idle = self._idle_until_stop(c, s, x)     # (revision 15, F: the energy that just stopped still tells)
            if idle == "wait":
                return "wait"                 # [N5] its "not charging" may be older than the energy: wait for it
            if idle:
                s.not_here.add(x)             # [N5] remembered for this plug-in (revision 7, Z40)
                continue
            if plug is True and not idle and self._sensor_unknown(x):
                U.append(x)                   # [N4] revision 11 (Q12): a sensor of it that could rule it out (its
                                              # power or charging state) is unknown now: hands off, never a default
            elif plug is True and not idle:
                R.append(x)
            elif not self._reports(x) or plug is None and self.p.cars[x].plug_only_with_energy:
                B.append(x)                   # it reports nothing: no sensor, or one that says "plugged" only with energy
            elif plug is None:
                U.append(x)                   # its sensor cannot tell now (unavailable, stale): it may be the one
        if R and not (other and B):
            # (revision 14, H: N1's elimination decides once the car it gives this charger has had its own chance (its
            # location, its power comparison): another car's reading that is still due (its location: taken as here
            # and as elsewhere, both must give the same car; its power) can only rule that other car out, which never
            # gives this charger another car, so it is not waited for)
            t = self._joint(c, s)
            if t in R and (not locwait or t == self._joint(c, s, extra=locwait)) and \
                    self._pending(c, s, t, strict=True) is None:
                return t
        if locwait:
            return "wait"
        if other and B:
            U, R = U + R, []                  # [N1] revision 7 (B): at a place with a charge point EVP does not see, a
                                              # plug-in that merely fits proves nothing while a household car that
                                              # reports nothing may be the one in this charger: hands off
        if len(R) > 1:
            fit = [x for x in R if self._coincide(s, self.cars[x], x, SETTLE)]
            R = fit if len(fit) == 1 else R
        for x in list(R):
            pend = self._pending(c, s, x, strict=True)
            if pend is not None and pend < INF:
                self.wake.add(pend)
                return "wait"                 # its location or power may still rule it out
            if pend == INF:
                if self._power_differs(c, s, x):
                    R.remove(x)               # one draws, the other shows nothing: not one and the same
                    if not any(y == x and tc >= s.start for (tc, y, _, _) in self.own_cmds):
                        s.not_here.add(x)     # (revision 11, Q16: remembered for this plug-in, as N5; EVP's own later
                                              # stop of the car no longer shows it. Not when the car's own state may
                                              # be EVP's: its own lever acted since the plug-in, D8)
                else:
                    return None               # the comparison that could rule it out is missing: hands off
        if R:
            if len(R) == 1 and not self._contested(c, s, R[0]):
                return R[0]
            return self._joint(c, s)          # [N1] revision 7 (Z21): several cars or chargers: the one assignment
                                              # in which every car is in a charger its own plug-in fits
        if B:
            return B[0] if len(B) == 1 and not U and not late and not self._contested(c, s, B[0]) else None
        return None if U else "foreign"

    def _sensor_unknown(self, x):
        """[N4] Revision 11 (Q12, Q19): a configured power or charging sensor of car x that had a value is unknown now
        (unavailable, asleep)."""
        cp = self.p.cars[x]
        def gone(k, sen):
            rd = self.r[(x, k)]
            return sen is not None and rd.unk_at > -INF and (rd.value is None or self.now < rd.ret_at + SETTLE)
        # (revision 13, A: a value back within SETTLE after its gap is a new observation that cannot count yet, R1)
        pw = self.r[(x, "power")]
        return gone("power", cp.power) or (gone("charging", cp.charging) and
                                           not (cp.power is not None and pw.value is not None and not pw.stale))
        # (not an HA restart; revision 13, L: a charging state unknown while the car's own power is known still lets
        # the car tell: its power says whether, and how much, it draws)

    def _told(self, c, s):
        """[A3] A household car that may be in charger c (no fact against it) reported a change to "plugged" or
        "charging" that fits the charger's plug-in (a re-report is no change). Remembered for the session, until the
        told car itself reports "unplugged" after the plug-in and that has stood SETTLE (revision 11, Q4: W1's fact; a
        shorter one is a blip, K1)."""
        if s.told in self.p.cars:
            rd = self.r[(s.told, "plug")]
            cp = self.p.cars[s.told]
            g0 = self.gap_from[c][0]
            out = rd.value is False and not rd.stale and rd.reported_after(s.start) and \
                self.now - rd.first1 >= SETTLE and self._car_flow(s.told) is not True and \
                (cp.charging is None or self.chg_raw.get(s.told) in (None, "disconnected"))
            unpl = out and s.start <= g0 <= rd.first1
            if out and not unpl and not _live(self.p.chargers[c].plug):
                # revision 16 (C1): a charger that cannot show a car leave at all (no live plug entity) cannot
                # contradict the told car's own "unplugged" either: it ends "told" once the charger's energy is
                # reported after it (a car that left draws nothing there) or the car's own stable location, seen
                # after it, says it is not at this place
                site_x = self._x_site(s.told, rd.first1)
                unpl = (self._ch_flow(c) is True and self._energy_reading(c).reported_after(rd.first1)) or \
                    self._loc_conflict(s.told, site_x, self.p.chargers[c].site)
            # (R4: all its own sensors say it is out, one that still says charging or "plugged, waiting" contradicts
            # it; K5/D9: and it said so after the charger went unknown (a WiFi loss, not an HA restart) during this
            # session, so that the charger itself could not show the car leave)
            site = self.p.chargers[c].site
            n5 = s.told in s.not_here and any(
                c2 != c and s2 is not None and not s2.dormant and not s2.firm and s2.occupied and
                self.p.chargers[c2].site == site and self._fits_plugin(c2, s2, s.told) for c2, s2 in self.chs.items())
            # (revision 12, C2: N5's evidence ruled it out for this plug-in (its "not charging" while this charger
            # delivers, each seen SETTLE after the other), and its own plug-in also fits the plug-in of another charger
            # at this place that shows an undecided car (elimination); never on N5 alone, which a late or contradictory
            # report can give for a household car in it, P6c)
            fw, fact = self._exclusion(c, s, s.told)
            w1 = bool(fact) and fw != "plug_off"
            own = sorted((tc, val) for (tc, y, val, c2) in self.own_cmds if y == s.told and tc >= s.start)
            if not (unpl or w1) and own and own[-1][1] == "off" and self._idle_while_flowing(c, s.told) is True:
                n5 = True                     # revision 16 (C2): N5 after EVP's own-lever stop of the told car (its
                # "not charging" caused by EVP, while this charger kept delivering, each seen SETTLE after the other):
                # a car EVP itself stopped is not the car drawing here (a cabin preheating without such a stop keeps
                # A3's rule: N5 alone never ends "told")
            # (revision 15, E: a W1 fact for this plug-in (its power and phases, a card, DC, V2L, its plug-in being
            # another charger's) ends "told" too; its "unplugged" ends it only as above)
            if unpl or n5 or w1 or self._firm_elsewhere(c, s.told):
                self._log("told_ended", charger=c, car=s.told, by="car_unplugged" if unpl else "evidence" if n5 else
                          ("w1:" + fw) if w1 else "at_other")
                s.not_here.add(s.told)        # (W1's facts: a reported "unplugged" after the plug-in, or firmly in
                s.told = None                 # another charger; it does not tell again for this plug-in)
        if s.told is None and s.edge:
            a0, a1 = s.edge
            for x in self.p.cars:
                if s.excluded.get(x, (None, None))[1] or x in s.not_here or self._firm_elsewhere(c, x):
                    continue
                cs = self.cars[x]
                if cs is not None and cs.elsewhere_at < s.start:
                    continue                  # D7: the meter or the panel had placed this plug-in of it elsewhere
                pr = self.r[(x, "plug")]
                out_t = pr.first1 if pr.value is False and not pr.stale else \
                    pr.prev_first1 if pr.prev is False else -INF
                for key in ("plug_own", "plug", "charging"):
                    rd = self.r[(x, key)]
                    if rd.edge and rd.edge[1] <= out_t:
                        continue              # (revision 13, N: a plug-in from before the car's own latest "unplugged"
                                              # belonged to its ended pairing: it tells nothing about this plug-in)
                    if rd.known is True and rd.edge and rd.edge[1] >= a0 - 2 * SETTLE and \
                            rd.edge[0] <= max(a1, s.start) + 2 * SETTLE:
                        s.told, s.told_by = x, key
                        self._log("told", charger=c, car=x, by=key)
                        break
                if s.told:
                    break
        return s.told

    def _firm_elsewhere(self, c, x):
        """[W1] Car x is firmly in another household charger in HA (a fact)."""
        return any(c2 != c and s2 is not None and s2.firm and s2.occupant == x for c2, s2 in self.chs.items())

    def _sign_of_new_car(self, c, s):
        """[K3] S3: a dormant session (its car left, the charger still shows a car) is identified again at the first
        sign of a car: the charger was unknown since the car left, its energy started since, or its plug entity
        reported "car" by a report observed after the car left (a polled charger re-reports every poll)."""
        g0 = self.gap_start[c]
        if s.left_at < self.known_since[c] < INF and g0 != self.restart_at and \
                (g0 != self.gap_from[c][0] or (self.now <= self.known_since[c] + self._energy_lag(c) + SETTLE and
                                               self._gap_change(c) == "gap")):
            return "gap"                      # (revision 13, G: as for a guest's session: never HA's own restart, D8,
                                              # and after a loss of the charger only when its energy is not as before
                                              # at its return; a car that came in meanwhile shows itself by its energy)
        if self._ch_flow(c) is True and self._energy_reading(c).after(s.gone_at, self.now):
            return "energy"                   # energy after its car was out, whoever started it
        prd = self.r[(c, "plug")]
        if prd.value is True and not prd.push and prd.reported_after(s.gone_at):
            return "report"                   # a polled charger re-reports each poll; a live one only changes (revision
                                              # 3, F11: observed after its car was certainly out, as for energy)
        if prd.value is True and prd.push and not prd.stale and prd.first1 > s.left_at:
            return "report"                   # revision 12 (C3): a live one changed to "car" after its car left
        return None

    def _late_change(self, c, s):
        """[K3] F10: a charger that cannot show a change of car (LATE plug entity, no plug entity, or unknown during the
        session) holds a non-household or unknown occupant, and a household car reports a plug-in that may have been
        into it."""
        ch = self.p.chargers[c]
        if _live(ch.plug) and self.known_since[c] <= s.start:
            return None
        if s.firm and s.occupant in self.p.cars:
            return None
        if self.p.sites[ch.site].other_charge_points or \
                (self.flow_since[c] is not None and self.flow_since[c] <= s.start):
            return None                       # revision 7 (E): a charge point EVP does not see can explain the plug-in,
                                              # or the charger's energy never stopped (no new car without a break)
        for x in self.p.cars:
            cs = self.cars[x]
            if cs is None or cs.firm or cs.edge[1] <= s.start or self._car_plug(x) is not True or c in cs.not_at or \
                    not s.firm and cs.edge[0] <= s.edge[1] + SETTLE:
                continue                      # (an undecided session: only a plug-in clearly after it)
            if not self._new_car_sign(c, cs.edge[0], x):
                continue                      # revision 9 (R3): nothing at the charger shows a new car since its
                                              # plug-in ("plugged in here" alone is no sign)
            site = self._x_site(x, cs.start, cs.obs0)
            cp = self.p.cars[x]
            if cp.location is not None and not cp.location_proxy and (site is None or
                                                                      self._loc_conflict(x, site, ch.site)):
                continue                      # it is elsewhere, or its location has not told yet
            why, kind = self._exclusion(c, s, x)
            if kind or self._coincides_elsewhere(c, x, SETTLE):
                continue                      # ruled out, or its plug-in is another charger's
            if not s.firm and any(c2 != c and s2 is None and ch2.plug is not None and
                                  not self.r[(c2, "plug")].after(cs.edge[1], self.now)
                                  for c2, s2 in self.chs.items() for ch2 in (self.p.chargers[c2],)):
                continue                      # (an undecided session: another charger may still report it)
            return x
        return None

    def _new_car_sign(self, c, t, x):
        """[K3] Revision 9 (R3): charger c, which cannot see a change of car, shows a sign that car x came in since t:
        its energy started again after a reported stop, not by EVP (D8); or its power stepped since, not by EVP, from a
        value that did not fit x's own power to one that does (the car's own energy start fitting it); or EVP itself
        holds it off (a hold or a pause), so that no energy can show (x's plug-in is then the only sign there can be)."""
        rf = self.restart_flow[c]
        if rf >= t and not self._evp_caused(c, rf, "on"):
            return True
        if self._evp_off(c):
            e, er = self._draws(x), self._energy_reading(c)
            # revision 16 (C3): ... unless the car says it draws energy, a change seen after the charger's own report
            # of no energy began: a car drawing cannot be in a charger EVP holds off (N5)
            return not (e and self._ch_flow(c) is False and er.first1 <= e[0])
        cr, xr = self.r[(c, "power")], self.r[(x, "power")]
        return bool(cr.value is not None and cr.prev is not None and not cr.stale and not xr.stale and cr.first1 >= t and
                    cr.value[0] >= FLOW_KW and self._power_match(cr.value, xr.value) and
                    self._power_match(cr.prev, xr.value) is False and
                    not self._evp_caused(c, cr.first1, "on") and not self._evp_caused(c, cr.first1, "off"))

    def _reopen(self, c, s, why, t0, label=None):
        """[K3] S3: identify the charger again: a new session with an unknown car, plugged in somewhere in (t0, now].
        It starts with no "told" (revision 6, F5: the car that left told nothing about this plug-in)."""
        ns = ChargerSession(start=self.now, edge=(t0, self.now), occupied=True, narrow=False)
        if label is not None:
            ns.provisional = label
        self.chs[c] = ns
        self._log("charger_plugged", charger=c, by="after_" + why, maybe=False, window=ns.edge)
        return ns

    def _charger_side(self, c):
        # [C1-C3, K3, W3, N1-N4]
        ch = self.p.chargers[c]
        occ, maybe = self._occ(c)
        s = self.chs[c]
        prd = self.r[(c, "plug")]
        if occ is False and ch.plug is not None and prd.value is False and self.now - prd.first1 < SETTLE and \
                s is not None:
            occ = None                        # [C3] revision 3 (F5): a "no car" counts once it has lasted SETTLE
        # end of a session: the charger saw the cable come out (S3)
        # (a polled plug entity's "no car" counts only if observed after the session began: a poll can carry data
        # from before it, R02/R06c with a cloud cache)
        if s is not None and occ is False and (ch.plug is None or (prd.obs1 >= s.start if ch.plug.push else
                                                                    prd.after(s.start, self.now))):
            self._end_charger(c, s, "charger_unplug", prd.obs1)
            s = None
        if s is not None and occ is False:
            occ = None                        # a "no car" from before this session says nothing about it (C3)
        new = s is None and (occ is True or maybe)
        if new:
            if ch.plug is not None and (prd.value is True or maybe):
                edge = prd.edge if prd.edge else (prd.obs0, prd.obs1)
                start = prd.first1
                narrow = _narrow(ch.plug, edge)
                if prd.stale:                 # [R1] old data (a cloud clock behind): the plug-in lies somewhere up to
                    edge, start, narrow = (edge[0], max(edge[1], prd.arr)), max(start, prd.arr), False   # its arrival
            else:
                fs = self.flow_start[c] if self.flow_start[c] is not None else self.now
                if self.known_since[c] < INF:
                    fs = max(fs, self.known_since[c])   # [R1] revision 6 (F4): never an energy start from before the
                                                        # charger's last return
                edge = (fs - self._energy_lag(c) - SETTLE, fs)
                start = fs
                # a flow start is a plug-in window only at a charger that cannot see plugs (FLOW-ONLY); where a plug
                # entity exists and did not show the car, the plug-in time is unknown (a timer, a lost report: R20)
                narrow = ch.plug is None and _narrow(ch.power, edge)
            s = ChargerSession(start=start, edge=edge, occupied=bool(occ), narrow=narrow)
            s.by_flow = ch.plug is None or not (prd.value is True or maybe)
            self.chs[c] = s
        if s is None:
            return
        if occ is True and not s.occupied and not s.firm and ch.plug is not None and prd.value is True and prd.edge:
            s.edge = (s.edge[0], max(s.edge[1], prd.edge[1]))   # [C1] "Preparing" may not yet have been the car:
            s.narrow = _narrow(ch.plug, s.edge)                 # its plug-in is somewhere up to "car"
        s.occupied = occ is True or (s.occupied and occ is None and not maybe)
        if s.by_flow and ch.plug is not None and prd.value is True and prd.edge and \
                prd.first1 >= s.start - ch.plug.lag - SETTLE and not s.firm:
            # the plug entity showed the car after all: its plug-in window is the session's (the car was in before
            # the energy started, so the window ends there at the latest)
            if prd.edge[0] <= s.start:
                s.by_flow, s.edge = False, (prd.edge[0], min(prd.edge[1], s.start))
                s.narrow = _narrow(ch.plug, s.edge)
            else:                             # the plug report came later than its lag allows: no window from it
                s.by_flow = False
                lo = self._no_car_bound(c)    # (revision 15, D: but the car came in after the entity's "no car")
                if lo > s.edge[0]:
                    s.edge, s.narrow = (lo, min(s.edge[1], s.start)), False
        lv = self.r[(c, "lever")]
        if s.by_flow and s.edge[0] > -INF and (self._evp_caused(c, s.start, "on") or (
                lv.value == "on" and lv.edge and lv.edge[0] > -INF and
                abs(lv.first1 - s.start) <= self._energy_lag(c) + SETTLE)):
            s.edge, s.narrow = (self._no_car_bound(c), s.start), False   # energy began because a relay was
            # switched on (by EVP or anyone): the car may have been in long before (K14, R22), but (revision 15, D)
            # never before the plug entity's own newest "no car"
        if new:
            self._log("charger_plugged", charger=c, by="plug" if ch.plug else "flow", maybe=maybe and not occ,
                      window=s.edge)
            a = next((y for y, cy in self.cars.items() if cy is not None and cy.by == "assumed" and cy.at == c), None)
            if a is not None and s.by_flow and self._car_flow(a) is True and self.sent.get((a, "car")) != "off" and \
                    not self._sensor_unknown(a):
                # (revision 15, I: as N4 everywhere: not while its power or charging sensor is unknown now, whichever of
                # the car's and the charger's reports comes first)
                # [N1] revision 7 (A): the energy the assumed car says it draws shows at its charger: the charger
                # confirms the assumption. (Revision 7b: not while EVP's own lever has stopped that car for its plan:
                # its "charging" is then from before the stop took effect, and the charger side decides, N1-N5)
                return self._match(c, s, a, "default_car", firm=True)
            if a is not None:
                s.told, s.told_by = a, "assumed"   # [A3] the car assumed here (N1) has told for this plug-in: not held
                self._log("told", charger=c, car=a, by="assumed")
        if s.firm and s.occupant in self.p.cars and s.by == "panel" and s.ans_unsure:
            why = self._answer_yields(c, s)   # [N6] D10: the car's own later report wins over a correction naming it
            if why:
                self._undo_panel(c, s, why)
            elif self._car_plug(s.occupant) is True and (self._car_edge(s.occupant)[0] is None or
                                                         self._car_edge(s.occupant)[0][0] == -INF or
                                                         self._coincide(s, self.cars[s.occupant], s.occupant, SETTLE)):
                s.ans_unsure = False          # its own "plugged", fitting this plug-in: confirmed (K1/K2 from now on)
        if s.firm and s.occupant in self.ids and s.occupant not in self.p.cars:
            # [K2/A5] revision 16 (C6): a car removed from the setup ends its pairings: the charger is decided again
            # (N1-N4) for the plug-in it showed, as at the end of a pairing EVP cannot confirm (what EVP held for the
            # car is given back by A5: its owner left the setup)
            self._log("unmatch", charger=c, car=s.occupant, by="car_removed")
            s = self._reopen(c, s, "car_removed", s.edge[0])
        if s.firm and s.occupant in self.p.cars:
            s = self._suspension_step(c, s)
        g0 = self.gap_start[c]                # (a WiFi loss, or a live "no car" shorter than SETTLE: K2; an HA restart
        replug = _live(ch.plug) and not s.dormant and not (s.firm and s.occupant in self.p.cars) and \
            prd.value is True and not prd.stale and prd.prev is False and prd.prev_first1 >= s.start
        if replug:
            g0 = prd.prev_first1              # (revision 13, M: its live plug entity said "no car" during this guest's,
                                              # allowed or undecided session and "car" again, however short: as K1 since
                                              # revision 12, the charger saw the cable come out)
        panel_kept = s.by == "panel" and g0 == self.gap_from[c][0]   # (revision 13, M: a panel correction holds
        # through a loss of the charger (D9), not through its own live "no car", even one shorter than SETTLE: D1, "the
        # answer holds until the cable comes out")
        gap = not s.dormant and not (s.firm and (s.occupant in self.p.cars or panel_kept)) and (replug or (
            s.start <= g0 < self.known_since[c] < INF and g0 != self.restart_at and
            (g0 != self.gap_from[c][0] or (self.now <= self.known_since[c] + self._energy_lag(c) + SETTLE and
                                           self._gap_change(c) == "gap"))))   # is EVP's own, D8; after a WiFi loss
        # only when something shows a change, K5/D9: the energy is not as before the gap, and not by EVP; revision 11
        # (Q3): judged at the charger's return (its energy lag + SETTLE), a later change is the session's own)
        if s.dormant or (s.firm and s.occupant not in self.p.cars) or (not s.firm and s.hands_off) or gap:
            # S3, one rule: a charger whose car may have changed unseen (its household car left while it still
            # shows a car; or a guest/allowed car at a charger that cannot show a change of car, F10; or an undecided
            # car) is identified again at the first sign of a new car. Revision 10 (R17): a gap of the charger during
            # a guest's or an undecided session is such a sign too (K3; not after a panel correction, N6)
            why = self._sign_of_new_car(c, s) if s.dormant else "gap" if gap else None
            x = self._late_change(c, s) if not why else None
            rf = self.restart_flow[c]
            if not why and not x and not s.firm and ch.plug is None and rf > s.start and \
                    self._ch_flow(c) is True and not self._evp_caused(c, rf, "on"):
                why = "energy_restart"        # [K3] D7a: energy again, not by EVP, at a charger that cannot see a
                                              # change, whose car was never decided: a new plug-in (D8: EVP's own stop
                                              # and start is not one)
            if why or x:
                if not s.dormant:
                    self._log("unmatch", charger=c, car=s.occupant, by="household_plugin:" + x if x else why)
                t0 = s.left_at if s.dormant else g0 if why == "gap" else s.start
                if x and not why:
                    t0 = max(t0, self.cars[x].edge[0])   # revision 7 (E): the change is that car's plug-in, no earlier
                old = s
                s = self._reopen(c, s, why or "plugin_of:" + x, t0,
                                 label=(s.occupant if s.firm else s.provisional) if why == "gap" else None)
                if why == "gap":
                    # revision 10 (R17, R9): a live plug entity saw the new "car": its own plug-in moment is the
                    # session's (exact); a car ruled out for the guest and plugged in before the gap stays out
                    if _live(ch.plug) and prd.value is True and prd.edge and prd.edge[1] >= g0:
                        s.start, s.edge = prd.first1, (max(prd.edge[0], g0), prd.edge[1])
                        s.narrow = _narrow(ch.plug, s.edge)
                    if old.firm or old.provisional == "foreign":
                        s.before = {y: cy for y, cy in self.cars.items() if cy is not None and cy.edge[1] < g0 - SETTLE}
                if why in ("gap", "energy_restart") and not old.firm and old.provisional != "foreign" and \
                        old.told in self.p.cars and self.cars[old.told] is not None and \
                        self._car_plug(old.told) is True and self.cars[old.told].start <= old.start + 2 * SETTLE:
                    s.told, s.told_by = old.told, old.told_by   # (A3: the car that told, still plugged in since
                    # (the same plug-in of it, no break), may still be the one: no hold; revision 14, E: also when the
                    # energy restarts at a charger without a plug entity, D7a)
            elif s.dormant:
                return                        # a status that hangs after the car left is no new car (C03)
        if s.firm:
            return
        if s.occupied and not s.dormant:
            for x in self.p.cars:
                # [N5] revision 15 (F): the evidence is taken (and remembered for this plug-in) at once, at every
                # evaluation, not only at the decision time: a car that says it does not charge while this charger
                # delivers (each SETTLE after the other) is not the car in it, nor one that draws while the charger
                # shows nothing (W1, before any own-lever command of it since the plug-in)
                if x in s.not_here or not self._reports(x) or self._car_plug(x) is not True or x == s.told:
                    continue                  # (not the car that told: N5 alone never ends "told", A3; its cabin
                                              # may be preheating from this charger)
                last_c = max([tc for (tc, key, _, _, _) in self.cmds if key[0] == c], default=-INF)
                if self._idle_while_flowing(c, x) is True or self._idle_until_stop(c, s, x) is True or (
                        self._power_differs(c, s, x) and
                        self._together(self.r[(c, "power")], self.r[(x, "power")]) and
                        last_c + ch.latency < self.r[(c, "power")].first1 and
                        not any(y == x and tc >= s.start for (tc, y, _, _) in self.own_cmds)):
                    # (W1 here as everywhere: both readings describe the same moment, with no EVP command at the
                    # charger in between)
                    s.not_here.add(x)
                    if self.cars[x] is not None:
                        self.cars[x].not_at.add(c)   # (and for the car's own plug-in: it stays plugged in where it
                                                     # is, so a later session of this charger is not it either)
                    self._log("evidence", charger=c, car=x, by="n5")
        cands, ev = self._candidates(c, s)
        # the leading car: the card's car; else the ONE car whose plug-in coincides (a car that coincides with two
        # chargers' plug-ins still competes but cannot lead: M12, R12); else the one car whose SoC rose
        coinc = [x for x, e in ev.items() if e in ("edge", "wide", "near")]
        rise = [x for x, e in ev.items() if e == "soc_rise"]
        lead = next((x for x, e in ev.items() if e == "identity"), None)
        if lead is None and len(coinc) == 1 and not self._coincides_elsewhere(c, coinc[0]):
            lead = coinc[0]
        if lead is None and not coinc and len(rise) == 1:
            lead = rise[0]
        lead_by = ev.get(lead)
        if lead_by == "edge" and self.p.sites[ch.site].other_charge_points and any(
                not self._reports(y) and y in cands for y in self.p.cars):
            lead_by = "wide"                  # [W3] revision 7 (B): where another charge point is declared, an exact
                                              # plug-in proves nothing while a silent household car may be the one
        if lead_by in ("identity", "edge") and (occ is True or lead_by == "identity") and \
                (lead_by != "edge" or lead not in s.not_here):   # (revision 11, Q16: N5's evidence is remembered)
            # firm once no other candidate can still report and nothing outstanding could exclude it (F5.5)
            if not any(y != lead and self._may_still_report(y, s) for y in cands) and \
                    (lead_by != "edge" or self._pending(c, s, lead) is None):
                return self._match(c, s, lead, lead_by, firm=True)
        # "Preparing" (maybe) is shown as a car only with a coincident household plug-in and no card tap reported (an
        # RFID tap gives "Preparing" too: G14, R03); it never makes a car firm (F5.3) and is never decided (N4)
        tapped = ch.identity and self.r[(c, "identity")].value is not None and \
            self.r[(c, "identity")].after(s.start - 1, self.now)
        shows = occ is True or (maybe and bool(coinc) and not tapped) or (ch.plug is None and s.occupied)
        if not shows or ch.open_place:
            return                            # "Preparing" alone is no car (an RFID tap gives it too): G14
        if lead is not None:
            prov, pby = lead, lead_by
        elif len(cands) == 1:
            prov, pby = cands[0], "only_candidate"
        elif not cands and occ is True:
            prov, pby = "foreign", "all_excluded"
        else:
            prov, pby = None, ""
        if s.provisional and (prov is None or pby in ("only_candidate", "all_excluded")) and \
                (s.provisional in cands or s.provisional == "foreign") or self._settling() and s.provisional:
            prov = s.provisional              # a weak label stays while it is still possible (no flicker)
        s.decide_at = self._decide_time(c, s)
        if lead_by == "edge":
            pend = self._pending(c, s, lead)
            if pend is not None and pend < INF:
                s.decide_at = max(s.decide_at, pend)    # it may still become firm by its exact plug-in
        due = self.now >= s.decide_at and not self._settling() and self.known_since[c] < INF
        # (revision 10, R17: S2, nothing is decided while the charger itself is unknown)
        who = self._default(c, s) if due else None      # [N1-N3] D12: decide by the defaults, never ask
        if who in self.p.cars:
            return self._match(c, s, who, "default", firm=True)
        if who == "foreign" and (occ is True or ch.plug is None and s.occupied and occ is None):
            prov, pby = "foreign", "default"  # [N3] a guest or a car EVP does not know: shown as such, never
                                              # controlled as a household car (held if the setting is on)
        elif s.hands_off and s.provisional and (who == "wait" or who is None and s.provisional == "foreign"
                                                and pby != "identity"):
            prov = s.provisional              # (a decided label stays while a reading is awaited: no flicker;
                                              # revision 9, R11: also against an exact plug-in that the defaults
                                              # could not take, only a card replaces it)
        if prov != s.provisional:
            s.provisional = prov
            if prov:
                self._log("provisional", charger=c, car=prov, by=pby)
        if due and who != "wait" and not s.hands_off:
            s.hands_off = True                # [N4] hands off, shown why (behind "?"); decided again by any evidence
            self._log("hands_off", charger=c, candidates=sorted(cands), label=s.provisional)

    def _no_car_bound(self, c):
        """[S2] Revision 15 (D): the earliest moment the car now in charger c can have come in, by its plug entity: after
        that entity's newest "no car" (the report's own observation start; once "car" has followed it, its first report
        less the entity's lag). -inf where it has no plug entity or did not say "no car"."""
        ch, prd = self.p.chargers[c], self.r[(c, "plug")]
        if ch.plug is None or prd.stale:
            return -INF
        if prd.value is False:
            return prd.obs0
        if prd.value is True and prd.prev is False and prd.prev_first1 > -INF:
            return prd.prev_first1 - ch.plug.lag
        return -INF

    def _coincides_elsewhere(self, c, x, margin=0.0):
        """[W3] Car x's plug-in also coincides with another charger's open plug-in (that does not exclude x)."""
        return any(c2 != c and s2 is not None and not s2.firm and not s2.dormant and x not in s2.excluded and
                   self._coincide(s2, self.cars[x], x, margin) for c2, s2 in self.chs.items())

    def _match(self, c, s, x, by, firm):
        s.occupant, s.firm, s.by, s.provisional = x, firm, by, None
        s.confirmed_at = s.paired_at = self.now
        self._log("match", charger=c, car=x, by=by, firm=firm)
        if x in self.p.cars:
            cs = self.cars[x]
            if cs is None:
                cs = CarSession(start=s.start, edge=s.edge)
                self.cars[x] = cs
            cs.at, cs.place, cs.firm, cs.by = c, self._site_of(c, x), True, "charger:" + by
            self._log("place", car=x, place=cs.place, at=c, by="match:" + by)
            for c2, s2 in self.chs.items():       # it cannot be in another socket
                if c2 != c and s2 is not None and s2.provisional == x:
                    s2.provisional = None

    def _site_of(self, c, x):
        """[L1] A charger is at its configured place, unless the car's stable location is another known place (a
        portable charger): then there."""
        loc = self._x_site(x, -INF)
        return loc if loc in self.p.sites else self.p.chargers[c].site

    def _end_charger(self, c, s, why, t_obs):
        self._log("charger_unplugged", charger=c, occupant=s.occupant, by=why)
        x = s.occupant
        if x in self.p.cars:
            cs = self.cars[x]
            if cs is not None and cs.at == c and cs.by != "assumed":
                self.unplugged_at[x] = t_obs
                self.cars[x] = None
                self._log("unplugged", car=x, by="charger:" + c, firm=False)
                self._let_go(x)
        self.chs[c] = None

    def _settling(self):
        return self.now < self.restart_at + SETTLE + 1

    # ------------------------------------------------------------------ the panel (N6): the only human input
    def _unpair(self, c, s, why):
        """End charger c's pairing with its household car (a panel correction, or the car's own report wins, D10): what
        EVP held for that car is given back; the charger is undecided again and is decided by the defaults."""
        x = s.occupant
        self._log("unmatch", charger=c, car=x, by=why)
        s.occupant, s.firm, s.by, s.provisional, s.suspended = None, False, "", None, None
        s.hands_off, s.ans_unsure = False, False
        if x in self.p.cars:
            s.not_here.add(x)
            cs = self.cars[x]
            if cs is not None and cs.at == c:
                self.cars[x] = None if self._car_plug(x) is not True else \
                    CarSession(start=cs.start, edge=cs.edge, obs0=cs.obs0, not_at={c})
            self._let_go(x)

    def _panel(self, c, v):
        """[N6] D12 / D10: a manual correction on the charger's page in the panel (a car, 'guest', 'allow', or 'none' =
        no car here). It replaces what EVP concluded for the charger. 'none' is refused while energy flows (a car draws)
        and leaves the charger waiting for a sign of a new car (K3). A correction naming a car that had not said
        "plugged" yields to that car's own later report that it is elsewhere (_answer_yields)."""
        s = self.chs[c]
        self._log("answer", charger=c, v=v, panel=True)
        if v == "none":
            if self._ch_flow(c) is True:
                self._log("answer_refused", charger=c, v=v, why="energy")
                return
            if s is None:
                return
            if s.firm and s.occupant in self.p.cars:
                self._unpair(c, s, "panel:no_car")
            self._log("unmatch", charger=c, car=s.occupant, by="panel:no_car")
            s.occupant, s.firm, s.by, s.provisional = None, False, "no_car", None
            s.dormant, s.decide_at, s.told, s.hands_off = True, None, None, False
            s.left_at = s.gone_at = self.now
            return
        if v in self.p.cars and self._says_unplugged(v, -INF):
            self._log("answer_refused", charger=c, v=v, why="car_not_plugged")
            return                            # [N6] revision 10 (R16): its own live "not plugged" (held its lag +
                                              # SETTLE) wins over a correction naming it, also one reported before
        if s is None or s.dormant:
            s = ChargerSession(start=self.now, edge=(self.now - SETTLE, self.now), occupied=True, narrow=False)
            self.chs[c] = s
        elif s.firm and s.occupant in self.p.cars and s.occupant != v:
            s.panel_out = s.occupant          # (revision 10: given back if the correction is undone, D10)
            self._unpair(c, s, "panel")
        if v in self.p.cars:
            for c2, s2 in self.chs.items():
                if c2 != c and s2 is not None and s2.firm and s2.occupant == v:
                    self._unpair(c2, s2, "panel_elsewhere")      # a car is in one charger only
            s.not_here.discard(v)
            s.ans_unsure = self._car_plug(v) is not True
            self._match(c, s, v, "panel", firm=True)
        else:
            self._match(c, s, "guest" if v == "guest" else "allowed", "panel", firm=True)

    def _says_unplugged(self, x, t):
        """[N6] Revision 10 (R16): car x's own live plug (or charging) sensor says "not plugged", and that has stood its
        lag + SETTLE since t (a car plugged in by then would have reported it)."""
        cp, rd = self.p.cars[x], self.r[(x, "plug")]
        return bool(_live(cp.plug or cp.charging) and rd.value is False and not rd.stale and
                    self.now >= max(t, rd.first1) + rd.lag + SETTLE)

    def _undo_panel(self, c, s, why):
        """[N6] D10: the car's own later report wins over a correction naming it: the charger is undecided again (and
        the car the correction had replaced may be the one again, revision 10)."""
        self._unpair(c, s, "panel_undone:" + why)
        y, s.panel_out = s.panel_out, None
        if y is not None:
            s.not_here.discard(y)
            if self.cars.get(y) is not None:
                self.cars[y].not_at.discard(c)

    def _answer_yields(self, c, s):
        """[N6] D10: a car placed in charger c only by a panel correction while its own sensor did not say "plugged" (a
        polled "unplugged" may be a cache), whose own report since the correction places it elsewhere: a fact (W1; for
        a live car also its reported "unplugged", revision 6 F3), a stable location elsewhere, or its own plug-in,
        reported after the correction, that does not fit charger c's plug-in and fits another charger's open plug-in (a
        car in it, not only "Preparing"). Returns why, or None."""
        x = s.occupant
        saved, s.occupant = s.occupant, None
        why, fact = self._exclusion(c, s, x)
        s.occupant = saved
        if fact and (why in ("dc", "v2l", "card") or why == "plug_off" and _live(self.p.cars[x].plug or
                                                                                  self.p.cars[x].charging) and
                     self.r[(x, "plug")].reported_after(s.confirmed_at)):
            return why
        if self._says_unplugged(x, s.confirmed_at):
            return "plug_off"                 # revision 10 (R16): its live "not plugged", also from before the tap,
                                              # has stood its lag + SETTLE since the tap (a car plugged in reports)
        site = self._x_site(x, s.confirmed_at)
        if site is not None and self._loc_conflict(x, site, self.p.chargers[c].site):
            return "away" if site == "away" else "other_place"
        e, _ = self._car_edge(x)
        rd = self.r[(x, "plug_own")] if self.p.cars[x].plug is not None else self.r[(x, "plug")]
        if e is not None and rd.first1 >= s.confirmed_at and not self._coincide(s, self.cars[x], x, SETTLE):
            for c2, s2 in self.chs.items():
                if c2 != c and s2 is not None and not s2.dormant and s2.occupied and \
                        not (s2.firm and s2.occupant in self.p.cars) and self._coincide(s2, self.cars[x], x):
                    return "plugin_at:" + c2
        return None

    # ------------------------------------------------------------------ S5 car side
    def _pairing_ends_by_car(self, x, cs, c):
        """[K1] S3, the end of a pairing on the car's side. Returns (earliest time the car can have left, why, suspend)
        or None. (1) The car's "unplugged", a change seen during the pairing, ends it; D5: it only suspends it while the charger's own plug entity shows a car and was never unknown since the car was
        last seen plugged (K2 decides at the car's next report). (2) The car's energy and the charger's disagree
        (_energy_disagrees) for a pairing that is not confirmed (R15, R32)."""
        s = self.chs[c]
        if s is None:
            return None
        if self._charges_elsewhere(x, c):          # (revision 12, C1: also after a card; the car's own report wins)
            return s.start, "elsewhere", False      # [N5] it charges while its charger delivers nothing: elsewhere
        if not self._confirmed(c) and self.known_since[c] < INF and self.r[(x, "plug")].value is not True and \
                self._energy_disagrees(x, c, s.start):
            return s.start, "energy", False
        rd = self.r[(x, "plug")]
        if rd.value is False and not rd.stale and rd.first1 >= max(s.start, s.confirmed_at) and rd.edge and \
                rd.first1 > self.unplugged_at[x]:
            left = max(rd.edge[0], s.start)
            ch = self.p.chargers[c]
            sees = _live(ch.plug) and self.r[(c, "plug")].value is True and \
                self.known_since[c] <= left and not self._energy_disagrees(x, c, s.start) and \
                not (self.r[(c, "plug")].prev is False and self.r[(c, "plug")].prev_first1 >= left)
            # (revision 12, C3: D5 only where the charger saw no unplug: a "no car" it reported after the car was last
            # seen plugged, even one shorter than its lag (then "car" again), is the charger seeing it)
            fs = self.flow_since[c]
            if sees and _live(ch.power) and self._ch_flow(c) is True and fs is not None and fs <= left:
                # (look again once the car's power could disagree with it)
                self.wake.add(max(rd.first1, self.r[(x, "power")].obs1) + 2 * SETTLE + ch.power.lag + 1.0)
                if not s.contradiction_logged:    # its live plug entity and live energy saw no break: it decides
                    s.contradiction_logged = True
                    self._log("contradiction", car=x, charger=c, why="car_says_unplugged_charger_flows")
                return None
            return left, "car", sees
        return None

    def _charges_elsewhere(self, x, c):
        """[N5] D12: car x says it charges while charger c says it delivers nothing, each by a report seen SETTLE after
        the other's state began (a late report on either side is no evidence): x is not in c. Replaces A4's
        "the car keeps drawing, its charger reports none" (which let go of the car until the cable was out)."""
        chg, pw = self.r[(x, "charging")], self.r[(x, "power")]
        cands = [r for r in (chg, pw) if r.value is not None and not r.stale and
                 (r.value is True if r is chg else r.value[0] >= FLOW_KW)]
        if not cands or self._ch_flow(c) is not False:
            return False
        er = self._energy_reading(c)
        if er.stale:
            return False
        ch = self.p.chargers[c]
        last_cmd = max([tc for (tc, key, _, _, _) in self.cmds if key[0] in (c, x)], default=-INF)
        since = max(er.first1, last_cmd + ch.latency)    # (EVP's own pause makes an earlier "charging" outdated)
        for r in cands:
            newer = (chg if r is pw else pw)
            if newer.value is not None and not newer.stale and newer.obs1 > r.obs1 and \
                    (newer.value is False if newer is chg else newer.value[0] < FLOW_KW):
                continue                      # its newer reading says it does not charge
            if r.after(since + SETTLE, self.now) and er.after(max(r.first1, r.since) + SETTLE, self.now):
                return True                   # (revision 14, F: its reading counts from its first report after it
                                              # was unknown, also after HA's restart: nothing from before is current)
        return False

    def _energy_disagrees(self, x, c, t0):
        """[K1, K2, A4] S3, the energy rule for a pairing: car x's and charger c's live power disagree after t0: one REPORTED nothing
        flowing after the other's energy began, and the other still shows energy SETTLE after that report (its silence
        counts only after its lag + SETTLE). Silence alone never starts a disagreement: a lost message looks the same
        (R35). Only live (push) power on both sides; the newest of the car's power and charging state decides (S6).
        Returns which side still shows energy ("car_flows" / "charger_flows"), or a false value."""
        cp, ch = self.p.cars[x], self.p.chargers[c]
        xr, cr, xc = self.r[(x, "power")], self.r[(c, "power")], self.r[(x, "charging")]
        if not (cp.power and cp.power.push and ch.power and ch.power.push) or xr.value is None or cr.value is None \
                or xr.stale or cr.stale or self._energy_reading(c) is not cr:
            return False
        if xc.value is not None and not xc.stale and xc.obs1 > xr.obs1 and xc.value != (xr.value[0] >= FLOW_KW):
            return False                      # the car's charging state is newer and says otherwise: its power lags
        for none, flows, who in ((xr, cr, "charger_flows"), (cr, xr, "car_flows")):
            if none.value[0] < TRICKLE_KW and flows.value[0] >= FLOW_KW and \
                    none.obs1 >= max(t0, flows.first1) and flows.after(none.obs1 + SETTLE, self.now) and \
                    none.after(flows.obs0 + SETTLE, self.now):
                return who                    # which side still shows energy (revision 3, F12: and the other side
                                              # still shows none SETTLE after its newest report of energy)
        return None

    def _car_side(self, x):
        # [L1-L3, D1, D5]
        rd = self.r[(x, "plug")]
        plug = self._car_plug(x)
        cs = self.cars[x]
        if cs is not None and cs.at in self.p.chargers and cs.by != "assumed":
            c = cs.at
            end = self._pairing_ends_by_car(x, cs, c)
            if end is not None and end[2] and self.chs[c].occupant == x and self.now < rd.first1 + SETTLE:
                self.wake.add(rd.first1 + SETTLE)
                return                        # [K1] revision 7 (D): D5's suspension counts once the car's "unplugged"
                                              # has lasted SETTLE (a shorter one, contradicted, changes nothing shown)
            if end is not None and end[2] and self.chs[c].occupant == x:
                s = self.chs[c]
                s.suspended, s.sus_by, s.left_at = rd.first1, "car", end[0]
                s.sus_from = rd.first1
                self._log("suspend", charger=c, car=x, by="car_unplug")
                self.cars[x] = None           # its own sensor says unplugged: not acted on, nothing given back yet
                return
            if end is not None:
                left, why, _ = end
                s = self.chs[c]
                if why == "elsewhere":
                    # [N5] it charges while its charger delivers nothing: it is elsewhere; the charger is decided again
                    self._log("unmatch_car", car=x, by="charges_elsewhere", firm=True)
                    self.cars[x] = CarSession(start=cs.start, edge=cs.edge, obs0=cs.obs0, narrow=cs.narrow,
                                              not_at=cs.not_at | {c})
                    if s is not None and s.occupant == x:
                        self._log("unmatch", charger=c, car=x, by="car_charges_elsewhere")
                        ch = self.p.chargers[c]
                        occ = self._occ(c)[0]
                        t0 = s.start
                        if _live(ch.plug) and s.start <= self.gap_start[c]:
                            t0 = self.gap_start[c]   # revision 16 (C5): a live plug entity watched its car until its
                            # loss (no "no car"): a change of car lies in the loss, not before it
                        if occ is True or (occ is None and ch.plug is not None):
                            # (revision 16, C5: also while its plug entity is unknown now, a charger just back: it
                            # said no "no car"; its next report shows the car in it, from the same window)
                            self._reopen(c, s, "elsewhere:" + x, t0).not_here.add(x)
                        else:
                            self.chs[c] = None
                            self._log("charger_unplugged", charger=c, occupant=x, by="car_charges_elsewhere")
                    self._let_go(x)
                    return
                gone = rd.value is False
                self._log("unplugged" if gone else "unmatch_car", car=x, by="car" if why == "car" else "energy",
                          firm=True)
                self.cars[x] = None if rd.value is not True else CarSession(start=self.now, edge=(-INF, self.now))
                if s is not None and s.occupant == x:
                    self._log("unmatch", charger=c, car=x, by="car_unplug" if why == "car" else "energy_disagrees")
                    s.occupant, s.firm, s.by, s.provisional = None, False, "car_left", None
                    s.dormant = True              # S3: re-identified at the next sign of a car (F6)
                    s.left_at, s.gone_at = left, self.now
                    s.decide_at, s.hands_off = None, False
                    if why == "car" and self.p.chargers[c].plug is None and \
                            self.paused_for.get((c, "pause")) == x and self.sent.get((c, "pause")) == "off":
                        # [A5] revision 7 (D): D5 ends the pairing at a charger that cannot see a plug, but EVP's pause
                        # stays until the charger is decided again (an empty charger draws nothing; a car still in
                        # it is still paused): its owner is now the charger's session
                        del self.paused_for[(c, "pause")]
                        self.keep_off[c] = (x, rd.first1)
                        self._log("keep", charger=c, car=x, why="car_unplug")
                self._let_go(x)
            return
        if cs is None and any(s is not None and s.occupant == x and s.suspended is not None for s in self.chs.values()):
            return                            # [K2] its suspended pairing decides first
        if plug is True and cs is None:
            edge = rd.edge if rd.edge else (rd.obs0, rd.obs1)
            if self.unplugged_at[x] > -INF and edge[1] <= self.unplugged_at[x]:
                edge = (-INF, rd.obs1)       # in again after its charger's unplug, but its own sensor saw no edge
            start = rd.first1 if rd.first1 > self.unplugged_at[x] else rd.obs1
            cs = CarSession(start=start, edge=edge)
            cs.obs0 = rd.obs0
            self.cars[x] = cs
            self._log("plugged", car=x, by="car", window=edge)
        if cs is not None and plug is False and not cs.firm and rd.value is False and not rd.stale and \
                _live(self.p.cars[x].plug or self.p.cars[x].charging) and self.now < rd.first1 + SETTLE:
            self.wake.add(rd.first1 + SETTLE)
            return                            # [K1] revision 10 (R10): a car not yet paired keeps its plug-in moment and
                                              # its energy starts through an "unplugged" shorter than SETTLE (a
                                              # contradicted one changes nothing shown, as K1 does for a pairing)
        if cs is not None and plug is False:
            self._log("unplugged", car=x, by="car", firm=rd.value is False)
            self.cars[x] = None
            self._let_go(x)
            return
        if cs is not None and self._in_v2l(x) and cs.at != "v2l":
            return self._set_place(x, cs, None, "v2l", "car:v2l")
        if cs is not None and cs.firm and cs.at == "other":
            # [W1] a place from the meter (or N1's "here, charger not known") ends when a household charger opens a
            # session it may be in, or decides
            for c, s in self.chs.items():
                if s is not None and not s.firm and not s.dormant and s.start > cs.start:
                    why, fact = self._exclusion(c, s, x)
                    if cs.by.startswith("meter") and self._car_edge(x)[1] and not self._coincide(s, cs, x):
                        continue              # revision 10 (R8): the meter's verdict stays while the new session's
                                              # window does not contain the car's exact plug-in (no flip, P7)
                    if not fact and why not in ("away", "other_place"):
                        self._log("place", car=x, place=None, at=None, by="session_at:" + c, firm=False)
                        cs.place, cs.at, cs.firm, cs.by = None, None, False, ""
                        break
        if cs is None or (cs.firm and cs.at is not None) or (self._settling() and cs.place is not None):
            return                            # (within SETTLE of a restart its label stays)
        site = self._x_site(x, cs.start, cs.obs0)
        away = site is not None and (site == "away" or site.startswith("!"))
        if cs.by == "location" and cs.place == "away" and not away:
            cs.place, cs.at, cs.by = None, None, ""
        # S5 place of a plugged car that no household charger has (yet)
        pending = []
        for c, ch in self.p.chargers.items():
            s = self.chs[c]
            if c in cs.not_at or (site is not None and self._loc_conflict(x, site, ch.site)):
                continue                                   # the evidence (N5) or its location says it is not there
            if s is not None and s.firm and s.occupant in self.p.cars and s.occupant != x:
                continue                                   # another household car is in it
            occ, maybe = self._occ(c)
            prd = self.r[(c, "plug")]
            if s is None and occ is False and ch.plug is not None and prd.after(cs.edge[1], self.now):
                continue                                   # empty after the car's plug-in: not there
            if s is not None and not s.dormant and (self._exclusion(c, s, x)[1] or x in s.not_here):
                continue
            if s is not None and s.firm and not self._late_change(c, s):
                continue                                   # a guest or allowed car is in it, seen live
            if s is not None and not s.dormant and s.edge and cs.edge[0] > s.edge[1] + SETTLE and \
                    self._live_unbroken(c, s) and (self.p.sites[ch.site].other_charge_points or
                                                   self._another_charger_for(c, cs.edge)):
                continue                                   # it showed its car, live, before this plug-in
            pending.append(c)
        if self.r[(x, "dc")].value is True:
            return self._set_place(x, cs, "away", None, "car:dc")
        if pending:
            lr = self.r[(x, "location")]
            label = ("away" if away else site) if site is not None else \
                (cs.place if cs.place is not None and (lr.value is None or not lr.stable(self.now)) else "pending")
            if cs.place != label:             # (an unknown or unstable location keeps the last label: F8)
                cs.place = label
                self._log("place_pending", car=x, chargers=pending, site=site)
            if self._settling() or site not in self.p.sites:
                return
            c = pending[0]
            ch = self.p.chargers[c]
            s0 = self.chs[c]
            blind_now = (ch.plug is not None and not _live(ch.plug)) or (ch.plug is None and self._occ(c)[0] is not True) \
                or self.known_since[c] == INF    # (revision 15, C: a charger unknown now cannot show a car either)
            if len(pending) == 1 and (s0 is None or s0.dormant) and blind_now and ch.site == site and \
                    self._reports(x) and not self.p.sites[site].other_charge_points and \
                    not self._shared_with(x, c, site):
                # [N1] revision 7 (A): the only charger at its place that can still hold it cannot show a car now (its
                # plug entity is late, or it is a socket that shows a car only by energy and none flows): the car is
                # ASSUMED to be in it, shown "probably <charger>", never acted on (no lever, the car's own neither),
                # until the charger shows a car (then the charger side decides, N1-N4) or the evidence (N5) says
                # it is elsewhere
                if self._charges_elsewhere(x, c):
                    cs.not_at.add(c)          # [N5] it charges while that charger delivers nothing: not there
                elif cs.by != "assumed" or cs.at != c:
                    cs.at, cs.firm, cs.by = c, False, "assumed"
                    self._log("place", car=x, place=cs.place, at=c, by="assumed", firm=False)
                return
            if cs.by == "assumed":
                cs.at, cs.by = None, ""
                self._log("place", car=x, place=cs.place, at=None, by="assumption_ended", firm=False)
            return
        if site is None:
            lr = self.r[(x, "location")]
            if cs.place is not None and not ((lr.value is None or lr.stale) and lr.known is not None):
                cs.place = None               # (revision 15, L3: a location unknown now (asleep) keeps the place shown,
                                              # as an unstable one does: no flicker; revision 16, C10: also old data,
                                              # HA's restored state after its own restart, which is unknown, R1)
            if not cs.by:
                cs.by = "unknown"
                if cs.place is None:
                    self._log("place", car=x, place=None, at=None, by="no_location_not_at_household_charger")
            return
        if away:
            return self._set_place(x, cs, "away", "other", "location", firm=False)   # a prior only: never firm
        # at a household site, but not at any of its chargers in HA: whose supply? (S5 meter rule)
        verdict = self._meter_verdict(x, cs, site)
        if verdict == "household":
            return self._set_place(x, cs, site, "other", "meter_step")
        if verdict == "public":
            return self._set_place(x, cs, "away", "other", "meter_no_step")
        if verdict == "wait":
            return
        # [N4] at home, on a charge point EVP does not know (or a public one in the zone): hands off, shown why
        self._set_place(x, cs, site, None, "hands_off", firm=False)

    def _shared_with(self, x, c, site):
        """[N1] Another household car that also reports plugged in at this place, with no charger, could be the car in
        charger c too: neither is placed there by default."""
        for y, cy in self.cars.items():
            if y == x or cy is None or cy.firm or c in cy.not_at or self._car_plug(y) is not True:
                continue
            sy = self._x_site(y, cy.start, cy.obs0)
            if sy is None or not self._loc_conflict(y, sy, site):
                return True
        return False

    def _set_place(self, x, cs, place, at, by, firm=True):
        if cs.place == place and cs.at == at and cs.firm == firm:
            return
        cs.place, cs.at, cs.firm, cs.by = place, at, firm, by
        if firm and at == "other":
            cs.elsewhere_at = min(cs.elsewhere_at, self.now)
        self._log("place", car=x, place=place, at=at, by=by, firm=firm)

    def _meter_verdict(self, x, cs, site):
        # [L2]
        sp = self.p.sites[site]
        m = self.meter[site]
        if sp.meter != "per_phase":
            return None
        xr = self.r[(x, "power")]
        flow_t = xr.first1 if xr.value is not None and xr.value[0] >= FLOW_KW else None
        if flow_t is None:
            xc = self.r[(x, "charging")]
            if xc.value is True:
                flow_t = xc.first1
        if flow_t is None:
            return "wait" if m["up"] else None     # nothing flows yet: the meter can tell once it does
        if xr.value is None:
            return None                            # the car's power is unknown: the meter cannot be matched
        lag = xr.lag
        w0, w1 = flow_t - lag - SETTLE, flow_t + SETTLE + sp.meter_lag
        for (s0, s1, ph, amps) in m["steps"]:
            if s1 < w0 or s0 > w1:
                continue
            if self._explained(site, s0, s1, ph, amps):
                continue
            xph = xr.value[1]
            xamps = xr.value[0] * 1000 / 230 / (xph or 1)
            if (xph is None or xph == ph) and abs(amps - xamps) / max(amps, xamps) <= MATCH_TOL:
                return "household"
        if not m["up"] or m["since"] > w0:
            return None
        if self.now < w1:
            self.wake.add(w1)
            return "wait"
        if sp.all_behind_meter and sp.meter_signed:
            return "public"                        # F9: only a meter that cannot be masked by export
        return None

    def _explained(self, site, s0, s1, ph, amps):
        for c, ch in self.p.chargers.items():
            if ch.site != site or self.flow_start[c] is None:
                continue
            if s0 - SETTLE - 60 <= self.flow_start[c] <= s1 + SETTLE:
                return True
        return False

    # ------------------------------------------------------------------ S7 actions
    def _evp_holds(self, c):
        return self.sent.get((c, "pause")) == "off"

    def _command(self, c_or_x, lever, value, reason, car, left=None):
        key = (c_or_x, lever)
        if self.sent.get(key) == value and key not in self.unsure:
            return
        self.unsure.discard(key)
        if left is None:
            x_ = c_or_x if lever == "car" else car
            left = x_ in self.p.cars and self._car_plug(x_) is False
        if left:
            # [D8] revision 15 (B2): a command for a car that has reported its own "unplugged" (a give-back after it
            # left) starts nothing of that car: it is no EVP start at the charger it left (K3 sees the next car)
            self.left_cmds.add((self.now, key))
        if key not in self.reissue and self.reissued.get(key, (None, 0))[0] != value:
            self.reissued.pop(key, None)       # [K4] a new command: its re-sends are counted afresh
        self.sent[key] = value
        self.cmds.append((self.now, key, value, reason, car))
        if lever == "car" and c_or_x in self.p.cars:
            # revision 7b: remember the charger a car's own lever acted "for" while the car was assumed in it (its stop
            # by the plan, and the start that undoes it, whoever sends it)
            last = next((o for o in reversed(self.own_cmds) if o[1] == c_or_x), None)
            at_c = self._own_lever_at(c_or_x) if reason == "plan(own_lever)" else None
            if at_c is None and value == "on" and last is not None and last[2] == "off":
                at_c = last[3]
            ats = {at_c} if at_c is not None and not left else set()
            if (reason == "plan(own_lever)" or ats) and not left:
                # revision 10 (R2): every undecided charger the car may be in (a plan candidate there): its start or
                # stop is EVP's own at each of them (D8), not a new car (K3)
                ats |= {c2 for c2, s2 in self.chs.items() if s2 is not None and not s2.firm and not s2.dormant and
                        c_or_x in self._plan_candidates(c2, s2)}
            for a in sorted(ats):
                self.own_cmds.append((self.now, c_or_x, value, a))
        if lever == "pause" and value == "off" and c_or_x in self.p.chargers:
            self.pause_log[c_or_x].append(self.now)
        self._act("command", target=c_or_x, lever=lever, value=value, reason=reason, car=car)

    def _release(self, c, why):
        self.holding.discard(c)
        self._log("release", charger=c, by=why)
        if self.sent.get((c, "pause")) == "off":
            self._command(c, "pause", "on", "release:" + why, None)

    def _let_go(self, x, why="let_go"):
        """[A5] When a car leaves, or its plan says charge while EVP cannot act for it, give back what EVP changed for it
        (charger switched off, car limit lowered). A hold is never lifted by it. (_owner_step catches every other end
        of an owner: revision 3.)"""
        for key, car in list(self.paused_for.items()):
            if car == x:
                del self.paused_for[key]
                if self.sent.get(key) == "off" and key[0] not in self.holding:
                    self._command(key[0], key[1], "on", why, x)
        if self.sent.get((x, "car")) == "off" and (why != "let_go" or self.plan.get(x) == "pause"):
            self._command(x, "car", "on", why, x)

    def _owner_step(self):
        """[A5] Revision 3 (F1-F3): every lever EVP holds has an owner: the plan pause of a configured car for the
        pairing it was sent for (also a suspended one), or the hold of a configured charger. When the owner ends (the
        pairing ends however it ends, the plan is charge or none ("Fra"), the car or the charger leaves the setup), EVP
        gives the lever back. One sweep, after the plan has acted."""
        for c in list(self.holding):
            if c not in self.p.chargers:
                self.holding.discard(c)
                self._log("release", charger=c, by="charger_removed")
        for c, (x, t_off) in list(self.keep_off.items()):
            s = self.chs.get(c)
            sen = self.p.cars[x].plug or self.p.cars[x].charging
            held = self._car_plug(x) is False and self.now >= t_off + sen.lag + SETTLE
            may = {x} | (set(self._plan_candidates(c, s)) if s is not None else set())
            if s is None or s.firm or s.hands_off or self.sent.get((c, "pause")) != "off" or \
                    (c, "pause") in self.paused_for or held or any(self.plan.get(y) != "pause" for y in may):
                del self.keep_off[c]          # decided again, gone, taken over by a plan or a hold, or the car's
                                              # "unplugged" has held its lag + SETTLE (it left: the next car may come),
                                              # or (revision 9, R4) the plan of the car it was kept for, or of any
                                              # household car that may be in it, no longer says "pause" (A5: a kept
                                              # pause ends with the plan's pause at the latest and always yields to
                                              # the plan's "charge")
            else:
                self.wake.add(t_off + sen.lag + SETTLE)
        ended = {}
        for key, x in list(self.paused_for.items()):
            why = self._owner_ends(key, x)
            if why is not None:
                del self.paused_for[key]
                ended[key] = (x, "let_go" if why == "pairing" else "give_back")
        for key, v in list(self.sent.items()):
            if not (isinstance(key, tuple) and len(key) == 2 and key[1] in ("pause", "car")) or v != "off":
                continue
            if key in self.paused_for or key[0] in self.holding or (key[1] == "pause" and key[0] in self.keep_off) or \
                    (key[1] == "pause" and key[0] in self.all_for):
                continue
            x, why = ended.get(key, (key[0] if key[1] == "car" else None, "let_go"))
            self._command(key[0], key[1], "on", why, x)

    def _owner_ends(self, key, x):
        """[A5] Why the owner of lever `key` (sent for car x) has ended, or None while it still holds."""
        if x not in self.p.cars or (key[1] == "pause" and key[0] not in self.p.chargers):
            return "removed"
        if self.plan.get(x) != "pause":
            return "plan"
        if key[1] == "pause":
            s, c = self.chs.get(key[0]), key[0]
            if s is None or s.occupant != x:
                return "pairing"
            sen = self.p.cars[x].plug or self.p.cars[x].charging
            if s.suspended is not None and sen is not None and self.r[(x, "plug")].value is not True and \
                    self.known_since[c] < INF:
                # [A5] revision 7 (F): a suspended pairing whose car cannot confirm it now (its plug state unknown;
                # revision 11, Q20: or "unplugged", D5) keeps the plan's lever at most the car's lag + SETTLE after its
                # charger is back
                due = max(s.suspended + (SETTLE if s.sus_by == "car" else 0.0), self.known_since[c]) + sen.lag + SETTLE
                # (a suspension by the car's "unplugged" begins SETTLE after it, K1; then the car's lag + SETTLE)
                if self.now >= due:
                    return "unconfirmed"
                self.wake.add(due)
            return None
        if self.cars[x] is not None or any(s is not None and s.occupant == x for s in self.chs.values()):
            return None
        return "pairing"

    def _resend(self, c):
        """[K4] Charger c may have lost EVP's last command (it was unknown; the guard wrote the same lever): send it again."""
        self.unsure |= {k for k in self.sent if isinstance(k, tuple) and len(k) == 2 and k[0] == c}

    def _back(self, dev, gone_at):
        """[K4] Revision 15 (A, A2): the lever state EVP wants is a standing intention. When a charger, or a car whose
        own lever EVP uses, is back from unknown, every command EVP sent to it that may not have reached it (sent while
        it was unknown, or within its latency and report lag before that showed) is sent again, in both directions: a
        start, a give-back or a hold's release as well as a pause."""
        self.back_at[dev] = self.now
        if dev in self.p.chargers:
            ch = self.p.chargers[dev]
            margin = ch.latency + self._gap_lag(dev) + SETTLE
        else:
            cp = self.p.cars[dev]
            margin = (cp.plug or cp.charging or cp.power or Sensor(0.0)).lag + 2 * SETTLE
        for key, v in self.sent.items():
            if not (isinstance(key, tuple) and len(key) == 2 and key[0] == dev and key[1] in ("pause", "car")):
                continue
            tc = max([c_[0] for c_ in self.cmds if c_[1] == key], default=-INF)
            if v in ("on", "off") and tc >= gone_at - margin:
                self.reissue.add(key)
            else:
                self.reissued.pop(key, None)  # (its last command had its time to arrive: the count starts afresh)

    def _reissue_step(self):
        """[K4] Revision 15: send again what may not have reached a device that is back (after every other step has
        said what it wants now: their own command replaces it). At most 3 re-sends of one command; then the runtime
        finding `command_lost` (the device drops out whenever EVP commands it) and EVP stops repeating it."""
        for c in self.p.chargers:
            # [K4] revision 15 (A): a charger that reports its own lever state (a relay) and still shows the state
            # from before EVP's last command, by a report seen after the command had its time (latency + SETTLE), did
            # not get it (an unavailability EVP did not see, a poll from before it): send it again. A state that
            # changed after the command (someone else switched it, A4) is not fought
            key, lv = (c, "pause"), self.r[(c, "lever")]
            v = self.sent.get(key)
            if v not in ("on", "off") or lv.value not in ("on", "off") or lv.stale or lv.value == v or key in self.reissue:
                continue
            tc = max([c_[0] for c_ in self.cmds if c_[1] == key], default=-INF)
            if lv.first1 < tc and lv.obs1 >= tc + self.p.chargers[c].latency + SETTLE:
                self.reissue.add(key)
        for key in sorted(self.unsure, key=str):
            # [K4] revision 16 (C9): a charger back from unknown (also after HA's own restart) whose pause EVP still
            # holds (its owner stands: a plan pause, also of a suspended pairing, a hold, a kept pause) and whose own
            # energy since its return shows that it forgot it, gets it again at once: the standing intention is
            # checked against the lever's actual state without waiting for the car to confirm the pairing (a value
            # R1 still holds back counts here: it decides nothing about a car, only that EVP's own pause is not held)
            c = key[0]
            if key[1] != "pause" or c not in self.p.chargers or self.sent.get(key) != "off" or \
                    self.known_since[c] == INF or not (key in self.paused_for or c in self.holding or
                                                       c in self.keep_off or c in self.all_for):
                continue
            er = self._energy_reading(c)
            flows = self._ch_flow(c) is True and not er.stale and er.obs0 >= self.known_since[c] - er.lag
            for sn in ("power", "flow"):
                pd = self.r[(c, sn)].pending
                if pd is not None and pd[3] is None and (pd[1] is True if sn == "flow" else
                                                         isinstance(pd[1], tuple) and pd[1][0] >= FLOW_KW):
                    flows = True
            if not flows:
                continue
            last = next((c_ for c_ in reversed(self.cmds) if c_[1] == key), None)
            if last is not None and last[0] < self.now:
                self._log("reissue", target=c, lever="pause", value="off", n=0)
                if key in self.paused_for:
                    self._command(c, "pause", "off", last[3], self.paused_for[key])
                else:                         # (the charger's own owner: a hold, a kept pause, the pause for every
                    self._command(c, "pause", "off",   # candidate: no car is named)
                                  "hold_unknown" if c in self.holding else "keep" if c in self.keep_off else
                                  "plan(all)", None)
        for key in sorted(self.reissue, key=str):
            dev = key[0]
            if dev in self.p.chargers and self.known_since[dev] == INF:
                continue                      # unknown again: wait for its next return
            if dev in self.p.cars and (self.now < self.back_at.get(dev, -INF) + SETTLE or any(
                    self.r[(dev, k)].pending is not None or (self.r[(dev, k)].cut is not None and
                                                             self.r[(dev, k)].value is None)
                    for k in ("plug", "plug_own", "charging"))):
                self.wake.add(self.back_at.get(dev, -INF) + SETTLE)
                continue                      # (a car back: its own entities report with it; SETTLE for them, and
                                              # until what R1/K1 hold back has settled)
            self.reissue.discard(key)
            v = self.sent.get(key)
            if dev in self.p.cars and v == "on" and self._car_plug(dev) is False:
                continue                      # (it has left meanwhile: nothing of it to give back; its next plug-in
                                              # starts with its own lever free)
            last = next((c_ for c_ in reversed(self.cmds) if c_[1] == key), None)
            if v not in ("on", "off") or last is None or last[0] == self.now:
                continue                      # (a step has just sent what it wants now)
            if last[3].startswith("plan") and last[4] in self.p.cars and \
                    v != ("off" if self.plan.get(last[4]) == "pause" else "on"):
                continue                      # revision 16: a re-send is always the CURRENT intention: a plan's
                                              # command whose plan has changed since is not sent again (what the plan
                                              # wants now is sent by the plan's own step once it may act)
            v0, n = self.reissued.get(key, (v, 0))
            n = n + 1 if v0 == v else 1
            self.reissued[key] = (v, n)
            if n > 3:
                if key not in self.findings:
                    self.findings[key] = self.now
                    self._log("finding", id="command_lost", target=dev, lever=key[1], value=v)
                continue
            self.unsure.add(key)
            self._log("reissue", target=dev, lever=key[1], value=v, n=n)
            why, car = last[3], last[4]
            if key[1] == "pause" and isinstance(car, str) and car in self.p.cars:
                s_, cs_ = self.chs.get(dev), self.cars.get(car)
                if not ((s_ is not None and s_.occupant == car) or self.paused_for.get(key) == car or
                        (cs_ is not None and cs_.at == dev)):
                    why, car = ("let_go", car) if v == "on" else (why, None)   # (its car is no longer there: what
                    # stands is that EVP holds nothing for it)
            self._command(dev, key[1], v, why, car, left=(last[0], key) in self.left_cmds)

    def _hold_from(self, c, s):
        """[A3] D4: a hold starts once no household car can still identify the car by its own exact plug-in (every
        live car's lag + SETTLE after the charger's plug-in)."""
        ts = [s.start]
        for x, cp in self.p.cars.items():
            sen = cp.plug or cp.charging
            if _live(sen) and not s.excluded.get(x, (None, None))[1]:
                ts.append(s.start + sen.lag + SETTLE)
        return max(ts)

    def _hold_step(self, c):
        """[A3] S7 Hold (D4), one rule: setting on, a car is in, it is unknown (or only known as "not ours" by its card),
        and no household car that may be here said "plugged" at this plug-in. The hold is a command like any other: sent
        again whenever the charger may have forgotten it (K4, the guard). Released only when this no longer holds
        (identified, answered, allowed, unplugged, setting off)."""
        ch = self.p.chargers[c]
        s = self.chs[c]
        want = bool(s is not None and ch.hold_unknown and not ch.open_place and s.occupied and not s.dormant and
                    (not s.firm or s.occupant == "foreign"))
        who = self._told(c, s) if want and not s.firm else None
        if c in self.holding:
            if not want or who:
                why = ("household_car_reported:" + who if who else "unplug" if s is None else "setting_off"
                       if not ch.hold_unknown else ("panel" if s.by == "panel" else "match") if s.firm else
                       "not_unknown")
                return self._release(c, why)
            last = max([tc for (tc, key, val, _, _) in self.cmds if key == (c, "pause") and val == "off"], default=-INF)
            if self._ch_flow(c) is True and self.resent_hold.get(c) != last and \
                    self._energy_reading(c).after(last + ch.latency + self._energy_lag(c) + SETTLE, self.now):
                self.resent_hold[c] = last    # [K4] energy still flows after the hold had its time: the charger did
                self.unsure.add((c, "pause"))  # not keep it (or got EVP's commands out of order): send it again, once
            return self._command(c, "pause", "off", "hold_unknown", None)     # K4: again if it may be forgotten
        if not want or who or self.now < self._hold_from(c, s):
            return
        if ch.pause not in ("resumable", "cut"):
            if not s.nohold_logged:
                s.nohold_logged = True
                self._log("refrain", charger=c, why="hold_needs_resumable_lever")
            return
        self.holding.add(c)
        self._act("hold", charger=c)
        if self.all_for.pop(c, None) is not None:
            self.unsure.add((c, "pause"))     # (revision 8: the hold takes the lever over from the plan of all)
        self._command(c, "pause", "off", "hold_unknown", None)

    def _plan_candidates(self, c, s):
        """[A1] Revision 8: every household car that may be the one in charger c, per the current evidence: no fact
        against it (W1), not placed elsewhere by N5 or by its own location, and it has not reported "not plugged" for
        this plug-in (a car that reports nothing, or whose plug state is unknown now, may be the one)."""
        site = self.p.chargers[c].site
        out = []
        for x in self.p.cars:
            cs = self.cars[x]
            if s.excluded.get(x, (None, None))[1] or x in s.not_here or (cs is not None and c in cs.not_at):
                continue
            if self._reports(x) and self._car_plug(x) is False and not self._may_still_report(x, s):
                continue                      # it said "not plugged" for this plug-in
            locs = [self._x_site(x, s.start)] + ([self._x_site(x, cs.start, cs.obs0)] if cs is not None else [])
            if any(self._loc_conflict(x, l, site) for l in locs):
                continue                      # its own location says elsewhere
            out.append(x)
        return out

    def _own_pause(self, x):
        """[A1] The car has its own pausing lever that A1 could ever let EVP use: one whose stop pauses, on a car with
        its own location and a plug state of its own (revision 9, R6: as _own_lever_ok asks; a car placed only by a phone
        never follows its plan by its own lever)."""
        cp = self.p.cars[x]
        lv = cp.lever
        return bool(lv and lv.get("stop") and lv.get("stop_effect") in ("pause", "limit") and
                    cp.location is not None and not cp.location_proxy and not cp.plug_only_with_energy)

    def _no_guest(self, c, s, cands):
        """[A1, A3, N1, N2] Revision 8: the D12 defaults rule a guest out of charger c, whichever candidate is in it:
        a candidate that reports told EVP its plug-in at this plug-in (A3: never held; N1), at a place where no charge
        point EVP does not see is declared (there a fit proves nothing, revision 7 B); or every candidate reports
        nothing and no household car that reports, and may be at this place, says "plugged" (N2: one of the silent
        cars is the car in it; the owner's accepted risk D12i: a guest is taken for it)."""
        site = self.p.chargers[c].site
        if not self.p.sites[site].other_charge_points and \
                any(self._reports(x) and ((s.told == x and s.told_by == "assumed") or self._fits_plugin(c, s, x, SETTLE)) and
                    self._x_site(x, -INF) == site
                    for x in cands):
            return True                       # (revision 9: a car whose own location says this place, N1/D12: a car
                                              # without one, or with a phone, is not known to be here)
        if any(self._reports(x) for x in cands):
            return False
        for y in self.p.cars:
            if any(c2 != c and s2 is not None and s2.firm and s2.occupant == y for c2, s2 in self.chs.items()):
                continue                      # revision 9 (R5): firmly in another household charger (W1's fact)
            if self._reports(y) and self._car_plug(y) is not False:
                cy = self.cars[y]
                locs = [self._x_site(y, -INF)] + ([self._x_site(y, cy.start, cy.obs0)] if cy is not None else [])
                if not any(self._loc_conflict(y, l, site) for l in locs):
                    return False              # a car that reports may be the one plugged in here (N1 before N2)
        return True

    def _plan_all_step(self, c):
        """[A1, A5] Revision 8: a charger that shows a car EVP has not decided yet (deciding, or hands off), where every
        household car that may be the one in it has the same plan, "pause", follows that plan by the charger's own
        lever, whichever of them it is: only with a lever that pauses (never a stop that ends the session, A2), never
        while the D12 defaults leave a guest possible (_no_guest), never as a probe (only a pause; a start is the owner's end,
        A5), never against someone else who switched it on (A4). The owner of that pause is the plan of every
        candidate for this plug-in: when the charger is decided, the session ends, a candidate's plan is no longer
        "pause" or a guest becomes possible, the lever is given back (A5) unless a decided car's plan or the hold
        takes it over."""
        ch, s = self.p.chargers[c], self.chs[c]
        own = self.all_for.get(c)
        ok = s is not None and not s.firm and not s.dormant and s.occupied and not ch.open_place and \
            ch.pause in ("resumable", "cut") and c not in self.holding and (own is None or own[0] is s) and \
            not self._settling()
        cands = self._plan_candidates(c, s) if ok else []
        for x in list(cands):
            if self._reports(x) and self._idle_while_flowing(c, x) is True:
                s.not_here.add(x)             # [N5] revision 10 (R1): its "not charging" while the charger delivers
                cands.remove(x)               # rules it out now (remembered for this plug-in)
        if ok:
            occ = self._occ(c)[0]
            ok = (occ is True or ch.plug is None) and bool(cands) and \
                not any(self._reports(x) and self._sensor_unknown(x) for x in cands) and \
                all(self.plan.get(x) == "pause" for x in cands) and self._no_guest(c, s, cands) and \
                not any(self._reports(x) and self._own_pause(x) for x in cands)
            # (a candidate that reports and has its own pausing lever follows its plan by that lever (A1, D12); its
            # stop then shows whether it is the car in this charger (N5): the charger's lever would hide that)
        if ok:
            # revision 11 (Q2; replaces revision 10's count of chargers against candidates, R4): one test, no
            # counting: no candidate here may also be the car in another charger that shows a car not yet decided
            # (then which charger holds which car, and whether one of them holds a guest, is not known)
            mine = set(cands)
            ok = not any(c2 != c and s2 is not None and not s2.firm and not s2.dormant and s2.occupied and
                         (self._occ(c2)[0] is True or self.p.chargers[c2].plug is None) and
                         mine & set(self._plan_candidates(c2, s2)) for c2, s2 in self.chs.items()) and \
                not any(self._reports(x) and self._may_show_later(c, x) for x in cands)
            # (revision 14, G: nor while another charger here may still show a candidate by its next report)
        if ok and own is None:
            # revision 10 (R1): the first pause waits until every candidate's own evidence has had its chance: N5's
            # "not charging" while the charger delivers (its lag + SETTLE after the energy began) and W1's power
            # comparison. Paused earlier, no energy flows, the evidence can never come, and N1 takes the candidate.
            for x in cands:
                pend = self._pending(c, s, x, strict=True, loc=False)
                if (self._reports(x) and self._idle_while_flowing(c, x) == "wait") or \
                        (pend is not None and pend < INF and self.wake.add(pend) is None):
                    ok = False
                    break
        if ok and own is not None:
            last_off = max([tc for (tc, key, val, _, _) in self.cmds if key == (c, "pause") and val == "off"],
                           default=INF)
            ups = [t for (t, off_seen) in self.uncommanded[c] if t >= s.start and t > last_off
                   and off_seen >= last_off + ch.latency and t - self.known_since[c] > SETTLE + self._energy_lag(c)]
            if ups:
                s.plan_all_off = True         # [A4] someone else switched it on after EVP's pause: leave it
                self._log("override", charger=c, car=None, by="uncommanded_flow")
        if ok and s.plan_all_off:
            ok = False
        if not ok:
            if own is not None:
                del self.all_for[c]           # the owner ended: _owner_step gives the lever back (A5)
            return
        if ch.budget and self.sent.get((c, "pause")) != "off":
            n, win = ch.budget
            if len([t for t in self.pause_log[c] if self.now - t < win]) >= n:
                return
        if own is None:
            self._log("plan_all", charger=c, cars=sorted(cands), want="pause")
        self.all_for[c] = (s, tuple(sorted(cands)))
        self._command(c, "pause", "off", "plan(all)", tuple(sorted(cands)))

    def _confirmed(self, c):
        """[K2] A pairing counts (shown firm, acted on) only while it is not suspended and its charger is known."""
        s = self.chs[c]
        ks = self.known_since[c]
        if ks == INF and self.now - self.gap_from[c][0] < self._gap_lag(c):
            ks = self.gap_from[c][1]          # (revision 3: a gap still shorter than the charger's lag is nothing yet)
        return bool(s is not None and s.firm and s.suspended is None and ks < INF and
                    (ks <= s.confirmed_at or s.occupant not in self.p.cars))

    def _against(self, c, s, x):
        """[K2] After a suspension: does anything speak against car x still being in charger c? A W1 fact, a location
        elsewhere, or a location not yet seen after the suspension ('wait'). Another plug-in moment does not count
        here (the car's own blip makes one)."""
        saved, s.occupant = s.occupant, None
        why, fact = self._exclusion(c, s, x)
        s.occupant = saved
        if fact and why != "plug_off":
            return why
        ch = self.p.chargers[c]
        if s.sus_by == "gap" and ch.power is not None and self.p.cars[x].power is not None and \
                self.now < self.known_since[c] + ch.power.lag + SETTLE:
            return "wait"                     # revision 16 (C4): "nothing shows a change" (K5) is judged once the
                                              # charger's power since its return has had its lag + SETTLE to show one
                                              # (W1's power and phases), whichever report comes first
        since = s.sus_from if s.sus_from > -INF else s.suspended
        site = self._x_site(x, since)
        if site is not None and self._loc_conflict(x, site, self.p.chargers[c].site):
            return "away" if site == "away" else "other_place"
        cp = self.p.cars[x]
        if cp.location is not None and not cp.location_proxy:
            lr = self.r[(x, "location")]
            if not (lr.after(since, self.now) and lr.stable(self.now)) and \
                    self.now < s.suspended + cp.location.lag + 2 * SETTLE:
                return "wait"
        return None

    def _suspension_step(self, c, s):
        """[K1-K3] S3, one rule for a pairing EVP can no longer confirm. It is suspended (not acted on) after a gap of
        its charger, after the car's "unplugged" that the charger did not see (D5), or, for a car that cannot
        report its cable at a charger without a plug entity, after its energy stopped. It goes on once the car says
        "plugged" and nothing speaks against it; it ends (the charger is identified again, the old car as its label)
        when something does, when the car's "unplugged" holds after its lag, or, for a car that cannot report, at the
        next energy start. Returns the session now in the charger."""
        x = s.occupant
        cp, ch = self.p.cars[x], self.p.chargers[c]
        blind = cp.plug is None and cp.charging is None
        site_other = self.p.sites[ch.site].other_charge_points
        if ((blind or self._mute(x)) and not site_other and (ch.plug is None or s.by == "default")) or \
                (s.suspended is not None and s.sus_by == "car"):
            # [K2] D12 (F1/F2): a pairing EVP cannot confirm by itself (a car that reports nothing at a socket that
            # cannot see cars, or a car whose own "unplugged" the charger did not see) yields to another household car
            # that reports its own plug-in at this place since, which no other charger explains
            lr = self.r[(x, "location")]
            site = self._x_site(x, s.paired_at)
            if site is not None and lr.first1 > s.paired_at and self._loc_conflict(x, site, ch.site):
                # (revision 14, D: nor does it outlive the car's own stable location, new since the pairing, that
                # says it is not at this place: the car left; the charger waits for a sign of a new car, K3)
                self._log("unmatch", charger=c, car=x, by="location")
                cs = self.cars[x]
                if cs is not None and cs.at == c:
                    self.cars[x] = None
                self._let_go(x)
                s.occupant, s.firm, s.by, s.provisional = None, False, "car_left", x
                s.dormant, s.decide_at, s.hands_off = True, None, False
                s.left_at = max(s.confirmed_at, lr.edge[0] if lr.edge else lr.first1)
                # (it left when its location changed: its own plug-in from before that tells nothing about the
                # charger's next plug-in, A3)
                s.gone_at, s.suspended = lr.first1, None
                return s
            y = self._newcomer(c, s, s.left_at if s.suspended is not None else
                               s.paired_at if ch.plug is None else s.start - SETTLE)
            if y is not None:
                self._log("unmatch", charger=c, car=x, by="newcomer:" + y)
                cs = self.cars[x]
                if cs is not None and cs.at == c:
                    self.cars[x] = None
                self._let_go(x)
                return self._reopen(c, s, "newcomer:" + y, s.left_at if s.suspended is not None else s.confirmed_at,
                                    label=y)
        if s.suspended is None:
            ks = self.known_since[c]
            stop = self._stopped(c, s) if blind and not _live(ch.plug) else None
            if s.confirmed_at < ks < INF:
                s.suspended, s.sus_by = ks, "gap"
                g0 = self.gap_start[c]
                s.sus_from = g0 if -INF < g0 <= ks else ks   # [K5] D9: a report since the gap began says "still"
            elif stop is not None:
                s.suspended, s.sus_by, s.sus_from = stop, "stop", stop   # D8: not EVP's own stop
            else:
                return s
            self._log("suspend", charger=c, car=x, by=s.sus_by)
        if self.known_since[c] == INF:
            return s
        rd = self.r[(x, "plug")]
        why = None
        if blind:
            rf = self.restart_flow[c]
            if rf > s.suspended and self._ch_flow(c) is True and (s.sus_by != "gap" or
                                                                   not self._evp_caused(c, rf, "on")):
                why = "energy_start"          # energy after a reported stop (after a gap: not EVP's own start, D8)
            elif s.sus_by == "gap":
                why = self._gap_change(c)     # [K5] D9 (revision 4): back, and nothing shows a change: the same car
                if why == "wait":
                    return s
                if why is None:
                    return self._resume(c, s, x)
        elif rd.value is True and not rd.stale and rd.after(s.sus_from, self.now):
            why = self._against(c, s, x)
            if why == "wait":
                return s
            if why is None:
                return self._resume(c, s, x)
        elif s.sus_by == "car" and rd.value is False:
            rf = self.restart_flow[c]
            why = "energy_start" if rf > s.suspended and self._ch_flow(c) is True and \
                not self._evp_caused(c, rf, "on") else \
                self._against(c, s, x)        # D5: the charger decides, unless energy starts anew, or the car's
            if why == "wait":                 # location or a fact says it is elsewhere (a lost "no car")
                return s
        if why is None:
            return s
        self._log("unmatch", charger=c, car=x, by="suspended:" + why)
        cs = self.cars[x]
        if cs is not None and cs.at == c:
            self.cars[x] = None
        if blind:
            # (revision 13, K: decided again by the defaults first; what EVP holds for the car is given back by A5's
            # sweep at the end of this evaluation only if no pairing owns it again by then: no superfluous toggle)
            return self._reopen(c, s, "suspended:" + why, s.suspended, label=x)
        self._let_go(x)
        # its car left (or is not the one): the charger waits for a sign of a new car (K3)
        s.occupant, s.firm, s.by, s.provisional = None, False, "car_left", x
        s.dormant, s.decide_at, s.hands_off = True, None, False
        s.left_at = s.left_at if s.sus_by == "car" else s.suspended
        s.gone_at, s.suspended = (s.suspended if s.sus_by == "car" else self.now), None
        return s

    def _mute(self, x):
        """[K2] Revision 13 (F): car x reports its cable, but every one of its own cable entities (plug, charging,
        power) is unknown now (its integration removed, its cloud down, or asleep): it cannot confirm a pairing now,
        like a car that reports nothing."""
        cp = self.p.cars[x]
        ks = [k for k, sen in (("plug_own", cp.plug), ("charging", cp.charging)) if sen]
        pw = self.r[(x, "power")]
        flows = cp.power is not None and pw.value is not None and not pw.stale and pw.value[0] >= FLOW_KW
        return bool(cp.plug or cp.charging) and all(self.r[(x, k)].value is None for k in ks) and not flows
        # (revision 14, D: its power alone cannot say "unplugged": a car whose cable entities are unknown now and
        # whose power does not show it drawing cannot confirm its pairing either)

    def _newcomer(self, c, s, t0):
        """[K2] Another household car (one that reports) whose own plug-in, after t0, may have been into charger c: it
        is plugged in, nothing places it elsewhere (location, DC, V2L, the evidence), and no other charger can explain
        it (one that shows an undecided car, or one at this place that may still report it)."""
        ch = self.p.chargers[c]
        for y in self.p.cars:
            cy = self.cars[y]
            if y == s.occupant or not self._reports(y) or cy is None or cy.firm or cy.edge[1] <= t0 or \
                    c in cy.not_at or self._car_plug(y) is not True or self.r[(y, "dc")].value is True or \
                    self._in_v2l(y) or (self.p.cars[y].plug is not None and self.r[(y, "plug_own")].value is False):
                continue                      # (revision 15: nor a car whose own plug entity says "not plugged": a
                                              # late power report says nothing of a plug-in of it)
            sy = self._x_site(y, cy.start, cy.obs0)
            cpy = self.p.cars[y]
            if cpy.location is not None and not cpy.location_proxy and (sy is None or
                                                                        self._loc_conflict(y, sy, ch.site)):
                continue                      # elsewhere, or its location has not told yet
            if any(c2 != c and s2 is not None and not s2.firm and not s2.dormant and s2.occupied and
                   y not in s2.not_here and not s2.excluded.get(y, (None, None))[1] for c2, s2 in self.chs.items()):
                continue                      # another charger shows an undecided car: it may be that one
            if any(c2 != c and self.chs[c2] is None and ch2.site == ch.site and ch2.plug is not None and
                   not self.r[(c2, "plug")].after(cy.edge[1], self.now) for c2, ch2 in self.p.chargers.items()):
                continue                      # another charger here may still report it
            if cy.by == "assumed" and cy.at not in (None, c):
                continue                      # (revision 13, C: N1 assumes it in another charger here: that explains it)
            wait = [cy.edge[1] + self._energy_lag(c2) + SETTLE for c2, ch2 in self.p.chargers.items()
                    if c2 != c and ch2.site == ch.site and ch2.plug is None and
                    (self.chs[c2] is None or self.chs[c2].dormant)]
            if any(self.now < w for w in wait):
                self.wake.update(w for w in wait if w > self.now)
                continue                      # (revision 13, C: nor one here that shows a car only by its energy,
                                              # until its energy lag + SETTLE after this plug-in)
            return y
        return None

    def _resume(self, c, s, x):
        """[K2] The suspended pairing goes on."""
        s.suspended = None
        s.confirmed_at = self.now
        self._log("resume", charger=c, car=x)
        self.cars[x] = CarSession(start=s.start, edge=s.edge, at=c, place=self._site_of(c, x), firm=True,
                                  by="charger:resumed")
        return s

    def _evp_off(self, c):
        """[K2] D8: EVP itself holds charger c off now (its plan pause or hold, or its guard at 0 A)."""
        return self.sent.get((c, "pause")) == "off" or self.guard.get(c) == 0

    def _last_on(self, c):
        """[K2] D8: EVP's own latest start of charger c (a pause given back, a hold released, its guard lifted)."""
        return max([tc for (tc, key, val, _, _) in self.cmds if key[0] == c and key[1] in ("pause", "guard")
                    and val == "on"], default=-INF)

    def _stopped(self, c, s):
        """[K2] D8 (revision 4): the energy at a socket that cannot see cars stopped, and not by EVP: no energy while EVP
        does not hold it off, reported after the pairing was confirmed and after EVP's own last start took effect, or
        still none once EVP's own start has had its time (no car charges after it). EVP's own stop is no stop."""
        if self._ch_flow(c) is not False or self._evp_off(c):
            return None
        on = self._last_on(c) + self.p.chargers[c].latency
        if self.off_seen[c] > max(self.chs[c].confirmed_at, on):
            return self.off_seen[c]
        if on > s.confirmed_at and self._energy_reading(c).after(on, self.now):
            return on
        return None

    def _gap_change(self, c):
        """[K5] D9 (revision 4): after a gap of its charger, does anything show a change for a car that cannot report?
        None: nothing (the plug entity, if any, still says "car" and the energy is as before the gap, or as EVP's own
        lever made it); 'wait': the charger has not told yet; 'gap': a sign of a change."""
        f = self._ch_flow(c)
        if f is None or (self.p.chargers[c].plug is not None and self.r[(c, "plug")].value is None):
            return "wait"                     # the charger is not back until its plug entity is
        before = self.flow_before_gap[c] is True
        if (f is True) == before:
            return None
        if f is True and self.flow_start[c] is not None and self._evp_caused(c, self.flow_start[c], "on"):
            return None                       # EVP's own start (D8)
        if f is not True and self._evp_off(c):
            return None                       # EVP's own stop (D8)
        return "gap"

    def may_control(self, x):
        """[A1] S7: by which lever EVP may act for car x now, or (None, why). Revision 7b (D12): a car that is not
        certain in a charger EVP can act on, but that reports plugged in itself and whose own location says it is at a
        household place, follows its plan by its OWN lever (route "car", why "own_lever")."""
        route, why = self._may_control(x)
        if route is None and why in ("assumed", "place_unknown", "occupant_unknown", "unconfirmed") and \
                self._own_lever_ok(x):
            due = self._evidence_due(x)
            if due is not None:
                return None, "evidence_due"
            return "car", "own_lever"
        return route, why

    def _evidence_due(self, x):
        """[A1] Revision 15 (F): the first own-lever stop of car x for a charger that is still deciding waits, as A1's
        pause for every candidate does (revision 10), until the car's own evidence there has had its chance: N5's "not
        charging" while the charger delivers, and W1's comparison of its power (or its charging) with the charger's.
        Stopped earlier, the car shows nothing more, and N1 may take it for another car. Returns the time due, or None."""
        if self.plan.get(x) != "pause" or self.sent.get((x, "car")) == "off":
            return None
        c = self._own_lever_at(x)
        cs = self.cars[x]
        s = self.chs.get(c) if c is not None else None
        if s is None or s.firm or s.dormant or not s.occupied or x in s.not_here or (cs.at == c and cs.by == "assumed"):
            return None
        cpx = self.p.cars[x]
        live = any(_live(sen) for sen in (cpx.power, cpx.charging) if sen is not None)
        # (a polled car's own evidence takes its polls: its own lever does not wait for it, only for another car's)
        due = []
        if live and self._idle_while_flowing(c, x) == "wait":
            due.append(INF)
        for y in self.p.cars:
            # (nor while another car's own-lever stop for this charger has not yet shown what it shows: one car's
            # evidence at a time, so that the second stop does not hide the first one's, N5)
            offs = [tc for (tc, y2, v, c2) in self.own_cmds if y2 == y and v == "off" and c2 == c and tc >= s.start]
            cpy = self.p.cars[y]
            cy = self.cars.get(y)
            ey, ny = self._car_edge(y) if cy is not None else (None, False)
            mine_y = ny and any(c2 != c and s2 is not None and not s2.dormant and s2.narrow and
                                self._coincide(s2, cy, y, SETTLE) for c2, s2 in self.chs.items()) and \
                not (s.narrow and self._coincide(s, cy, y, SETTLE))
            if y != x and y not in s.not_here and offs and not mine_y and \
                    any(_live(sen) for sen in (cpy.power, cpy.charging) if sen is not None):
                # (not for a car whose own exact plug-in is another charger's and not this one's: its stop shows there)
                lag = max((sen.lag for sen in (cpy.charging, cpy.power) if sen is not None and _live(sen)),
                          default=0.0)
                t_y = max(offs) + 3 * SETTLE + lag + 1.0     # (as N1 waits for it, _default)
                if self.now < t_y:
                    due.append(t_y)
                    self.wake.add(t_y)
        pend = self._pending(c, s, x, strict=True, loc=False) if live else None
        xr, cr = self.r[(x, "power")], self.r[(c, "power")]
        ch = self.p.chargers[c]
        if live and x not in s.ruled_out and xr.value is not None and cr.value is not None and not xr.stale and \
                not cr.stale and xr.value[0] >= FLOW_KW and cr.value[0] >= FLOW_KW and \
                self._power_match(cr.value, xr.value) is False and \
                ((xr.value[1] and cr.value[1] and xr.value[1] != cr.value[1]) or xr.value[0] < cr.value[0]):
            # (only where the difference cannot be the car's own reading of what it MAY draw (an admissible power,
            # cars.md 2.17, is above what the charger delivers on the same phases): other phases, or less power)
            # (both draw, at another power or phases: W1's fact needs both values held with no EVP command at the
            # charger in between (a hold, its release): wait until it has had that chance)
            last = max([tc for (tc, key, _, _, _) in self.cmds if key[0] == c], default=-INF)
            t = max(xr.first1, cr.first1, last + ch.latency) + SETTLE + max(
                0.0 if (r_.push and r_.lag <= SETTLE) else r_.lag + SETTLE for r_ in (xr, cr)) + 1.0
            if xr.first1 < last + ch.latency and xr.push:
                t = max(t, last + ch.latency + SETTLE + xr.lag + SETTLE + 1.0)   # (its silence through the command)
            if self.now < min(t, s.start + 6 * SETTLE + max(xr.lag, cr.lag)):
                due.append(t)
                self.wake.add(t)
        if pend is not None and pend < INF:
            due.append(pend)
        elif pend == INF:
            xr, cr = self.r[(x, "power")], self.r[(c, "power")]
            if xr.value is not None and cr.value is not None and not xr.stale and not cr.stale and \
                    (xr.value[0] >= FLOW_KW) != (cr.value[0] >= FLOW_KW):
                cp, ch = self.p.cars[x], self.p.chargers[c]
                # (when W1's comparison (_power_differs) can hold: each side seen SETTLE after the other's value
                # began, a push source's silence counting after its lag + SETTLE, a polled one at its next report)
                t = max(max(xr.first1, s.start) + SETTLE + cr.lag + (SETTLE if cr.push else 0.0),
                        max(cr.first1, s.start) + SETTLE + xr.lag + (SETTLE if xr.push else 0.0))
                cap = s.start + max(cp.power.lag, ch.power.lag) * 2 + 3 * SETTLE
                if self.now < min(t, cap) + 1.0:
                    due.append(min(t, cap) + 1.0)
                    self.wake.add(min(t, cap) + 1.0)
        if not due:
            return None
        ch = self.p.chargers[c]
        cap = max(s.start, cs.start) + 4 * SETTLE + (ch.power or ch.status or ch.plug or Sensor(0.0)).lag
        if self.now >= cap:
            return None                       # (bounded: what has not shown by then is left to N1-N5)
        self.wake.add(cap)
        return min(max(due), cap)

    def _own_lever_ok(self, x):
        """[N1, A1] Revision 7b, D12: "a household car that reports plugged in at a household place ... until then it
        follows its plan via its own lever only if it is known to be at home": the car says "plugged" by its own plug or
        charging sensor (one that also says it while not charging), its own location (stable, seen after the plug-in)
        is a household place, and it has a lever whose stop pauses (never a stop that ends the session, never a probe).
        Its charger side stays what it is (an assumption is shown "probably", not firm)."""
        cs, cp = self.cars[x], self.p.cars[x]
        if cs is None or cs.manual or not (cp.lever and cp.lever.get("stop") and
                                            cp.lever.get("stop_effect") in ("pause", "limit")):
            return False
        if not self._reports(x) or cp.plug_only_with_energy or self._car_plug(x) is not True or \
                self._sensor_unknown(x):
            return False                      # (revision 11, Q12: not while a sensor of it is unknown now, N4)
        site = self._x_site(x, cs.start, cs.obs0)
        c = self._own_lever_at(x)
        return site in self.p.sites and c is not None and self.p.chargers[c].site == site

    def _own_lever_at(self, x):
        """[N1] Revision 7b: the EVP charger the car may still be in and that cannot confirm it yet ("until then" in
        D12): the charger it is assumed in (N1's car side) or paired in but not confirmed, or one at its place that
        shows a car, is still deciding (or hands off), and whose plug-in the car's own plug-in (an edge it saw) fits;
        else None (then L2 governs a car at a household place: hands off unless the meter tells)."""
        cs = self.cars[x]
        if cs is None:
            return None
        if cs.at in self.p.chargers:
            return cs.at
        site = self._x_site(x, cs.start, cs.obs0)
        for c, s in self.chs.items():
            if s is None or s.firm or s.dormant or c in cs.not_at or self.p.chargers[c].site != site:
                continue
            if s.told == x or self._fits_plugin(c, s, x):
                return c
            ch = self.p.chargers[c]
            if ch.plug is not None and not _live(ch.plug) and self._occ(c)[0] is not True and \
                    not s.excluded.get(x, (None, None))[1] and x not in s.not_here:
                return c                      # revision 9 (R14): a late charger whose session shows no car now (its
                                              # queued reports may be an earlier car's) cannot confirm it yet either
        return None

    def _may_control(self, x):
        cs = self.cars[x]
        cp = self.p.cars[x]
        if cs is None:
            return None, "not_plugged"
        if cs.manual:
            return None, "manual_override"
        if not cs.firm:
            return None, "assumed" if cs.by == "assumed" else "place_unknown"
        if cs.at in self.p.chargers:
            c = cs.at
            ch = self.p.chargers[c]
            s = self.chs[c]
            if s is None or s.occupant != x or not s.firm:
                return None, "occupant_unknown"
            if not self._confirmed(c):
                return None, "unconfirmed"
            if ch.pause or ch.start:
                return ("charger:" + c), "charger"
            if cp.lever:
                return "car", "household_charger"
            return None, "no_lever"
        if cs.place in self.p.sites and cs.at == "other" and cp.lever:
            return "car", "household_place"
        if cs.place == "away":
            return None, "away"
        return None, "no_lever"

    def _fits_plugin(self, c, s, x, margin=2 * SETTLE):
        """[A3, N1] Car x (no fact against it here) reported a change to "plugged" or "charging" (an edge it saw, not a
        re-report) that fits charger c's plug-in (the test of _told, without remembering it)."""
        if not s.edge or s.excluded.get(x, (None, None))[1] or x in s.not_here:
            return False
        a0, a1 = s.edge
        for key in ("plug_own", "plug", "charging"):
            rd = self.r[(x, key)]
            if rd.known is True and rd.edge and rd.edge[0] > -INF and rd.edge[1] >= a0 - margin and \
                    rd.edge[0] <= max(a1, s.start) + margin:
                return True
        cx = self.cars[x]
        # (revision 14: an energy start of its own since its plug-in that fitted stays a fit, as N1's elimination
        # remembers it (revision 9, R7): EVP's own pause stopping the car does not undo it)
        return cx is not None and any(e and e[0] > -INF and e[1] >= cx.edge[0] and e[1] >= a0 - margin and
                                      e[0] <= max(a1, s.start) + margin for e in self.drew.get(x, []))

    def _control_step(self, x):
        # [A1-A2]
        want = self.plan.get(x)
        cs = self.cars[x]
        if want is None or cs is None:
            return
        route, why = self.may_control(x)
        cp = self.p.cars[x]
        if route is None and want == "charge":
            self._let_go(x, "give_back")      # [A5] what EVP holds for it is given back: it charges as without EVP
        if route is None:
            key = ("refrain", x, why, want)
            if key not in self.sent:
                self.sent[key] = True
                self._log("refrain", car=x, want=want, why=why)
            return
        if route.startswith("charger:"):
            c = route.split(":", 1)[1]
            ch = self.p.chargers[c]
            s = self.chs[c]
            if c in self.holding:
                return
            if want == "pause":
                use_charger = ch.pause in ("resumable", "cut")
                if use_charger and ch.budget:
                    n, win = ch.budget
                    recent = [t for t in self.pause_log[c] if self.now - t < win]
                    if len(recent) >= n and self.sent.get((c, "pause")) != "off":
                        use_charger = False
                        self._log("lever_budget", charger=c)
                if use_charger:
                    self.paused_for[(c, "pause")] = x
                    self._command(c, "pause", "off", "plan", x)
                    if self.sent.get((x, "car")) == "off" and self.paused_for.get((x, "car")) == x:
                        # [A2/A5] revision 16 (C8): one plan pause, one lever: once the charger holds the pause for
                        # the car it confirmed, the car's own lever (used while the car was only assumed there) is
                        # given back; K4 sends it again if it may not have reached the car
                        del self.paused_for[(x, "car")]
                        self._command(x, "car", "on", "one_lever", x)
                    return
                if cp.lever and cp.lever.get("stop") and cp.lever.get("stop_effect") in ("pause", "limit"):
                    self.paused_for[(x, "car")] = x
                    return self._command(x, "car", "off", "plan(charger lever ends the session)" if
                                         ch.pause == "ends" else "plan", x)
                key = ("refrain", x, "no_pause_lever", want)
                if key not in self.sent:
                    self.sent[key] = True
                    self._log("refrain", car=x, want=want, why="no_resumable_lever")
                return
            # charge
            if self.sent.get((c, "pause")) == "off":
                self.paused_for.pop((c, "pause"), None)
                return self._command(c, "pause", "on", "plan", x)
            if self.sent.get((x, "car")) == "off":
                return self._command(x, "car", "on", "plan", x)
            if ch.start and self.sent.get((c, "pause")) is None and ch.pause == "cut" and \
                    self.r[(c, "lever")].value == "off":
                return self._command(c, "pause", "on", "plan", x)
            return
        # car lever at a household place (revision 7b: also a car that follows its plan by its own lever, D12)
        reason = "plan(own_lever)" if why == "own_lever" else "plan"
        if want == "pause":
            if cp.lever.get("stop"):
                self.paused_for[(x, "car")] = x
                self._command(x, "car", "off", reason, x)
        else:
            if self.sent.get((x, "car")) == "off" and (cp.lever.get("start") or cp.lever.get("stop_effect") == "limit"):
                self._command(x, "car", "on", reason, x)

    def _override_step(self, c):
        """[A4] S7 Override: energy that starts after EVP's own pause had taken effect (no energy reported after the
        command), not caused by EVP, is someone else's (K06); a report of energy before EVP's pause was seen to take
        effect is the charger catching up (F3). (Revision 6: a paired car that keeps drawing after its charger reported
        none is N5's "it is elsewhere" (_charges_elsewhere), no longer an override. The self-test line
        other_controller reports an override; nothing is asked.)"""
        s = self.chs[c]
        if s is None or not s.firm or s.occupant not in self.p.cars:
            return
        x = s.occupant
        cs = self.cars[x]
        last_off = max([tc for (tc, key, val, _, _) in self.cmds if key == (c, "pause") and val == "off"], default=INF)
        ch = self.p.chargers[c]
        back = SETTLE + self._energy_lag(c)     # a charger just back (or HA) is catching up
        ups = [t for (t, off_seen) in self.uncommanded[c] if t >= s.start and t > last_off
               and off_seen >= last_off + ch.latency and t - self.known_since[c] > back]
        # energy started that EVP did not start (someone else controls it, K06): EVP gives its lever back and leaves
        # the car until the cable is out
        why = "uncommanded_flow" if self._evp_holds(c) and ups else None
        if why and cs is not None and not cs.manual:
            cs.manual = True
            self._log("override", charger=c, car=x, by=why)
            self._let_go(x)

    # ------------------------------------------------------------------ the loop
    _acting = False

    def _evaluate(self):
        self.ids |= set(self.p.cars)          # [K2] revision 16 (C6): every car ever in the setup (a removed one: in
        pre = {x: self._draws(x) for x in self.p.cars}   # self.ids, no longer in self.p.cars)
        for (dev, sn), rd in self.r.items():
            if rd.pending is not None and dev in self.p.chargers and sn in ("plug", "power", "flow") and \
                    self.now >= rd.ret_at + SETTLE:
                # [R1] revision 6 (F4): a value held back by R1 counts as reported when it settles, through the same path
                # as a report (for energy: the energy starts then), not by a bare update of the reading
                p, rd.pending, rd.unk_at = rd.pending, None, -INF
                self._feed_charger(p[0], {"id": dev, "s": sn, "v": p[1], "observed_at": p[3]})
            else:
                rd.settle(self.now)
        for x, b in pre.items():
            e = self._draws(x)
            if b is None and e:
                self.drew[x] = self.drew.get(x, [])[-7:] + [e]  # (revision 15: also an energy start that R1 held back)
        self._acting = False
        for _ in range(3):
            for c in self.p.chargers:
                self._charger_side(c)
            for x in self.p.cars:
                self._car_side(x)
        self._acting = True
        for c in self.p.chargers:
            self._charger_side(c)
        for x in self.p.cars:
            self._car_side(x)
        for c in self.p.chargers:
            self._hold_step(c)
            self._override_step(c)
            self._plan_all_step(c)
        for x in self.p.cars:
            self._control_step(x)
        self._owner_step()
        self._reissue_step()
        self._refresh_step()

    def _refresh_step(self):
        """[N4] S4: one refresh of each car that could be the new car, SETTLE after a charger's plug-in; and (revision 3,
        F10) one refresh of the car of a suspended pairing, once its charger is known again."""
        for c, s in self.chs.items():
            if s is None or s.suspended is None or s.sus_refreshed == s.suspended or s.occupant not in self.p.cars \
                    or self.known_since[c] == INF:
                continue
            s.sus_refreshed = s.suspended
            x, cp = s.occupant, self.p.cars[s.occupant]
            lag = (cp.plug or cp.charging or cp.soc or Sensor()).lag
            if cp.refresh_s and self.now - self.refreshed_at.get(x, -INF) >= lag:
                self.refreshed_at[x] = self.now
                self._act("refresh", car=x, charger=c)
        for c, s in self.chs.items():
            if s is None or s.firm or s.dormant or s.refreshed or self.now < s.start + SETTLE:
                continue
            s.refreshed = True
            for x, cp in self.p.cars.items():
                lag = (cp.plug or cp.charging or cp.soc or Sensor()).lag
                if cp.refresh_s and not s.excluded.get(x, (None, None))[1] and \
                        self.now - self.refreshed_at.get(x, -INF) >= lag:
                    self.refreshed_at[x] = self.now      # at most one refresh per car within its own lag
                    self._act("refresh", car=x, charger=c)

    # ------------------------------------------------------------------ output
    def snapshot(self):
        out = {"cars": {}, "chargers": {}}
        for x in self.p.cars:
            cs = self.cars[x]
            sus = next((c for c, s in self.chs.items() if s is not None and s.occupant == x and
                        s.suspended is not None), None)
            cp = self.p.cars[x]
            if cs is None and sus is not None and not _live(cp.plug or cp.charging):
                # [K2] a polled car's "unplugged" may be a cache: its suspended pairing is shown "probably at" it
                cs = CarSession(start=self.chs[sus].start, edge=self.chs[sus].edge, at=sus,
                                place=self.p.chargers[sus].site, firm=False)
            route, why = self.may_control(x)
            out["cars"][x] = {
                "plugged": True if cs is not None else self._car_plug(x),
                "place": cs.place if cs else None,
                "at": (None if cs.by == "assumed" else cs.at) if cs else None,
                "probably": cs.at if cs and cs.by == "assumed" else None,   # [N1] revision 7 (A): an assumption
                "own_lever": why == "own_lever",  # revision 7b (D12): it follows its plan by its own lever
                "firm": bool(cs and cs.firm and (cs.at not in self.p.chargers or self._confirmed(cs.at))),
                "flow": self._flow_of_car(x),
                "control": route,
                "why": why if route is None else cs.by,
            }
        for c in self.p.chargers:
            s = self.chs[c]
            out["chargers"][c] = {
                "occupied": self._occ(c)[0] if s is None else (True if s.occupied else self._occ(c)[0]),
                "occupant": (s.occupant if s and s.firm else None) if s else "none",
                "provisional": s.provisional if s else None,
                "firm": bool(s and s.firm and self._confirmed(c)),
                "flow": self._ch_flow(c),
                "held": self._shown_held(c),
                "hands_off": bool(s and not s.firm and s.hands_off),
                "plan_all": c in self.all_for,   # revision 8 (A1): paused for the plan of every candidate car
            }
            if s is None and self._occ(c)[0] is None:
                out["chargers"][c]["occupant"] = None
        return out

    def selftest(self):
        """[P3] D7: self-test findings the model can see. One so far: a charger that has said "car" for STUCK_S with
        no energy since and no known car in it (none of our cars, no answered guest): a status stuck at "car". It changes nothing EVP does: with the hold
        on the charger stays held (safe) until "No car here" or a sign of a car; the finding explains why."""
        out = []
        for c in self.p.chargers:
            s, prd = self.chs[c], self.r[(c, "plug")]
            if s is None or prd.value is not True or prd.stale:
                continue
            since = prd.first1
            fs = self.flow_start[c]
            if self.now - since < STUCK_S or (fs is not None and fs >= since) or self._ch_flow(c) is True or s.firm:
                continue                      # (a car that is known, by evidence or by an answer, is no finding)
            h = int((self.now - since) // 3600)
            held = c in self.holding
            out.append({
                "id": "charger_stuck", "severity": "WARN", "charger": c, "held": held,
                "text": f"{c} har sagt \"bil\" i {h} timer uden strøm, og ingen kendt bil er i den",
                "help": ("Laderens status siger, at der er en bil i, men der er ikke løbet strøm, og EV Planner kender "
                         "ingen bil i den. Er der ingen bil, så tjek laderens status-sensor, og svar \"Ingen bil her\" "
                         "på laderens side i panelet. "
                         + ("Med \"Hold laderen, til bilen er kendt\" slået til holder EV Planner den slukket "
                            "indtil da, så ingen ukendt bil lader (det sikre valg)." if held else
                            "Indtil da gætter EV Planner ikke på, hvilken bil der er i.")),
            })
        for x, cp in self.p.cars.items():
            # [P3] revision 13 (F): a car that reports, whose own entities have all been unknown for SILENT_S (its
            # integration removed, a subscription lapsed, a car sold but left in the setup). Until it reports again its
            # pairing yields to another household car's own plug-in at that place (K2). INFO only: a car parked asleep
            # for days looks the same (EVP reads "unknown" and "unavailable" alike).
            rds = [self.r[(x, k)] for k, sen in (("plug_own", cp.plug), ("charging", cp.charging), ("power", cp.power),
                                                  ("soc", cp.soc), ("location", cp.location)) if sen is not None]
            if not (cp.plug or cp.charging) or not rds or any(rd.value is not None for rd in rds):
                continue
            last = max(rd.arr for rd in rds)
            if self.now - last < SILENT_S or last == -INF:
                continue
            out.append({
                "id": "car_silent", "severity": "INFO", "car": x, "held": False,
                "text": f"{x} har ikke meldt noget i {int((self.now - last) // 3600)} timer",
                "help": ("Alle bilens egne sensorer har været ukendte længe. Er bilen solgt, eller er dens integration "
                         "fjernet, så fjern den fra EV Planner. Står den bare parkeret og sover, kan du se bort fra det. "
                         "Så længe den intet melder, giver dens plads i laderen efter, når en anden af husstandens biler "
                         "selv melder, at den er sat i dér."),
            })
        # [P3] revision 15 (I): one configured entity of a car or charger that has been unknown for SILENT_S while
        # another entity of the same device reported meanwhile (renamed or removed by an update). INFO: an entity that
        # reports only while charging looks the same. EVP keeps its hands off where that entity could rule a car out
        # (N4); the finding says which entity to check.
        devs = [(x, "car", (("plug_own", cp.plug), ("charging", cp.charging), ("power", cp.power),
                            ("location", cp.location))) for x, cp in self.p.cars.items()] + \
               [(c, "charger", (("plug", ch.plug), ("power", ch.power), ("flow", ch.status)))
                for c, ch in self.p.chargers.items()]
        for dev, kind, ents in devs:
            known = [(k, self.r[(dev, k)]) for k, sen in ents if sen is not None]
            for k, rd in known:
                if rd.value is not None or rd.unk_at == -INF or self.now - rd.unk_at < SILENT_S:
                    continue
                if not any(rd2.arr > rd.unk_at + SETTLE for k2, rd2 in known if k2 != k):
                    continue                  # (the whole device was silent since: car_silent, or asleep)
                out.append({
                    "id": "entity_unknown", "severity": "INFO", kind: dev, "entity": k, "held": False,
                    "text": f"{dev}: {k} har været ukendt i {int((self.now - rd.unk_at) // 3600)} timer",
                    "help": ("En af de sensorer, du har valgt, har været ukendt længe, mens enhedens andre sensorer "
                             "melder. Er den omdøbt eller fjernet ved en opdatering, så vælg den igen i opsætningen. "
                             "Indtil da holder EV Planner fingrene fra det, den sensor skulle afgøre."),
                })
        for key, t in self.findings.items():
            out.append({
                "id": "command_lost", "severity": "WARN", "target": key[0], "held": False,
                "text": f"{key[0]} har tabt EV Planners kommando flere gange",
                "help": ("Enheden var utilgængelig hver gang, EV Planner sendte sin kommando (WiFi eller sky). EV "
                         "Planner sender den igen, når enheden er tilbage, men har opgivet efter 3 forsøg. Tjek "
                         "forbindelsen."),
            })
        return out

    def _shown_held(self, c):
        """[A3] "Held" is shown only while EVP knows it works: the charger is known and no energy was seen flowing
        after the hold (as last sent) took effect."""
        if c not in self.holding or self.known_since[c] == INF:
            return False
        sent = max([tc for (tc, key, val, _, _) in self.cmds if key == (c, "pause") and val == "off"], default=-INF)
        er = self._energy_reading(c)
        return not (self._ch_flow(c) is True and er.after(sent + self.p.chargers[c].latency, self.now))

    def _flow_of_car(self, x):
        cs = self.cars[x]
        if cs is None:
            return False if self._car_plug(x) is False else None
        if cs.at in self.p.chargers and self.chs[cs.at] is not None and self.chs[cs.at].occupant == x:
            f = self._ch_flow(cs.at)
            if f is not None:
                return f
        return self._car_flow(x)

    def _car_flow(self, x):
        pw = self.r[(x, "power")].value
        if pw is not None:
            return pw[0] >= FLOW_KW
        return self.r[(x, "charging")].value
