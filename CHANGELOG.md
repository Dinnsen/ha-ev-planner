# Changelog

All notable changes to EV Planner. The version is the one in `custom_components/ev_household_planner/manifest.json`.

## [2.5.2b44] - 2026-12-30

### Fixed
- **Two cars on their own chargers behind one supply limit no longer pick the same night** (PLANREGLER rule 41): with Insight steering, the week plan counted each car at its full power, as if it were alone. Both chose the cheapest night at 11 kW; the limit could give each only about half, and the rest was charged in the evening's dear hours, or a car left short (a week at 16 A: 1.00 kr/kWh with Insight against 0.79 without). Each car is now planned at its share of the room in every hour – the limit, less the guard's margin, the house and a guest – and its hours are laid out at that current. With no room for both at once, they take turns in whole blocks. While the guard's meter has been silent for 5 minutes or more, the joint plan counts a steered car at its least current, as the guard holds it.
- **No more commands to the chargers than needed** (rule 41): behind a supply limit, a steered car keeps its current in the hour it charges in until it is done, and what it still needs goes next to its own hours, not into a new one. In twelve test runs of three or seven days: about 500 commands against 561 before (618 without Insight).
- **One charger, two or three cars: the evening question is sent again** (rules 2 and 7; it was never sent since 2.5.2b42). The week plan no longer counts on a cable nobody has said they will move: the car in the charger keeps the night until the household answers "Jeg sætter X i". The coming nights are tried in turn, and Insight asks in the evening when another car should have the night – also with Insight's evening message off, also after a restart in the evening, at most once an evening for a charger, never in the night. An answer counts only for the night it was asked about, and the hour the car in the charger leaves in is still its own. Unanswered, the plan is as without Insight. Before, a car without the cable could be planned for hours it could not have and leave for a long trip with too little.
- **A long weekday every week is learned as that weekday** (rule 42): a weekday seen three times or more is learned from its own days (three quarters of the weight). A car that drives 200 km every Saturday was planned for an ordinary day and left with too little; at the careful levels the same Saturday raised every other day.
- **A car whose charger is found each time shares the charger it uses** (rule 2): with Insight steering, it belongs to the charger it is in, else the one at home it was found at the most in its last ten plug-ins. Its reminder no longer asks to take the cable from the car in that charger every evening; the evening question comes instead. Before, the other car never got the night the week plan had given it (80 kWh short in a test week, 52 without Insight; none in that week now).
- **"Cannot reach X %" waits for a silent meter** (rule 41): a plan made while the guard's meter is silent counts the car at its least current, and its warning now waits for the meter, at most until an hour before the departure. A meter that reports every quarter gave five such messages at night, two for cars that left at their target.

### Changed
- **Two cars starting in the same minute, with the guard's meter, in every household** (the owner's approval): a car just started that draws nothing yet is no longer taken off the meter's reading as the house, so the two start within the limit instead of over it until the guard turns them down.

Without Insight nothing else has changed (rule 0).

## [2.5.2b43] - 2026-12-28

### Fixed
- **The plug-in reminder no longer contradicts itself**: with a plan it said "Billigste ladning er i nat 02.00-04.30 … Billigste pris: 0,29 kr./kWh (i nat 00.45-01.00)" – the cheapest single quarter lay outside the hours the plan charges in. It now says when the car charges and about what it costs, as the plug-in message does: "Lader i nat 02.00-04.30, ca. 7,32 kr." The cheapest price is only given when there is no plan; while prices are missing it says the plan is made when they come.

## [2.5.2b42] - 2026-12-28

### Changed
- **Fewer messages, and only those worth having** (PLANREGLER rules 0 and 7, agreed 28/12):
  - A car gets the evening message or a reminder only when it should go in the charger tonight: below "Påmind under" (with the reminder on), or the week plan charges it within a day or cannot reach its target before the car next leaves without charging tonight. The morning's "remember tonight" gives the same answer. Not a car that is plugged in, has what it aims for (before: "bør i laderen i aften" at 100 %), or whose charger a guest has tonight. "Only cars plugged in", if chosen, comes as before.
  - Insight's "I aften" names only those cars, and a guest who charges tonight; with nothing to do, nothing is sent. Insight's evening says the week plan's own reason (its target and by when) – before, a busy day's need it had not chosen the car for – and no longer sends "Ingen bil behøver laderen i aften".
  - "Only at a low price" for the reminder is followed also when the week plan steers.
  - A "tonight" message held in the quiet hours is dropped, not put in the morning's "Mens du sov".
