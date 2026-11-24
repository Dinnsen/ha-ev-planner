# Planregler

Reglerne for, hvordan EV Planner planlægger og fortæller om det. De er brugerens og må **aldrig ændres, slettes eller
omgås uden at spørge brugeren først**. Hver regel har en test, der vogter den. `tests/test_planregler.py` fejler, hvis
en regel her mangler sin test, eller testen ikke findes.

Baggrund: 24/11 2026 viste Forside, ugeplanen og bilens side tre forskellige planer for samme bil (37 %, 100 % og en
ladning kl. 06.27, som ikke kunne ske). Årsagen var to planlæggere: ugeplanen og bilens egen, som lagde sine egne
regler ovenpå. Se `handoff/HANDOFF.md`, b82.

## Regel 0 – Uden Insight ændres intet, og intet slettes

En husstand, der ikke lader Insights ugeplan styre (Insight slået fra, eller "Lad ugeplanen styre" slået fra), får
præcis de samme planer, mål og kommandoer som før. Ingen brugers indstillinger eller planer slettes eller overskrives
af en ny version. Slår man Insight til og fra igen, er alt som før.

- Test: `tests/test_freeze_without_insight.py::test_without_insight_nothing_changes`
- Test: `tests/test_settings_kept.py::test_every_setting_is_kept`
- Test: `tests/test_settings_kept.py::test_insight_on_and_off_again_leaves_the_plans`
- Facit: `tests/golden/without_insight.json` (lavet af 2.5.0b81). Ændres kun efter aftale med brugeren.

## Regel 1 – Én plan

Når ugeplanen styrer, er den den eneste, der vælger ladetimer. Bilens egen planlægger lægger kun ugeplanens timer for
det aktuelle ophold ud i kvarterer: samme mål, ingen andre timer. Undtagelse: en tur eller en kalender med eget mål
(den kender ugeplanen kun som et krav), men heller ikke den må bruge en anden bils timer (regel 2).

- Test: `tests/test_one_plan.py::test_tonights_case_one_plan_and_no_charge_in_the_other_cars_night`
- Test: `tests/test_one_plan.py::test_the_guard_finds_each_disagreement`

## Regel 2 – Kablet flyttes ikke i natten

Ved en delt lader er natten (det tidsrum, brugeren selv har sat under Insight) én bils. Den bil, der sidder i laderen,
når natten begynder, har den. Den anden bil får ingen ladetid i den nat, heller ikke af bilens egen planlægger.

- Test: `tests/test_weekplan.py::test_the_cable_is_not_moved_at_night`
- Test: `tests/test_weekplan.py::test_the_hours_that_are_another_cars`
- Test: `tests/test_one_plan.py::test_tonights_case_one_plan_and_no_charge_in_the_other_cars_night`

## Regel 3 – Ingen ladetid, der ikke kan ske

En bil vises ikke med en ladning i timer, hvor laderen er en anden bils. Kan et mål ikke nås, siger appen det
("planen når kun ≈X %"), i stedet for at vise en plan, der ikke kan udføres.

- Test: `tests/test_one_plan.py::test_tonights_case_one_plan_and_no_charge_in_the_other_cars_night`
- Test: `tests_frontend/behaviour.test.mjs` – "a Fast day the plan cannot reach says so"

## Regel 4 – Krav før ønsker

Rækkefølgen i ugeplanen: 1) hver bils minimum ved afgang, 2) faste dagsgrænser (Fast), ture og kalender, 3) ugens
behov, 4) billige ekstra timer. Minimum og Fast er krav: de nås også over prisloftet. De lægges ind *i* ugeplanen,
aldrig ovenpå bagefter.

- Test: `tests/test_weekplan.py::test_a_fast_days_target_is_a_requirement`
- Test: `tests/test_weekplan.py::test_the_price_ceiling_except_for_the_least`
- Test: `tests/test_insight.py::test_the_evening_which_car_and_the_hold`

## Regel 5 – Samme tekst alle steder

Forside-uret, "I aften", ugeplanen, bilens side og beskeder fortæller det samme om en bils næste ladning. De læser
alle ugeplanen, når den styrer (`_nextCharge` i panelet, `insight.next_charge` i beskeder).

- Test: `tests_frontend/behaviour.test.mjs` – "the same next charge on Forside, the car's page and I aften"

## Regel 6 – Ny plan ved ændringer

Ugeplanen laves om, når en bil kommer hjem, kører, sættes i eller tages ud (inden for et minut), når et mål eller en
indstilling ændres, og hver time.

- Test: `tests/test_insight.py::test_the_week_plan_hour_by_hour_and_what_it_hands_on`

## Regel 7 – Beskeder, når Insight vælger

Kun når brugeren har valgt "Insight" under Beskeder → Hvem vælger, og Læring er slået til. Ellers sendes alt som før
(regel 0). Beskeder at vide (sat i, aftenstatus, ladet, kvittering) samles til én "I aften" og én "I nat" for hele
huset, inden for brugerens tidsrum, højst tre om dagen, og en ny erstatter den gamle (samme tag). Det, der skal svares
på (hvem holder ved laderen, Insights spørgsmål), og fejl sendes straks; "når ikke målet" også i de stille timer.
Live-beskeder, mens bilen lader, røres ikke. Svaret "Behold" på Insights spørgsmål giver den bil nattens strækning i
ugeplanen; ubesvaret gælder regel 2.

- Test: `tests/test_curator.py::test_yesterdays_five_messages_become_three`
- Test: `tests/test_curator.py::test_jeg_vaelger_selv_is_unchanged`
- Test: `tests/test_curator.py::test_live_answers_and_problems_are_never_held`
- Test: `tests/test_curator.py::test_nothing_outside_the_households_hours`
- Test: `tests/test_weekplan.py::test_a_night_the_household_gave_a_car`
- Test: `tests_frontend/behaviour.test.mjs` – "Insight can choose the messages, between the household's own times, and shows what it sent"

## Vagten

Efter hver planlægning ser `guard_plans.PlanGuard` efter, at bilens plan og ugeplanen er enige (regel 1-3). Er de
ikke, kommer et kort på Forside ("Planerne er uenige"), en linje i tidslinjen ("VAGT: …") og en markering i
supportfilen (`plan_guard`). Kun når ugeplanen styrer (regel 0).
