# Funktioner, der ikke må gå tabt

Brugerens krav 26/11: ingen funktion må forsvinde, når ugeplanen bygges om (`handoff/UGEPLAN.md`). Hver funktion
har en test, som skal bestå før og efter. Kommer der en funktion til, eller mangler en test, skrives den ind her.
Andre kort end Bilernes uge, bilens Afgange og Læring · Opladning ændres ikke uden at spørge brugeren først, med
et billede af løsningen.

| Funktion | Hvor | Test (`tests_frontend/behaviour.test.mjs`, hvis ikke andet står) |
| --- | --- | --- |
| Smart, Lad straks, Pause, Sluk | bilens side | "a mode button stores the mode at once"; "on Pause the clock does not say it charges now…" |
| Rullemenuen: Week plan og husstandens afgange (Morning, Midday, Afternoon, Evening, Tomorrow afternoon, Weekend) | bilens side | "the household's departures: your own is added, changed and in every car's dropdown"; "with a preset as the next departure, the battery's handle sets that preset's target, and the week plan says it is off until then" |
| Holiday | bilens side | "Holiday waits for its day home: the picker is not drawn away while the car's state comes in" |
| "Use the forecast" / "Known prices" | bilens side | "a plan on the price forecast says so, and a button makes it from the known prices" |
| Batteriets håndtag sætter dagens mål (Fast), Auto indtil det flyttes | bilens side | "the battery's handle moves the week plan's own target of the day, and says so"; "a car Insight steers: the target is Auto until it is moved, then Fast for that day…"; "the handle goes below the battery…" |
| Batteriets håndtag på en dag, Insight har sat (valg A, 2.5.0b99): datoen bliver en Afgang med Insights tid | bilens side | "Insight steers: the battery's handle on a day Insight has set makes that date a departure of one's own, at Insight's time" |
| Dagens tre valg, når Insight styrer: ✦ Insight, Ingen afgang, Afgang | Biler, bilens Afgange | "Insight steers: a day is Insight's, without a departure, or a departure of one's own; a target belongs to a departure"; "without Insight the day's editor is as it was: no departure, the usual time, or another" |
| Målets trin | bilens side | "the steps of the target move at once when another is chosen" |
| Dagens editor: klar kl., mål, gælder, klima | Biler, bilens Afgange | "Cars opens with tonight as in Learning and the cars' week; a day opens its editor: ready by, target, applies and climate" |
| Ugens klima pr. dag og temperatur | bilens Afgange | "the week plan's climate: on or off for the day, and its temperature"; "the climate's sheet is closed by a swipe down…" |
| Engangsafgang | bilens side, I aften | "with a one-off departure, tonight follows the car's own plan, not the week plan that does not know it" |
| I aften | Biler | "I aften tells the night, each car its next departure, and today's goal after the morning (2.5.0b84)"; "tonight's boxes show every car, one that is out says so…" |
| Lyn-menuen | alle sider | "the quick menu: Lad nu to a level for one car, the climate and the next departure a tap away"; "the quick button is on every page…" |
| Ugeplanens næste ladninger | Forside, bilens side | "the week plan's next charges on Home and on a car without a plan of its own" |
| Ugen mandag–søndag og næste uge (kun når Insight styrer) | Biler, bilens Afgange | "without Insight Bilernes uge is seven days from today, with no week to choose"; "Insight steers: Bilernes uge and a car's departures show Monday to Sunday, and the next week" |
| Samme perioder på alle skærme, når Insight styrer (2.5.0b101): ugeplanens ladninger er dem, laderen følger | Forside, Biler, bilens side, Læring | `tests/test_insight.py::test_the_cable_decides_who_charges_now_and_every_screen_has_the_cars_own_periods` |

Planlægningen bag funktionerne er dækket af `tests/` (bl.a. `test_one_plan.py`, `test_insight.py`,
`test_weekplan.py`, `test_quarters.py`, `test_freeze_without_insight.py`, `test_freeze_supply.py`).

**Kendt sammenstød, som brugeren skal spørges om (b98):** batteriets håndtag gør i dag dagens mål til Fast, også på en
dag uden egen tid. Efter beslutningen "et mål hører til en Afgang" skal det afklares, hvad håndtaget gør på en dag
med ✦ Insight. Batteri-kortet er et andet kort: spørg med et billede.