- The message centre's "Aftenstatus" says so: "Når en bil skal i laderen i aften".
- **Every message has its own icon, and it shows on an iPhone**: the battery at the car's level (reminder, evening, charging, done), a receipt, an alert for a fault, "which car?" for a car not known, sunrise for the morning. On an iPhone the icon is the coloured glyph without "group" – with it the phone showed Home Assistant's icon (found with test messages on the owner's iPhone). Android keeps the glyph, its colour and the group.

## [2.5.2b41] - 2026-12-28

### Changed
- **One "Sparet", and it is true** (a user, #62): the app showed three amounts saved that were counted three ways – the plan's "Du sparer" (against charging at once, and unknown whenever the week plan steered), the History's receipt (against each day's mean price) and Insight's 30 days (against Insight's day price). Now there is one: what each charge saved against the mean price of the day it charged on, as the History's receipt counts it.
  - The car's sensor "Sparet denne måned" (was "Besparelse") is that amount for the month. Its attributes `charge_now_cost` and `average_price` are gone.
  - A month from before this version gets its amount from the charges in the History (a charge from before 2.5.2b13 at Insight's mean price of its day, as the History counts it). The sensor shows 0 until the month's first charge.
  - Insight's "Sparet de sidste 30 dage" counts the same way, and its line is drawn from the charges (it was a fixed picture). The month in the car's sheet now shows its amount.
  - The plan's "Du sparer" is gone from the car card, the plan and the dashboard card.
  - The guest's own sensor "Besparelse" (its charge against charging at once) is unchanged; in the app it follows the switch below.
- **"Vis besparelse"** (Indstillinger → Afregning med gæster): turned off, no amount saved is shown anywhere in the app – also not Insight's "at vente kunne have sparet" and a charge's mean price on its receipt. On by default.
- Insight's Læring keeps its own 90-day figure "Mod døgnets snitpris", counted from Insight's record of the charges and its hourly prices; it follows the switch as well.

## [2.5.2b40] - 2026-12-28

### Fixed
- **Two cars that start in the same minute each start at their share** (found by the twin of a tester's household): behind a fuse with the guard, two cars told to charge at midnight – the first was started at its full 16 A and turned down to 10 A a moment later, when the second started (a command too many for a Zaptec, which counts them, and a moment over the share). Each car's decision is now made before any is carried out, one at a time, so a car that starts leaves room for the others that start with it; with room for only one, the second waits as before.
- **A car that can only be switched on and off no longer starts into room another car was just given**: told to charge in the same minute as a car whose current is set, it counts that car's room first, and the other way round – either way, with room for one the second waits (before, one order could go over the fuse until the guard stopped a car).

## [2.5.2b39] - 2026-12-28

### Fixed
- **The car's own limit is raised in the stay for its departure, not the day before** (found by the twin of a tester's household): Tuesday's departure at 80 %, Wednesday's at 90 % – at Tuesday's departure (06.00), the car still plugged in from Monday evening, the car's limit went to 90 at once, and the car drove all Tuesday with 90 in its own limit (charged elsewhere, it would have gone to 90). Now a car plugged in since before the last departure gets its limit raised when a charge for the new departure starts (a plan's period, "Lad nu" or a low battery – not a late charge for the last departure, a cheap hour that morning, the charger kept on, or warmth); otherwise when it is plugged in. A restart keeps when the car was plugged in and the last departure. Once raised it stays as before. Meanwhile there is no warning that the car stops at its own limit, and the week plan plans a Fast day over the car's limit as it does a trip's.

## [2.5.2b38] - 2026-12-27

### Fixed
- **A car that draws nothing gives its share of the fuse to the others** (EVP-ZLBS): two cars told to charge at midnight got 11 A each under a 25 A fuse; one, held at 80 % by the car itself, drew nothing all night, and the other charged at 11 A (6–7 kW). A car told to charge that has drawn nothing for 10 minutes (20 by the car's own sensor) is set to its least current once, keeps no room, and gets its share back once it has drawn for 10 minutes in one go (a car that tops up now and then is left alone).
- **No "start" again and again to a car that does not charge**: three tries, then the problem is reported; three more tries after 30 minutes, 1 hour and 2 hours (a car asleep, a command lost), then only when something has changed (plugged in again, its level, target, limit or mode). One car got "start" 24 times in a night.
- **A pause at 0 A is sent again once an hour, not every 15 minutes**, while the charger shows 0 A (a Zaptec counts each command; an Easee's limit still runs out and is renewed every 15 minutes).

## [2.5.2b37] - 2026-12-26

### Fixed
- **A day's own target above the car's limit raises the limit** (EVP-S34N): Sunday at 90 % in the week plan with the car's own limit at 80 % – the plan bought hours for 90 %, but the car stopped at 80 %. EV Planner now raises the car's limit for that departure, as for a trip, and puts it back after it (it stays when the next day is above as well). Not for a level Insight works out itself; only where EV Planner can set the limit. A limit changed in the car's app meanwhile is the newest: it is not raised again for that departure nor set back over (trips too). A restart while it is raised writes nothing.

## [2.5.2b36] - 2026-12-26

### Fixed
- **A car the charger started on plug-in waits for its own period** (EVP-V9YY): behind a fuse limit with two cars in one stretch, a car the charger started as it was plugged in – its cloud still saying "charging" after EV Planner paused it – was taken as "charging now with a little left" (rule 29) and finished at once at an evening price instead of its period at night. A car's own report now counts only once its own period has begun; one EV Planner lets charge, and one in its period with its sensor behind, finish first as before.

## [2.5.2b35] - 2026-12-26

### Fixed
- **A pause at 0 A stands** (EVP-UXAM): a charger whose stop ends the session (Zaptec, OCPP) is paused at 0 A. At a place with a fuse limit, the supply's rest put it back at 16 A because it drew nothing, and the pause set it to 0 A again – every few seconds, for hours. Nothing in EV Planner now turns up a charger held at 0 A while its pause stands; a hold no pause stands behind any more (the car left while Home Assistant was away, or giving the current back failed) gets its current back, tried again each minute.

### Added
- **"Plugged in at another charger"**: a car set to one charger that is plugged in at another at the same place (the charger it is set to says it has no car, the other got a car within 15 minutes of the car, no other car of the household is there, and this has stood for 10 minutes) is shown on Forside and in "Test opsætning", with "Find selv" as the one-tap fix. Nothing is steered differently until it is tapped.
- Every test now fails when EV Planner sends one entity back and forth, and a new test runs a night with every kind of charger lever (switch, Zaptec, OCPP, Easee, current only) with and without a fuse limit and the guard, with and without the car's own switch and the new recognition. The simulator checks every night for a fight as well.

## [2.5.2b34] - 2026-12-25

### Added
- **"Connected car" per charger** (`sensor.<charger>_connected_car`, a tester): which car is in the charger – its name, a guest, an unknown car or none – also when EV Planner does not steer the charger. Attributes: the car's id, how it was found, when it was plugged in, and whether the charger sees a car.
- **The charger on the car's status**: `charger` and `charger_id` on `sensor.<car>_status` say which charger the car is in, or "Other charger" at a charger EV Planner does not know.
- Both read what the plans already use (also the new car recognition, when on): nothing is steered by them, and no plan changes.

## [2.5.2b33] - 2026-12-22

### Fixed
- **A car that charges at under 4 kW is on one phase** (PLANREGLER rule 38, GitHub #55): a 3.6 kW plug-in hybrid on Auto at a charger whose meter never moves could not learn its phases and was counted on the place's three. The guard counts a car it holds down on the car's own phases (10 A on one phase is 2.3 kW, not 6.9).
- **A battery update from 100 % to 99 % after the ready-by time, while the car warms from the charger, sends no stop** (#55): a test now guards it, with the charger's meter or only the car's, with and without the week plan.
- **The car's and the charger's real limits are planned with** (rule 39, GitHub #59): a learned power is capped by the charger; a charger's power by the most its current setting allows; a new optional field "Bilens maks. ladestrøm (sensor)" (also a sensor that can only be read, e.g. Volvo's charging limit) caps the plan, the joint plan and the guard; the learned speed is planned in proportion to what the car can be given now.

### Added
- **The level estimated between late readings** (rule 40, GitHub #52): a car whose level comes late (VW Group's EU Data Act) is estimated from what the charger gave since, shown as "ca." and used to stop at the target; a new reading puts it right. Needs an energy or power sensor on the charger; Test opsætning says so.
- **The new car recognition knows the supply guard's currents as EV Planner's own**: the guard's 0 A is no charger that gives nothing, and a pause it holds on the same current is sent again instead of taken for someone else's start (also in the shadow).
- **Test opsætning: "Ny bil-genkendelse: N dage, X af Y rigtige"** while it runs alongside, counted once a day.
- **Test opsætning: a sensor later than its delay, two sensors of a car or charger that contradict each other, and a car charging at home without a zone.**

## [2.5.2b32] - 2026-12-20

### Fixed
- **A stop that ends the session is never used as a pause** (PLANREGLER rule 33, rule 0 exception 4, for every household): OCPP's "stop transaction", Monta's stop and Zaptec's "stop charging final" end the charge, and the car did not start again before it was plugged in anew. Such a charger is now paused at 0 A when it has a current, else by the car's own switch, else not at all (the timeline says so once). Over a charger's pause budget (Zaptec: one change in 15 minutes) the car's own switch pauses. When the car leaves, what EV Planner changed is given back: the charger's current, and a Mercedes' limit it was paused by.

### Added
- **"Ny bil-genkendelse (beta)"** under Steder, off for everyone (rules 34-37, rule 0 exception 5). On, EV Planner tells by itself from the cars' and chargers' own sensors which car is in which charger and where it is, and never asks: no sticky "elsewhere" (#58: a Tesla at a Monta that reports late keeps its plan and is the car in the Monta when it reports), the charger's "car" alone never makes the household's car plugged in, a car where the sensors cannot tell is "Styres ikke nu" (why behind "?"), the hold starts from the plug-in, a command lost while a charger was away is sent again, and a correction is made on the charger's page. A car that says itself it is plugged in and home follows its plan by its own switch, also at a charge point EV Planner does not see.
- **The new recognition runs alongside for everyone, also off**: where it would have decided otherwise than today, the timeline says so ("shadow_differs"), and it checks afterwards who was right (the car's battery rose while the charger delivered, both plugs out together, or a correction). After 14 days without a case where it was wrong and today was right, Test opsætning recommends it with one tap. It never turns itself on and sends no message for it. The support file has its conclusions, score and readings ("identify").
- **Test opsætning says what each car and charger reports**: no plug or location of its own, a phone as the car's place, a slow or night-slow integration, no power sensor, a charger that cannot see a car, a stop that ends the session, "Hold laderen" without a pause, a car plugged in at home that no charger showed (recommendations as "i").
- **"Vi lader også her på et ladepunkt, EV Planner ikke ser"** per place (Steder).

## [2.5.2b31] - 2026-12-20

### Fixed
- **A car's phases are learned only from its charger's own starts, three alike** (PLANREGLER rule 32, rule 0 exception 3, GitHub #60): one step in the house at midnight, while the car charged on and its cloud said it began, made a car on three phases "one phase". Behind a supply limit it was then planned at a third of its power, started in the dear hours and said it could not reach its target, and its current on the two other phases was learned as the house's. Now only a start the charger's own meter shows (from nothing to what it gives) counts, with the charger's power, and three alike are needed; until then the charger's phases are used. A car never gets more phases than its charger: at a 3.7 kW charger it charges on one, also when it is set to 3.
- **The house is the meters less the car on every phase it charges on.** A house forecast learned while a car was counted on one phase is cleared once and learned anew; nothing else is removed.

## [2.5.2b30] - 2026-12-20

### Fixed
- **A charger or car that is offline or in fault is never "a car plugged in"** (PLANREGLER rule 31, rule 0 exception 1, for every household with or without Insight): every state that was not on the "not plugged in" list was a car, also "offline", "error", "" and Easee's "unknown 102", so a charger that lost its cloud had a car in it. A state is now a car, no car, or not known, by the sensor's lists, its integration and the words every integration uses; a fault is never a car, also when a list says so. Monta's "disconnected" (Monta cannot reach the charger) is offline, not "no car", and Monta's charger state is never suggested as the plug (its "cable plugged in" is).
- **Mercedes' numbers are read as Mercedes means them** (rule 0 exception 2): the charging status was read as kW, so "0" (charging) was not charging and "3" (not plugged in) and "8" (plugged in, not charging) were charging. Now "0" charges, "1" is plugged in and done, "3" is not plugged in and "8" is plugged in and not charging; the AC coupler status "0" is plugged in, "2" not, and "1" (the cable in the car only) is at no charger. A number without a unit of power or current is no longer taken for a power.
- **NRGkick's "standby" and go-e v1's "Charger ready, no vehicle" are no car**, and both get their status suggested as the plug. Porsche's "not_plugged", Toyota's "Not connected" and Škoda's "connect_cable" are not plugged in; MG's and Smart's AC/DC charging, Renault's and Ford's "in progress" are charging.
- **V2C's "Pause session" is turned the right way**: on pauses, so EV Planner turns it off to charge. A "paused" switch of any other charger is no longer suggested as the charge switch.

### Added
- **"States that mean plugged in"** next to "States that mean unplugged" in a car's and a charger's setup. Each status sensor got the list once from its options and its last 7 days (nothing in the setup was changed or removed; the timeline says what was added). With the list, a state on neither list is not known.
- **Test opsætning fails on a plug state EV Planner does not know**, and a card on Forside puts each on its list with one tap ("Ret").
- **A Mercedes without a plug sensor is offered its coupler status**: the setup suggests it, and a card on Forside sets it with its states in one tap.

## [2.5.2b29] - 2026-12-20

### Fixed
- **No stop while the car warms from the charger after its departure time** (PLANREGLER rule 30, GitHub #55): a car at its target since the night, with the charger kept on, preconditioned from the charger after its departure time and dropped to 99 %. A new plan came for the 1 % (the next night's quarter, "04:00–04:15"), and the charger was stopped in the middle of the warmth. Now a car that has reached its target and draws from a charger that is on, up to an hour before or after its departure, gets warmth from the grid as with "Varme fra laderen", also without a climate EV Planner can read: no stop. A charger that is off is not switched on for it.
- **A small drop at the target is no new plan**: once the car has reached its target while plugged in, a drop of no more than the margin under "Lad ved lavt batteri" ("Og videre") does not make a new plan before the next stay. Without that rule the margin is 0, as before.

## [2.5.2b28] - 2026-12-14

### Fixed
- **Behind a supply limit, a car with "Én periode", or with "Lad færdig i ét stræk" that made its plan one period, charges in one stretch** (PLANREGLER rule 25, GitHub #55, #56): the joint plan gave a car ahead of its plan the cheapest slots of its period, with gaps between, so it was stopped and started again at an hour's end. It now lays the same kWh slot after slot from the first slot the car gets, as far as the limit allows. And it keeps the car's own period: it took its own share, laid over the car's plan, for the car's period, and the car was taken to be split at the next reading. In a system test of 810 nights (with and without a supply limit and the guard, one or two cars, Insight off, on and steering, switched or current-set chargers, cars faster and slower than planned, three kinds of plan and three nights of prices), with everything in this version and without Insight steering: stops 252 → 190, nights with a stop 143 → 97, not ready by the ready-by time 6 → 0, nothing over the limit, 1.1 % more in price. Without a supply limit, nothing changed.
- **With the guard, a car that is only switched on does not start into a peak**: it waits while the guard has just stopped another car for the house, and until the meters show room for all it draws. Before, it could start a minute after the other car was stopped, and the fuse was over until the guard stopped it too. In a system test with a house that draws in bursts and two cars on switched chargers, 12 nights where a car did not get to charge at all are now ready by the ready-by time, and the minutes over the fuse went from 18 to 5.
- **A plugged-in car that says "away" for a moment stays at home** (PLANREGLER rule 28): a Tesla's "located at home" fell off for about 7 seconds 5-7 times a day, and each time its charge was let go of and taken again. A plugged-in car is away after its place has said so for two minutes; the cable out counts at once, and a car out of the plug is away at once, as before. The timeline says when it waits.
- **Behind a supply limit, a car in one stretch charging now with a little left finishes before the other car takes its turn** (PLANREGLER rule 29): where there is not room for two cars at once, a car with "Én periode" or "Lad færdig i ét stræk" with no more left than the rest of this hour and half an hour was stopped at the hour's end and started again hours later (in a system test, the plug-in hybrid charged 22-00 with 0.9 kWh left, and got the rest at 04.00). It now finishes first, when no car ends shorter for it; the other car starts when it is done. A split plan, one car, and no supply limit: nothing changed.
- **A charger switched off for a car that has gone is switched on again for the other car** (GitHub #43): with one charger for two cars, one paused by the charger's switch (a BMW i3s on an Easee) and one by its own switch or not by EV Planner at all (a Tesla, a plan-only car), the charger stayed off when the first car was unplugged or set to Fra, and the other could not charge at it. It is switched on again once nothing holds it off (a car paused by it, a charger held for a car nobody knows, the guest). A charger only one car uses stays as it was.

### Added
- **"Varme fra laderen": the warmth comes from the grid while the car preconditions at home** (PLANREGLER rule 26, GitHub #57), on by default: the charger is on while the car's climate runs and it is plugged in at home. Before, a car at its target with its own limit above it was paused (it would charge on to the limit), so the preconditioning ran on the battery (Tesla 12/12: target 67 %, limit 100 %, warmed at 07.45 on the battery). It does not charge for it: a car at its own limit takes only the warmth; else EV Planner sets the car's limit to its level while it preconditions and back afterwards (a limit changed in the car meanwhile stays, and it goes back after a restart too). When the limit cannot be set that low, the car charges meanwhile only with "Må lade imens". A start button without a status counts as running for its set minutes and 10 more.
- **A car warmed on its battery is not started and stopped every few minutes**: with the setting off (or the warmth not to be had), the percent or two the warmth took under the target started the car, it reached the target, stopped, and started again five minutes later. While it warms, up to 3 % under the target does not start it; what is left is charged afterwards. In a test of 72 nights, a warm morning on the battery went from 2-7 stops to 0-2 (the charge after the warmth) and from 15-17 commands to 5-7; with the warmth from the grid (the default) none, and nothing from the battery.
- **Amina S in the list of chargers** (GitHub #57): found by its manufacturer on Zigbee2MQTT, with its charge switch, charge limit (6-32 A), "EV connected", total energy and total power. Zigbee2MQTT gives every entity the device's name, so "Enable offline" and "Charge limit with on/off" looked as good as the right ones; the Amina's are taken by their own keys. With any charger, an "offline" switch or current is never taken for the charge switch or the current.
- **"Hold laderen, til bilen er kendt"** for each charger with a switch and a plug sensor (PLANREGLER rule 27, GitHub #45, #57), off by default: the charger is switched off when the car is unplugged, and a car EV Planner does not know does not charge until it is found, is a guest, or is allowed this time ("Tillad denne gang" in the message and on the charger's page, until it is unplugged). A car of the household follows its own plan as before; one that is found a little late, or says "away" for a moment, is not stopped for it (two minutes). Never at an open place. The hold is kept over a restart. Off: nothing changed.
- **Told when something else switches the charger on again after EV Planner paused it** (GitHub #57): an automation that keeps a charger on, or the charger's own app, and EV Planner's pause take turns with the charger (on and off, with a "Pause ved" message each time). Each time is in the timeline; the second time within an hour, the household is told once a day for that switch. A switch EV Planner turned on itself, or one it does not hold off, is not counted.

## [2.5.2b27] - 2026-12-13

### Fixed
- **Insight learns the forecast's correction only from the price sensor's own forecast** (PLANREGLER rule 19 D): each kept forecast says which price sensor it came from, and only the household's sensor now counts. A household that went from Energi Data Service to Strømligning had Energi Data Service's correction (about +1 kr. at night, where its forecast is far too low) laid on Strømligning's forecast, which is near the price: for 14/12 Strømligning said 2.46 kr. on average, Insight 3.34 kr., and the price was 2.22 kr. The coming days looked too dear, so charging moved to the known prices more than needed. After a change of sensor the correction starts afresh; the other sensor's forecasts are kept and count again if the household goes back. Forecasts kept before this version count as the sensor's now, except with Strømligning's sensor (it may have come after another): those are kept, not used. Only with Insight (rule 0).

### Added
- **Strømligning is recommended in Denmark**: compared with the published prices for a week (8-14/12, 44 forecasts), Strømligning's forecast was off by 0.31 kr. an hour on average and near the price at night; Energi Data Service's by 0.87 kr., and 1.16 kr. too low at night. The setup suggests Strømligning's "Daily prices" when it is there, and a card on Forside recommends it: with one tap when Strømligning is set up (Fortryd puts the old sensor back), else with a word on setting it up. The card can be hidden, and nothing changes by itself.

## [2.5.2b26] - 2026-12-12

### Fixed
- **The joint plan behind a supply limit counts each car on the phases it charges on** (PLANREGLER rule 24): a plug-in hybrid charging 16 A on one phase was planned as if on the place's three, so it was given a third of the time it needed and came up short at its ready-by time. In a system test of 810 nights (with and without a supply limit and the guard, one or two cars, Insight off, on and steering, switched or current-set chargers, faster and slower cars, three kinds of plan and three nights of prices): without Insight steering, nights not ready by the ready-by time went from 26 to 6 and stops from 154 to 143, for 0.2 % more in price; nothing went over the limit. Without a supply limit, and with one car on the place's phases, nothing changed.

## [2.5.2b25] - 2026-12-12

### Added
- **A charger without a sensor for a car plugged in, whose own device has one, is found** (support #10): Test opsætning says it, and a card on Forside sets it with one tap ("Brug Charger mode"), with its "no car" state, and Fortryd puts it back. Without it EV Planner cannot see the charger stand empty, so a car charging at home at a charger EV Planner does not have (a Clever box) was taken to be at this one, and paused and started by its plan.

### Fixed
- The setup's guess of a charger's "car plugged in" sensor never takes a cable lock, the charger being online or a card asked for (a Zaptec's "Permanent cable lock" could be taken).

## [2.5.2b24] - 2026-12-12

### Changed
- **"Lad ved lav pris" in steps charges each step only to its own level, while the car is under it** (PLANREGLER rule 18, the owner 12/12): steps of 2 kr. → 20 %, 1.2 kr. → 50 % and 0.75 kr. → 100 % mean under 20 % at 2 kr. or less, from 20 to 50 % at 1.2 kr., over 50 % at 0.75 kr.; the plan takes the car the rest of the way to its target. Before, a step always charged at least to the target, so "2 kr. → 20 %" charged to 100 % as soon as the price was under 2 kr. 0 % is still the target, and a step over the target is as before. In a system test of 432 nights (low price off, one step the old way, the owner's steps and steps over the target; Insight off, on and steering; one or two cars; 15, 41 and 70 % at plug-in; split or in one go; three nights of prices, one of them the owner's 12-13 December): nothing changed where it should not; with the owner's steps every car was ready as before, for 24 % less, and no minute was charged outside a step (28,058 before); the night of 12 December from 41 %: 91 kr. → 67 kr. A step that reaches its level stops, and the plan goes on later: one pause more in 40 of 72 such nights.
- **While the week plan steers, a low price charges only in it** (rule 1): the car's own planner laid the first step's price on top of the week plan and charged to the week plan's target. The week plan has the steps, each to its own level, as before; the car always reaches the week plan's target.
- The help behind "?" for "Lad ved lav pris" has the example.

## [2.5.2b23] - 2026-12-12

### Fixed
- **A charge under way is no longer stopped by the joint plan behind a supply limit (#55, #56; PLANREGLER rule 23):** the joint plan for the cars behind a supply limit was made again at each new reading, and when the car charged faster than planned (or the prices fell a little through the night), what was left was laid in a later, slightly cheaper slot: the car was stopped now and started again a few minutes later, also with "Én periode" on. A car charging now in its plan now keeps what it had in the slot it charges in; from the next slot on the joint plan shares as before. The limit and the guard always come first. In a system test of 810 nights (with and without a supply limit and the guard, one or two cars, Insight off, on and steering, switched or current-set chargers, faster and slower cars, three kinds of plan and three nights of prices): the stops before the target went from 1294 to 650, a plan moving under a charging car from 404 nights to 178, the commands from 5725 to 4431, and nights not ready by the ready-by time from 378 to 354, for 0.9 % more in price. No night was less ready, and nothing went over the limit. Without a supply limit nothing changed.
- A frontend test for the week plan (#53) waited too little after a tap and failed now and then.
- The simulator watches it: three nights behind a supply limit (each kind of plan) with a car that charges faster than planned and reports its level every ten minutes fail if the joint plan takes the slot a car charges in from it.

## [2.5.2b22] - 2026-12-12

### Changed
- **Insight counts a forecast's days from the day it was made** (PLANREGLER rule 19): the correction is learned by how many days a forecast reaches from the day it was made, but was used counted from today. After midnight the forecast in hand is yesterday's until the morning's comes, so every day of it looked a day nearer and got a smaller correction: on 12 December Sunday night became 0.37 kr. cheaper at 00:00, and the Tesla's night charge (95 %) moved there (67 % that night). Only with Insight.
- **A limit changed in the car's app is the next departure's target** (PLANREGLER rule 22, support #9): where the next departure has a target of its own (the day's in the week plan, or the week plan's when it steers), a change in the car's app becomes that date's target, as a change for that date only; after the departure, EV Planner sets the car's limit back to what the plan says then. Without a change in the car's app nothing is different.

### Added
- **Live while charging away can be turned off** (Settings → Messages → Live: "Også når bilen er ude"): live at home only, while the other messages away still come. On unless turned off, as before.
- **A charger started and stopped with a dropdown (#51):** go-e's "Force state" (Neutral/Off/On) via go-e APIv2 Connect, or any dropdown: the option that charges and the one that pauses are found among its options (On/Off, Charge/Don't charge, 2/1), or set with the charger. Neutral is neither. Chargers with a switch are as before.

### Fixed
- **A switch in Settings showed its new state only when the sheet was opened again:** settings open over a car's page were not drawn again with a new state, and the message centre waited for Home Assistant. Both show it at once now.
- **The week plan folded up after one tap (#53):** the car page's "Ugeplan" (and "Info") stay open, as they were left, when the page is drawn again.

## [2.5.2b21] - 2026-12-11

### Fixed
- **A charge is saved in the history when the car is unplugged, not first after a reload (#54):** where the car's plug sensor is the charger's own (a Zaptec's mode), the car was read while the charger still said it held a car, so the unplug was never timed, and the charge waited for a restart or reload. It is now saved two minutes after the unplug.
- **The charge's end time is when it stopped charging (#54),** not when the car was unplugged or the entry was saved.
- **A charge ends when the charger says the car is out, though the car's own plug sensor does not know (support #8):** a car whose cloud says "unknown" when it is not plugged in kept one charge open from 3 December, adding each night to it (333 kWh in the morning message), and December's history stood empty. A charge left open like that is saved two minutes after the update, as one entry; the nights after it are each their own.

## [2.5.2b20] - 2026-12-08

### Fixed
- **The large car card stood empty in Classic (#50):** the cards draw with the panel's own code, but not as an element; in Classic that code asked the element whether it was a card, and the browser refused ("Illegal invocation"), so the card was never drawn. The card's drawing now answers as a card does. Every card is now tested in each look (Classic, Modern, Futuristic).

## [2.5.2b19] - 2026-12-07

### Fixed
- **The search's reason for a charge for need** said "the power for the next days, bought in the cheapest hours". A charge for need is what a departure must have: the day's driving and Insight's reserve on top; it now says "nok til dagens kørsel og reserven".

## [2.5.2b18] - 2026-12-07

### Changed
- **A full charge may be done the day before it is due** (PLANREGLER rule 21): with "full charge every 7 days", a car is to be full at the latest 7 days after it last was, and from the day before. A 100 % planned that night counts, so the week plan no longer fills to 100 % one night (because it is the cheapest) and again the next (for the full charge due the day after). Only with Insight.

### Added
- **The search answers "why does it charge to 100 % three times"**: the week plan's charges of the car, each with its time, the level it reaches, what it costs and its reason (the power for the next days in the cheapest hours, the set full charge, cheaper than the days after, under the limit for cheap power), and that the levels are Insight's choice.

### Fixed
- **The search's picture of the prices is a day of hours again:** with prices by the quarter, 24 of them were six hours, so a night's charge was not in it, and "the day's average" and "cheapest within a day" were of six hours. A charge further on than the next day is shown with the hours around it.

## [2.5.2b17] - 2026-12-07

### Changed
- **Insight lifts the forecast at once when the market moves** (PLANREGLER rule 19 B, #47): the newest day that has both the morning's forecast and its published prices (usually tomorrow, from about 13:00) says how far off the corrected forecast is now; that, for night, day and evening, is added to the days after it, 30 % less for each day further on. Before, the correction learned only slowly, so a forecast 1.5-2 kr. too low (as Carnot's was in early December) was planned with nearly as it was. Only with Insight.
- **A forecast's tail of the tariffs alone is no price** (rule 19c, #47): where Carnot's forecast ends, Energi Data Service fills the rest of the week with the tariffs alone (a spot price of nothing), which looked like the cheapest nights of the week. When the forecast ends with 12 hours or more of the tariffs' few steps, all under the mean of the prices known, Insight goes by the usual price of the weekday and hour there instead, and does not learn from them. Cheap power, which varies and ends, is never taken for it. Only with Insight.

### Added
- **The log package has Insight's forecast:** the correction, the newest day's miss, where a tail of the tariffs alone begins, and each coming day's forecast, raw and as planned.

## [2.5.2b16] - 2026-12-07

### Fixed
- **Dashboard cards that stood empty (#50):** a card fetches EV Planner's code from beside its own file; when an old copy of the cards was added as a dashboard resource, that copy could be the one loaded, and the code was not beside it, so every card stood empty (a thin line). The cards now also try EV Planner's own address, and a new try asks at a new address (a failed module stays failed at its old one).
- **A card that cannot load EV Planner's code says so** ("EV Planner kunne ikke indlæses. Genindlæs siden.") and tries again a little later, instead of standing empty. The console says where it looked.

### Added
- **The settings check finds an old copy of the cards as a dashboard resource** and says where to remove it (Indstillinger → Dashboards → Ressourcer).

## [2.5.2b15] - 2026-12-07

### Changed
- **Tonight, a car that is out has its battery ring too** (Futuristic): grey and still, the track dashed, no plan and no wave, with its number beside it, so the two cars' boxes look alike.
- **The clock on a car's own page:** the car's name and what it does next to the left, its battery (the number and the ring) to the right. On Forside, with two cars, each keeps its side.
- **A car that is out has its ring on the clock as well**, grey with the track dashed, instead of only the number.
- **The disc sits in the middle of the room under the cars' words**, on a car's own page and on Forside, instead of at a fixed height.
- The line under a car's number on the clock is shorter ("21–02 → 90 %"), and a per cent never parts from its number, nor a time from its "kl.", at a line break.

## [2.5.2b14] - 2026-12-07

### Fixed
- **Dashboard cards just added (#50):** a car, car-large, charger, Bubble, climate or learning card without its car or charger is no longer refused with an error; it says what to choose ("Vælg en bil i kortets indstillinger."), so the editor stays open. A card whose drawing fails says so instead of being empty.
- **The card editor** asks EV Planner for its cars and chargers again when they did not come the first time, and shows its fields even if EV Planner's texts could not be loaded.
- **"Hele planneren" as a card:** the tab bar, the quick button and the sheets stay inside the card instead of on the screen's bottom, also when the card is shorter than the screen.

## [2.5.2b13] - 2026-12-06

### Added
- **History: the month as a receipt.** Above the numbers, what the charging at home had cost at the day's mean price, struck out, what it cost with the plan, and what was saved, with the percentage in a stamp beside it. Under the split, what was saved each day, the best day in gold. "?" says how it is counted.
- **Each charge at home keeps what it had cost at the mean price of the day it was charged on**, so the receipt needs no Insight. Charges from before keep counting through Insight's day prices, where it knows them.

### Changed
- **History: the charges in weeks** (in months for a year): a group to a week with its sum, its kWh and a bar of who charged, the newest open and the older folded, so a month is short.
- **Sorting** by time, price or kWh (by price or kWh one list, the first 8, then "Vis alle"), and **filters** Alle / Hjemme / Ude / Gæster where there is more than one kind.
- **A charge away opens into its receipt** (kWh × the price, the total, what it had cost at home), with Ret and delete. A charge at home opens into its details and what it saved; a guest's into its total and Afregn.
- **The newest charge away without a price waits on top** as a receipt to fill in: the amount, and Betalt / Gratis / Arbejde / Abonnement. It replaces the yellow notice.
- An amount being typed in History is no longer drawn away by an update.

## [2.5.2b12] - 2026-12-06

### Changed
- **Tonight: each car's battery as a ring** (all three modes). The ring is filled to the battery, the part the plan adds is pale after it, and a mark shows the target; inside, the battery as a liquid with a slow wave, a pale layer up to the target and a lightning bolt while it charges. The number stands beside it.
- **Tonight: the battery's way through the night.** Over the next day's prices a line shows the battery of the car that charges: from what it has now, up through the hours it charges, to what it leaves with at the departure ("90 % kl. 07"), with a legend under it.
- **The clock (Drejeskiven) has the same ring by each car's number**, and the disc sits lower in its card, with the fade at the bottom shorter, so the ring is seen all the way round.

## [2.5.2b11] - 2026-12-06

### Changed
- **The battery in the clock** (Classic and Modern, the car cards and the large car card). The clock's face fills from below with the battery as a liquid with a slow wave, livelier while the car charges; a pale layer goes up to the target, with a dashed line and marks at the edge where the target is. The centre says the level and the target ("27 % · mål 90 %"). The wave stands still with reduced motion.
- **Beside the clock: when it is ready.** "Klar kl. 07.00" large, what the car gets (+47,3 kWh) and the charge with its cost ("Lader 21–02 · 29,36 kr."), where the battery bar and the price were. Without a ready-by time the card is as before.

## [2.5.2b10] - 2026-12-06

### Fixed
- **The supply guard counted a car on one phase as a third on each phase** (GitHub #49). A plug-in hybrid at 3.4 kW draws about 16 A on one phase; the guard counted about 5 A, so the house looked 10 A bigger than it was on that phase. The guard now counts each car on the phases it charges on.
- **A car the guard stopped at a charger that can only be switched was started again with only 6 A free.** It draws all its current at once, so the fuse was over again a minute later, and the car was stopped and started every six minutes (in a simulation of the night in #49). Now it starts again only when there is room for what it drew when it was stopped.

### Added
- **Phases on each car** (Settings → the car → Supply): Auto, 1 or 3. Auto finds it on the place's meters when there is one on each phase: one phase up by all the car draws, or all three by a third, when it starts or when the guard stops it. Shown under the setting ("Charges on 1 phase (L1), seen on the meters").
- **The guard says why.** The timeline has the numbers each time it stops a car: "Golf paused by the guard: phase L1 28.7 A over 25 A (house 12.7 A + car 16.0 A)". A new card in the message centre, "The guard stopped the car", sends it to the phone, at most once an hour for each car; in the quiet hours it comes in the morning.
- The simulator has the night from #49: a plug-in hybrid on one phase behind a 25 A fuse, with a water heater on its phase.

## [2.5.2b9] - 2026-12-06

### Added
- **A search field in the quick menu, in all three modes.** One field at the top; its hints change quietly inside it (no list under it), and what is typed stays while the results change below. The words can come in any order. It runs on what EV Planner already has: nothing leaves the house.
  - **Book a charge away:** "189" or "189 kr" lists the charges away without a price, with kr/kWh for each; tap the right one. Undo right after. "Free", "employer" and "subscription" set the kind. With the kWh ("150 kr 20 kWh") it writes in a charge away EV Planner did not see.
  - **Departures:** "Tesla Friday 6.30" offers this Friday only, or every Friday; "90 %" sets the target; "climate 21" (or "21 degrees", or just "climate") comes with it, once or every week. "No departure Saturday" too.
  - **Do something:** charge now (to a per cent), follow the plan, pause, climate now or at a time.
  - **Ask:** why it charges then, why the charge is split (with the price in the pause and what it saves, and "Charge in one period" when the car plans itself), why it does not charge, why that target, when it is ready, where the car is, how much it has and how far it goes, what power costs now and when it is cheapest, what the driving cost this month or year (home, away, km, per km), the last charge, who is at the charger, what Insight does. The answers say what the plan says, with the day's prices as bars and the hours charged lit.
  - **Find:** every page, every setting of a car and of the household, the messages, the cars and the chargers, and every explanation behind a "?".
  - **It need not be written exactly.** A letter or two off, or two swapped ("tesal fredga"), is the word meant; a car's name with an ending ("teslaen") or just its start ("merc") is that car. Many words mean the same ("varm", "forvarm" and "klima"; "elprisen" and "pris"; "regnskab" and "brugt"; "delt op" and "split"). The time as it is said: "halv 7", "kvart over 6", "kvart i 7". A question needs no "why" when it is clear what is asked ("elprisen nu", "tesla delt op", "regnskab november"); a month by name, or "sidste måned", gives that month. When nothing fits all the words, it offers what comes closest: "Mente du: …?".

## [2.5.2b8] - 2026-12-06

### Added
- **Charges away get a price (kontering), and History says what the driving cost.**
  - A charge away from home is now a card in History like the others, with its kWh, where it was (the zone, when the car's tracker knows it) and **Book**: the amount, and whether it was paid, free, paid by the employer or a subscription. Booked, it shows its price and kr/kWh; the pencil books it again.
  - When a charge away ends, a message asks what it cost: write the amount in the message (iPhone; on Android "Reply" when one car is waiting), or tap **Free**. A new card in the message centre, "Charged away", on unless turned off.
  - History's numbers for the cars, when there are charges away or km: **what the driving cost** (home and away), **per km** and **km driven** (from Insight's log of the odometer), the energy, the average price at home and away, and a bar of home, away and free. Away is its own colour in the chart. "N charges away have no price" above the list.
  - Free and the employer's count in kWh and km, not in what the driving cost.
- Commands `outside_price` and `outside_add` (a charge away EV Planner did not see, written in).

## [2.5.2b7] - 2026-12-06

### Fixed
- **The house picture showed the plugged-in car without its cable.** With two cars on one charger, the first car on the list had the charger in the picture, even when it was not plugged in: the Mercedes stood at the charger with nothing in it and the Tesla, plugged in, without its cable. The car in the cable now has it, on the front page, the House page and the place card.

## [2.5.2b6] - 2026-12-06

### Added
- **Four dashboard cards in the newer design**, each a part of EV Planner's own pages, drawn and kept up by the panel itself, so they look and behave as there:
  - **Car, new design** (`custom:ev-planner-car-next-card`, `vehicle:`): the car's next departure, its clock, the battery with the target and the modes. The large car card stays as it was.
  - **Tonight** (`custom:ev-planner-tonight-card`): the cars by the house, who charges tonight and the night's prices.
  - **The clock** (`custom:ev-planner-wheel-card`): the price clock with the cars, as on the front page.
  - **Week plan** (`custom:ev-planner-week-card`): the week's charges for every car over the price.
  What would open another page (a car in Tonight, a car on the clock) opens it in the pop-up, or in EV Planner with `tap_action: panel`.

## [2.5.2b5] - 2026-12-06

### Fixed
- **The dashboard cards did not tell the week plan.** The car, Bubble, household and charger cards read only the car's own plan. A car out of the plug with a charge in the week plan just said "Not plugged in", and a plan with two charges a day apart was told from its first start to its last end ("22:00–02:00" over two days). They now tell the next charge as the panel does (rule 5): the week plan's while it steers, one charge at a time with its own cost, and for a car out of the plug its next charge too ("Thu 01–03"). The large car card's dial, energy and savings follow it; savings are only shown for the car's own plan.
- **Bubble cards were orange** where Bubble Card sets no colour (Home Assistant's accent colour). They now take EV Planner's own colour; a colour set in Bubble Card still wins.

## [2.5.2b4] - 2026-12-06

### Added
- **Different even and odd weeks** (GitHub #48; PLANREGLER.md, rule 20). A new switch for each car under Settings → the car → Time, shown when Learning is on. For a car that drives differently every other week (shared custody, rotating shifts), Insight learns the hours at home, the departures and the driving for each weekday of the even and the odd weeks apart (ISO week). Until a weekday has been seen 3 times in that kind of week, the weekday counts as before. Off by default; without Insight nothing changes (rule 0).

## [2.5.2b3] - 2026-12-06

### Added
- **Strømligning: the week plan sees the days after tomorrow.** With Strømligning's forecasts on, its own forecast sensor (with or without VAT, as the price sensor) is found by itself and gives Insight's week plan prices for day 3 and on. The car's own planner does not read it, so without Insight nothing changes (rule 0).
- **Settings check: a price sensor with today only.** Strømligning's "Current price" has today's prices only, so EV Planner cannot see the night. When the same Strømligning has "Daily prices" (today and tomorrow), one tap uses it, with Undo; otherwise the card says to turn on "Daily prices in Nord Pool format" in Strømligning's options.

### Fixed
- **Strømligning's forecast for tomorrow counted as a published price.** Before tomorrow's prices are out, Strømligning puts its forecast in the same list and says so only by `forecast_data`. Tomorrow is now a forecast until it is published, as with Energi Data Service.
- The setup test showed "meter_still" instead of its text for an energy meter that does not keep up.

## [2.5.2b2] - 2026-12-05

### Fixed
- **Two charges a day apart were told as one.** A car's stay laid out for the charger in periods far apart (Sunday 07:00-07:45 and Monday 04:00-04:30) was one charge on every screen: "charges Sun 07:00-04:30". The periods of one charge are told as one only within 3 hours of each other (one night, rule 5); further apart, each is a charge of its own, with its own level ("charges Sun 07:00-07:45 → 60 %", then Monday's). The plan itself is unchanged.

## [2.5.2b1] - 2026-12-04

### Changed
- **Insight learns the price forecast's error and corrects it** (PLANREGLER.md, rule 19). Energi Data Service's forecast (Carnot) is still where it starts. Each day Insight keeps the forecast (now also in the morning, before tomorrow's prices are published) and, once the prices are known, compares every hour: what the forecast was off by, in kr, is learned for each number of days ahead (1-6) and for night, day and evening, the newest days counting the most. With Insight on, the week plan and the evening's choice plan with the forecast plus that correction. Before, Insight only measured how much the forecast scattered: a forecast that was always far too low counted as sure, and nights that only looked cheap were waited for. The forecast's uncertainty is now the corrected forecast's error, its bias included.
- **Without Insight nothing changes** (rule 0): a car's own planner uses the forecast as Energi Data Service gives it. A forecast price still never counts for the low-price steps (rule 18).
- **The forecast is shown after the published prices.** The panel gets prices up to two days ahead, the forecast after the published ones, as Insight corrects it (Energi Data Service's own in the tooltip). The car's "Prices the next days" goes on after the known prices with the forecast, striped, and its "Cheapest" is the cheapest known price.
- **Learning → Prices: the new card "The forecast"** replaces "How well does the forecast hit?": the typical error with and without Insight and how much better it is, how many days it has learned from, and three views: History (each day's price against what Energi Data Service and Insight had said), Days ahead (the error 1-6 days ahead, before and after) and Learning (the error day by day, and what Insight adds now for night, day and evening). Under them the next nights, Energi Data Service's price struck through beside Insight's.
- The support file has the forecast's error before and after the correction, and the correction.

## [2.5.1] - 2026-12-04

Everything from 2.5.1b1 to 2.5.1b8. **Update now:** it closes a security hole in the home-screen app.

### Security
- **The home-screen app trusted another server named in a sign-in answer** (high; 2.5.0 and earlier). A crafted link could make the app load code from another server on Home Assistant's address. The app now talks to its own Home Assistant only, and removes a saved sign-in for any other address the next time it opens. Nothing to do after updating. If you ever opened a link to the app that you did not make yourself, remove unknown refresh tokens under Profile → Security and change your password.

### Fixed
- **"Én periode" stays one period under a supply limit** (GitHub #33).
- **"Pause at …" comes as soon as the charger is paused**, not minutes later when the car's cloud is read again.
- **A charger meter that stands still no longer undercounts the charge**; the setup test warns about it.
- **A live notification no longer stands still** when the car goes on charging away.
- **A night's charge in two periods is told as one** (I aften, departures, the clock), and no false "The plans disagree" while a car is out.
- **Tonight's picture** has the cable only in a car that is plugged in.

### Changed
- **Week plan, rule 2:** a night another car needs for its next departure goes to that car; the car in the charger charges before the night.

### Added
- **Guests on or off** under *Billing guests* (GitHub #46).

## [2.5.1b8] - 2026-12-04

### Security
- **The home-screen app trusted another server named in a sign-in answer** (high). A crafted link to the app could make it sign in with, connect to and load code from another server, which then ran on Home Assistant's address and could read a sign-in this browser had saved. Affects 2.5.0 and earlier versions with the home-screen app. Now the app accepts only sign-in answers for its own Home Assistant, uses saved sign-ins only when they are for this address (any other is removed the next time the app opens), and loads only EV Planner's own panel from Home Assistant itself. Nothing to do after updating. If you ever opened a link to the app that you did not make yourself, remove unknown refresh tokens under Profile → Security in Home Assistant and change your password.

## [2.5.1b7] - 2026-12-03

### Fixed
- **"Pause at …" came minutes after the pause.** A car paused by its charger's switch was taken to charge until the car itself said otherwise, and a car read from its cloud every few minutes said so late: paused 33 s after the cable came in, the message came 5 minutes later and looked like 5 minutes of charging. Now a car paused by the switch is paused as soon as the switch is off and the charger measures nothing.
- **A charger meter that stands still undercounted the charge** (support #7). Its minutes counted nothing, and when it caught up, the jump was thrown away as too big: a 6 kWh night was 0.5 kWh in the history. Now a meter that has stood still for more than 5 minutes is not waited for: the power (or the charging time) counts, and when the meter catches up, the rest is added. A meter that keeps up counts as before. The timeline says when a meter stands still, and the setup test warns for two days.

## [2.5.1b6] - 2026-12-03

### Fixed
- **Tonight's picture had the cable in a car that was not plugged in.** The cable went to the first car whatever its plug said. Now it goes only to a car that is plugged in, on whichever side it stands; with none plugged in, it hangs rolled up beside the charger.

## [2.5.1b5] - 2026-12-03

### Fixed
- **A live notification stood still when the car charged away.** Charging began at home with the live notification, then the car counted as charging elsewhere; with *Messages while the car is away* off (the default) nothing more was sent, and the phone showed 58 % all day while the car reached 80 %. Now the live notification is taken away as soon as it is no longer updated, and it still ends when the charge ends.

## [2.5.1b4] - 2026-12-03

### Added
- **Guests on or off** (GitHub #46). A switch under *Billing guests*. Turned off, there is no guest anywhere: no guest tab in any of the three modes (nor under *More*), no guest card on Hjem or on the dashboard cards, and "Which car?" offers the household's cars alone, in the app and in the notification. On by default.

## [2.5.1b3] - 2026-12-01

### Changed
- **A night another car requires goes to that car** (rule 2, with the week plan steering). The car in the charger kept the night it would charge in, also when it only wanted the cheapest hours: the Mercedes, plugged in at 20 % for 30 %, kept the night for 45 minutes, and the Tesla, which must have 100 % at 07:00, got 17–20 and would leave with 63 %. Now, when the other car would leave without enough and the car in the charger reaches its own without the night, the car in the charger charges before the night and the night is the other car's.

## [2.5.1b2] - 2026-12-01

### Fixed
- **"Én periode" was cut in two under a supply limit** (GitHub #33). The car planned one period (03:45–05:45), then the joint plan under the limit took the cheapest quarters before the ready-by time and charged 02:45–03:00 and 03:15–05:00; the next planning kept the two. A car with "Én periode" now keeps its one period in the joint plan, as far as the limit allows. Other cars on a supply plan as before.

## [2.5.1b1] - 2026-12-01

### Fixed
- **"The plans disagree" while the car was out.** Chosen while the car is out of the plug, a trip's own target was set against the week plan's hold for a stay the car was not in yet. The guard now looks only at a car that is plugged in (or whose plug is not known): a car out charges nothing, and both plans are made again when it is plugged in.
- **A night's charge in two periods was told by its first.** With 23:00–23:30 and 00:00–05:00 to 100 %, I aften said *i nat 23:00–23:30* and *Så har den 28 %*, and the departure *lader 23:00–23:30*. The periods of one charge are told as one everywhere: I aften, the departures, the car's card and the clock (*lader 23–05 til 100 %*).

## [2.5.0] - 2026-11-29

The first stable 2.5: everything from 2.4.0b1 to 2.5.0b115, tested by households every day since 2.3.0. The README is new, with a tour of every page in the three modes and drawings of how EV Planner plans – see [What's new in 2.5](README.md#whats-new-in-25).

### Highlights
- **Three modes:** Classic (simple and manual), Modern (every feature) and Futuristic (the street, the clock and 3D cars), per person. A new household starts in Classic.
- **Insight and the week plan:** learns each car's days and plans the whole week for all the cars; when it steers it is the only plan, on every screen and in every message. Opt-in; without it nothing changes.
- **Departures** for the household, once on a car or per weekday with its own time and target.
- **Charge at a low price in steps**, **"klar" only with a charge before the departure**, and a night named by its morning.
- **The house's day**, **Help and log**, **settings checks with a fix in one tap**, **Test setup**, and **fewer messages from the start**.
- **Chargers:** Easee can pause by its current limit, an OCPP charger (ABB Terra AC) is read by its connector, and the trip is a select on every car.

### Changed
- README and README.da: what is new in 2.5, a tour with screenshots of every page in Classic, Modern and Futuristic (`tests_frontend/readme-shots.mjs`), and drawings of how it plans (`docs/diagrams/make_diagrams.py`).

## [2.5.0b115] - 2026-11-29

### Fixed
- **"Morgen" with the week plan steering was not in the week plan** (rule 4). A trip without a target of its own now asks what the car aims for that day, as the car does, so the car charges for it in the cheapest hours. Before, the week plan gave it only the day's need, the car aimed for its target, found no hours, and said it could not finish before the deadline.
- **"Raise the charger power…" while the week plan steers**: no window there means the two plans disagree, and it now says so.
- **"Ingen afgange de næste syv dage"** on a Sunday, while the next week had departures: the week shown is said of ("resten af ugen"), with *Næste uge ›*.

### Changed
- **"klar" only when the car charges before the departure.** Without a charge and with what it aims for, it says *nok til kl. 07.00*: the car's line, page and glance, the guest page, the confirmation in the quick menu, the evening message (*20 % · sidder i · nok til kl. 07.00*, not *fuld · klar*), the plug message (*Har nok, lader ikke før.*) and the morning receipt (*Kl. 07.00: 20 %. Intet ladet – den havde nok.*). The Cars card's pill shows the level the car leaves with. The timeline says *afgang*. The setting is still called *Klar kl.*
- **A night's charge is named by the morning it ends in**: *lader natten til tor*.
- **"Morgen" says it is once**: *Gælder til man 07.00, derefter ugeplanen.* under the menu.
- "I aften": *… lader i nat 01.00–05.00, klar i morgen kl. 07.00.* and *Planen når ikke målet til i morgen kl. 07.00.*

## [2.5.0b114] - 2026-11-29

### Fixed
- **A car at an ABB Terra AC (OCPP) was said to be at another charger** (#44). The charger was read by the charge point's *Status*, which says *Available* with a car in the cable too; the cable is the connector's *Status Connector*. A yellow card now says so with one button, *Brug … Status Connector*, which can be undone, and a new charger's setup picks *Status Connector* by itself. Only for the OCPP integration; nothing is changed without the tap.
- **"lader tir nat" for a charge Tuesday at 04:00**: a charge before 06:00 is the night before, so it now says *lader man nat*.
- **"klar i morgen 07:00" with no charge before it** read as if the car would charge by then. Drejeskiven now says *nok til i morgen 07:00* when no charge comes before the departure, and *klar* only when one does.

## [2.5.0b113] - 2026-11-29

### Fixed
- **Lad ved lav pris in steps reads as a list**: one row per step, the price it is at or under, then the level it charges to, under the headings *Pris højst* and *Til*. The first price now stands with its own level instead of by the switch, which stays by the title. Steps are added and removed as before; nothing stored changes.
- **The message for a charge at a low price** said "2,00 kr. er under 2,00: lader til 20 %" when the price was the limit itself. It now says "Lav pris: 2,00 kr. (grænse 2,00 kr.). Lader til 20 %", the same in the live message, on the car's page and on Forside.

## [2.5.0b112] - 2026-11-29

### Changed
- **Fewer messages for a new household** (the owner's decision): *Plugged in*, the morning receipt, *Messages while the car is away* and the evening status at 22:00 are off from the start, as *Charged*, the live message, the reminder and Insight's evening message already were. Problems, the warning that a car will not reach its target and the questions about which car is at a charger stay on. A car added later gets the same defaults.
- **A household from before keeps exactly the messages it had**: at the first start of this version the old defaults (on) are written into its settings and each of its cars' settings, once, where nothing of its own was stored.
- **Insight's learning (*Log and learn*) is on for everyone**: switched on once for a new household and for one that updates. Only learning: where it was off, the week plan does not start steering, Insight's evening message stays off and the household keeps choosing its messages, as before. The plans are the same (PLANREGLER.md, rule 0). Turned off afterwards, it stays off. Learning alone still shows nothing in Classic.

### Added
- **What Insight is**, when its week plan is made to steer, from any place (Classic's *Settings*, Insight's settings, Insight's pop-up): a short pop-up on what it learns and does, what it has learned so far (days, charges and each car's usual departures), that it is experimental, and a button to *Help and log* to send a log package. Closing it keeps steering on. The same is behind "?" by the switch.

## [2.5.0b111] - 2026-11-29

### Added
- **Three modes: Classic, Modern and Futuristic**, chosen per person under *Look* (from the profile menu or *Settings*). **Classic** is new: simple, manual planning, where the car charges in the cheapest known hours to the targets you set, by the ready-by time. Its tabs are *Cars* (the car cards, then the cars' week), *Home*, *Guest*, *History* and *Settings*; the car pages have no *Use the forecast* button and nothing of Insight until its week plan steers (*Settings → Insight → Let the week plan steer*, which turns learning on with it), and then its things come as in Modern; learning alone shows nothing in Classic. **Modern** is the layout called *Classic* until now, and **Futuristic** the one called *EV Planner*: both unchanged. The plans are the same in all three, and switching deletes nothing.
- **Where you land:** a new household, and one updated from 2.3, starts in Classic with Insight off and the week plan not steering (also when learning is turned on later); a household with Insight settings stored keeps them. A household that ran the 2.4/2.5 betas keeps Futuristic, decided once from what the household had stored. A person who had chosen the old Classic is asked once whether they want Classic or Modern, and stays on Modern until they answer.

## [2.5.0b110] - 2026-11-28

### Added
- "Charge at a low price" in steps (GitHub #37): up to four more steps on top of the first, each "at or under a price, to a level". At a price under several steps the highest level applies; 0 % is the car's target. Turned off, the steps are kept. With Insight the week plan charges each cheap hour up to its step's level. Only known prices count, never the forecast, with one step or several.
- A charge at a low price says the price and the step, e.g. "0.72 kr is under 0.75: charging to 100 %", on the car's page, on Forside and in the live message.

### Changed
- Without Insight, "Charge at a low price" now charges to its level ("To") also when that is above the car's target; before, the target stopped it. "To" is now shown whenever the rule is on, not only when Insight steers.
- A step above the car's own charge limit raises the limit while the step charges, and puts it back afterwards, as for a trip. A Fast target at its ready-by time is still a ceiling.

## [2.5.0b109] - 2026-11-28

### Added
- **Easee: pause by current limit** (GitHub #43): an option per Easee charger with a charging current, under *Settings → Places*, off by default. When on, a pause in the plan sets the charger's dynamic current to 0 A and leaves its switch on; a start gives back the current it had, or what the supply's guard gives the car (never more). For cars that do not start again after a pause by the switch, such as Škoda cars on Easee. A car that goes on saying it charges at 0 A counts as paused. The 0 A is renewed before Easee's 30-minute limit runs out, and the charger gets its current back when the car is unplugged or the option is turned off. Off, everything is as before.

## [2.5.0b108] - 2026-11-28

### Added
- **The trip as a select on each car** (`select.<car>_trip`): the dropdown under *Charging* on the car's page, for dashboards and automations. It shows the trip chosen in the panel (`none` for the week plan) and choosing one does exactly what choosing it in the panel does. The holiday needs its day home, as in the panel: set it with the `set_trip` action and a date.

## [2.5.0b107] - 2026-11-28

### Fixed
- **The top under the iPhone's clock in Classic** (a tester): with Home Assistant 2026.9 or later the panel draws its own safe areas, but the Classic layout never got them. Its top bar (the menu, the button back to Home Assistant, your profile) and the profile's menu lay under the status bar, and on Android its tab bar under the system's bar (GitHub #40). Classic now keeps clear of both, exactly as the EV Planner layout always has; nothing moves in the EV Planner layout.
- **The button back to Home Assistant on every page**: Look (as a page on a phone) hid the top bar and the button with it. It has the button too.
- **Husets døgn** keeps clear of Android's status bar as well.

### Changed
- **In the companion app** the button back to Home Assistant comes only when the panel is opened with `?home`; the app has its own way back. In a browser it still comes by itself when Home Assistant's sidebar is hidden or in kiosk mode.

## [2.5.0b106] - 2026-11-28

Only when Insight steers.

### Fixed
- A Fast target is a ceiling again away from its own time (rule 11): 2.5.0b105 let a day with Fast 30 % and no time of its own be filled to the car's limit of 100 % on cheap power. It now stops at 30 %, as before. A Fast target still does not lift the day after it.

## [2.5.0b105] - 2026-11-28

Only when Insight steers.

### Fixed
- A ready-by time later in the hour that is now (07.30 with a plan made at 07.10) is kept, and a time at half past leaves the half hour before it for charging.
- A trip or a calendar event later the same day is a departure with its own target: its target is no longer asked of the morning, and a Fast time after another departure that day keeps its target.
- A Fast day's target holds only until its ready-by time: the car is no longer topped up to it for the next day.
- A one-off choice for a date no longer applies to the same weekday a week later.
- A day set to "No departure" asks only the car's minimum, not the reserve on top.
- A calendar event's target above the car's own limit raises the limit, as a trip's does.
- Expected sun no longer trims or holds back the week plan's charge.
- After a restart in the middle of a charge, the period under way still runs to its planned end.

## [2.5.0b104] - 2026-11-27

Only when Insight steers.

### Changed
- **One plan** (PLANREGLER.md, rule 1, now one section): when the week plan is made, each car's stay is laid out in quarters once. The charger and every screen follow those periods until the plan is made again. Before, the car's plan was worked out again from the week plan's hours every minute, which is where the early stops, the missing hour and the screens that disagreed came from.
- The car stops when it has its target. If its periods are used and it has not reached the target (it charged slower than planned), the plan is made again once.

### Fixed (found by reading the whole planner through three times)
- A stay over several days handed on the level at its end as the target, so the car stopped below what the plan charged it to, or got no plan at all. It now gets the level its charging reaches.
- The car in the charger keeps the hours it needs, not cheap top-ups that could keep the other car from its minimum night after night (rule 4).
- A car whose cable is not known is not in the charger when another car is; a car with a cable at another place does not hold the charger at home.
- A car that is out now no longer "leaves in the next hour".
- The evening message names the car that charges in tonight's night, not the car that charges the most within 18 hours.
- A plug-in at the turn of the hour, a trip added to the calendar and periods that moved with new prices now make a new plan, and the car follows it at once.
- A battery sensor that drops out for a moment no longer stops a charge or takes the car out of the week plan.
- "Charge at low battery" charges to the level and its margin in the week plan.
- Summer time: the week's hours are counted in real hours.
- Screens: a charge split in periods is told as one on the front page (rule 5); times are shown to the quarter when Insight steers; the Learning page no longer says "now" for a charge that has not begun and shows its minutes; a day's level comes from the week plan hour by hour; a day without a known departure no longer shows "✦ 00.00"; the tonight card no longer shifts the time on a phone in another time zone.

## [2.5.0b103] - 2026-11-27

Only when Insight steers.

### Changed
- **One rule for the charger** (PLANREGLER.md, rule 2, which now holds the former rule 17): the car in the charger has the charger, the night too, until you move the plug. A night it charges in is its own. With no car in the charger, the plan still suggests the night to the car that lacks the most, but only if that car charges in it; otherwise the night is free for the other car. A night you have given a car yourself is still that car's.

### Fixed
- A car in the charger was left with the first hours of the morning, dearer than the night, because the night had been given to the other car, which had no cable in it and did not charge in it (27 November).
- **A day shows what the car has when it leaves**: The cars' week and the car's departures showed the level after the last charge before the day, so a car charged to 100 % on Sunday stood with 100 on every day after it.

## [2.5.0b102] - 2026-11-27

Only when Insight steers.

### Fixed
- **A stay over several days keeps its first hours** (PLANREGLER.md, rule 1): the driving the week plan counts on within the stay is charged for too. Before, that energy was taken for "charged already" and removed from the stay's first hours, so the car's plan left out a cheap hour the week plan had (found right after 2.5.0b101: a Tesla to be full on Sunday lost Saturday noon and a quarter of its evening).

## [2.5.0b101] - 2026-11-27

Only when Insight steers. Without Insight nothing is changed.

### Fixed
- **The cable decides** (PLANREGLER.md, rule 17): a car that is not plugged in is no longer given the hour that is now. It is asked to be plugged in, and its hours stand as waiting. When its hour comes and it still has no cable, the plan is made again around it.
- **The car in the charger keeps it until the plug is moved**: the hours it would charge in while it is home are its own, and the other car is planned around them. On 27 November a Mercedes plugged in at 13 % with a minimum of 20 % stood for five hours and never charged: each hour went to the other car, which had no cable in it.
- **No invented departure** (rule 10): a car at home in hours it is usually out in is no longer said to leave "in the next hour", hour after hour. Your own times, trips and calendar are still departures. This also stops the week plan from being made again each hour for that reason.
- **One plan on every screen** (rule 1): the front page, The cars' week, the car's page and Learning now get the periods the charger follows. The stay the car is in is the car's plan itself, to the minute; later stays are laid out in quarters. Before, the front page showed the week plan's whole hours and the car's page the plan in quarters.

### Good to know
- Whether a car under its minimum charges at once is your own choice: the rule "Charge at low battery" under the car's rules. It is in the week plan (rule 14) and now goes to the car in the charger. Off, the minimum is charged in the cheapest hours before the departure.

## [2.5.0b100] - 2026-11-26

Only when Insight steers.

### Changed
- **One message for a stay** (PLANREGLER.md, rule 7): a stop between two of the week plan's periods no longer sends "Paused … charges on". The stay has one message when the car is plugged in (the plan) and one when it is charged. A stop the plan does not go on after, errors and "does not reach the target" are sent as before, and each message can still be switched off.

## [2.5.0b99] - 2026-11-26

Only when Insight steers. Without Insight the day's editor is as it was.

### Changed
- **The day has three choices: ✦ Insight, No departure, Departure** (PLANREGLER.md, rule 16). On Insight's day Insight sets the departure and the target, and its departure stands in the day's field: the time in italics and ✦ with the level. A target belongs to a departure: it is set under Departure, as your own or left to Insight. A tap is for that date; "every Thursday" is chosen beside it.
- **No departure** keeps Insight from putting a learned departure in the day: nothing is needed that day, and only the minimum is kept. A day the car stood still on is not learned from. Your own trips and calendar still count. Days that had no time before are Insight's days; nothing stored is changed.
- **The battery's handle on a day Insight has set** makes that date a departure of your own, at Insight's time and with your target, for that date only.
- **The time picker stays open** while a time is chosen: the page is drawn again when the picker is left.

## [2.5.0b98] - 2026-11-26

Only when Insight steers.

### Changed
- **A period under way is charged to its end** (PLANREGLER.md, rule 15): a new week plan is for the periods after it. A change on the other car, new prices or the hour turning no longer stop a charge that runs. Pause, Off, Charge now and the cable taken out stop it as before, and so does the car's own choice when it was about the stay the charge is for: its departure taken away, or a target under what the battery has.
- **The week plan is no longer made again each hour** (rule 6): only when something has happened: new prices, a car that comes, goes or is plugged in, a choice that is changed, a departure that has passed. A plan nothing has happened to is made again after six hours. On 26/11 at 00:00 the hourly plan lowered the Mercedes' target from 36 to 33 %, and its charge at 03:00 was gone.

## [2.5.0b97] - 2026-11-26

Only when Insight steers. Without Insight the week views are as they were: seven days from today.

### Changed
- **The cars' week, a car's departures and the week under Learning · Charging show Monday to Sunday**, with a step to the next week. A day that has gone is shown and cannot be changed; today's always can. A one-off day can be set up to two weeks ahead. Under Learning a night stands under the day it ends, and a day the week plan has no night for is an empty column.

## [2.5.0b96] - 2026-11-26

Only when Insight steers. Without Insight nothing is changed.

### Fixed
- **A charge under way stopped before its target** (from 2.5.0b94): what the car had charged was taken from the hour's start, so the plan ended earlier the more it charged. On 25/11 the Mercedes stopped at 22 % of 28 % and at 33 % of 36 %, and on 26/11 the Tesla at 26 % of 30 %. What is charged is now taken from the first hours of the week plan, and the hour under way ends when it is charged.
- **Three minutes of charging at the end of an hour**: the last minutes of an hour are not started for their own sake. A car that charges keeps them, and so do minutes that run on into the next hour.
- **"Does not reach it" at 99 % of 100 %**: a car that is full at 99 % has reached its target and is not started again.

## [2.5.0b95] - 2026-11-25

### Added
- **`guest_lookup` with a `license_plate`** (GitHub #42): looks that plate up and returns the result as response data, without writing anything to the guest car. Without the field it works as before.

### Changed
- **`fuel_type` is a fixed set** (GitHub #42): `electric`, `plug_in_hybrid`, `hybrid`, `petrol`, `diesel` or `other`, whichever register it came from (the Danish register says "El", NHTSA "Electric"). The register's own word is in `fuel_type_text`. Documented in the README.

## [2.5.0b94] - 2026-11-24

### Fixed (with Insight steering)
- **A plan from before was charged on beside the week plan**: a car charging in a plan made before the week plan steered (or before a restart) kept that plan until its period ended, and the guard said "Planerne er uenige" (the Tesla, 22.14–03.29 against the week's 23–00 and 02–06). The week plan is the plan also while the car charges. A part of an hour ends when it is charged; it does not move on with the clock.

## [2.5.0b93] - 2026-11-24

### Changed
- **The charging speed is learned from a charge of 10 points** once it has ended (30 before): a car that charges from the 50s to 80 % (a tester's car) learns its own speed. While a charge goes on it is still followed from 30 points.
- **Insight's hard day is held to how often it held lately** (with Insight): Insight tests itself on the car's last 30 days. When a level held less often than it says (the Tesla: 80 % held on 63 % of the days), the days are asked a higher one, found between the levels tested; never a lower one.

### Fixed
- **A learned speed faster than the charger can give** (GitHub #39): 17.4 %/h of 80 kWh on an 11 kW charger planned 56 kWh in 4 h 15 min. A band is never planned much faster than the car's own speed or the charger's power (15 % room), and no speed more than 25 % over what the charger's power fills of the battery as set.

## [2.5.0b92] - 2026-11-24

### Changed (with Insight steering)
- **One planner**: the week plan is the only one. Its hours for the car's stay become the car's plan, laid out in quarters (each hour's charge takes the time the car needs for it, rounded up to whole quarters, from the start of the hour). Nothing is chosen again by the car's own planner, so the two can no longer disagree ("Ikke tid nok", 29.6 of 30 %, an hour gone by the next price). PLANREGLER rule 1.
- **Trips and calendar trips are in the week plan**, as departures with their own target as requirement and ceiling (over the car's limit, which EV Planner raises for a trip). Before they were planned beside it, and the week plan knew them only as "tomorrow's need" within 36 hours.
- **"Sammenhængende" (one period) is kept** when Insight steers (GitHub #33): the week's time as one period at the cheapest place in the stay.
- **"Lad ved lavt batteri" is a rule in the week plan**: under its level the car charges from now, whatever the price; the week's target never holds it below. Rule 14.
- **The morning receipt knows the car's own limit**: a plan that promised more than the car takes is not late, and teaches no buffer.
- **With a supply limit** (load balancing), the joint plan keeps to the week plan's hours as far as the limit allows. The current per slot, the sharing between cars and the guard are unchanged; without Insight the joint plan is exactly as before (new facit, `tests/golden/with_supply.json`, made by 2.5.0b91). PLANREGLER rule 0.

## [2.5.0b91] - 2026-11-24

### Fixed (with Insight steering)
- **Departures Insight made up** (a tester, the Tesla): a car home at an hour it is usually out got a "departure" in the next hour, with its minimum and a Fast target as requirements, at any price (a tester's car at 3.71 kr. at 18.25; the Tesla a small charge every hour on a Tuesday). The week plan now counts a departure only at a ready-by time, a trip or calendar, or an hour the car is out in at least as many weeks as the household's level. A car home now stays until it is known to leave. PLANREGLER rule 10.
- **88 % for a Fast 80 % and a car that stops at 80 %** (a tester): Fast is a ceiling as well as a requirement, at the day's ready-by time, and the car's own limit is a ceiling for the week plan. Rule 11.
- **"Ikke tid nok" though the night had hours enough** (a tester): the week plan now charges as the car does: its own learned speed, band by band, and its learned buffer before each departure. Rule 11.
- **A short trip later today took the whole hard day** (the Tesla at 14.00, 2.80 kr.): it takes a typical day now.
- **Before its days are known** (under 28 days), only the minimum and Fast are requirements, not a hard day from a few trips. Rule 12.
- **A car on Pause or off was planned**, shown as charging and given the night. It is left out of the week plan. Rule 13.
- **The night went to the car that leaves first**, not the one that needs it: before the night begins it goes to the car that lacks the most. Rule 2 (changed with the user's approval).
- **A plan the car does not take up** (not at the charger) moved on with the clock and wrote a line in the timeline every minute: one line now.

### Added
- **"Lad ved lavt batteri" goes on by a margin** (GitHub #38): once it charges for a low battery, on to the level and the margin, not a minute for each per cent the car drops. Default 0: as before.

## [2.5.0b90] - 2026-11-24

### Fixed
- **No menu on a PC** (a tester): on a screen wider than 1100 px the pages' rail lay fixed at the screen's left edge, under Home Assistant's own sidebar, so the menu and the logo were hidden. It lies beside the sidebar now, and follows it when the sidebar is folded.
- **Opened on Settings with no way out**: the panel remembered the last page. Opened without a page in the address it shows Forside; Settings is never where it opens.
- **"lader nu" on Pause**: the clock said a car charged when the hour was planned, also on Pause and with the charger off. It says "lader nu" only while the car charges; a car on Pause or off has no planned charge drawn.
- **Three numbers for one target**: the battery bar said Fast 80 %, the clock 52 % and the quick menu 55 % (a stay's stop rounded to 5). While Insight steers, "Næste afgang" is the household's own next departure (not a time Insight guessed), and the bar, the header and the quick menu show what the car is to have then.
- **Status "Allerede ved målet"** says "Ladet til målet" (GitHub #41).
- **Solar panels on a house without any** (GitHub #32): the grid's meter set for charging on the sun drew panels on the house. Panels are drawn only with a solar sensor or a solar forecast.
- **Android's system bar over the tab bar** (GitHub #40): the tab bar keeps above it, by Home Assistant's own insets as well as the web view's.

### Changed
- **Hjælp og log**: "Få hjælp" and "Log og support" are one place. "Lav logpakke", then "Send logpakke til udvikleren" or "Gem logpakke som fil". The big support file with 48 hours of history is offered only with "Fuld log" ticked. An optional "Dit navn" goes under the message, so the developer knows who wrote; it is kept on the device only.
- **The week plan's own settings** (Lademængde, Fuld opladning hver N. dag, "Lav pris" up to) are shown only where Insight's week plan steers; what is set is kept.

### Added
- **The guest car's lookup as attributes** (GitHub #42): variant, fuel type, model year, match score and where the battery came from, on the guest car sensor (never the VIN).

## [2.5.0b89] - 2026-11-24

### Fixed
- **Started and stopped for nothing, with a message each time** (with Insight steering). A car 0.1 % short of the week plan's target was started and was "done" a minute later; and when the week plan's part for a stay ran out on the hour, the car was stopped before the next part was handed on, then started again. Now a car less than 1 % from the week's target is there; the next part is handed on before the car is planned; and a charge under 1 kWh is not said as "Ladet".
- **"Test opsætning" with Zaptec 0.8** (a tester): Zaptec makes its "Charging" switch unavailable while no car is in the charger, which the test said as "1 svarer ikke". When the charger itself says no car, it is a warning now: "svarer, når en bil er sat i". With a car in it and the switch still silent, it is a fault as before.

### Added
- **"Test opsætning" says another charger at home** (a Clever box): "Bil 2 lader også på en lader, EV Planner ikke kender – styres via bilen", when the car has charged at home this week while its own charger said no car.

## [2.5.0b88] - 2026-11-24

### Changed
- **The car's page has the Forside clock** ("Bilen på sit ur"): the same disc, the ring of hours in the prices' colours, the charger and its cable, the charges and the departure flags, with the car alone in the middle by its charger. It replaces the round dial on the car's page (Classic keeps the dial). Both clocks are one component, so they say the same.
- **One car on Forside** stands in the middle of the disc too, not to one side.

## [2.5.0b87] - 2026-11-24

### Fixed
- **Two chargers and two cars on the clock.** A car EV Planner has not yet found at a charger hung on the first charger, so with two chargers both cables came from the same one. It gets the free charger now; a car found at a charger keeps that one.
- **A car at the summer house's charger** is "i Sommerhus" on the clock, on Forside and in "I aften", not "ude".

### Added
- **"+1 bil"** on the clock when more cars are home than the disc has room for (two).
- A test of the drawings with two chargers and two cars, in light and dark: both plugged in and not found yet, one at each, only one plugged in, one at the summer house (the pictures with `EVP_PICTURES=<folder>`).

## [2.5.0b86] - 2026-11-24

### Fixed
- **A warning on Forside lay behind the cars' clock.** The clock is lifted onto the top, and the warnings came before it, so it covered them. They are right under the clock now: what is wrong, the setup test and the settings checks.
- **"Only the minimum under the price ceiling" for hours the week plan gave the car.** With Insight steering, the car's own planner applied the price ceiling again on top of the week plan, which had kept it already (and goes over it for the minimum and a Fast day): Forside said "Tesla når kun 19 %". The ceiling is used once, in the week plan. A trip or a calendar with its own target keeps its ceiling; without Insight nothing changes.
- **"Når kun …" when the plan reaches the target after all** (the week plan's target moved under it): no warning then.

## [2.5.0b85] - 2026-11-24

### Added
- **Insight learns when to say it.** "I aften" waits for a car that is out and usually home before the night (from its own outings), so both cars are in one message; at the latest half an hour before the night.
- **"Færre af denne slags"** on "I aften" and "I nat": then "I aften" comes only when a car is to be plugged in for the night, and "I nat" only when there is something to do today. Also chosen in Beskeder (Kun når der er noget at gøre: I aften / I nat), and undone there.
- **Swiped away often** (the companion app on Android says so): Beskeder asks "Du stryger ofte «I aften» væk" with the same choice. Insight never changes it by itself.

## [2.5.0b84] - 2026-11-24

### Fixed
- **A car that is out is not planned home.** The week plan took the weekday's pattern from the next hour on, also for a car that was out: it could plan a charge while the car was at work. A car out now is home again when it usually is back from an outing begun at that time (the median of its own outings, same kind of day, ±1½ h); with too few, as before.
- **Today's driving is counted once.** A short trip later today got the whole day's need, also when the car had driven most of it already, so it was charged at a dear hour for it. What the car has driven today is taken off.
- **"I aften" tells the night.** It said the first charge of any car ("Sæt Mercedes i – den lader 12–13"), though the night was the other car's. Now: the car that has the night, its charge then and when it is ready; a car that is out is to be plugged in "når den kommer hjem"; the day's charges after it.
- **Each car on Forside shows its next departure as the week does** ("100 % · i morgen 07.00"), with a goal before it small under it ("først 20 % kl. 16.00"), not only the stay's own goal.
- **Today after the morning's departure** shows the goal of a stay later today ("16.00 ✦20") instead of "kørt", when there is one.
- **Test opsætning says which charger entity does not answer** (a tester: "Garagelader: 0 mangler, 1 svarer ikke"). "?" names it (Start/stop, I kabel, Effekt, Energi or Strømstyrke, with its entity), and where another entity of the same kind on the same device answers – one the charger's integration put in its place after an update – a button uses it ("Brug …"), and the test runs again.
- **The same numbers.** The departure is its own time (07.30, not the hour 07.00) everywhere; the prices show the week plan's charges, and their label the night's charge ("lader kl. 00–06") or "billigst …" – not a charge no car has.

## [2.5.0b83] - 2026-11-24

### Added
- **Beskeder → Hvem vælger: Mig / Insight.** With Insight choosing (and Learning on), «Sat i», the evening's status, «Ladet» and the morning receipt come as one "I aften" and one "I nat" for the whole household, only between the household's own times (Mellem 07.00–21.30 by default), at most three a day, each replacing the one before. "I aften" comes a quarter of an hour after the last car is plugged in, at the latest half an hour before the night starts; "I nat" when the charges are done, inside the household's morning. What needs an answer and problems still come at once, a departure that will not be reached also in the quiet hours. Live messages while a car charges are unchanged. "Mig" (the default) sends everything as before.
- **Insight's question with buttons**: when the other car is plugged in, "Behold <bil>" gives that car tonight's night in the week plan; "Jeg sætter <bil> i" keeps the plan. Unanswered, the car plugged in keeps the night when it starts.
- **The message centre** shows the two combined messages in "Sådan bliver din dag", and under the phone what Insight lately sent, held together and left out.
- Rule 7 in `handoff/PLANREGLER.md`, with its tests.

## [2.5.0b82] - 2026-11-24

### Fixed
- **One plan when the week plan steers.** Forside, the week and a car's page showed three different plans for the same car (37 %, 100 % and a charge at 06.27 that could not happen: the car was not plugged in, and the other car had the night). The week plan is now the only one that picks hours: a car's own planner lays the week's hours for this stay out in quarters, with the week's target, and never charges in another car's hours (it charges then, or has the night the cable is not moved in). The minimum is no longer lifted on top of the week plan's target afterwards.
- **A Fast day's own target is a requirement in the week plan** (like the minimum: over the price ceiling too), not a wish filled in free hours. When it cannot be had, the departure says so: "planen når kun ≈37 %".

### Added
- **The guard.** After every planning, with the week plan steering, each car's plan is checked against it. A disagreement is a card on Forside ("Planerne er uenige"), a line in the timeline ("VAGT: …") and a record in the support file.
- **The planning rules** in `handoff/PLANREGLER.md` and `CLAUDE.md`, each rule with the test that guards it; a test fails when a rule has lost its test.
- **Without Insight nothing changes**: what 2.5.0b81 gave a household without Insight's week plan steering is frozen in a test (one and two cars, the minimum, Fast days, unplugged, Lad nu, a full charge, low prices, the price ceiling, the car's own limit), and every setting of a real household comes through a new version untouched.

## [2.5.0b81] - 2026-11-24

### Fixed
- **Få hjælp**: "undefined" stood on Send and on the GitHub button (an icon that was not there); Send has its own icon, and the icons are drawn as lines. With sending set up, GitHub is a quiet link under the buttons ("Eller opret en offentlig sag på GitHub"), so Send is the one to tap; "?" says Send is private and GitHub public.
- **The GitHub issue** opened on the template chooser and lost what was filled in: it opens the bug report form with its fields filled (what happened with the code and the setup test's problems, the versions, the last lines of the timeline).

## [2.5.0b80] - 2026-11-23

### Added
- **Få hjælp → Send works**: EV Planner's help is set up (`HELP_ENDPOINT` is the Worker `evp-help`). A package sent is filed in the private support repo, and the answers show under "Dine henvendelser".

## [2.5.0b79] - 2026-11-23

### Added
- **Få hjælp sends by itself (phase B).** "Send" sends the package the person has seen (with its code, the screenshot made at most 1600 px, and "Fuld log med" when ticked: the whole log and a week of events, still cleaned) to EV Planner's help: a small Worker (`support-worker/`) that files it as an issue in a private GitHub repo, with the package and the screenshot as files. No GitHub token is in the app; each package has its own key, and only its hash is in the issue. "Dine henvendelser" in the same sheet shows the packages sent in the last 90 days, open or solved, with the developer's answers. Until the Worker's address is set (`HELP_ENDPOINT`), the sheet shares the package or opens a GitHub issue as before.
- **Insight-indstillinger** in the Insight popup from Forside.
- **The learned battery under Learning → Lært** too ("Batteri: Mercedes ca. 72 kWh, lært af 5 ladninger").

### Fixed
- **A car's page**: the name is on one line (smaller for a long name), and the line under it ("Sat i ved Carport · klar …") is whole and readable on a glass pill over the car.
- **Turning the 3D car went on to the next car's page**: a drag on the car only turns it.
- **A car's departures**: space between the week and the departures.
- **Forside's and Huset's wheels**: "lader i morgen 03–05" was cut to "03–…"; it takes two lines when it needs them.

## [2.5.0b78] - 2026-11-23

### Added
- **Få hjælp** in the profile menu (in place of Supportfil, which is now at the bottom of the same sheet): a line about what is wrong, a screenshot, and "Lav pakken". The package has the last 48 hours, the versions, the cars' figures, the last setup test and the log, with no names (cars, chargers, places, people), no e-mail addresses, no phone numbers and no location; entity ids are short codes. It gets a reference code (EVP-7K3Q, without 0/O/1/I).
- "Se hvad der sendes" shows the package as it is. "Del" sends it with the phone's share menu (the file and the screenshot), or downloads it; "Opret sag på GitHub" opens a new issue with the code, the line, the versions, the setup test's problems and the last lines of the timeline filled in, to read and send. Nothing is sent by itself; "?" says that an issue on GitHub is public.

## [2.5.0b77] - 2026-11-23

### Added
- **Is the car in the house meter?** EV Planner finds out by itself: when a charger starts or stops (1.5 kW or more), the house's reading a minute before is compared with the one two to four minutes after. Three steps that agree decide it. Most homes have one meter, and the car is taken off the house's use as before; when the charger has a meter of its own, nothing is taken off, so the house no longer shows 0 kW while the car charges. It changes the house's figure (Forside, Huset, the flows); the guard at the main fuse is not affected.
- **Settings → Steder: "Bilen er med i husets måler"** with Auto, Ja and Nej, for an administrator with a grid sensor. Auto shows what was learned; "?" explains.
- **A card on Forside when Auto finds the house meter does not count the car**, only to know (with "?" and Skjul). The change is in the timeline too.

## [2.5.0b76] - 2026-11-23

### Added
- **The battery's size, learned from the charges.** Each charge at home with the battery level at start and end, a rise of 20 % or more and energy counted by a meter or by power gives the battery's size (the energy into the battery over the rise); the median of the newest five is the estimate. It shows on the car's page under Lært ("Batteri ca. 72 kWh, lært af 5 opladninger").
- **A suggestion when it is off**: from three such charges and more than 8 % from the size the car is planned with, a card on Forside says "Tesla ser ud til at have 72 kWh, ikke 80 kWh" with "Brug 72 kWh" (and Fortryd) and Skjul. EV Planner never changes the size by itself; a hidden suggestion comes back only when the estimate moves on by more than 5 %. Cars that report their own battery size are left alone.

### Fixed
- A frontend test of the week's editor failed now and then: it looked for the pop-in after a redraw had taken it off.

## [2.5.0b75] - 2026-11-23

### Fixed
- **The house had the wrong colour when the app opened or woke up** (blue-grey in Sand) until another page was opened: three of the house's redraws (waking up, the light changing, Huset) had no theme tint. The tint is now part of the house itself.
- **The house in Look stood white by day in every theme**: the small houses to choose from were painted in daylight with a search that caught the big one too.
- **The cars' own photos in Look did not show** until one went back and forth: they waited to load lazily in a sheet that is built off the page.
- **The target in a departure's row could not be read on a PC**: Biler's ".x-dep span" (another card of the same name) gave it light grey text on its light pill. It keeps its own colours now, in every theme.
- **The charging cable on the wheels jumped in front of the car**: the port went from side to side as the car turned, and the cable was always drawn in front. The port is where the 3D car has it (its left side, near the rear), and the cable goes behind the car when the port faces away.

### Changed
- **The cars on the wheels have the 3D car's own lights** by night (the light strip, the red lights and their glow), and the cable and the charger's ring are green as on the 3D car: a light running to the car while it charges, a slow breath when it is full.
- **Look**: the layout is called EV Planner (it was Futuristic) and has the colours; Frisk and Hverdag are Classic's looks only. Each car has its paint (white or black) and its place in the drive here, beside its body.
- **A car's page has no Look of its own**: its round picture button opens Look in Settings, at the car. Classic keeps it on the car's page.

## [2.5.0b74] - 2026-11-23

### Changed
- **The cars on the wheels are the live 3D car**: drawn at exactly the way they face as the disc turns, so they turn smoothly, with no steps; by night in the 3D car's own night light, and warming or cooling as on the car's page. A car is drawn again only when it has turned a little, its light changed or its climate moves, and only while the wheel is on the screen. On a device where it takes too long, the cars are drawn at a lower resolution, and then as the 64 pictures again; without WebGL2 they are the pictures.

## [2.5.0b73] - 2026-11-23

### Added
- **Settings checks with a fix in one tap**: EV Planner keeps an eye on combinations it knows go wrong and shows each as a small yellow card on Forside, under the wheel: two at a time and "+n" for the rest, each with one line, a "?" and one button, and "Skjul". The car's own limit below EV Planner's target ("Sæt grænsen til 90 %"), an earliest start that leaves too little time before the ready-by time ("Start når det er billigst"), a charger that can draw more than the fuse while the guard is off ("Slå vagten til"), no price sensor (to the setup), and a battery sensor that has said nothing for a day (explained only). After a fix, "Rettet" with "Fortryd" for a few seconds. A hidden card comes back when its figures change.

### Fixed
- **The setup test's card on a phone** lay under the wheel on Forside and could not be tapped; it is under the wheel now.
## [2.5.0b72] - 2026-11-23

### Fixed
- **The cars on the wheels looked pale and doubled while the disc turned**: two of the car's pictures were blended, so each car had a second, see-through outline. A car is now always one whole picture, the nearest of 64 (it was 32), so it turns in small, quiet steps with the disc. The pictures for the wheel are about 600 KB a car, fetched only for the cars the household has.

## [2.5.0b71] - 2026-11-23

### Added
- **The new 3D car everywhere there is a car.** Every car picture is now made from the new 3D car, in the car's own paint (white or black; a black car was drawn white before): the street at the top of Forside, Biler and a car's page, Husets billede, the cars side by side on Biler, the bodies to choose from under Look, and the wheels.
- **The wheels turn all the way round again**, a turn in two minutes, as they did before 2.5.0b64: the cars on them are the 3D car from 32 sides, the two nearest blended, so they face the right way all the way round. They only swayed while the cars were one picture facing one way.
- **The car in 3D on its own page**: a card under the top with the car turned with a finger sideways (the page still scrolls up and down), zoomed with two fingers or the mouse wheel, double-tap to start over, and a slow turn of its own when nothing moves. It shows what the car does: its lights by night, warming (a reddish steam rising and the windows warming up) or cooling (a cold stream flowing over the car), and when it is plugged in the charger, the cable and the battery along the sill: light running while it charges, a green breath when it is full, quiet while it waits. The file is loaded the first time a car's page is opened; without WebGL2, or for a car shown by its own photo, the picture.

### Changed
- **A car's climate in the pictures looks as on the 3D car**: warming, a reddish steam rising off the roof; cooling, a cold stream flowing over the car from the front to the back. The warm and cold glow on the ground is gone: the climate never changes the car's shadow.

## [2.5.0b70] - 2026-11-23

### Added
- **Test opsætning** (Settings → Test opsætning, for administrators): checks in about ten seconds that EV Planner can do its job, each check ✓, ! or ✕ with one line and a "?" that explains it: the chargers answer and have been heard from, each car's battery level is a number and not old, the car's limit can be set, there are prices for today (and after 13:30 for tomorrow), the house's meter gives a number, and no charger can draw more than the fuse. **Test start/stop** (after an extra yes) starts a car that is plugged in and not charging, waits up to 30 s for it to charge, and stops it again; the plan is always sent again afterwards.
- The test runs by itself, without the start and stop, two minutes after Home Assistant starts with a new version of EV Planner (or the first time). A failed check is a repair issue and a card on Forside for administrators; the last result is in the support file and in the timeline.

### Changed
- **The support file's timeline** is in the language of EV Planner's notifications, says why there is no plan in words ("allerede ved målet", not `limit_not_above_soc`), and a removed trip is "tur fjernet".

## [2.5.0b69] - 2026-11-23

### Added
- **A timeline at the top of the support file**: the last 48 hours as one short line per event, in Home Assistant's language, so a problem can be followed in two minutes ("21:14 Tesla sat i · SoC 42 %", "21:15 Tesla plan: 00:15–02:40 → 90 % (pris 0,82) · sat i", "00:15 Tesla start", "02:40 Tesla grænse 80→100 % (tur)", "06:55 Tesla stop · 100 %"). The plan says why it was made again (plugged in, a new target, a new ready-by time), a pause says what it waits for, and the same event many times in a row is one line with "×20". Cars and chargers by their names: no entity ids and no e-mail.
- The event log now has the battery when a car is plugged in and when it is started or stopped, whose switch a start or stop was, and the car's limit before a trip raised it.

## [2.5.0b68] - 2026-11-23

### Added
- **A car's climate in the picture**: while it runs, a warm (heating) or ice-blue (cooling) glow on the ground round the car, and air rising off its roof, on Forside's street and in Huset.
- **The cars' usual day (Learning)**: each car's chart now has how often it is home (grey, behind), how often it is plugged in (its colour) and its battery on average (a line), with a key under it. Home and the battery come from Learning, when it has them.

### Fixed
- **The house's colour at dawn and dusk**: in a theme following the sun the house and the street are in the page's own day or night, not grey between them.
- **The wheel's words at dawn and dusk**: at now the wheel takes the page's own day or night (the card was a muddy brown with grey words); at another hour it is that hour's day or night, never between.
- **The "?" on the cars' day did nothing when Learning had Insight's pages**; now it opens, and the charts are not drawn again.
- **Room under the cars' day** on every Learning page.

### Changed
- **The sub-menus on a phone** (Learning's pages, a car's Nu / Regler / Historik) are a small dock like the tab bar, as tall as the quick button and in line with it at its left. The quick button stays in the same place on every page, and the quick menu no longer goes under it.

## [2.5.0b67] - 2026-11-22

### Changed
- **The profile's menu on a phone is a card inside the screen**, its corners and sides whole and its tiles smaller (it went from edge to edge, and its sides were cut).
- **When the cars are usually plugged in: the lanes go out to the card's edges.**

## [2.5.0b66] - 2026-11-22

### Fixed
- **The week's editor flashed at every tap** (+, −, Auto, Fast): it faded in again each time the page was drawn, and again when Home Assistant sent the new numbers. It fades in once, when it is opened; after that only what changed is put in, on Biler and in a car's Afgange, so it stays where it is.

## [2.5.0b65] - 2026-11-22

### Fixed
- **The battery's handle could not go below the battery** (a tester): at 99 % the handle stayed at 100 %, so a departure set to 100 % could not be set back to 80 %. The target may now go below the battery; the car then simply does not charge.
- **A departure's target above the car's own limit is reached** (a tester): Morgen at 100 % with the car's limit at 80 % stopped at 80 %. EV Planner raises the car's limit for the departure (when it is a number it can set), and puts it back when the departure is over or its target is lowered again.
- **Setting the picture: the bar lay under the quick button.** The quick button steps aside while the picture is set, and the bar sits just over the tabs.
- **"Lader 00–00"**: a charge within one hour is shown with its minutes ("lader 00.15–00.30"); longer charges keep whole hours.

## [2.5.0b64] - 2026-11-22

### Changed
- **Quick menu: its own height, the bottom fixed.** The window was as tall as its tallest panel and reached up under the phone's status bar; it now takes the open panel's height and never comes nearer the top than the status bar. Charge now and Ready by light up in the theme's colours.
- **Quick menu, Climate:** the car large, seen from above, its air streaming while the climate runs, with a glow that breathes in the colour of heating or cooling. The temperature big under it, with − and +, and a line from the temperature inside to the one it is set to.
- **The wheels take the theme's colours:** Drejeskiven's and Husets hjul's sky, disc, hand and figures follow the theme, by day and by night.
- **The cars on the wheels are the cars from Husets billede.** The disc sways a little instead of turning round, so the cars face the way their pictures do.
- **Husets hjul as Bilernes hjul:** the whole disc is in the card (it was cut at its sides); each car's battery is an arc of dots on the disc with its name, battery and what comes next in the sky over it; the house's energy (sun, battery, heat pump, grid) are small tags at the disc's foot, each opening its box when tapped. The tiles under the wheel are gone.
- **When the cars are usually plugged in:** a lane for each car through the day, drawn in as the card comes, with when the car is usually plugged in and taken out, its hours a day, its most usual hour and the hour now; a ? explains the lanes.
- **The house's design is chosen under Look only** (one row for each place when there are more); Settings → Places no longer has it.

### Fixed
- **A car's departures: the date boxes' text ran out of the boxes.** Forside's departure tiles share their class, and their large type was used in the rows; the rows have their own sizes again.

## [2.5.0b63] - 2026-11-22

### Added
- **One street in every top, the camera travelling between the pages.** The street and the house are kept from page to page; each kind of page has its camera on them: Forside the street, Huset the house and its labels, Biler the drive, a car that car, Læring, Gæst, Historik, a charger and Settings the drive. Going from one page to another the camera glides there while the top grows or shrinks; back zooms out again. Huset's labels fade in on Huset and out elsewhere. Each page's content is as before.
- **Each kind of page's picture can be set by hand** (administrators, under Look → "Juster billedet på denne side"): drag the picture, pinch, the wheel or the slider to come closer, Nulstil for the page's own, Færdig to keep it for the household. It is kept as a point in the house's picture and a closeness, so it fits a phone, a tablet and a PC alike; on Huset the labels still keep 16 px to the edge.

### Fixed
- **Huset zoomed in and then jumped out** (2.5.0b62): the camera was aimed before the labels had their places, and aimed again with a jump once they had. The labels are now measured by their places in the picture before the camera moves, and a later correction glides.

## [2.5.0b62] - 2026-11-22

### Added
- **Five themes, each with a day and a night:** Nordlys (the default), Sand, Grafit, Fjord and Skumring, chosen under Look as swatches of their day and their night. By day the cards are light and the ink dark, by night dark. The page follows the sun, or is always day or always night (Følg solen, Dag, Nat). They replace Auto, Lys, Mørk and Himmel: a choice made before becomes Nordlys in that light. The house and its street are tinted to the theme (lamps, windows and tail lights keep their glow), and the tops' sky is the theme's, never the saturated light blue.

### Changed
- **One top for every sub page:** Biler, a car, Læring, Gæst, Historik, a charger and Settings have the same top, of the same height, with the brand, the title and its line in the same places. The picture is Forside's street with the camera gone in to the cars in the drive, the road going on behind the first, glass card; a car's page goes in to that car. Forside and Huset keep the big top.
- **Biler's cars are glass cards under the top**, each a button to its page, as before.
- **Læring's picture of when the cars are plugged in is a card of its own** under the top.
- **A car's photo and its climate are round buttons by its name** in the top; the photo button opens where it is changed, as the picture did.
- **Huset: "Flyt ting" is a small round button** at the top's right.

### Fixed
- **Huset's labels could be cut off at the left:** the camera frames the house and its labels together, and every label keeps at least 16 px to the edge (it comes less close where it must).

## [2.5.0b61] - 2026-11-22

### Fixed
- **A departure changed "only this day" took the last one's place**: Wednesday set to 100 %, then Monday changed, and Wednesday was the week plan's again. Each was kept as the car's one trip, so the second replaced the first, and the week plan's departures before it were set aside. Each date now has its own change of the week plan (new per-car setting `day_once`): its time or no departure, and its target, Auto or Fast. The other days are untouched, and a date gone by is dropped.
- **The cars' week hopped at every tap** in a day's editor: the editor came in anew each time, the page glided to it while it was put back where it was, and it was dimmed while the change was sent. The editor now comes in once, when it is opened, and a change is shown at once and saved quietly.
- **The house hopped when the page was scrolled to its top** on Forside and Huset: the street drifted slower than the page as it scrolled, and its drift started over whenever the picture was brought up to date. The street lies still in the page now.

## [2.5.0b60] - 2026-11-22

### Changed
- **Forside's wheel: each car's battery is on the disc, fixed to its side.** The first car to the left, the second to the right, as an arc of ten glowing dots (ten per cent each) that stays where it is while the disc turns. A white ring marks the target; the dots the plan will fill have a rim, and while the car charges a light runs up through them. Over each arc, in the sky: the car's name, its battery and what comes next, a button to the car's page. The two cards under the wheel and the small gauges in front of the cars are gone, and so is the charger's sign that turned with the disc.
- **Settings open the same way everywhere.** Each of the profile menu's tiles (Look, Messages, Holidays, Support) and each of Settings' sections opens as a sheet from the bottom over the page it is opened on, with its title and Færdig; it closes with Færdig, a swipe down or a tap beside it. The profile's tiles no longer go to Settings first, and Look is a sheet with the house in it (it was a page of its own).
- **More opens from the bottom**, over the tabs, with only the pages not in the bar (Gæst and Historik) and Husets døgn. The settings are in the profile's menu.
- **Gæst has the house and its street in its top**, and its price clock is in a card. Gæst's, Historik's and a charger's older cards are drawn as the newer pages' cards.

### Fixed
- **The zoom from Forside to Huset is as before 2.5.0b59**: 2.5.0b59 aimed at the labels and came less close, and drew a fade into the picture that could be seen as a box while the camera moved.
- **Huset fades into the page at the bottom again** (2.5.0b59 took the fade away, and the picture ended in an edge when the page was scrolled). The fade is shorter, so the labels over the cars stay clear of it.
- **Biler's and Learning's titles could not be read by day on a dark page** (dark on dark). Their tops have the sky behind them by day, as Forside and Gæst, fading into the page at the bottom.
- **Settings was drawn anew at every tap**, and its tiles came in again one by one. Only what changed is drawn again, and the sheet stays open and in place.
- **The wheels drew the cars' colours wrong** (the signs on the ring, the charging tracks): the panel gives the colours as its look's variables, and a canvas cannot read those. They are now read as colours.
- **The drive ran out over the road** on Forside and Huset: the pavement was drawn over the drive's last 1.9 m, so the cars stood on it and the road seemed to start under them. The pavement now starts where the drive ends, and the road lies beyond it.
- **Forside's wheel still sat 20 px down in its card** with EV Planner's own look (the look's own card padding won). It now reaches the card's top and sides.

## [2.5.0b59] - 2026-11-22

### Changed
- **Biler's top: the cars are the picture's own.** Each car stands in the top with its name, its battery and a few words (charging, its next charge, out), and the whole car is a button to its page. The list of cars under the top is gone. A car that is out is drawn as an empty, dashed place with only a shadow of the car (it was a pale car in a white haze).
- **Learning's top shows what EV Planner has learned:** when each car is usually plugged in, hour by hour, in the car's colour, with how many charges it has learned from. It showed the day's prices without saying so.
- **Forside's wheel fills its card** (it was a card in the card). Each car has a small gauge on the disc in front of it with its battery and a tick at its target, and the cards under the wheel say the car's battery with a bar and its target, and what comes next: "lader 02–04 → 80 %", "klar i morgen 07.00 · 80 %", "ude".
- **The clouds sail slowly across the sky**, behind the house, and are softer. They stand still for those who ask for less motion.
- **The week plan's picker (Ugeplan, Morgen …) is under Smart, Lad nu and Pause** on a car's page.
- **Quick menu, Klar kl.:** a picker under I dag and I morgen: an own time, the week plan, or one of the departures (Morgen, Middag …).
- **Quick menu, Klima:** says "ude" when the car is out.

### Fixed
- **The quick menu jumped and seemed to load** at every tap and every update: it was built anew, its backdrop faded in again, and its three tiles had each their own height. It now stays, only what changed is drawn again, and it has one height.
- **Huset jumped and its labels popped up again** at every update: the house was drawn anew. It is now kept, and only its labels are brought up to date.
- **Huset's labels were behind the lamp posts and under the fade** at the bottom, so they could not be read. They are now over both, and the fade is drawn under them.
- **The lamp posts stood in front of the cars**, and the road could be drawn off from the drive when Huset's picture changed its size after it was drawn. The lamps keep clear of the drive as it is seen, and the street is drawn again where the house's picture has settled. Huset's camera goes to the house's labelled things, so a house that lies to one side does not cut off its cars.
- **A white haze on Biler and Learning by day** on a dark page: the white veil from the left and the white landscape. They now take the page's own colour.
- **Husets døgn stuttered:** its play and its start ran on a timer of their own in steps. They now follow the screen's frames.

## [2.5.0b58] - 2026-11-22

### Added
- **Two layouts: Futuristic and Classic.** Futuristic is the pages as they are now. Classic is the pages as they were in 2.5.0b43: Hjem with the house, Biler with I aften and the cars' week, a car's page with the price clock, the battery and the week plan, Gæst, Læring and Historik, and the tabs in the bar at the top (at the bottom on a phone). What EV Planner does is the same in both: the plans, the rules, the control, Insight and the settings. The newer parts are on Classic's pages too: the quick menu, the departures with "only this time", Auto and Fast and the climate in the week plan, and the notes from 2.5.0b57. Chosen under Look (Layout), and kept for each person, like the look. Classic has the looks it had, Frisk, Hverdag and Theme Studio, with Frisk as its default.

## [2.5.0b57] - 2026-11-22

### Changed
- **The departure picker is over the week plan** (a tester's wish): on a car's page, Afgange comes before the prices, with the picker (Week plan, Morning, Midday …) at its top. While a preset is set, a line says the week plan is off until it, and the week plan's departures before it are struck through.
- **The cars at the top of Biler** (a tester): each car is a row with its charge, and the whole row opens its page.

### Fixed
- **A car at home was shown as out when its charger did not answer** (a tester: the Zaptec's integration was down; its switch was unavailable and its mode still said "disconnected" from before). The car was taken to be at another charger and left out of the home. A charger whose own switch or current is unavailable is no longer believed when it says no car is plugged in: a car whose own location says it is at that place is at home, its charging is the home's, and it says "the charger does not answer", with a note on its page and at the top of Biler.
- **A car whose own location says home is shown at home**, also when it is plugged in at a charger at home that EV Planner does not have (it still gets no plan there, and its charging is kept apart).
- **The battery's handle with a preset** (a tester: Morning at 80 %): the handle changed the car's own target (for this tester the car's own limit), and sprang back to the preset's 80 %. While a preset or a moved departure is the next ready-by time, the handle sets that departure's target, and its name is on the handle.

## [2.5.0b56] - 2026-11-21

### Changed
- **Drejeskiven and Husets hjul are the day's clock**: the ring is 24 hours with 00 at the top, 06 to the right, 12 at the bottom and 18 to the left, a hand at now, and the next 24 hours all round it. The long labels are gone: a bolt in the car's colour where it starts charging and a flag where it leaves, each with its hour; a tap on a sign or on an hour of the ring says what it is in a small bubble (the price, who charges). Look ahead is gone, so nothing changes while you read. The charger's display is short (⚡ 10.8 kW, ⚡ at 04, Free); the moon and the sun are not drawn on the wheels.
- **Husets hjul**: a larger house (a thinner ring, the camera closer) and only a row of small tiles under it; Next and The next 36 hours are gone.
- **Huset's top is Forside's street, gone in to the house**: coming from another page the camera travels in and the house's labels (the sun, the battery, the grid, the heat pump, the chargers, the cars) pop up on it, and open with a tap as before. The card with the house is gone; an administrator opens it with Move things in the top to move things and wires.
- **The cars' week from Learning's overview** (three weeks back and a week ahead, scrolled sideways, with the week plan over it) is at the top of Learning's Charging.

### Fixed
- **The cars on the wheels faced the wrong way**: the clay body was drawn back to front, so the red lights were where the bonnet looked to be. The bonnet and the headlights are at the front now.
- **A page jumped up by itself after a while**: when new data came, the page was drawn again and was shorter for a moment while the wheel was put back in, and the browser pulled the reader up. The page now stays where it was scrolled to.

## [2.5.0b55] - 2026-11-21

### Added

- **Drejeskiven on Forside**: the cars at home on a turntable in the app's clay world, slowly turning, the next 36 hours as a ring round it: the price outermost, a track for each car that glows where it charges. One label for each period ("Tesla charges 02–05 → 80 %", "Renault leaves 07:00 · 64 %"); the charger's little display says who charges, at what power and price, or who waits. Drag across it (or use Look ahead) to see a later hour: the light, who is home, who charges. Tap a car: the camera goes in, its plan unfolds with Ready/Short for its next trip, and Charge now, Ready by and Climate open the quick menu for that car; Open the car goes to its page. It replaces the road scene.
- **Husets hjul on Huset**: the whole house on the same kind of turntable, in its design from Husets billede (all ten, walls, roofs, windows and garage doors after the app's drawings), turning so it is seen from all sides. The solar panels, the battery, the gateway, up to two chargers and the heat pump stand where the app puts them, the cars on their places in front of the garage; the energy runs between them as light (yellow from the sun, violet from the battery, the price's colour from the grid), and over the roof it says whether the house buys, sells or manages on its own. The ring has the price, the sun by the Energy dashboard's forecast and each car; the battery and the heat pump are shown as they are now, as EV Planner does not plan them. A house without some of these things simply has no track or box for them. Under it: the next things that happen and the next 36 hours in figures.
- **The sun's forecast hour by hour** is in the state (`solar.forecast_hours`) for Husets hjul.
- **Husets ur on Huset**: today as a clock, a petal an hour, as in The house's day: what the house bought, the cars' part in their colours, the typical day and the planned charging for the hours to come, the hour's price as a ring; tap an hour for its figures. For every house, with or without sun, battery or heat pump.

### Changed

- **Learning's "saved the last 30 days"** counts the charging at home against each day's mean price, as Learning's Charging page does; it showed only what waiting a night had saved, which was nothing.
- **The next day's prices** (tonight's card): each hour in its price's colour.
- **Tonight's card**: the price on one line, smaller levels, the boxes' tags as soft chips; no "0 kr." for a charge that costs nothing.
- **Forside**: the cars' card is gone (Drejeskiven and the departures show it).
- **The quick menu** reads plainly in the light look: a chosen tile is ringed in ink, an active one keeps its colour with white text.

## [2.5.0b54] - 2026-11-21

### Added

- **EV Planner's look, the night street**: the layout from the EV Planner Next preview, in the whole app. Cards lit like panels on a dark road, the lamp's amber for what happens now (charging, the chosen page, the quick button), green for cheap power; new type (Schibsted Grotesk, small labels set like a charger's display); a glass dock and glass sub-menus on a phone; the street drifts as the page scrolls; page changes slide and fade where the browser can.
- **A rail on a PC**: the pages in a menu at the left with the brand at its top and the quick button beside Mere; Forside's cards float up over the road, Huset's house twice the size of the cards beside it.
- **Himmel, a new theme** (Udseende): the page takes its colour from the sky over the house, from night through the blue and the golden hour to day; light by day, dark by night.
- **Each page its own picture in the top**: Forside and Huset the street, Biler the household's cars under the lamp, Learning and History the next day's prices as a landscape with the cheapest hours a lit valley.
- **The week plan's climate**: the day's editor always shows the climate for a car that has one, with its temperature (half a degree at a time); on a day without a departure it says to choose a time first.

### Changed

- **The cars are shown also when they are out**: tonight's card and Huset's cars card have a box for every car, one that is out marked "Ikke hjemme".
- **Huset's cars card** no longer repeats tonight's picture: the house above shows the cars by the charger.
- **Learning**: also with Insight off, Overview is not in the row.
- **Learning's own page** (Insight) takes the same colours, surfaces and type.

## [2.5.0b53] - 2026-11-21

### Fixed

- **Forside: the cars in tonight's card** open the car's page on the Cars tab (they did nothing).
- **Learning's row of pages on a phone** (with Insight on) lay behind the floating tab bar; it now sits just above it, as the other sub-menus do.

### Changed

- **Learning's Overview is hidden**: Forside shows the evening now. The page is kept, only taken out of the row; Learning opens on Driving.

## [2.5.0b52] - 2026-11-21

### Added

- **Forside, a new front page**: the street with the house, the greeting and the day's line in a big top; tonight's card lies on the top; then the next departures, the cars, the house now and Learning.
- **Mere in the tab bar**: the pages that are not in the bar, the profile's tiles, and Tilpas, to pick which four pages the bar shows.
- **The street in the tops**: the house on its street with the neighbours, lamps, passing cars, clouds in front of the houses, sky, sun or moon, and the holidays' touches (Sankthans with the witch, hearts, snow).

### Changed

- **Huset has the small top** with the street, and the house picture in its own card; its editor opens under the picture in the card.
- **One look across the app**: a deeper dark palette, rounder cards, and a glass tab bar. What the pages show and how the cards work is unchanged.
- **A swipe to the side** walks the pages in the bar, in the bar's order.
- **On a tablet and a PC** the tabs sit at the bottom of every page's top, and the cards start under them.

## [2.5.0b51] - 2026-11-20

### Fixed

- **Learning's pages on a phone** (Overview and the others): the menu lay behind the floating tab bar; it now sits just above it, with the quick button above the menu and room at the page's end.
- **The home-screen app's end**: where iOS still draws its own status bar above the page, the app was made as tall as the screen, so the end of every page lay below the screen. It is only made taller where the page really runs up under the status bar.

## [2.5.0b50] - 2026-11-20

### Added

- **Press and hold on a chart** (tonight's prices, the cars' week, a car's prices): the hour, the price and what charges or how full the cars are, in a bubble; drag along the chart to move it.
- **A car's prices show its charge windows**: a band over the hours it charges, in the car's colour, with the times.
- **Klar kl. can start the climate for the departure** (the quick menu): the one-off departure carries the climate, as a week day's departure does.

### Changed

- **The quick button is on every page**; on a car's page it opens with that car.
- **The home-screen app runs up under the status bar and the camera**, also on iOS 26, where the page was given a viewport one status bar too short.
- **The small top**: no price dots; the house runs up to the screen's top edge.
- **The cars' week**: its title stays on one line.
- **Tonight with a one-off departure** follows the car's own plan: the week plan does not know the departure and showed a charge after it.

## [2.5.0b49] - 2026-11-20

### Changed

- **Under the status bar on an iPhone**: the panel asks Home Assistant to leave the safe areas to it (`handle_safe_area`), so the top runs up under the clock as in Hverdagsro.
- **Huset's top**: the price now and the cheapest hours are pills under the greeting instead of labels behind the house, and a holiday is no longer shown there.
- **Tonight on Biler** shows only the cars that are home; with none home it says so.
- **The small top**: the page's line is two lines that do not wrap, and the house sits under the logo.

## [2.5.0b48] - 2026-11-20

### Changed

- **Every page as drawn**: Huset, Biler, a car's own page, the quick menu, Insight, the profile menu and Look follow the drawings 1:1, on a phone, a tablet and a PC.
- **The top is the header**: the logo, Home Assistant's menu and the profile sit in each page's own top, as in Middagsro and Hverdagsro; there is no separate bar over it. On a PC and a tablet the tabs are glass pills at the bottom of the top (the active one white); on a phone they float as a bar at the bottom.
- **A PC and a tablet**: the pages sit in a column of at most 1180 px with the cards side by side. The small top shows the page's name and the prices at the left and the house with the cars at the right.
- **EV Planner's own look** is the default, in Auto, light or dark (Look). Frisk, Hverdag and Theme Studio can still be chosen.
- **Biler**: a problem first, then tonight, and the cars' week with the price, each car's battery and its charges. A day opens its editor: ready by (none, standard or another time, and "make standard"), the target (Auto or Fast, with − and +), whether it is that day only or every week, and climate to the departure.
- **A car's own page**: the car big in its top; the next departure with what decides its target (Insight: Auto or Fast, with a "?" that explains it), the clock, the battery and the modes; the prices of the next days with the battery over them; the departures of the week, each with its target and climate. Rules as cards with a small picture of each, and the history with the month at the top.
- **The quick menu** is drawn as tiles: Lad nu for one car, both or all (with the level), climate now or to the departure, and **Klar kl.** today or tomorrow at an hour, with Auto or a fixed target.

### Added

- **Insight's pop-up** from the pill in Huset's top: what it has learned (how well it knows your driving, a typical and a hard day, the reserve, each car's week), what it does tonight, and what it saved; Insight is turned off and on there.
- **A departure this time only** (`vehicle_trip` kind `once` with a date and a time), from the day editor and from the quick menu.

## [2.5.0b47] - 2026-11-20

### Added

- **The quick menu**: a round button on Huset and Cars. **Lad nu** to a level of its own for one or all cars (a slider, the plan's level, 80 % or 100 %), and back to Smart. **Climate** opens the car's climate, **Ready by** its next departure. Lad nu's level is for that charge only (new per-car setting `now_target`, forgotten when the mode changes).
- **The top in Look**: Look has a row for the top on Huset that opens the house's editor.

### Changed

- **The profile menu** drops from the top as six tiles: the house's day, Look, Settings, Messages, Holidays and special days, Support. A tap beside it only closes it.
- On Huset with more than one place, the places no longer cover the price arc's cheapest hours.

## [2.5.0b46] - 2026-11-20

### Added

- **Auto or Fast on the car's page**: while Insight steers a car, its charging says so ("Insight steers"), and the target under the battery is **Auto**: Insight's level for the next departure. Moving the handle gives that departure's day its own target and makes it **Fast**: Insight then keeps to it. "Auto" next to it goes back to Insight's level (the day's own target stays as a wish).
- **The battery over the prices**: the price graph on the car's page draws the battery's level as the plan fills it, with the level it ends at.

### Changed

- The modes on a car's card keep their icons on a phone.
- A day's own target is binding while Insight steers only when it is Fast (new per-car setting `day_fixed`); targets set before stay wishes, so nothing changes for them.

## [2.5.0b45] - 2026-11-20

### Added

- **Tonight on Cars**: the Cars page opens with tonight as Learning draws it: who charges when (or which car to plug in), what the car then has, the cars by the charger filled to their level, with the holiday's decorations, and the night's price. Two chargers are drawn as two, each with its cable to its car. Each car is a block to tap for its own page. With one charger and two cars the hours with no cable swap are shown (Settings › Learning). The next day's prices are under it, the hours a car charges in its colour.
- **The cars' week**: under tonight, each car's ready-by time and target for the next seven days (the week plan), with a mark for the climate. A day opens the car's page with the week plan open at that day.

## [2.5.0b44] - 2026-11-20

### Added

- **Huset is the front page, with a big top**: as in Middagsro and Hverdagsro. The sky of now (day, dusk, night, with stars), the date and week, a greeting, one line of what happens next, a pill when Insight steers (it opens Læring) and the holiday or special day when there is one. Under it the animated house as before, with its labels and Tilpas, and over the house the price arc: the next 24 hours as beads, now on the left, the cheapest hours marked, and the hours a car charges ringed in its colour.
- **A small top on the other pages**: the same sky, the page's name, the cars' levels, the price now and the cheapest hour, the next day's prices as a row of dots, and a slice of the house with the cars and their chargers (the whole house when no car is home).
- **I dag** shows what the cars' charges cost too.

### Changed

- **The Home tab is called Huset** (House in English).
- **A tap on the tab you are on goes to the top of the page.**

## [2.5.0b43] - 2026-11-19

### Added

- **Husets døgn (a preview)**: the profile menu opens a day of a house with solar panels, a home battery, a heat pump and two cars, drawn as a flower with a petal an hour. There is a simulated day for each season (winter, spring, summer, autumn): drag round the flower or play the day, and the hour is shown as a scene with the power running in the wires, the day's money, its moments, where the power came from and went, and the day in a few words. Example data, not the household's own.

### Fixed

- **A restart does not stop a charge for a trip**: after a restart the plan the car was charging in is kept, but its ready-by time was not read again, so a trip's target gave way to the week plan's lower one and the charger was paused for a few minutes. The ready-by time is read again with the kept plan.
- **The evening status once an evening, also over a restart**: a restart within half an hour of its time sent it again to every car. The day it went out is kept on disk now.

## [2.5.0b42] - 2026-11-18

### Changed

- **The battery's handle moves the day's own target**: when the week plan gives the day of the next ready-by time its own target, the handle changes that one (it changed the usual target, and the day's target won, so the handle seemed to jump back). The target says it comes from the week plan.
- **A car limit EV Planner can only read**: the warning that the car stops at its own limit offers to set the target to that limit in one tap.
- **History's chart has values on its lines**: the scale is in round numbers (0, 20, 40, 60 kWh), each line labelled.

## [2.5.0b41] - 2026-11-18

### Fixed

- **Holiday's day home could not be picked on an iPhone**: the departure box was drawn again each time the car's temperatures came in, which closed the date picker before a day was picked. It is now drawn again only when what it shows changes.
- **Holiday waits for its day home, and says so**: picking Holiday set nothing until a day home was picked, while the ready-by chip still showed the departure before it. The date picker now opens at once, and until a day is picked the chip says "Pick the day home" (a tap opens the picker).
- Setting or clearing a one-off departure made the car's plan again at once, but the week plan in Learning only at the next hour: for up to an hour Learning and the car page could disagree. The week plan is now made again at once too.

## [2.5.0b40] - 2026-11-18

### Changed

- **The cars' week names a night by the day it ends**: the charge on Saturday 04–06 is under Saturday, as the text and the timeline have it (it was under Friday, the evening the night starts). "Now" is tonight.

### Fixed

- A car the week plan held where it was (nothing to charge in its stay) got a target a few hundredths above its level, and a planned quarter of an hour of charging that would never happen: the car page showed a charge tonight while Learning said none, and the car showed "Charged" with a plan. The week plan now holds the level rounded down, and no charge is planned for a car that is within 0.15 % of its target (as it already counted as full).

## [2.5.0b39] - 2026-11-18

### Changed

- **Pictures are changed under Look**: a car's or charger's picture has nothing on it any more. A car's picture is changed in its Rules › Look, and a charger's in Settings › Look (new or another picture, the background cut away or back, removed). Tapping a picture opens the place it is changed.

### Fixed

- The house showed a car at home, and charging, while it was on the road or charging elsewhere when its location was not known. A car is drawn only when it is known to be there; without a location, when it is plugged in at a charger there that says a car is.

## [2.5.0b38] - 2026-11-18

### Fixed

- The fix in 2.5.0b37 for the first minute after a restart was not enough: a car whose state came in while the week plan was still being read could be started on its plain target for a few seconds. Nothing is now sent to a car or charger before the calendars and the week plan are read.

## [2.5.0b37] - 2026-11-18

### Added

- **The cars' week shows the battery's scale**: quiet lines at 0, 50 and 100 % under the cars' levels, with their labels kept at the left edge while the timeline scrolls.

### Fixed

- After a restart or a reload, a car steered by the week plan could be started on its plain target for a minute before the week plan was read again (and charge at an expensive hour). The week plan is now made before the first command, with the cars' hours at home read first.
- A car whose charge level arrived a minute after it stopped (as a Tesla's does) was told "Charged to …" twice. The late rise is counted in the charge, and the message is sent once.

## [2.5.0b36] - 2026-11-17

### Added

- **Learning has a Prices tab**: Power is split into Prices (what power will cost) and Charging (what was charged, as before). Prices shows the price now against what it usually is at that hour, the cheapest three hours of the coming day and whether tomorrow's prices are out; the next 48 hours as bars (known prices solid, the forecast light with the range it lands in 8 times of 10, and the hours the week plan charges in under them); and the week in prices, a row a day from 06 to 06 with the week plan's charges under the hours. The forecast's outlook, its accuracy and the price's rhythm follow. The day's prices on the Overview open the tab.

### Fixed

- A tap on the price's rhythm changed the view of the chart above it and lost its tip.
- A chart's tip is kept inside its card: under the finger when there is no room above it, and no longer cut off by a chart that scrolls sideways (every trip in 90 days, use per day). A finger's tip stays until it taps elsewhere or the page scrolls.
- Dragging the price line in the forecast scrolled the page as well: a finger now takes the line by its handle, which never scrolls the page; the rest of the chart scrolls as before.
- The house on the Home tab could open white in a dark app, until another tab was opened: it now follows the sun as soon as Home Assistant reports it (and dark mode until then), and takes the light of now at once when the app comes back from the background.

## [2.5.0b35] - 2026-11-17

### Changed

- **One week plan for every charger, hour by hour.** EV Planner now plans the coming seven days for each charger in one place: the cheapest hours each car is home, night or day, so that it always has enough for a hard day with the reserve at every departure. Two cars at one charger never get the same hour. Home, the car cards, the charger, Learning's overview, the cars' week, the graph and "Have enough for" all show this one plan, so they can no longer disagree ("can wait 4 nights" beside a week with no charge is gone; it now says when the car charges, e.g. "Fri 11–14").
- **Learned per weekday and hour.** When each car is home is learned for each weekday and hour (from its trips, and until there are enough of them from Home Assistant's own history of its tracker), so a car home on Mondays charges in Monday's cheap hours. Prices past the forecast follow the years' prices for that weekday and hour.
- **The charger follows the week plan** ("Let the week plan steer", on by default): each car's stay at home gets the plan's target and a time to be done by. The planner that picks the hours, the charger control and load balancing are unchanged.
- **How careful** sets both the reserve at each departure and how sure the plan must be that a car is home before it counts on an hour. Its last step, "Fill up", fills every car at every stay as before.
- **"Have enough for"** is the week plan played by EV Planner over the household's own 90 days at each step (charges a week, days a battery ran short, the mornings), worked out once a day.
- The evening message names the car the week plan charges the most in the coming hours.

### Added

- **How much a charge** (per car): "Always cheapest" (what is needed, and more in the week's cheapest hours) or "Fill up" (to the target every time it is home).
- **Full charge** (per car): to a level every so many days, e.g. 100 % once a week as Tesla advises, in the week's cheapest stay just before a departure.
- **Low price to its own level**: "Charge at a low price" now charges to a level of its own (0 % is the target, as before).

- **The week plan keeps the household's own limits**: at a shared charger the cable is not moved in the window (the night, 21–07, unless set otherwise), so a night is one car's and the car plugged in keeps it; a car's price ceiling (never for what it must have at the least), its earliest start, and its own ready-by times, which count as departures known for sure.
- While the week plan steers a car, "Top up before departure" and "lower the ceiling / follow the end price" rest (they are hidden; with the week plan off they work as before), and the plug-in reminder goes out only when the plan charges the car before it next leaves. The evening status says "should be plugged in tonight" only then too; otherwise it says when the next charge is (or that none is needed this week).

### Removed

- "How hard a day" (80/90/95 %), long since replaced by the steps of how careful.
- The rules from 2.5.0b34 that hid a car's plan when Insight gave the charger to another car: the week plan never gives two cars the same hour.

## [2.5.0b34] - 2026-11-17

### Fixed

- **Only a car that will charge counts as charging tonight.** A car turned off or paused keeps a plan for when it is on again, and a car not plugged in has one for when it is; neither was a charge tonight. The cars' week, the graph, "Have enough for", Home's Tonight and the car cards now show only the car EV Planner will charge (plugged in and on), so with one charger they no longer show two cars charging at once. A car not plugged in is left out of Home's Tonight when Insight gives its charger to another car.

## [2.5.0b33] - 2026-11-17

### Changed

- **The cars' week and "Have enough for" follow one rule.** The circles under "Have enough for" are the coming seven nights from tonight, worked out as the cars' week is; at the household's own step they are the same nights, and moving the slider shows what this week would be at that step. The numbers (nights a week, days under 5 %, the morning) are still from the household's own 90 days.
- **Christmas lights on the house** are coloured (red, gold, green, warm white and blue, as the garland in Learning), bigger and closer, so they are seen by day too.

### Fixed

- **Tonight in the cars' week is the plan as it is**: every car EV Planner's own plan charges tonight has its bolt, so the table, the graph and Home agree (before, only Insight's choice had one).
- Insight's tabs (Overview, Driving, Power, Learned) sit above the tab bar again on a phone: the bar is measured with the room for the home indicator, which can come after it is drawn.

## [2.5.0b32] - 2026-11-17

### Added

- **An afternoon departure** at 15:00 (a tester's wish): home by the afternoon and out again. New households have Morning 06:00, Midday 12:00, Afternoon 15:00 and Evening 18:00; a household's own list gets the afternoon once, after midday, and keeps its own times.

### Changed

- **"How careful" has eleven steps**, about half a night a week apart, from Bold to Every night; Settings → Insight has the same slider. A step chosen before keeps its place (old step n is step 2n).
- **Departures look like the messages and the holidays**: a card per departure with its time and what it does; "Adjust" opens it. The long text is behind a "?".
- **At Christmas the house's trees are spruces**, green by day too, with lights, baubles and a star.
- The profile menu is 90 % solid, with a light blur behind it.

### Fixed

- **A price forecast that is only the tariffs is left out.** Energi Data Service gives one when its Carnot forecast is missing: the tariffs' few steps, far under every published price. The coming days, the probability and the plans no longer wait for nights that only look cheap.
- The night's price bars by "a cheap night" stand still (they flew up with the Midsummer bonfire's sparks).

## [2.5.0b31] - 2026-11-17

### Added

- **The message centre** (Settings → Messages): a card per message and a phone beside them with one example of each message that is on, in the order they come. Each card: on and off, which cars, which phones, icon and colour on the phone, and whether it goes through the quiet hours or is held back. After the quiet hours what was held back comes as one message ("While you slept"), or nothing.
- **Evening status at 22:00** for every car, also when it is plugged in: the battery, whether it is plugged in, when it charges and about what it costs. Time, days and which cars (all, plugged in, not plugged in) can be chosen; live with a bar for the battery.
- **Holidays and special days**: Hverdagsro's eleven days with days before and after, the dates of the anniversaries and the household's birthdays. The house and Learning are decorated; the weather stays the weather (no holiday snow).
- **Three looks**, chosen per person in the profile menu: Frisk (as before), Hverdag, and Theme Studio when it is installed.
- **Hide the map** per car (Devices & services → EV Planner → the car → Privacy). The trips and places are still logged, but the map and the trips are not sent to the panel.
- The support file counts each car's trips, places and position reports of the last 10 days, and how many of them have a position. No positions are in it.

### Changed

- **Tabs: Home, Cars, Guest, Learning, History.** Settings, messages, the look, the holidays and the support file are in the profile menu; History is a tab of its own.
- **"How careful" fits the household**: each step about one night more a week, from the household's own days; "Every night" is the last step.
- Trips are counted between parked positions, also for cars that only report where they are when they stand still.
- "Cannot reach the target" is its own message, not part of the morning receipt.

### Fixed

- A car found at a charger was asked again and again (104 times in an hour and a half). It is asked at most three times per plug-in.
- No "Paused at …" message when you paused the car yourself.
- "kr.." at the end of a message.
- The house's window light and its glow stay on their own wall, the cables are hidden behind roofs, and trees in front of the house are drawn in front of it.

## [2.5.0b30] - 2026-11-16

### Changed

- **History is a tab in Learning.** With Insight on, Overview, Driving, Power, Learned and History are one row; from History the others lead back to Insight.
- **On a phone, the sub-menus sit just above the tab bar**, where a thumb reaches them: a car's Now/Rules/History, and Learning's tabs.
- **Charging elsewhere is kept, apart.** A charge away from the household's chargers (out, at a fast charger, or at a charger at home EV Planner does not have, such as a Clever box) is kept for what is learned, shown as a grey line "Charged elsewhere · 60 % → 80 %", without kWh or price, and not counted in the month, its price or the car's habits at home. Charges kept while away before are moved out of the month's figures once.
- **The evening's advice says why**: "Plug in the Tesla tonight: it has 69 %, and a busy day can take 38 kWh."
- The plug-in message has a dash between the departure and its time: "Morning – tomorrow 06:00 · 80 %".
- A charge over midnight shows both days ("8–9 Nov").

### Fixed

- After a pause the charger stayed at the current the guard had left it at, and charge now started at it. A car's cloud says it charges for a minute or two after the charger has stopped; whether a car charges is now judged by its charger's own meter when there is one. The charger goes back to its full current, and the next start sets what there is room for.
- Switches in Settings did not show what they were set to until something else was drawn, so a second tap turned them off again (a tester could not turn on "Log and learning"). They are drawn at once; only typing in a field holds the page.

## [2.5.0b29] - 2026-11-16

### Changed

- **A start goes by the house now.** A car (or a guest) is started when the meter shows 6 A free now: the limit, less what the house draws now, less the margin. It no longer waits for the house to have been quiet for the place's wait; that is for the raises only. If the house then needs more, the guard turns the charger down (at once over 20 % above the limit, after 30 seconds below).
- **A car that waits for room starts as soon as the meter shows it**: each reading is looked at, not only the next time EV Planner works the plan out again. The same for a car the guard stopped, once its five minutes are over.
- **The guest waits for room too.** After the guard has held it back, or when it is to start with the oven on, the guest is started when the meter shows 6 A free, not into an overload.
- **The place waits 15 minutes after a peak before the cars get more** (it was 10): a dishwasher pauses up to 14 minutes between its heats, a dryer about 5. 10, 15, 20 or 30 minutes can be chosen; 5 is no longer offered (a place set to 5 waits 10). The wait is for the raises only: a start goes by the house now.
- **The margin under the fuse is a setting of the place**, from 0 to 3 A (Devices & services → EV Planner → the place → Shared supply). 1 A unless set (it was 2 A). At 0 A the supply runs right up to the fuse; the setting and the panel warn of it.

### Fixed

- Charge now did not start after a pause. The charger's own meter fell at once, the supply's showed the car's current for half a minute more, and the house was taken to draw 17 A, a peak kept for ten minutes. A charger that has just gone down is no longer kept among the house's peaks until the supply's meter has reported since.
- A car waiting for room on the supply said "Waiting for prices". It says "Waiting for room · 3.7 A free".
- The map of the trips had no map under the roads in a browser (it had in the app): the tiles' address was made with `{z}/{x}/{y}` written as `%7Bz%7D/…`, so no tile was ever asked for by its number (403). Also, the map's token is asked for again when a tile is turned away, and the cars' positions again a minute after a failed fetch.

## [2.5.0b28] - 2026-11-16

### Changed

- **The current on a shared supply is steered by the meter and the charger only, one way for every charger.** Whatever started the car (the plan, charge now, its app, a guest, a car EV Planner does not know), the charger gets the room there is: the limit, less what the house draws without the chargers (the meter less what each charger's own meter measures, or what it is set to), less 2 A. The plan only starts and stops the cars. One memory per charger replaces the five there were, and one formula the four ways of setting the current.
- **Down at once, up seldom, straight to its share.** Over the limit, a charger goes down at once (a small overload after 30 seconds) to its share, worked out from what is measured, not from what the charger was thought to be at. Up again only when the house has left the room all the place's wait after a peak (10 minutes, or as set), and not more often than the charger allows (a Zaptec every 15 minutes, Zaptec's own guidance); a car that would not be ready in time otherwise waits only the charger's own time. Up straight to its share, not 3 A at a time, and never to a "before" value.
- **The room is shared evenly** between the chargers that charge; a car set to come first gets it before the others. A charger there is not 6 A for is stopped (the heat pump is held back first, when allowed).
- **The current is set before a start.** A car is started at its share of the room, and the chargers that charge already go down to theirs first. With no room for 6 A, the car waits ("waiting for room on the supply").
- **A charger nothing charges at goes to its full current** (once), when a car is done, or unplugged: a car plugged in while Home Assistant is away charges at all the charger gives. One the guard has stopped for a while is left until it starts again.
- **Zaptec: the installation's "Available current" is turned**, as Zaptec asks, when the charger is the only one of its installation; the charger's own "Charger max current" is set back to full once.
- **A charger's cloud that shows its old current for a while** (a Zaptec's for up to a minute) is not believed: what EV Planner set counts until the charger says the same. A current set in the charger's app is taken as it is, and goes up again only after the charger's wait.
- **The plan works out when the car is done at the current it gets**, while the guard holds it below its full current.

### Added

- **A message when a car is plugged in**: which charger, when it is to be ready and how it charges, e.g. "Bil 1 · Garagelader – Week plan tomorrow 07:00 · 80 %. Charges tonight 01:00-03:30, about 12,40 kr." Once a plug-in, when the car and the charger have found each other and the plan is made. On by default, per car under its messages.

### Fixed

- After the oven, the charger stayed at 14 A until the charge was stopped (it went back to a stale "before" value); it was cut to 7 A where 11 A would do (worked out from 11 A while the charger was at 16 A); and it was left at 6 A after the stop (the car's own current, in the seconds before it said it charges, was taken for the house's).

## [2.5.0b27] - 2026-11-16

### Fixed

- **Learning, the log:** a day's square can be tapped: the day opens under the card with each car's trips and charges, the temperature and the night's price. The tip that shows on a held square no longer appears at the top of the page under the tabs.
- **Driving, the map:** kilometres counted while the car stood at home (an odometer that catches up when the car wakes, or the car moved in the drive) were taken for a trip to a place a short way off, such as "≈ 1.7 km", which then had no spot on the map. Where Home Assistant's positions show the car never left home, it is no longer a place. A place in the Top 10 that has no spot on the map says so.
- **The shadow ledger** says when its first evening counts: once the day after has gone.

## [2.5.0b26] - 2026-11-16

### Fixed

- **A Tesla's battery from its VIN.** NHTSA does not decode Teslas built in Shanghai or Berlin, and the dataset cannot tell a Model 3 "standard range" with LG cells (51 kWh) from one with Tesla's 60 kWh LFP pack: DN96146 was looked up as 51 kWh. Tesla's VIN says it: an F or Q in place 7 is LFP, which is 60 kWh in a Model 3 or Y from 2021 on (55 kWh before). The VIN also tells one motor from two, so the dataset's Long Range and Performance variants are not offered for a car with one motor, and the other way round.

## [2.5.0b25] - 2026-11-16

### Changed

- **Insight looks at the whole day's prices, at the hours each car is usually home.** It learns from each car's trips (the last eight weeks) at which hours of each weekday the car is usually at home. Tonight's price, and each coming day's (morning to morning), is then the cheapest three hours at those hours, by day as well as by night: a car that is home at a cheap noon can wait for it, a car that is at work then cannot. Waiting needs a cheaper time to come for every car that is not full. A car whose hours at home are not known yet (fewer than eight trips from home or two weeks) goes by the night's prices as before.
- **The cars' week** charges a car to its target on the days that are cheap at the hours that car is home.
- "A cheaper night" is now "a cheaper time".

## [2.5.0b24] - 2026-11-15

### Fixed

- **"Insight is still learning your rhythm" after a restart.** Tonight's choice is kept from the evening and not changed in the night window, but a restart in the window forgot it until 07:00: the page said it was still learning, and "Wait, or charge" said 0 %. It is read back from the evening. A new choice of how careful is looked at again at once, also in the window.
- **A car's own charge limit with EV Planner's own steps.** A limit set in the car or its app before EV Planner started (or that the car never took from EV Planner) was not followed: a tester's car stood at 80 % in the car and 90 % in EV Planner. The car's limit is now compared with what EV Planner set, and followed when they differ, except just after EV Planner sent a new one.
- **The guard gave a charger its current back only through the plan.** A car on *Charge now* (or charging outside its plan) has nothing in the plan to be raised by: a tester's charger stayed at 12 A after a peak. The guard now keeps, for each charger it turns down, what it was at, and gives it back when the house has left room for it for three minutes, whoever charges there (at most every ten minutes for one charger, and not just after the meter was gone, so a house that comes and goes does not make it go up and down). A car whose shared plan has amps for it now gets them from the plan.
- **"Plugged in at Garagelader" for a car at another charger, before it was known.** While the car says it is plugged in and its charger says no car is, the charger is not named. The time it has been so is kept over a restart, so a restart does not start the five minutes again.

### Changed

- **The cars' week and the timeline** expect each car's use by weekday (what that weekday has taken), not one day's average for all. A car that is expected to charge is charged as far as the day and the way take (a hard day tomorrow with the reserve, and a typical day after), and all the way to its target on a cheap day; the timeline's expected battery rises with the charging planned tonight and expected on the days after.
- **A day's price** is the cheapest three hours from noon to noon the next day, at the hours a car is usually home (charging by day counts too), with the hour it is cheapest; the colours compare the week's days with each other and are stronger.
- **"The log goes, what is learned stays"** shows the log as it is: a square for each of the 90 days (darker: driven farther; hold a finger on one to read it), the day that goes tonight, and what is learned from them: each car's week rhythm, use and cold, the forecast's error and the prices kept.
- **The guest's battery.** The register's model year is often missing; the year of first registration is used. A battery that the car's VIN gives (NHTSA) comes before the dataset's guess, and a motor power given as the variant ("208 KW") no longer spoils the match. When the data cannot tell the batteries apart, the possible ones are shown to choose from, and the battery chosen for a number plate is kept for the next time that car is looked up.

## [2.5.0b23] - 2026-11-15

### Added

- **How careful, in one slider (Learning → Learned).** From »Bold« to »Every night«, with what each choice would have done on the household's own 90 days: how many nights a week the charger is used, which car, how often a battery would have gone under 5 %, and the battery in the morning. A »?« opens the whole explanation and the 90 nights week by week. The same six choices are under Settings → Insight, in place of »Always have enough for«. Before, a car got the charger nearly every night whatever the level was set to, and every day after tomorrow was counted as a hard day; now a car charges the night it must, or when the cars would otherwise meet at the charger, and the days in between count as typical days. »Every night« keeps the old way. With »Let the plan wait for a cheaper night« on, a night no car needs the charger holds them at their floor.
- **The cars by their sides in the evening's picture**, drawn from the body and colour chosen for each car and standing left and right as at home. The battery fills the body from left to right; the dashed line is what a hard day takes.
- **The cable shows what to do.** It sits in the car that is plugged in (with the power running in it while it charges); when the car that should have the charger is not plugged in, the plug goes out to it and back, the cable stretching and swinging loose, and its port pulses. The steps under the picture are gone: one line says what to do, and warns when both cars need the night.

### Changed

- **The cars' week** is smaller and calmer: short day names, »now« as a small pill, each car a small battery filled to the expected level (with a bolt and an edge the night it charges), and the night's price as a bar in muted green, yellow or red for a cheap, ordinary or dear night; the cheapest has a ring. The chosen evening's figures (each car and the night's price) stand on one line.
- **The three answers** stand on one line as rings that fill as they come in, and their sheets open between the top bar and the tab bar, scrolling inside, so nothing hides under the tabs.
- **The map:** a place that is tapped (on the map or in the list) brings the map to its road, drawn white on top of the others; on a phone one finger scrolls the page and two move and zoom the map. The trip's box folds away, and has a Top 10 of the places driven to most.
- **Charts are read with a held finger.** Rest a finger on a chart for a moment and slide: the page stays put and whatever is under the finger (or the nearest dot) shows at once, without marking text. The week's clock, every trip, km a week, use per day, the price's rhythm, every charge, said and done, and the coming days' prices.

### Fixed

- **The target slider did not follow a limit changed in the car.** With EV Planner's own steps (1, 5 or 10 %), a charge limit set in the car or its app stayed at EV Planner's old target (90 % in the panel, 80 % in the car). A change made in the car is now the new target; EV Planner's own setting, and the car's late report of the old value just after it, are not taken for one.
- **"Plugged in at Garagelader" for a car at another charger.** A car whose own cable sensor says plugged in, while its charger has said for five minutes that no car is, is at a charger EV Planner does not know (a public one, or one not added). It now says "Plugged in at another charger", gets no plan, and is not paused or counted there. It stays there until its cable comes out, so a car plugged in at its charger meanwhile is known to be the other car: a tester's car at the garage charger was shown as the household's other car (plugged in at a Clever charger), and the charger charged it though it was set to pause.
- **A charger that starts by itself when a car is plugged in** is now told again what the plan says (a pause sent while no car was there is not taken as done).
- **The guard did not turn down a charger charging a car it did not know.** The supply is what counts: every charger at the place that draws power while none of the household's charging cars is at it (a car taken for another, a car EV Planner does not know, a renter's) is now turned down like a guest's charger when the house goes over the limit, and given its current back when the peak is over. Each charger turned down is given back its own.

## [2.5.0b22] - 2026-11-15

### Fixed

- **"Not quite ready" of a car that was ready.** A target raised and then lowered again in the evening (to where the car already was, so nothing was left to charge) left the first promise standing: the morning said "80 % of 90 % (planned 90 %)" and the car was taught to finish an hour earlier from then on. The promise now follows the target down. Found in a tester's support file.

## [2.5.0b21] - 2026-11-15

### Fixed

- **The map under Driving showed "API KEY REQUIRED"** over every tile: CARTO's tiles, which Home Assistant's own map used until this autumn, now ask for a key. The map is now OpenStreetMap fetched through Home Assistant's own map tiles, as its own map is, toned down to a light style (dark in the dark theme). Where Home Assistant has no such tiles (before 2026.9) the roads and places are drawn without a map under them.

## [2.5.0b20] - 2026-11-15

### Added

- **A real map under Driving**, in a light style (dark in the dark theme). It shows home, the places the car goes to, each with how many times it was driven to in 90 days, and the chosen trip's road. It is dragged to move and zoomed with + and − or two fingers. The places are found from the car's position on the days Home Assistant still has it (about 10), and a place that lies in one of your zones has the zone's name; older trips of the same length are counted to the same place.
- **A tap on a place on the map chooses it**, with its name ready to be written. A name is kept with the place's position, so the place stays on the map when Home Assistant no longer has the positions. Trips that cannot be placed are listed under the map and can be named there.
- **A known trip through the 90 days**: under the map, every time the chosen route was driven, out and home: how often, kWh a trip and per 100 km on average, the lowest and the highest, the usual departure, what a trip costs in power, km and kWh in all, and each trip's use as a dot coloured by the temperature. A tap on a dot chooses that trip.
- **The home button shows by itself** where Home Assistant's own menu is hidden for the user (the sidebar set to always hidden, or a kiosk), not only with `?home`.

### Fixed

- **"Target steps" did not move when another step was chosen** (a car's rules → Battery): the choice was stored, but the row was not drawn again until the sheet was closed and opened. Reported by a tester.

## [2.5.0b19] - 2026-11-15

### Added

- **The cars' week**, over the timeline in Learning's overview: the coming seven evenings in one small table, with each battery's expected level and a bolt on the car expected to get the charger that night, and the night's price under each day (the cheapest marked). A tap on an evening shows it.
- **A trip made often can be given a name** (Driving → the map → "Name this trip"). Every trip of that length then has the name, on the map and in the lists. The names are kept with the household's settings.

### Changed

- **Fewer buttons on the timeline.** Both cars are drawn together, each in its own colour, so there is no car to choose; the zoom is a + and a − on the chart, with "now" to come back; the row of jumps is gone.
- **The top of the overview** shows the evening as a badge and the night's price beside the last nights', saying whether it is a cheap, an ordinary or a dear night.
- **Driving opens with 90 days at a glance** in one small card (how far, week by week, and what a kilometre takes, from the lowest to the highest), then the map, then the use per day.
- "A hard day" can be set anywhere from 50 to 95 % of the days.

### Fixed

- **The coming days' price showed only today and tomorrow**, without the forecast, so there was no uncertainty, no "Ways it may go" and no probability. The panel's own prices stop at tomorrow; Learning now gets every price the sensor has, its forecast included.

## [2.5.0b18] - 2026-11-15

### Fixed

- **Learning: a car whose energy meter misses its charging** (seen on a Mercedes, where the meter rose 1 kWh in three days) now has its charging read from the battery rising while the car stands still, so its charges, their price and its share of the power are shown.
- **Learning: a long trip with a fast charge on the way** counts what was charged on the way as used, so its kWh per 100 km is no longer far too low.

## [2.5.0b17] - 2026-11-15

### Added

- **Tonight in a picture**, at the top of Learning's overview: one line saying what to do ("Plug in the Mercedes this evening"), the cars drawn filled to their level with the hard day's floor as a mark, the cable going to the car that gets the charger, the night's prices with the hours the plan charges in, and up to three steps.

### Changed

- **Learning is drawn as it was designed.** The page is the design itself, with your own figures: the same cards, colours, charts and movement in *Overview*, *Driving*, *Power* and *Learned*. Under *Power*, "Ways it may go" is again 500 possible weeks flowing out from now, green under the price you set with the red line, amber above and red far above.
- **Trips and charging from before the log** are read from Home Assistant's own hourly statistics (odometer, battery, energy and temperature, 90 days): each stretch the odometer moved is a trip, to the hour, and each stretch the energy meter rose is a charge. Places are only known for trips logged while Insight has been on; the older ones are gathered on the map by how far they went.
- With Insight on, the history (the list, the export, deleting, the guest's bill) and the page of what is learned about the charging open from *Power* and *Learned*, with a way back. With Insight off they are the tab, as before.
- The learning centre is a file of its own, fetched the first time the tab is opened with Insight on. It stays in place while EV Planner sends new figures, so a chart being read or a timeline being dragged is not drawn over.

## [2.5.0b16] - 2026-11-15

### Changed

- **Learning has four parts**: *Overview*, *Driving*, *Power* (charging and prices together) and *Learned* (what is learned and how it has held).
- **The overview is a timeline**: what happened to the left (price, battery, driving, charging), now in the middle, and what is expected to the right (the price forecast with its uncertainty, the battery on a typical and on a hard day, tonight's charge). It is dragged sideways, zooms between day, week and month, and jumps to tonight, the next cheap night, the cheapest night, the longest trip and the last charge. A tap on a day shows that day. Three answers stand under it: tonight's car, what it has cost, and how well EV Planner knows the household.
- **The coming days' price three ways** (under Power): the forecast with bands for 5 and 8 of 10 outcomes; 22 ways the prices may go, drawn one after the other, green where they end cheaper than tonight and red where dearer; and how likely each coming night is to be cheaper.

## [2.5.0b15] - 2026-11-15

### Changed

- **History is now Learning**: one tab with everything EV Planner knows about the cars, in one row of six parts. *Overview* (tonight's car and the last 30 days), *Charging* (the history as before: each charge, the export, deleting, the guest's bill; and what each car charged each day), *Cars*, *Prices*, *Learned* (the charging speed and curve as before, with the week's rhythm, the cold and the forecast's error) and *Ahead*. With Insight off, Charging and Learned are as they were, and the other four are dimmed.
- **Fewer words on the page.** A card's explanation is behind its "?".

## [2.5.0b14] - 2026-11-15

### Added

- **Insight has its own page** (History → Insight, when Insight is on), in six parts. *Together*: tonight's choice of car, the last 30 days of driving for each car against the night's price. *Cars*: when each car leaves home through the week, 90 days of driving, the week as it is learned, and the latest trips with their places, km, kWh and temperature. *Prices*: the night's price and the day's mean for 90 days, the night's price by weekday, and the forecast's error for each day ahead. *Charging*: what each car charged each day, and about what it cost. *Learning*: how far each thing learned has come, and what the cold costs. *Ahead*: how likely a cheaper night is, and the ledger of what was expected against what happened.

## [2.5.0b13] - 2026-11-15

### Added

- **A way back to Home Assistant's front page.** Opened from a shortcut with `?home` at the end (`/ev-planner?home`), the panel shows a home button in its top bar: for a tablet on the wall, where Home Assistant's own menu is hidden.

### Fixed

- **A tall sheet went up under the top bar** on a phone, so its title and its Done button could not be reached. A sheet now stops under the bar.
- **"Other cars charge at once"** is called **Open charger**, with a short explanation: cars that are not yours charge right away, with no questions asked.

## [2.5.0b12] - 2026-11-15

### Fixed

- **Insight's fetch of older prices was still turned away.** Energi Data Service says how long to wait, and Insight now waits that long. What is fetched is kept as it comes, so a fetch that is stopped goes on from where it was instead of starting over.

## [2.5.0b11] - 2026-11-15

### Fixed

- **Insight's first fetch of older prices was turned away** by Energi Data Service for asking too fast. It asks for one period at a time now, with a pause between, waits longer when it is told to, and tries again an hour later if it still fails.
- **Tonight's expectation was made before the cars' older days were read**, and said "still learning" for the first hour. It is made again as soon as they are in.

## [2.5.0b10] - 2026-11-15

Insight: EV Planner writes down what the cars do, learns their rhythm, and says each evening which car should have the charger. All of it is off until it is turned on, and the plan only follows it when that is turned on too.

### Added

- **Insight** (Settings → Insight, and switches on the household's device). With it on, EV Planner keeps a log: each trip with its times, places (the names of zones, never coordinates), distance and charge levels for 90 days; one line for each car and day (km, kWh used and charged, temperature, first departure) for two years; the price of each hour for two years; and the price forecast as it looked each day for half a year.
- **The first time, it reads what is already there.** The cars' odometer, battery, charged energy and outside temperature are found on the device the battery sensor belongs to (by what kind of sensor they are, not by their names), and their history is read from Home Assistant's long-term statistics. Two years of spot prices are fetched from Energi Data Service when the price sensor says which price area it is in, and recalculated to the household's price with the sensor's tariffs.
- **What it learns**: what each weekday takes of each car (a typical day and a hard day), what a km costs and how much more in the cold, and how far off the price forecast is for each day ahead.
- **Which car gets the charger tonight.** For cars that share a charger, Insight works out how many nights each can do without it and still have enough for a hard day. The one that reaches its floor first gets the charger; a trip in the calendar comes before the pattern; and when both can wait and a cheaper night is likely, no car needs it. A message says so each evening (off until turned on), only when the right car is not already plugged in, and warns when both need the same night.
- **Do not swap cars at night**: between two times of the household's choosing, the evening's choice stands.
- **Let the plan wait for a cheaper night** (off until turned on): a night Insight waits, the cars charge no further than what a hard day takes. A trip or a calendar's target is never held back, and the car's lowest level is never gone under. The expectation never lowers a car under a hard day: simulated on a household's real driving, charging only what tomorrow looked like left a car short some thirty mornings a year.
- **A ledger**: each evening's expectation is kept and scored against what the cars did. When it has held for three weeks, the household is told once, with what waiting could have saved.

## [2.5.0b9] - 2026-11-14

After a review of the whole of EV Planner. Nothing new to learn: what was wrong, and what could go wrong.

### Changed

- **A shared supply follows each car's own rules.** With a supply set up, the cars are planned together, and that plan took every hour before the ready-by time: a car's price ceiling, its earliest start and "published prices only" did not count. They do now, as far as the car's target allows: the hours its rules allow are used first, and only what is still missing comes in the others. The target comes first. A departure that charges at the cheapest prices only (Weekend, Holiday) still never goes over them.
- **The guard also turns a guest down.** When the house goes over its supply and the household's own cars are at their least (or none of them charges), the guest's charger is turned down, when its current can be set, and else paused for five minutes, when it has a switch. It gets back what was taken when the peak is over.
- **Every time in the panel is Home Assistant's**, also when the panel is opened from another time zone (on a trip): the times of the plans then fit the ready-by times.
- **A car a tenth of a percent from its target is full** (99.9 of 100 %): it is not started for a few minutes more.

### Fixed

- **A rule changed just before leaving the car's page was lost**: a change is stored after a moment, and going back, to another car or another tab within that moment threw it away. It is stored at once now.
- **The guest's preview** showed the old plan after the departure, the price ceiling or the target's step was changed.
- **The app on the home screen** had no photo upload, no support export, no calendars to choose, no climate to choose and no way to place the house, and its house stood in daylight at night. Pulling a sheet down to close it there no longer refreshes the page as well.
- **The support export** left the names of calendar events and of zones in (where a car or a person is: at home or not is kept, a zone's name is not).
- **A calendar that does not answer** no longer takes the trip away: the trip known from before stays until the calendar answers again, and one calendar that is away does not hide the others.
- **A car's or a charger's integration that fails in its own way** (not as Home Assistant's errors) stopped the whole round of decisions; every command to a car, a charger, a home battery and a phase switch now has a time limit and takes any failure as a failure.
- **A price ceiling under every price** said "No charging window"; it says that every price is over the ceiling.
- **The night winter time begins**, with a price sensor whose times have no offset: one of the two hours at 02:00, and its price, was lost.
- **A charger that is away** was asked to change its current at every check while idle; the guard wrote in the event log at every check while its meter had no reading.
- **The climate card**: the mouse wheel over the temperature sent a command to the car for every step; the steps of one turn are sent once.
- **In the panel**: a command that starts or stops something is not sent a second time when the connection was lost for a moment (a setting still is); a household setting that could not be stored no longer stands as if it was; the history of a charger shows the charges that happened at it; the day home for a holiday is counted in local time; the note about waiting for the sun gave 4.1 kW also for a supply of one phase.
- **Setup**: a supply under 6 A (the least a charger gives) is not accepted; a car whose charger was deleted, and two cars that share one battery sensor, get a repair that says so; a charger whose model is not known is not shown as the brand's first model; and a charger named "Carport" no longer makes every sensor look like a plug sensor.
- **Behind the scenes**: the panel and each card left a listener behind every time they were opened; the state was made once for each of them at every update (now once for all); a plan that is only tried out no longer writes in the event log; the status sensor's level and ceiling are not kept in the recorder minute by minute; a stored reminder time that cannot be read no longer stops the start; the event log's times are compared as moments, not as text.

## [2.5.0b8] - 2026-11-14

### Added

- **The last charge as sensors**, per car: energy (kWh), cost and price per kWh, for dashboards and automations. They change when a charge ends.
- **Messages while the car is away** can be turned off per car (Settings → Messages): no messages about a car that is at none of the household's places, charging on the road, say. Needs a location for the car.
- **Swipes.** A sheet or pop-up is closed by a swipe down (the cards' pop-up from anywhere in it, when its page is at the top); the tabs are changed by a swipe to the side; and the climate's temperature by a swipe across its number, or the mouse's wheel, a step at a time, in EV Planner and on the climate card.

### Fixed

- **"Cannot reach 100 %" for a car at 99 %**: a full car that warms its cabin before it leaves drops a point; the warning is no longer sent for a car within two points of its target (the morning's message counts that as reached, too).

### Changed

- **The supply's limit is asked for as the main fuse's size** (25 A for a 25 A fuse): with a meter and the guard, EV Planner itself keeps 2 A free when it turns a car up, so a limit set to 23 A gave up 2 A twice.

## [2.5.0b7] - 2026-11-14

### Fixed

- **The place card's labels** (what the grid, the house and the cars draw) no longer jump: a dashboard gets an update for every entity that changes anywhere in the house, and each one drew the labels anew, so they popped in again several times a second. A label that stays is now kept, and only its text changes.

## [2.5.0b6] - 2026-11-14

### Fixed

- **The clay car on the climate cards** was grey and flat in Home Assistant: a car's id there starts with a digit, and the escaped id (with a space in it) kept the drawing from finding its colours, glass and shadows. It is white clay with soft shadows, as in EV Planner.

## [2.5.0b5] - 2026-11-14

### Fixed

- **The climate Bubble card** shows the air moving in its little car while the climate is on, as the large and the small climate card do.
- **The climate cards** keep to the rows they are given in a sections view: the cabin shrinks instead of the card running over the card below.
- **The small car card** at half a column: the status goes under the name, so the name is no longer cut to a letter.

## [2.5.0b4] - 2026-11-14

### Added

- **New dashboard cards:** *Climate* (the clay car, the temperature, inside and outside, on and off, and when it starts by itself), *Climate, small* (a square: a tap turns it on and off, holding opens the car), *Climate, Bubble*, *What it learned* (as on the car's history page) and *Place* (a place's house, its numbers and its chargers, with a tab for each place). The Bubble card for a car can have a climate button (`climate: true`), and the household card can show one place (`place:`).
- **The whole planner as a card** (`custom:ev-planner-app-card`): all of EV Planner in a dashboard view of the *Panel* type, with its own tabs, so a tablet or a phone without Home Assistant's sidebar has it among the dashboard's tabs and comes back with them. The address does not change; `view:` opens it at a page.
- **Target steps** (a car's rules, *Battery*): *The car's* (as before: the target follows the car's own charge limit and its steps), or EV Planner's own steps of 1, 5 or 10 %. With your own steps EV Planner stops the car at the target, and sets the car's limit to the step above as a safety net (80 % for a target of 75 % on a car that takes tens). The guest has steps of 1, 5 or 10 % too.
- **The guest** can be ready by one of the household's departures (one with a price charges only in its cheapest hours), and can have a price ceiling.
- **History:** each charge shows the charger and what it cost per kWh.

### Changed

- **The climate** is a clay model like the houses: white, soft shadows, light glass, no dark background; the air is orange or blue. It shows the temperature inside (the climate's own, or the car's inside sensor) and outside (the car's sensor, else the place's).
- **The guard** waits out a short peak: a small overload (up to 20 % over the limit) must last 30 seconds before it turns a car down; a large one is cut at once. It reads what a car draws from its charger's own power sensor (which reports every few seconds), not the car's cloud, and gives a car back what it took as soon as the meter has shown room for three minutes, also at a Zaptec.
- **A charger no car is charging at** is set to what the place has room for, at most its full current: back to full when the house is quiet, lower while the oven is on, so a car plugged in later starts at what it may take.
- **A car whose current is set** is planned at its full current, not at what it was measured at while it was turned down; a charge that was turned down teaches nothing (its speed and power were what it was given). The first days, with a meter and the guard, the house is counted at what it has drawn of late, not the full reserve.
- **The Home tab** shows only the chosen place's cars, chargers and supply: the summer house's charger is under the summer house.
- **A car that cannot be paused low** (a Mercedes: its charge limit goes no lower than 50 %) is planned to charge there at once, as it does, and says so in its rules.
- **A guest's plan at a charger that cannot tell whether a car is plugged in** lets go when a car of the household is plugged in there after it: one cable, one car.
- The menu button of Home Assistant is there also when EV Planner is opened straight at its address.

### Fixed

- *"cannot reach 80 % by 15.00: about 80 %"*: the joint plan aims an hour early, and what it left for that hour was counted as missing. Now a car is short only when it cannot be charged by the ready-by time itself, a percent of the battery or more, and never when it would reach the target as rounded.
- A guest who had driven off was forgotten again every minute, which wiped a new guest's plate.
- The support export keeps a meter's peak within a minute, and a departure's time in the event log no longer replaces when it was set.

## [2.5.0b3] - 2026-11-14

### Changed

- **The climate** is the car seen from above, its roof off as in Tesla's app: soft bands of air stream from the vents over the seats and sway slowly, warm orange (with the windshield glowing) while it heats, ice blue while it cools, calmer as the cabin nears the temperature. Under it: on/off, the temperature with arrows, and the car's own inside temperature. Changing the temperature no longer starts the picture over.
- **The price graph** can be used: tap an hour and it stays picked (tap it again to let go), drag along it to move; the bubble shows the price, the time, how far below or above the average it is, and whether the car charges then. The forecast is paler, after a line where it starts, and *Known prices* / *With forecast* switches between them. A long press no longer selects text.
- **A car's card** shows which charger it is plugged in at, keeps its status badge top right (the name and its line wrap beside it), shows the whole *Charge now*, and, with nothing planned, the latest charge: kWh, what it cost and when.
- **The guest:** *Plan again* stays on top, and under it *Smart*, *Charge now*, *Stop* and *Remove*, as on a car.
- **Settings → Places:** the long explanations are behind a small *?*; *House shape* has a heading and a picture of each house, two in a row.
- **Settings → Calendar:** *Which word belongs to which car?*, the words to write in bold, and examples with your cars' own words.

### Fixed

- A settings sheet no longer jumps to the top (and slides in again) when something in it is changed, e.g. a departure.
- The calendar trip in a car's *Details* stayed inside the card; the week plan in the dropdown is just *Week plan*, so the dropdown does not widen the card.

## [2.5.0b2] - 2026-11-13

### Added

- **A place you let out** (*Settings → Places → Other cars charge at once*): the charger is left on whenever no car of the household has it, so a renter's car charges as soon as it is plugged in, and the household is not asked which car it is. A household car that paused the charger before it left hands it back on. The household's own cars are still found and follow their plans.

## [2.5.0b1] - 2026-11-13

Every setting has one place: Home Assistant for what is connected, the panel for how it behaves.

### Added

- **Departures**, under *Settings → Departures* in the panel: the household's list of what every car's dropdown offers besides the week plan. Each has a name, a day (next time, today, tomorrow or a weekday), a time, how cheaply it charges (the cheapest hours before it; only up to X % above the lowest published price; or only the cheapest X % of the hours) and maybe its own target. Change, delete, move or add your own – *Tomorrow afternoon 17:00* is there from the start. The weekend's behaviour can be changed too; *Week plan* and *Holiday* are always there. The cars' own morning, midday and evening times become the household's.
- **Prices per place:** a place (a summer house in another price area) can have its own price sensor; a car there is planned, and its charging counted, at that place's prices.
- **Settings → Places** in the panel: for each place its prices, the guard (on or off, and how long it waits after a peak), how the cars share it, and its house. *House and supply* and *Setup* are folded into it.

### Changed

- **Messages in one place**, under *Settings → Messages*: at the top what is for all cars – all messages on or off, the quiet hours, the phones (chosen here now, not under *Configure*) and the language – and then each car's own messages. A car's *Rules → Messages* tile leads there with that car open.
- **The car's climate** is always under *Rules → Climate*, where its entity can be chosen (or left to be found on the car's device); the car's setup no longer asks for it.
- **What is added to every price** is set under *Settings → Billing guests*, and **Refresh iOS widgets** under *Settings → App on the home screen*. *Configure* under the integration has only the currency left.
- The guard, its wait and the sharing are no longer in the place's setup; a place's setup asks for its own price sensor instead. Everything set before moves by itself.
- The action `ev_household_planner.set_trip` takes the id of any departure, your own too.

## [2.4.0b9] - 2026-11-13

### Changed

- **The car's climate is found by itself** on the car's own device (a Skoda's `climate.…_air_conditioning`, a Tesla's climate) when none is chosen in the car's setup, so the climate button and its rules show up without setting anything.
- **A car's messages show the household's**: a line at the bottom of *Rules → Messages* with the quiet hours (or that all messages are off) leads to *Settings → Notifications*, where the phones, the quiet hours and the language are set for all cars.

### Fixed

- **A car that still says it is plugged in after the plug came out** at its charger is asked to report, after half a minute and after two minutes (two calls, for cars whose cloud allows few), so the car and the charger are free again without waiting for the car's cloud.
- The lists that open from a dropdown (the departure on the car's page) were light text on a white box on a PC; they now have the panel's colours.

## [2.4.0b8] - 2026-11-13

### Changed

- **Calendars for the whole household**, under *Settings → Calendar* in the panel: as many as you like. Each car finds its trips by its word in the event – the first word of its name (`Tesla`, `Elroq`) unless you choose another. A calendar from a car's setup moves there by itself, with the car's keyword (or `*`, every event, when it had none); the car's setup no longer asks for one.
- **The guest's page** is laid out as the car's: the ready-by time and the target at the top, three numbers, the charger, the time and the plan folded under *Charger and time*, and the buttons in two rows.

### Fixed

- The hours under *Tonight* on the Home tab no longer run into each other when a plan spans days: every 3, 6, 12 or 24 hours, with the day at midnight.

## [2.4.0b7] - 2026-11-13

### Changed

- The ready-by time at the top of the car's page is the one that shows where it comes from (calendar, preset or week plan) and opens the next departure; the second line under the departure list is gone.

## [2.4.0b6] - 2026-11-13

### New

- **The next departure, at a glance.** Under the departure list, the ready-by time shows where it comes from (calendar, preset or week plan); a tap opens it: the day and time, how long until then, the calendar event, the target, the cost, the climate, and a line from now to the departure with when the car charges and when the climate starts.
- **A climate control.** The climate button opens it instead of starting the climate: a dial for the temperature (drag it, or − and +), a big *Start/Stop*, the temperature inside when the car tells it, and when the climate starts by itself. A car whose climate is a button or a switch (Mercedes) gets the big button and its own temperature.

### Fixed

- A long calendar title no longer runs out of the car's details.

## [2.4.0b5] - 2026-11-13

### New

- **How long the guard waits after a peak** before it turns the cars up again is set on the place's supply (*Guard: wait after a peak*, 5–30 min, 10 by default). Longer is calmer for appliances that come and go every few minutes; shorter lets the cars use the room sooner. Turning down is always at once.

### Fixed

- A car already at its target showed `vstatus_limit_not_above_soc` on the Cars tab instead of *Already at the target*.

## [2.4.0b4] - 2026-11-13

### Fixed

- The holiday's date comes and goes at once: the departure list let the page wait until it lost the focus.
- *Make it the default* takes the time in the field, also one just changed.

## [2.4.0b3] - 2026-11-13

### Changed

- **The week plan in a few taps:** pick a day, then its departure (the usual time, *Other* or *None*), its target on a slider and, with a climate, whether to warm the car and to what. *Other* can be made the usual time. The days show their time, target and climate at a glance. The one *Ready by* for every day is gone, and *One period / Cheapest periods* has moved to *Rules → Time*.
- **The climate per weekday:** a day of the week plan with the climate on starts it before leaving, as a calendar event does.
- **A start button for the climate with a stop button beside it** (Mercedes: *Preclimate start* and *Preclimate stop*) is stopped with it, and its status sensor tells whether it runs.

### Fixed

- Choosing *Holiday* shows its date at once, and choosing something else takes it away at once.
- A lost connection to Home Assistant (a phone waking up) no longer shows "Something went wrong: 3": the command is sent again when the connection is back.

## [2.4.0b2] - 2026-11-13

### New

- **Quiet hours** for notifications (e.g. 22:00–06:00) under *Settings → Notifications*: no messages then, nor updates of the live notification, which is taken away and comes back silently in the morning. The plan and the charging go on as usual.
- **A switch for all notifications** on the new *EV Planner* device, with the quiet hours' switch and times: turn them off from an automation when the house goes to sleep.

### Changed

- **A calmer car page.** At a glance: the dial, when it is ready and to what. The departure is one dropdown (*Week plan*, *Morning*, *Midday*, *Evening*, *Weekend*, *Holiday*) next to the climate button; the week plan and the details fold away. Time, energy and price per kWh, the charge level ahead and the latest charge follow below. Informational notes are gone; warnings stay.
- **Morning, Midday and Evening** (06:00, 12:00 and 17:00 under *Rules → Time*) are the next of that time; *This afternoon* and *Tomorrow afternoon* are only left for the action.
- The holiday's date field is readable in every theme.
- **A simpler calendar:** `Elroq 7:15 80% klima 21,5` – a time in the event is the departure, and the number after `klima` the temperature; no `°` or `afgang` needed (they still work).

## [2.4.0b1] - 2026-11-13

### New

- **Presets** on the car's page: *Tomorrow morning*, *This afternoon*, *Tomorrow afternoon*, *Weekend* and *Holiday*, once, then the week plan again. *Weekend* charges only when the price is at most 10 % above the lowest published, ready Monday morning; *Holiday* only in the cheapest tenth of the hours, ready the morning you are home. The morning and afternoon times are under *Rules → Time* (06:00 and 15:00). The minimum level still applies, and an earlier calendar trip still wins.
- **The car's climate.** Give the car a climate entity (or a switch, button or script) under its settings: the car's page gets a *Start climate* button, at the temperature under *Rules → Climate*. A climate entity is set to its heating mode (e.g. *heat_cool*) and the temperature in the car's own steps. *Start the climate by itself* (off by default) starts it before a calendar trip or a preset when it is colder than a limit, and by default only while the car is plugged in.
- **More words in a calendar event:** `fuld`/`full` charges to 100 %, `afgang 7:30`/`leave 7:30` is the departure when it is not the event's start (also in an all-day event), and `klima`/`forvarm`/`preheat` with an optional temperature (`klima 22°`) warms the car before it leaves. The README has a guide with examples, in English and Danish.
- **The latest charge** and **the charge level until departure**, as a graph, on the car's page.
- **Actions** `ev_household_planner.set_trip` and `ev_household_planner.climate`, for dashboards and automations (a button on the wall, *preheat when the alarm goes off*).
- Setting up a car from its device also finds its climate and its *refresh* button.

## [2.3.1b1] - 2026-11-13

### Fixed

- **A car with its own charger is asked to report.** When the charger sees a plug and the car's cloud has not said so yet, the car is asked to report after 30 seconds, two and eight minutes (and no more once it has answered, as some car clouds allow few calls), also when it always uses that charger. Until it answers, the charger's plug counts: the car is plugged in.
- **Never under 6 A.** A charger whose current goes down to 0 A (a Zaptec Go 2) was turned down below what a car charges on; the guard now stops at 6 A and pauses the car when that is still too much.
- **Up only into room that was free all the last ten minutes**, less 2 A, so a kettle or an oven that comes and goes does not make the guard turn the cars up and down. The plan leaves the 2 A out too, so it is long enough.
- *Keep the charger on* only after the car's own plan in the same plug-in.
- A car's current setting that is another charger's is not used for the car.
- The target slider moves in the car's own steps (a Skoda: tens), and the target sent to the car is rounded up to one.
- The forms no longer say *(beta)*.

### New

- **Charge on after the ready-by time** when the target was not reached, while the car is plugged in (a rule, on by default). Not for a car plugged in just before the ready-by time, nor one left to the sun.
- **The charger's energy meter counts the car's charge**, when the charger has one and it is the car's charger: what the meter counts is what is paid for. The history shows *Charger meter* as the source.
- **Log and support** under *Settings*: one file with everything EV Planner knows and has done, for a question or a bug report. The settings, the plans, what it has learned about each car, a week of events (plug-ins, plans, decisions, commands, the guard, pairing, notifications, settings changes), its log lines, and every entity it uses and its own, with their attributes and the last 48 hours of history. Locations, number plates, VINs and keys are left out. The same file is the integration's diagnostics.
- A guest who unplugged after the charge is cleared after half an hour; the charge stays in the history. The button says *Remove the guest* while one is filled in.

## [2.3.0] - 2026-11-12

Everything from the 2.2 and 2.3 betas, for those coming from 2.1.2. The betas below list each change.

### Coming from 2.1.2

- **Nothing to do.** Your cars, chargers, settings, plans, history and entities stay as they are; the entity ids do not change. Your home becomes the place *Home* under the integration by itself.
- **The Home tab** is new in the panel: your house as a clay model, by day and by night, with the cars, chargers, the sun, a home battery and a heat pump. Ten houses to choose from under *Settings → House*.
- **Configure** now has only the currency, the phones, the iOS widgets and an amount added to every price. A shared supply is set on the place *Home*; solar panels, a home battery and a heat pump are added under the integration (*Add solar panels*, ...).

### New

- **A shared supply.** Several cars behind one fuse are planned together under a limit per phase, in line or by need. The *guard* watches the meter and turns the cars down within the minute when the house needs more, holds a heat pump back if it may, and pauses a car as the last thing. Easee's own dynamic limit is used, so the charger falls back by itself if Home Assistant stops.
- **The sun and the home battery.** A car can charge on the surplus (*Sun and plan* or *Only sun*), amp by amp and on one phase when the sun is small, with the home battery first. The surplus is sold instead when a kWh sells for more than the car's plan pays at night. The history shows each charge's share of sun.
- **Places, and cars that find their charger.** A summer house with its own chargers, supply, sun and picture. A car that uses several chargers is found at the one it is plugged in to, by its location, the plugs and the chargers' power, and you are asked on your phones when it cannot be told.
- **The charger and the car back each other up.** When one does not answer a start or a pause, the other one's switch does it.
- **Known prices or the forecast.** A plan for a ready-by time days ahead can use the price forecast, or only the published prices; the button shows what the other would cost.
- **Get started** on the Cars tab for a new household, with what is done ticked off.
- **History** by day, week, month or year for each car, charger, the guests or the whole house, with *Export CSV*; and what EV Planner has learned about each car.
- **The car's page** in three views (*Now*, *Rules*, *History*), and *Settings* as tiles.
- **A price for what you sell** and **an amount added to every price**, for sensors without tariffs.
- **Peblar** (also OK's chargers), **Zaptec** and about 40 other chargers are filled in from their device, with the care each one needs (Peblar: at most three pauses in ten minutes; Zaptec: raised at most every 15 minutes).

### Safer

- A command that fails is tried again later and later, a stop from the guard always goes out, and what was held back is remembered across a restart.
- *Keep the charger on* only leaves a car on when it stops at its target by itself.
- Every release has passed the tests, the panel's tests, 72 simulated nights and days, and an upgrade from the last release.

## [2.3.0b17] - 2026-11-12

Beta: only those who show beta versions in the Marketplace get it.

### Changed
- **Known prices or the forecast: one line and one button.** The long notes are gone. The car's card and page show which prices the plan is made from (*Price forecast* or *Known prices*) and a button to change, with what the charge would cost more or less on the other.

## [2.3.0b16] - 2026-11-12

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **A plan that builds on the price forecast says so.** When the ready-by time is further ahead than the published prices (a Friday without a ready-by time, and the next is Monday), the cheapest hours can be ones that only have a forecast. The car's page and card now say that it is a plan for now, made again when the prices come.
- **Use known prices.** A button on that note makes the car's plan from the published prices only: it is charged in the cheapest hours there are prices for, by the ready-by time or by the end of the known prices when that comes first. *Use the forecast* turns it back.

## [2.3.0b15] - 2026-11-12

Beta: only those who show beta versions in the Marketplace get it.

### Changed
- **Zaptec on the sun.** A Zaptec charger's current is raised at most every 15 minutes when it follows the surplus too, as it already was under a shared supply. It is still lowered at once.

### Added
- **The rules and their times** in the README: what EV Planner does by itself and how long it waits, for the shared supply and the guard, the sun, and starting and pausing, in three tables.

## [2.3.0b14] - 2026-11-12

Beta: only those who show beta versions in the Marketplace get it.

### Fixed
- **Keep the charger on does not charge a car past its target.** At the target, a car with *Keep the charger on* was turned on again, and a car whose own limit is higher than the target then charged on to that limit. It is now only left on when it stops at the target by itself: the target is 100 %, or the car's own limit is the target. Otherwise it is paused there.

## [2.3.0b13] - 2026-11-12

Beta: only those who show beta versions in the Marketplace get it.

### Fixed
- **Any price integration, and no integration's name filled in.** Setting up EV Planner suggested `sensor.energi_data_service` whether it was there or not, which read as if Energi Data Service was needed. The form now suggests a sensor in your Home Assistant that has prices EV Planner can read (Nord Pool, Energi Data Service, Stromligning, ENTSO-e, Tibber and others), or none, and the error says what to choose.
- **Where the price sensor is changed** is said where it is shown: under the integration, the three dots by EV Planner → *Reconfigure*.
- **Get started is not shown to a household that is set up.** It could come back with *Electricity prices* unticked while the prices had a hole or an odd unit. It now only asks for prices when none can be read, and then names the sensor and where to change it.
- **A limit of 0 % is not a flat battery.** The numbers for a car's levels (target, minimum, *must have by the ready-by time*, ...) and the guest's had the battery class, so cards that list low batteries showed them as one.
- **Sheets on a wide screen** open in the middle of the screen, not at its bottom edge.

## [2.3.0b12] - 2026-11-11

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **Get started.** A new household sees what to set up, in order, on the Cars tab: prices, a car and a charger first, then the house's supply, the sun, a home battery and a heat pump, and notifications, with what is done ticked off. It is gone when there is a car, a charger and prices.
- The simulator runs nights with two places and cars that find their charger: at home and at the summer house on its own fuse, chargers that are swapped, and a charger or a car that does not answer all night, where the other one's switch does the work. And nights where two cars share a tight supply by need.

### Fixed
- **The guard looks at the meter again each minute.** It acted when the meter's number changed; a meter that stayed on the same too-high number gave it nothing new to act on, and the cars could stay over the limit until the plan was made again. Found by the simulator.
- **The guard turns down the car that has just been started.** When two cars changed places at the top of the hour, the guard could turn down the one that was on its way off, as its sensor still said it charged, and leave the one that had just started.

## [2.3.0b11] - 2026-11-11

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **Eight more houses** for the picture in the Home tab: the long house, the T-house, the H-house, the functionalist house, the wooden summer house, the hipped bungalow, the storey and a half, and the terraced house. Each has its own garage or carport, driveway, roof for the solar panels and places for the chargers, the home battery and the heat pump, and all of it can be moved with *Edit* as before.
- **Each place has its own picture and its own house.** With more than one place, the Home tab has a button for each: the picture, the chargers, the cars and the numbers are then that place's. The house is chosen for each place under *Settings → House* (a new place starts as the wooden summer house), and what is moved in the picture is saved for each place.
- **The surplus is sold when that pays more than the plan costs** ([#12](https://github.com/Dinnsen/ha-ev-planner/issues/12)). A car on *Sun and plan* leaves the surplus to the grid while a kWh is sold for more than the car's plan pays for one in its cheap hours, and says so. *Only sun* is not changed: that car has no plan to charge on instead. The price you sell for is set under the place's solar panels.

### Fixed
- Two labels in the picture could end on top of each other on a phone when a third was just below them.

## [2.3.0b10] - 2026-11-11

Beta: only those who show beta versions in the Marketplace get it.

### Changed
- **The home is a place, and the sun, a home battery and a heat pump are parts of their own.** What was one long form under *Configure* is now added under the integration, like cars and chargers: places (*Home*, and say a *Vacation house*), each with its supply and its meter to the grid, and solar panels, a home battery and a heat pump, each at a place. *Configure* keeps what is the whole household's: currency, notifications and what is added to every price.
- **Your settings are moved for you.** The first time this version starts, your home becomes the place *Home* with your supply and grid settings, and your solar panels, home battery and heat pump become parts of it. Nothing has to be set again, and no entity changes.
- **A summer house can have its own sun, home battery and heat pump.** A car there charges on that place's surplus, and its energy is counted at that place's price for what it sells.

## [2.3.0b9] - 2026-11-11

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **A car that finds its charger.** A car that uses more than one charger gets *Found each time* as its charger. When a charger gets a car, EV Planner finds out which one it is from where the cars are and which of them says it is plugged in; two cars it could be are told apart by which charger gives power. A car that reports slowly can be asked at once (*Ask the car now*: a button, a script or an entity of the car's integration). When the car cannot be told, the household is asked on its phones (which car, or a guest), and the charger shows *Unknown car* and is left alone until then. The answer can also be given, and changed, on the charger's page.
- **Places.** A place with chargers besides the home, a summer house say, is added under the integration, with its zone and its own supply limit and meter. A car at the place is planned on that place's supply, and finds the charger there.
- **A backup for start and pause.** With *The other one is the backup*, the car's own switch steps in when the charger does not answer, and the other way round. What paused the car starts it again.
- **Sharing by need** on a shared supply: cars share an hour there is not room for all of them in by the kWh each lacks, never less than 6 A each. Chosen under *Sharing between the cars*; in line, as before, is still the default.
- **Peblar**, also the chargers Peblar builds for OK: the charger's device fills in its switch, current limit, power, energy meter and status, for Peblar's own integration and the community ones.
- A charger's *Power now*, and its current limit, are found from its device.

### Changed
- **A new car is started and paused by its charger** when the chargers have a switch, with the car's own switch as the backup. A charger is more often there to answer than a car. Cars already set up are not changed.
- **A car is paused at most three times in ten minutes:** a start waits when the next pause would be one too many (Peblar's own limit). A pause is always sent.
- **Zaptec's current is raised at most every 15 minutes,** as Zaptec asks; it is still lowered at once for the house.
- The sun on the roof, and the picture in the Home tab, are for the cars at home, not for a car at another place.

## [2.3.0b8] - 2026-11-10

Beta: only those who show beta versions in the Marketplace get it.

### Fixed
- **The charging window on the clock was only a blur.** When the plan changed, the window should sweep in, but two animations had the same name and the wrong one won: the sharp arc never came, and only its glow was left. The window is drawn in full again.
- **An error that stayed after it no longer mattered.** When a command to the car did not get through, the error stayed on the car's card, with the red line and the number on *Cars*, also after the car was set to *Off*, or when the car was already as EV Planner wanted. The error, and the repair in Settings, now go away when EV Planner lets go of the car or there is nothing more to send.

### Changed
- **A command that did not get through is first tried again quietly.** A Tesla that is just plugged in is often not awake yet, and the first command does not get through. The card now says when it is tried again, without red. Only when it has failed three times in a row is it shown as a problem, the same moment it becomes a repair in Settings.

## [2.3.0b7] - 2026-11-10

Beta: only those who show beta versions in the Marketplace get it.

### Fixed
- **The editor of the house picture on a phone.** While editing, the labels lay down over the editor's bar instead of in the picture, so most of them could not be seen, the one that could was in the wrong place, and where it was dragged to was not where it ended up. The labels now stay where they are in the picture while it is edited, and stay where they were put after saving.
- **Easier to grab with a finger:** the chargers, the box, the battery and the heat pump, and the stretches of wire, can be grabbed in an area of at least 40 pixels, and the labels do not get in the way while things or wires are moved.

## [2.3.0b6] - 2026-11-10

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **Place things in the house picture yourself.** An administrator taps *Edit* on the picture in the Home tab:
  - *Things:* drag a charger, the box where the current comes in, the home battery or the heat pump. Things on a wall stay on a wall and can move to another wall; the heat pump stands on the ground, outside the house. The wires to a thing that was moved are drawn anew, straight and round the house.
  - *Wires:* drag a stretch of wire to move it; the wire stays straight and its ends stay on their things. *Draw this one again* gives back the picture's own way.
  - *Solar panels:* tap the roof, or draw across it, to put panels up or take them down; on the classic house also on the garage's flat roof.
  - *Labels:* drag a label to where it is not in the way; the others make room for it.
  - Undo, put back, cancel and save. It is saved in EV Planner for each house, so it looks the same on every device and for everyone.

### Fixed
- The icons in the house picture's labels could be drawn too small after the picture changed size.

## [2.3.0b5] - 2026-11-10

Beta: only those who show beta versions in the Marketplace get it.

### Changed
- **Smaller labels in the house picture.** The grid shows its pylon, an arrow (down: in to the house, up: out to the grid) and the power; a car shows its charge level. Tap a label for its name and the rest: *buying* or *sending out*, the charging power or when the plan starts. The labels no longer lie over the cars on a phone, and the others make room when one is opened.

## [2.3.0b4] - 2026-11-10

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **A car's place in the drive.** On the car's page, under *Rules*: *Automatic* (in front of its charger), *Left* or *Right*. The house picture shows the car there.

### Fixed
- **Sheets and the tab bar could be seen through** with a theme with glass cards: the text behind showed through them. They are solid now, in light and dark.
- **A sheet in Settings lay under the tab bar on a phone**, so its last lines could not be read. It lies over the tab bar now.

### Changed
- **The panel and the cards get only what changed.** The whole state is sent once when they open; after that only the parts that changed, and of the cars and chargers only the ones that did. Nothing is sent when nothing changed. Less to send and to read on a phone, most of all with two days of quarter-hour prices.

## [2.3.0b3] - 2026-11-10

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **Two houses to choose between.** *Settings → House* has the classic house and a new *angle house*: an L-shaped house seen with the garage nearest, with the same clay look, day and night, wires, cables and labels.
- **A price for what you sell** (options, *The sun and the home battery*), as a number or a sensor: a charge's kWh from the sun cost that in the history, instead of nothing.
- **An amount added to every price** (options), for a price sensor with only the spot price.
- **Export CSV** in the History tab: the period you are looking at, one line per charge, with the part from the sun. In Danish with ";" and decimal commas, so Excel opens it directly.
- **A repair when a car cannot be controlled:** after three failed commands in a row. It goes away by itself when a command works.
- **The simulator** has cars whose cloud is down, cars that answer slowly and show an old charge level, and a supply meter that freezes. The panel and the cards have their own tests, run in a browser before every release.

### Changed
- **A stop from the guard always goes out**, also when the hour's commands are used up: the last of the twelve is kept for a stop.
- **A command that fails is tried again later and later** (1, 2, 5, 10 and 15 minutes) instead of every minute, and a command that gets no answer is given up after 30 seconds.
- **A car that was paused rests two minutes** before it is started again, unless you ask by hand.
- **A supply meter that has not reported for five minutes is not trusted**, even if it still shows a number: the cars go to the least current.
- **What was held back is remembered across a restart:** the heat pump, a charger's current and the phases are released again after Home Assistant has restarted.
- **A charger's current is only sent when it changes** when charging on the sun, not every minute.
- **Lighter on Home Assistant:** the prices are read once and reused, a charger's energy meter no longer makes a new plan each time it counts, and the counters are saved every two minutes while charging instead of every second.
- **The dashboard cards load by themselves**; the panel's code is fetched only when a card opens a pop-up.
- **A release is only made when the tests, the simulator and the panel's tests pass.**
- The supply meter is picked among current sensors only.

### Fixed
- Two evaluations could run at the same time and send the same command twice.
- The guard could count a car as stopped when its stop had failed.
- Times across the change to and from summer time are counted in real time everywhere.
- The panel listened to EV Planner twice each time it was opened, and drew everything twice.
- A choice in *Settings* (the house, the language of notifications) shows at once on an iPhone.
- The labels in the house picture no longer cover each other on a phone, and *Price now* fits in its field.
- Long car names in *Tonight* end in "…" instead of being cut.

## [2.3.0b2] - 2026-11-10

Beta: only those who show beta versions in the Marketplace get it.

### Changed
- **A new house picture.** Grey walls, a white roof, dark solar panels and soft shadows under the eaves that stay put all day. The picture slides from day over dusk to night with the sun (day above 6°, night below −6°): warm windows, lamps by the doors and stars at night.
- **The wires are green and show where the current goes.** Pulses of light run along them in the colours of the Energy dashboard: yellow from the sun, blue bought from the grid, purple sold, turquoise from the home battery. The more power, the more and faster pulses; when the house uses both sun and grid, they take turns. The wire to the grid ends in its label with a pylon and *buying* or *selling*.
- **The wires run like real ones:** from the panels straight down the wall into the box, out of the box to the left and along the garage to the chargers, out to the right and along to the heat pump.
- **Real charging cables.** A black cable with a plug into the car's port, or rolled up on a hook beside the charger when no car is plugged in. The charger's light, a ring by the plug and the car's label show the state: grey not plugged in, blue plugged in, yellow (slowly pulsing) planned with its start time, green charging or done.
- **Two chargers:** one in the middle of the garage and one by its right-hand corner, each car in front of its own charger. The cars' labels sit in the drive in front of them.

## [2.3.0b1] - 2026-11-09

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **The weather in the house's forecast.** Pick a weather entity under *Shared supply* (with only one, it is suggested). EV Planner learns how much more the house draws for each degree colder, from its own hours, and counts on the night's temperature: a cold night after mild weeks plans less for the cars and starts sooner, a mild night after cold weeks more. In the simulator a cold night was 3 A less wrong on average and both cars were ready; without the weather one stopped at 72 %.
- **A heat pump.** Its power (shown in the Home tab), and a switch that holds it back: when even the least current is too much, the guard holds the heat pump back for at most 15 minutes, at most twice a night, before it stops a car. Off unless you pick the switch.
- **The Energy dashboard is read by itself.** The grid's power, the sun, the home battery and the devices with their power show in the Home tab without choosing anything again. A device called *Heat pump* or *Varmepumpe* is the heat pump.
- **The Home tab** shows what the home draws right now (grid, house, cars, sun, heat pump, the price and the temperature outside), tonight's plans of all cars on one line of time over the prices, today's use of the whole house with the cars' part of it, and the chargers.
- **The house by day and by night.** The picture follows the sun: light by day, warm at dusk, dark at night with lit windows and a lamp over the garage.
- **History by day, week, month and year**, for all, one car, one charger, the guests or the whole house (from Home Assistant's statistics), with numbers that count up, bars that grow and, for a year, every day as a square.
- **What EV Planner has learned:** each car's charging speed, how it slows down near full, when it usually charges and with how much, extra time and how the last morning went; the house's day and its answer to the cold. With how sure it is.

### Changed
- **The car page has three views:** *Now* (the clock and the plan), *Rules* (tiles that say what is on and open as a sheet) and *History* (what it has learned and its charges).
- **Settings are tiles** that open as sheets.
- **The Cars tab shows only the cars.** The guest is under *Guest*, the chargers are in the Home tab.
- **The price clock shows the price ceiling** as a thin ring, and says why some hours are faint: they are above the ceiling.
- **Labels in the house picture are small** and sit straight above what they belong to; tap one for its name. The house stands in the middle of the picture, with more contrast.
- *Repeat every* for the plug-in reminder is now called *Remind me again after*, and says what it does.

### Fixed
- The app could be moved sideways on a phone, and the page could show over the tab bar.

## [2.2.0b5] - 2026-11-09

Beta: only those who show beta versions in the Marketplace get it.

### Changed
- **The cars in the Home tab** are new clay models of modern electric cars, made in the same view and light as the house, so they stand on the drive instead of being pasted onto it: real side windows, a closed front with a slim light across it, a light bar at the back and aero wheels; the SUV has black trim and roof rails. Each kind keeps its own colour, and the car brings its own soft shadow.

## [2.2.0b4] - 2026-11-09

Beta: only those who show beta versions in the Marketplace get it.

### Changed
- **The cars in the Home tab** are clay renders now, one for each kind: small car, saloon, SUV, estate and van, each in its own colour. They stand where the drawn cars stood, with their own soft shadow; your own cut-out photo can still take a car's place.

## [2.2.0b3] - 2026-11-09

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **Charging on the sun** (options, *The sun and the home battery*): with a sensor for the power to and from the grid, a car set to *Sun and plan* or *Only sun* charges on what the house would otherwise send to the grid. It starts after a minute of enough sun, stops after four minutes without, and its current follows the surplus: down at once when the house would buy, up only when the sun has stayed for a while, so a passing cloud does not switch it on and off. *Sun and plan* still makes sure the car is ready by its ready-by time; *Only sun* makes no plan from the grid.
- **One or three phases:** with a phase switch on the car or the charger, a car on the sun charges on one phase from about 1.4 kW instead of 4.1 kW.
- **The home battery:** below the level you set it keeps the sun it takes, above it the cars may have it, and a battery that discharges is never counted as sun. A switch that holds the battery can be turned on while a car charges from the grid, so the battery does not empty itself into the car.
- **The solar forecast:** with a forecast in the Energy dashboard (Forecast.Solar, Solcast), a car on *Sun and plan* counts on half of the sun promised before its ready-by time (less what the house uses) and buys that much less from the grid. If the forecast covers it all, the car waits for the sun.
- **The sun's share** of each charge in the history; what came from the sun costs nothing.
- **The Home tab**, redrawn as a calm white house: the grid, the house, solar panels, the home battery, the heat pump, up to two chargers and two cars, each only when you have it. Lines light up where the current runs, a car's charging cable lies across the drive to the car, or hangs rolled up beside the charger when the car is not plugged in. The chargers, the home battery, the heat pump and the panels are dark grey, with lights that show what they do. Each car can be a small car, a saloon, an SUV, an estate or a van, in white or black, or your own cut-out photo of it (the car's page, *The car in the Home tab*).

### Development
- The simulator runs days with the sun: a clear June day, passing clouds, a small spring roof with and without a phase switch, a home battery that comes first, a battery held at night, and a weekend that waits for a sunny forecast. A run fails when the current changes more than 12 times in an hour, the car is started more than 8 times, it is not ready, or *Only sun* takes more than a tenth from the grid.

## [2.2.0b2] - 2026-11-09

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **The Home tab** in the panel, when a shared supply is set up: the grid, the house and the cars with the current flowing between them, how much of the limit is in use, and a timeline of who gets the current through the night, with a line on why.
- **Easee chargers** are controlled through Easee's own action: pick any sensor of the charger as its charging current (no number is needed). EV Planner sets the charger's current with a time limit of 30 minutes and sends it again every 15, so the charger goes back to its own setting if Home Assistant stops.
- **The guard** (options, *Shared supply*, off by default): with a meter and a current setting, EV Planner watches the meter and turns the cars down at once when the house and the cars draw more than the limit, the last in line first, and lets the plan raise them again after two minutes. If the meter stops reporting, the cars go to the least they can take until it is back. It is not a fuse: leave it off if an Equalizer or the charger already balances the load.

### Development
- The simulator runs nights without an Equalizer, where only the guard turns the cars down: a house with a washing machine, a dryer, a kettle and a water heater during the night, the same with Easee's cloud delay, a meter that drops out for 40 minutes, and the same night without the guard for comparison. A guard that leaves the house over the fuse for more than two minutes after the delay, or changes a car's current more than 12 times in an hour, fails the run.

## [2.2.0b1] - 2026-11-09

Beta: only those who show beta versions in the Marketplace get it.

### Added
- **Shared supply: several cars behind one fuse** (options, *Shared supply*). Set the most the house may draw per phase (e.g. 23 A on a 25 A supply, or the circuit the chargers share), the phases, and a meter if you have one (current per phase, from a HAN/P1 reader, a Shelly EM or an Equalizer). The plugged-in cars are then planned together under the limit, a slot at a time, cheapest first. The house comes first: what it is expected to draw is taken from the limit, learned from the meter hour by hour, apart for the cheap hours (a heat pump on a price plan runs then); without a meter, a fixed reserve.
- **Must have and priority** per car: every car first gets what it must have by its ready-by time, then the cars fill up by priority (*Normal* or *First*). Asking for 100 % makes it a must.
- **Charging current:** a car or charger with a current setting (the car's charging amps, the charger's current limit) is told how many amps its share is in each slot. A charger that can only be switched on and off takes its turn instead.
- **An hour to spare:** on a shared supply a plan aims to be done an hour before the ready-by time, so the house can take what it needs on the way; the last hour catches up.
- The panel shows each car's share and what the house is expected to draw, and says when there is not enough current for the whole target.

EV Planner plans under the limit; it does not protect the fuse. A charger's own load balancing (an Easee Equalizer, say) does that, and when it turns a car down, the next plan follows the car's measured speed.

### Development
- The simulator runs two cars behind one fuse with an Equalizer: a house with room for both, a heat pump that runs in the cheap hours, and a night with too little for both (the first car first, the other its must).
- The release workflow publishes beta versions as pre-releases.

## [2.1.2] - 2026-11-09

### Fixed
- **The price ceiling in the panel on a phone:** the choice between a fixed price and the average + % sits under the rule as two buttons, with the value next to them, instead of squeezing the text into a narrow column.

## [2.1.1] - 2026-11-09

### Added
- **A price ceiling that follows the prices:** instead of a fixed price, the ceiling can be the average price up to the ready-by time plus a percentage (switch *Price ceiling: average + %* and number *Price ceiling above average*). On a dear day it rises with the prices, so the car still charges; on a cheap day it falls. Before, this took an automation (from the community).

## [2.1.0] - 2026-11-09

### Added
- **History per plug-in.** With a plug sensor, a charge goes to the history when the car is unplugged (for two minutes): one entry with its charging periods and charging time, instead of one entry per pause and small "49 % → 49 %" entries. Without a plug sensor, a blip joins the next charge or is left out.
- **The charging curve.** The speed is learned per band of the charge level, so a plan to 100 % gives a car that slows down near the top the time it needs.
- **A learned margin.** A morning the car was not quite ready makes the next plans finish earlier (in quarters, at most an hour); three mornings on time bring it back.
- **Morning receipt and warnings** (on by default): at the ready-by time, how it went; and a warning, with *Charge now*, when a plugged-in car cannot reach its target in time.
- **Prefer early:** the plan that is done soonest within a few øre per kWh of the cheapest (from the community).
- **Top up before departure:** to a level at the cheapest prices, the rest just before the ready-by time (from the community).
- **A target per weekday** in the week plan.
- **ENTSO-e, GE-Spot and generic price sensors** (lists with a start and a price), with cents per kWh turned into the currency. The panel says when prices have stopped, have holes or look like øre/cents.
- **A plan when prices do not come:** waiting for prices, a car with a ready-by time charges just in time anyway if they never arrive.
- **Other country** in the setup: everything works outside Denmark; only the guest's license plate lookup is Danish.
- **Add a car from its device:** its charge level, limit, plug, charging, location, power and charge switch are found and filled in.
- **Panel:** a line to read at a glance, *why* the car does what it does now, when it really charged in the price graph, *Simple / Smart / Expert*, the learned curve, margin and last morning, and periods in the history.

### Changed
- **The first night:** before a car has shown its speed, the estimate leaves 10 % for charging losses (11 kW and 77 kWh is 12.9 %/h, was 14.3 %/h), so a first night no longer ends a few percent short.
- **A plan does not move for a few øre:** a new price or reading keeps the plan from before unless a new one saves more than 0.50 (or 2 %).
- **Commands that do not take** are sent again after 6 and 12 minutes before a problem is reported, then now and then; at most 12 per car per hour.
- **A car that does not charge again after a pause** in its plan is learned (the second time) and then charges in one go; *Try again* on its page forgets it.

### Fixed
- **Guest bill with a plan in two periods** (from the community): a charger that says "no car" while charging is paused no longer ends the guest; *Plan again* or *Charge now* while the guest charges keeps what was charged on the bill; unplugging without an energy meter bills the share that was charged, not the whole plan. The bill lists the periods.
- **Energy of a short charge:** a charge of a few seconds no longer counts a whole minute.
- **The night the clocks go back:** a charge through the repeated hour is counted in full (time that passed is measured in UTC).
- **A charge without prices holds still:** its end no longer moves a few minutes every time the charge level rises.
- **A plug that blinks while the car charges** (reads unplugged for a moment) no longer drops the plan and pauses the charge: while charging, an unplug counts after two minutes.

### Development
- **A simulator** (`sim/`) runs nights through EV Planner minute by minute against a simulated car (charging curve, sensors that drop out, a car that does not start again after a pause), checks the rules that must never break, and compares with 2.0.1 on every push.

## [2.0.1] - 2026-11-08

### Fixed
- **Dashboard cards were as tall as the screen** (since 1.2.3). The cards share the panel's style, and the rule from 1.2.3 that makes the panel fill the screen reached the cards too. It now applies to the panel only; the panel still scrolls with the mouse wheel.

### Changed
- **HACS is the Marketplace** in Home Assistant 2026.11, and EV Planner is in its catalog: install it under *Settings → Marketplace* (search *EV Planner*). The README, the button and the texts say Marketplace; no custom repository is needed.

## [2.0.0] - 2026-11-05

### Changed – read this when you update from 1.x
- **New domain: `ev_household_planner`** (it was `ev_planner`, which another integration in HACS' default list uses, installing to the same folder). The name EV Planner, the panel, the dashboard cards, the home-screen app and the entity ids stay the same.
- **Moving from 1.x:** update in HACS and restart; EV Planner 1.x goes on working. Then add EV Planner under *Settings → Devices & services*: it offers to move the 1.x household with everything in it – setup, cars, chargers, settings, plans, history, learning, photos – and the entities with their entity ids, so dashboards and automations that use them go on working. Delete `config/custom_components/ev_planner` afterwards and restart; a repair reminds you while it is there.
- **Actions** are now `ev_household_planner.*` instead of `ev_planner.*`: change automations and scripts that call them. The blueprint picks the new domain's sensors.
- Installation through HACS search comes first in the README; the custom repository is the fallback.

### Rolling back
- Install 1.2.3 again in HACS: until the household is moved, 1.x is untouched.

## [1.2.3] - 2026-11-04

### Fixed
- **Scrolling with the mouse wheel in the panel on a PC** (#6). In Home Assistant's sidebar the box around the panel has no height of its own, so the panel grew with its content and the page scrolled instead of the panel; on a PC the mouse wheel then did nothing, only dragging the scroll bar worked. The panel now fills the screen, and its content scrolls under the header as intended. A new page also starts at the top again.

### Changed
- HACS installs EV Planner from the release zip, so the downloads are counted. The README shows the downloads and a Buy Me a Coffee link.

## [1.2.2] - 2026-10-29

### Fixed
- **A charge no longer starts and stops every few minutes.** A plan made again in the middle of a minute could only begin at the next minute, so a period that had begun moved on a minute each time the plan was made again, and the car was switched on for a few seconds every three minutes. A plan now begins from the minute that is running.

### Changed
- **Charging is planned in whole quarters of an hour**, like EV Smart Charging: no period of a minute or two, and a little to spare for the time a car takes to start. A car stops by itself at its limit, so the quarter it does not need in full costs nothing. Plan cost and energy are for the planned time.

## [1.2.1] - 2026-10-28

### Fixed
- **A restart no longer pauses a charge.** The plan is stored, so a car charging when Home Assistant restarts (for example for an update) goes on in the plan it was charging in. Before, the plan was made again and could only start at the next whole minute, so the car was paused for a minute or two and a "paused" message was sent.
- While a car's own sensors are unavailable (its integration is starting), a charge going on is neither ended nor reported as paused.
- **The "paused" message is removed when the car charges again**, so it never stays on the phones while the car charges.
- **Learning:** a falling charge level starts the measurement over completely. Time a car was active without charging (warming up from the battery) no longer counts towards the next learned speed.

## [1.2.0] - 2026-10-24

### Added
- **EV Planner learns how fast each car charges.** Plans are made from the charging speed in % per hour that the car shows, like EV Smart Charging, instead of from the battery capacity, the charging power and a guessed efficiency. A charge in which the level rose at least 30 % teaches the speed, measured over the time the car actually charged; a new charge moves it 30 % of the way. Once a charge has risen 30 %, the plan follows the speed it shows. Until a car has shown anything, the charging power against the battery capacity is the estimate. The status sensor shows `charge_speed`, `charge_speed_source` and `charge_speed_learned_from`, and the panel shows the speed under the car.
- **Charging power sensor** (optional) for a car: its own charging power in kW. EV Planner learns the power from it (`charge_power`, `charge_power_source`) and counts the energy per month with it.

### Changed
- The energy and cost of a plan are the charging time at the charging power.
- A car imported from EV Smart Charging starts with its speed in % per hour. Its charging power is no longer worked out from that speed with an assumed 75 kWh battery, which gave cars too high a power.
- Changing a car's battery capacity or charging power in its setup starts learning over.

### Removed
- **Charging efficiency**, for cars and the guest, with `number.<car>_charging_efficiency` and `number.guest_car_charging_efficiency`. The speed the car shows includes its losses. The entities are removed on update.

## [1.1.1] - 2026-10-24

### Fixed
- **Finish in one go only keeps clear of a car that is plugged in.** 1.1.0 also kept clear of the periods of a car at home without a cable, which on a charger with one cable stopped the car that is plugged in from finishing. Now the car that is plugged in charges in its own plan, as before.

## [1.1.0] - 2026-10-24

### Added
- **Finish in one go** (*Lad færdig i ét stræk*), per car under *Rules*, and as `switch.<car>_finish_in_one_period` and `number.<car>_one_period_price_difference`: when charging on now, or in one period, costs at most the set amount more per kWh than the cheapest plan (0.05 by default), the car charges in one go instead of stopping at dawn and finishing the next night for a few øre less. The plan says so, with what it costs more. It never takes the periods another car plugged in on the same charger has planned.

### Changed
- When a plan ends, the car is planned again before EV Planner acts, so a car that goes on charging is not paused and started again in between.

## [1.0.0] - 2026-10-23

The first stable version, for HACS' default list. Nothing changed since 0.8.0: settings, plans and history carry over, and 0.8.0 can be installed again.

## [0.8.0] - 2026-10-23

### Added
- **Cards for your own dashboards**, included in the integration – no resource to add, nothing to install in HACS. Under *Add card* (search *EV Planner*), with a visual editor:
  - **Household:** all cars, the guest and the chargers on one line, with charge level and status.
  - **Car:** one car with battery, target, when it charges, cost and savings.
  - **Car, large:** the car card from EV Planner's overview, with the price clock and the mode buttons, which work on the card.
  - **Guest:** *Add guest*, then the plate, the car, the plan and the cost, with *Stop charging* and *Bill*.
  - **Charger:** what it is doing, for whom, and who is next.
  - **Bubble:** a car, the guest or a charger as one Bubble Card button, with Bubble Card's measures and `--bubble-*` variables: the charge level fills it like a slider, with the target marked, and sub-buttons for the cost and the mode (a menu with *Smart*, *Charge now*, *Pause*, *Off*), *Add*/*Stop*/*Bill* for the guest and the power for a charger.
  The cards use the panel's own drawing and texts, so they look and update exactly like it, and all cards on a page share one connection.
- **The cards and the pop-up follow the theme:** Home Assistant's card and dialog variables, Bubble Card's variables (also for the pop-up, so it matches Bubble pop-ups), and Theme Studio's glass blur, raised surface, chip radius and pop-up border and shadow.
- **A pop-up from every card** (`tap_action: popup`, the default) with the page of that car, the guest or the charger: price clock, battery with handles, ready by, weekly plan and plan type for a car, and everything for the guest. It is Home Assistant's own dialog, so it opens above everything, also inside a Bubble Card pop-up, and closes with the back button or by pulling it down. `tap_action: panel` opens EV Planner on that page instead.
- **A page per charger** in the panel (tap its name on the overview): what it is doing, who is next and the cars that use it.
- **Addresses for the panel's pages:** `/ev-planner/car/<id>`, `/ev-planner/charger/<id>`, `/ev-planner/guest`, `/ev-planner/history`, `/ev-planner/settings`. The address follows what is shown, so a reload or a link opens the same page. In the home-screen app: `app.html#car/<id>` and so on.

### Fixed
- **The home-screen app no longer moves on iPhone.** Tapping a time or number field on a car's page (14 px text) made iOS zoom in, after which the whole page could be dragged around. Fields are now 16 px on touch screens, the app cannot zoom, the page itself never scrolls or bounces – only its content scrolls – and pull to refresh only starts at the very top, not when you scroll back up.

## [0.7.6] - 2026-10-21

### Fixed
- **The plan in a message names each charging period.** A plan in two parts read *tomorrow 04.00-14.00*, which looked like ten hours of charging. It now reads *tonight 04.00-04.41 and tomorrow 12.00-14.00* (*i nat … og i morgen …*); hours after midnight are *tonight* when it is afternoon or evening.
- **Status *Charging* when the car charges anyway.** A car that charges while EV Planner waits (started from the charger's or the car's app, or a car EV Planner does not control) showed *Planned*; it now shows *Charging*.

## [0.7.5] - 2026-10-21

### Fixed
- **A charge without a deadline no longer waits for tomorrow's forecast.** Without a deadline the plan looked 24 hours ahead from *now*, forecast prices included. After midnight the window reached a little further into the (cheaper) Carnot forecast for the next night every few minutes, so the start crept later and later, and at 02:53 the rest of the charge was moved to the next night: the car stopped at 73 % instead of 100 %. A plan without a deadline now only uses published prices, and its window ends on a whole price slot, so it no longer creeps. With a deadline after the published prices, forecasts are still used to reach it.
- **"Charged" message when a charge stops early.** A charge that stops before the target now says *Paused at 73 % of 100 % … Charges on tomorrow 04.28-05.53* instead of *Charged to 73 %*.

## [0.7.4] - 2026-10-20

### Fixed
- **Icons on iPhone notifications.** iOS draws the icon as a glyph on a round coloured badge, and both were sent in the same colour, so only a coloured circle showed. The glyph is now white.

### Added
- **Language of notifications** under *Settings → Notifications*: automatic (Home Assistant's language), Danish or English, so a household can get Danish messages with Home Assistant in English. `sensor.<car>_summary` (the line for phone widgets) follows it too, also when it shows the car's status in words.

## [0.7.3] - 2026-10-20

### Fixed
- **The wand no longer spoils photos.** Cutting a background left a dark (or light) rim around the car and frayed, speckled tyres and shadows. The cut now follows a smoothed outline, softens the edge and takes the background's colour out of it, and drops loose specks.

### Added
- **Undo for a cut-out.** The photo as uploaded is always kept: an arrow on the photo brings it back, and the wand always works from it, never from an earlier cut-out. A new photo with a plain background is saved as it is, and its cut-out is shown, with the arrow to go back.
- `ev_planner/restore_image` websocket command, and `image_original` on each car and charger in `ev_planner/state`.

## [0.7.2] - 2026-10-20

### Fixed
- A photo with a transparent background came out black: photos were always saved as JPEG. Transparency is now kept (PNG).

### Added
- **Photos look good on any card:** a plain background (black, white or any one colour) is removed when a photo is added, the car or charger is trimmed to fill the frame, and photos sit on a soft "studio" background in light and dark themes. A wand on the car's photo removes the background of a photo that is already there (the original is kept in Home Assistant).
- Car photos are shown wide, like cars.

## [0.7.1] - 2026-10-19

### Added
- `binary_sensor.<car>_charge_now` now has every attribute of EV Smart Charging's charging sensor (`current_price`, `ev_soc`, `ev_target_soc`, `charging_number_of_hours`, `opportunistic`), so dashboards made for EV Smart Charging work by changing the entity.

## [0.7.0] - 2026-10-19

### Added
- **Plug-in reminder, your way:** choose the **days** (e.g. only Sunday to Thursday), **repeat** it every so many minutes while the car is still not plugged in (at most 3 repeats a day), and for *only at a low price* **how far ahead** to look for the cheap hour (1–48 hours).
- **Phones per car:** choose which of the household's phones get the messages about each car (reminder, live notification, charged, problems). All of them by default.

### Changed
- **Charging away from home is never touched.** With an *at home* entity, an unknown or unavailable location now counts as away, so a charge on the road is not paused when the car's location sensor drops out.

## [0.6.0] - 2026-10-19

Everything a typical Node-RED / EV Smart Charging setup does around the car is now in EV Planner itself.

### Added
- **Checks that a pause takes, too:** when a car keeps charging after it was paused (for example a car that starts by itself when plugged in, while its switch already says off), EV Planner pauses it again after a few minutes and then reports it: "... should be paused, but it is still charging".
- **Plug-in reminder only at a low price:** an option (switch and number per car, and in the panel) to remind only when the cheapest price of the coming day is below a limit. The reminder now also tells the cheapest price and when it is.

### Changed
- A car that is (nearly) full and does not draw power is not reported as a charging problem.

## [0.5.1] - 2026-10-19

### Added
- **Stop the guest's charge:** while the guest charges, *Charge now* turns into *Stop charging* (also a button entity and `ev_planner.guest_stop`). What was charged goes to the history, marked *Stopped*, and the charger stays paused for the guest car until it is unplugged – or, without a plugged-in sensor, until the charge would have ended. New guest status *Stopped*.

## [0.5.0] - 2026-10-19

### Fixed
- A car without a ready-by time planned with Energi Data Service's week-long price forecast and could pick next Sunday. Without a deadline a car now looks at most 24 hours ahead, a published price always wins over a forecast for the same hour, and opportunistic charging only looks at published prices.

### Added
- **Battery capacity from the car:** an optional sensor (kWh, Wh or MWh) replaces the number from the setup while it has a value. Every car is still set up the same way.
- **Guest *Charge now*:** charges the guest car right away to its target, whatever the price, with the charger, meter and history working as for a plan (button, panel and `ev_planner.guest_charge_now`).
- **Photos** of cars and chargers in the panel, stored with Home Assistant's image upload and shown as the entity picture of the car's status and the charger's control sensor.
- **Chargers by brand and model:** pick the charger's device and/or one of about 40 known chargers; EV Planner fills in the power, switch, energy meter and plugged-in sensor, and the panel draws the kind of charger.

## [0.4.0] - 2026-10-19

The first release. It contains all four planned milestones.

### 0.1 – Foundation: plans for your own cars
- A household (one config entry) with **cars and chargers as subentries**: *Add car* and *Add charger* on the integration's page.
- **Start a car from EV Smart Charging**: sensors, charge switch and settings are copied; EV Smart Charging is not changed.
- EV Guest's planner for each car: cheapest one period or cheapest periods before the deadline, minute by minute, with charging losses, cost and savings.
- Status, plan, cost, savings and a *Charger control* sensor per car; `binary_sensor.<car>_charge_now` with `charging_schedule` and `raw_two_days` like EV Smart Charging.
- The **EV Planner panel** in the sidebar and as a home-screen app, with the new logo and icon.

### 0.2 – Control and EV Smart Charging's rules
- **Who starts and stops charging, per car:** the car, the charger, or neither (plan only).
- Modes: Smart, Charge now, Pause, Off.
- Minimum level, price ceiling, charge at a low price, charge at a low battery, opportunistic charging (lower the ceiling, or follow the last known price), earliest start, keep the charger on.
- A car that starts by itself when plugged in is paused right away; a charge started by hand is left alone.
- **Checks that charging started**, tries once more, then reports it (`binary_sensor.<car>_charging_problem` and a message).
- Blueprint *EV Planner – charger follows the plan*.

### 0.3 – The guest
- EV Guest's guest flow on a chosen charger: license plate lookup, plan, bill and history.
- **Sharing a charger:** the guest has it during the guest session; among the household's cars the one that must be ready first plans first.
- `sensor.<charger>_charger_control` says what each charger should do, and for whom.

### 0.4 – Everyday
- **Ready by per weekday**, and **trips from a calendar** (with a target such as "90 %").
- **Plug-in reminder** with *Charge now* / *Follow the plan* buttons, **live notifications** while charging (iOS Live Activities, Android Live Updates), and a **message when charged** – all with icons.
- **iOS widgets**: `sensor.<car>_summary`, and an option to refresh widgets when a status changes.
- Energy, cost and sessions per car and month.
