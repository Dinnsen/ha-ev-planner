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
| Lad ved lav pris i trin (2.5.0b110, regel 18): "Til" og op til fire trin mere, kun når reglen er slået til; teksten ved en ladning siger prisen og trinnet | bilens Regler, bilens side, Forside | "Lad ved lav pris in steps: Til and the steps under the rule while it is on, a step added and removed, five at most (2.5.0b110)"; "a charge at a low price says the price and the step, the same on Forside and the car's page (2.5.0b110)"; `tests/test_rules.py::test_low_price_steps_without_insight` |
| Samme perioder på alle skærme, når Insight styrer (2.5.0b101): ugeplanens ladninger er dem, laderen følger | Forside, Biler, bilens side, Læring | `tests/test_insight.py::test_the_cable_decides_who_charges_now_and_every_screen_has_the_cars_own_periods` |
| Toppen og menuerne fri af telefonens statuslinje, i begge layouts og hver måde panelet åbnes på, aldrig rykket ned to gange (2.5.0b107) | alle sider | "the top bar is never under the phone's status bar, in either layout, and never pushed down twice (2.5.0b107)" |
| Knappen tilbage til Home Assistant (`?home`) på hver side og fane, også Udseende (2.5.0b107) | alle sider | "the button back to Home Assistant is on every page and tab once it is shown (2.5.0b107)" |
| I companion-appen kun knappen tilbage til Home Assistant med `?home`; i en browser også med skjult sidebjælke/kiosk (2.5.0b107) | alle sider | "in the companion app the button back to Home Assistant comes only with ?home; elsewhere also with the sidebar hidden (2.5.0b107)" |
| Rullemenuen som select pr. bil (`select.<bil>_trip`): viser turen fra panelet, og et valg gør det samme som i panelet; Ferie kræver sin dag hjem (2.5.0b108) | Home Assistant | `tests/test_trips.py::test_each_car_has_its_trip_as_a_select_both_ways`; `tests/test_trips.py::test_the_trip_select_has_your_own_departures_and_the_holiday_needs_its_day` |
| Easee: Pause med strømgrænse pr. lader (fra som standard): pause = 0 A, kontakten røres ikke, start giver strømmen tilbage, forsyningens strøm holdes (2.5.0b109) | Indstillinger → Steder | `tests/test_easee_pause.py` (alle fire); "Steder: Pause by current limit only for an Easee charger with a current, off until it is switched on (2.5.0b109)" |
| Tre tilstande (2.5.0b111): Classic (gemt som `simple`), Modern (`classic`, det gamle Classic) og Futuristic (`futuristic`), i den rækkefølge i hver vælger, fra profilmenuen og Indstillinger | alle sider | `tests_frontend/modes.test.mjs`: "the pickers show Classic, Modern and Futuristic in that order, in each mode"; "each mode's tabs and pages"; "switching modes keeps every setting" |
| Hvor man lander (2.5.0b111): intet valgt → husstandens `mode_default` (Classic for ny husstand og 2.3.x, Futuristic for 2.4/2.5-beta, besluttet én gang i `household.mode_default_of`); gemt Futuristic uændret; gemt gammelt Classic spørges én gang Classic/Modern (`ev_planner_mode_asked`) og er Modern til svaret | alle sider | `modes.test.mjs`: "nothing stored, a new household or one from 2.3 lands on Classic…"; "Futuristic stored is unchanged…"; "the old Classic stored is asked once…"; `tests/test_modes.py` (alle); `tests/test_upgrade.py` |
| Classic: Biler (bilkort, så Bilernes uge, intet I aften), Hjem, Gæst, Historik, Indstillinger som fane; ingen "Use the forecast" og intet om Insight, før ugeplanen styrer (`insight` og `insight_use`; kontakten "Lad ugeplanen styre" under Indstillinger → Indsigt slår begge til); så som Modern (Læring, ugeplanen). Læring alene viser intet. Ny husstand og 2.3.x får `insight_use` slået fra én gang | Classic | `modes.test.mjs`: "Classic's Biler is the cars, then the cars' week…"; "Classic's car page has no forecast control and nothing of Insight while it is off…"; "Insight steering is switched on in Classic's Indstillinger"; "learning alone shows nothing of Insight in Classic" |
| Færre beskeder for en ny husstand (2.5.0b112): sat i, kvittering, beskeder når bilen er ude og aftenstatus fra som standard; fejl, "når ikke målet" og spørgsmål om bil/lader til. En husstand fra før beholder sine (skrevet ind én gang, markør `messages_defaults_kept`); en bil tilføjet senere får de nye | Indstillinger → Beskeder | `tests/test_messages_defaults.py` (alle) |
| Læring slået til for alle én gang (2.5.0b112, markør `learning_on`); kun læring: styring, Insights aftenbesked og "Hvem vælger" som de virkede; slået fra igen bliver den fra | Indstillinger → Insight | `tests/test_messages_defaults.py`; `tests/test_modes.py`; `modes.test.mjs`: "learning alone shows nothing of Insight in Classic" |
| Pop-up om Insight, når ugeplanen sættes til at styre, fra hvert sted og i alle tre tilstande; samme bag "?" ved kontakten; knap til Hjælp og log; lukket styrer den stadig (2.5.0b112) | Indstillinger → Insight, Classics Indstillinger, Insights pop-up | `tests_frontend/steer-info.test.mjs` (alle) |
| Indlejrede kort, pop-ups og appen virker i alle tre tilstande | kort, app | `modes.test.mjs`: "the standalone app and the embedded pop-ups work in every mode" |

Planlægningen bag funktionerne er dækket af `tests/` (bl.a. `test_one_plan.py`, `test_insight.py`,
`test_weekplan.py`, `test_quarters.py`, `test_freeze_without_insight.py`, `test_freeze_supply.py`).

**Kendt sammenstød, som brugeren skal spørges om (b98):** batteriets håndtag gør i dag dagens mål til Fast, også på en
dag uden egen tid. Efter beslutningen "et mål hører til en Afgang" skal det afklares, hvad håndtaget gør på en dag
med ✦ Insight. Batteri-kortet er et andet kort: spørg med et billede.
