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

Efter aftale med brugeren 28/11 lader "Lad ved lav pris" også uden Insight til "Til", når det er over målet (regel 18;
2.5.0b110). Før stoppede målet ladningen. Facit fik ingen ny linje, for ingen af dets situationer har "Til" over målet
ved en lav pris.

Efter brugerens beslutning 28/11 (2.5.0b112) slås Læring ("Log og lær", `insight`) til én gang for alle husstande,
også dem, hvor den var slået fra. Kun læringen: hvor den var fra, sættes "Lad ugeplanen styre" fra, Insights
aftenbesked fra og "Hvem vælger" til husstanden selv, som de virkede, mens læringen var fra. Ugeplanen styrer altså
ikke, og planerne er de samme. Slår husstanden læringen fra igen, bliver den fra (markøren `learning_on`). Beskeder,
der er fra som standard for nye husstande, skrives ind med den værdi, en husstand fra før havde (`messages_defaults_kept`).

- Test: `tests/test_messages_defaults.py::test_a_household_from_before_keeps_its_messages_and_a_car_added_later_gets_the_new_defaults`
- Test: `tests/test_messages_defaults.py::test_a_household_with_learning_and_steering_keeps_them`

Efter aftale med brugeren 28/12 (2.5.2b42) gælder beskedreglerne for alle husstande, også uden Insight: en bil
får kun en aftenbesked eller en påmindelse, når den skal i laderen i aften: under "Påmind under" (når påmindelsen
er slået til), eller når ugeplanen lader den inden for et døgn eller ikke når sit mål før bilens næste afgang uden
at lade i nat. Morgenens "husk i aften" svarer det samme. Ikke en bil, der er sat i, har sit mål, eller hvis lader en
gæst har i nat. Valgt "kun biler, der er sat i" sendes som før. En "i
aften"-besked, der blev holdt tilbage i de stille timer, smides væk og kommer ikke med i morgenbeskeden.

- Test: `tests/test_notifications.py::test_only_a_car_to_put_in_the_charger_tonight`
- Test: `tests/test_notifications.py::test_what_is_for_tonight_is_not_kept_for_the_morning`
- Test: `tests/test_notifications.py::test_the_evening_status_goes_at_its_time_also_when_the_car_is_plugged_in`

Med en forsyningsgrænse (load balancing) gælder det samme: uden Insight er den fælles plan under grænsen og den strøm,
den sætter, som før. Med Insight holder grænsen altid, huset først (2.5.0b92). Ugeplanen regner hver bil ved den del af
grænsen, den kan få (regel 41; 2.5.2b44).
Undtagelse, godkendt af brugeren 1/12 (GitHub #33; 2.5.1b2): en bil med "Én periode" beholder sin ene periode i
den fælles plan, så langt grænsen tillader. Før tog den fælles plan de billigste kvarterer og delte perioden.
- Test: `tests/test_supply_ha.py::test_one_period_stays_one_period_on_a_shared_supply`

Med vagtens måler, for alle husstande også uden Insight (godkendt af brugeren 30/12; 2.5.2b44): starter to biler i samme
minut, regnes en bil, der lige er startet og endnu ikke trækker strøm, ikke af målerens tal som husets: huset er
målerens tal minus de ladere, der trækker. (Før startede den anden bil, som om huset intet brugte: 12 + 12 A ved siden
af 3 A i huset på 25 A, til vagten skruede ned.)

- Test: `tests/test_idle_share.py::test_a_car_started_a_moment_ago_is_not_taken_off_the_meter_as_the_house`
- Test: `tests/test_freeze_supply.py::test_with_a_supply_limit_nothing_changes`
- Test: `tests/test_freeze_supply.py::test_with_insight_steering_the_supply_limit_still_holds`
- Facit: `tests/golden/with_supply.json` (lavet af 2.5.0b91). Ændres kun efter aftale med brugeren.

Undtagelser 1 og 2, godkendt af brugeren 20/12 (D15; 2.5.2b30), for alle husstande med og uden Insight: en sensors
fejl- og offline-tilstande er ukendt, aldrig "bil i", og Montas `disconnected` er offline (1); Mercedes' talstatus og
andre integrationers ord læses rigtigt (2). Se regel 31. En husstand uden sensorer på bil og lader er som før; facit er
uændret.

- Test: `tests/test_catalog.py::test_every_brand_map_reads_faults_as_unknown`
- Test: `tests/test_catalog.py::test_mercedes_numeric_states`
- Test: `tests/test_migration.py::test_the_plugged_in_lists_are_added_once_and_nothing_is_deleted`

Undtagelse 3, godkendt af brugeren 20/12 (GitHub #60; 2.5.2b31), for alle husstande med og uden Insight: bilens faser
læres kun af laderens egne starter, tre ens, og en bil får aldrig flere faser end sin lader (regel 32). Husets prognose,
lært mens en bil blev regnet på én fase ud fra det, der blev set før 2.5.2b31, ryddes én gang; intet andet slettes. En
husstand uden en grænse på forsyningen er som før; facit er uændret.

- Test: `tests/test_phases_learned.py::test_the_forecast_learned_with_one_phase_too_few_is_cleared_once_and_nothing_else`

Undtagelse 4, godkendt af brugeren 20/12 (D15; 2.5.2b32), for alle husstande: et stop, der afslutter ladningen, bruges
ikke som pause (regel 33). En husstand uden sensorer på bil og lader er som før; facit er uændret.

- Test: `tests/test_control.py::test_a_stop_that_ends_the_session_is_never_used_as_a_pause`

Undtagelse 5, godkendt af brugeren 20/12 (D15, D16; 2.5.2b32), kun med "Ny bil-genkendelse (beta)" slået til (fra som
standard): ingen klæbende "et andet sted" (#58); laderens "bil i" alene gør ikke husstandens bil sat i og hjemme; en
bil uden egen stiksensor tages ud med sin lader; "Styres ikke nu", hvor sensorerne ikke kan skelne; hold fra
tilslutningen; ingen spørgsmål; kommandoer sendes igen, når en enhed er tilbage (regel 34-37). Slået fra er alt som
før, og facit er uændret. Slået til giver husstanden i facit de samme planer og mål; kun "start igen" efter
kontrollen af, at bilen startede, sendes ikke igen (K4 erstatter den).

- Test: `tests/test_freeze_without_insight.py::test_without_insight_nothing_changes`
- Test: `tests/test_identify_ha.py::test_where_no_sensor_can_tell_the_setup_decides`

## Regel 1 – Én plan

Når Insight styrer, er ugeplanen den eneste plan (godkendt af brugeren 24/11 og 27/11; samlet til ét afsnit i
2.5.0b104). Den vælger de billigste timer med bilens lærte hastighed og buffer (regel 11), krav før ønsker (regel 4) og
prisloftet brugt én gang. Når den lægges, lægges hver bils ophold ud i kvarterer **én gang**, og laderen og alle skærme
(Forside, Bilernes uge, bilens side, Læring, beskeder) følger de perioder, til planen lægges igen (regel 6). Intet
regnes om imellem. Bilen stopper, når den har sit mål, og under 1 % fra målet startes den ikke. Er periodene brugt, og
bilen ikke nået målet, fordi den ladede langsommere, lægges planen igen én gang. En tur og en kalenderaftale er afgange
i ugeplanen med deres eget mål. Med "Sammenhængende" lægges tiden som én periode. Holdes laderen nede for huset
(forsyningsgrænsen), lægges opholdet ud igen ved den strøm, der er. Bag en grænse på forsyningen er hver time af
opholdet lagt ud ved bilens del af grænsen i den time; holdt nede til ikke under den følges perioderne (regel 41;
2.5.2b44). De sidste minutter af en time startes ikke for deres egen skyld. En ladning under 1 kWh giver ingen
"Ladet"-besked. En advarsel om, at bilen ikke når målet, står under Forside-uret.

Baggrund: 24/11 viste tre skærme tre planer; 26/11 stoppede ladninger før målet; 27/11 manglede en time i bilens plan,
og skærmene var uenige. Alle kom af, at bilens plan blev regnet om fra ugeplanens timer hvert minut.

- Test: `tests/test_quarters.py::test_the_week_plans_hours_in_quarters_and_nothing_chosen_again`
- Test: `tests/test_quarters.py::test_one_period_when_the_car_is_set_to_it`
- Test: `tests/test_quarters.py::test_what_was_charged_is_taken_from_the_hour_under_way_not_from_its_start`
- Test: `tests/test_quarters.py::test_the_hours_to_come_keep_theirs`
- Test: `tests/test_quarters.py::test_three_minutes_at_the_end_of_an_hour_are_not_started`
- Test: `tests/test_quarters.py::test_the_driving_within_a_stay_is_charged_for_and_not_taken_from_the_first_hours`
- Test: `tests/test_one_plan.py::test_tonights_case_one_plan_and_no_charge_in_the_other_cars_night`
- Test: `tests/test_one_plan.py::test_the_guard_finds_each_disagreement`
- Test: `tests/test_one_plan.py::test_the_week_plans_hours_are_not_cut_again_by_the_price_ceiling`
- Test: `tests/test_one_plan.py::test_no_start_for_less_than_one_percent_and_a_new_part_before_the_old_runs_out`
- Test: `tests/test_insight.py::test_the_cable_decides_who_charges_now_and_every_screen_has_the_cars_own_periods`
- Test: `tests_frontend/behaviour.test.mjs` – "a warning on Forside lies under the clock, not hidden behind it (2.5.0b86)"
- Test: `tests/test_weekplan.py::test_a_trip_later_the_same_day_is_a_departure_with_its_own_target`
- Test: `tests/test_solar_ha.py::test_a_sunny_forecast_lets_the_plan_wait_for_the_sun`

## Regel 2 – Bilen i laderen har laderen

Ved en delt lader. Når Insight styrer (godkendt af brugeren 27/11; 2.5.0b103 samler den gamle regel 2 og regel 17; de
fire første punkter og en bil uden fast lader godkendt af brugeren 30/12, 2.5.2b44):

- **Bilen i laderen har laderen, også natten, til brugeren flytter stikket.** Indtil husstanden har svaret "Jeg sætter
  X i", er aftenens nat bilen i laderens, så længe den er hjemme i natten, også når den ikke lader i den: planen
  regner aldrig med et kabel, som ingen har sagt, de vil flytte. En bil, der er hjemme uden kabel, lader ikke, mens en
  anden bil sidder i laderen og er hjemme. Timen, bilen i laderen kører i, er stadig dens: kablet sidder i den, til den
  er kørt (kører den kl. 7.30, lader en anden bil ikke kl. 7-8, før nogen har sagt, de sætter den i). En dag, bilen i
  laderen er hjemme hele dagen, beholder den kablet over midnat.
- **Nætterne på skift (brugeren 29/12).** Kan aftenens spørgsmål sendes (Insight styrer, der er telefoner, beskeden er
  ikke slået fra, bilernes dage er lært, og spørgsmålets tid ligger før natten), regner ugeplanen de kommende nætter på
  skift: de næste tre nætter (to ved tre biler) prøves sammen, og ugeplanen vælger den fordeling, der giver færrest
  afgange uden nok inden de nætter, der ikke er fordelt, derefter mindst for lidt, derefter den laveste pris for ugen;
  hver flytning af stikket skal spare mindst 3 kr. Bilen i laderen beholder altid en nat, den ellers selv kører uden
  nok efter, næste gang den kører. Kablet regnes flyttet fra spørgsmålets tid, rundet op til hel time (kl. 19.30: fra
  kl. 20), og aldrig før en periode i gang er slut (regel 15); en periode i gang, der løber ind i natten, gør natten
  til bilens. Kan spørgsmålet ikke sendes, regnes nætterne ikke på skift: bilen i laderen har laderen som i første
  punkt, og de nætter, den ikke lader i, går efter behov som før.
- **Spørgsmålet.** Vil nætterne på skift give aftenens nat til en anden bil, så den lader i natten eller i opholdet
  efter, mens bilen i laderen er hjemme, spørger Insight "Sæt X i laderen i aften: ugeplanen lader den til N % inden
  kl. …" med "Jeg sætter X i" og "Behold Y". Det sendes, når Insight styrer, også når Insights aftenbesked er slået
  fra; ved aftenbeskedens tid, eller senere samme aften, når en bil kommer hjem eller sættes i (eller EV Planner er
  startet igen); højst ét spørgsmål om aftenen for en lader, aldrig i natten, ikke for en nat, der er svaret for, og
  ikke til en bil, der har sit mål.
- **Svaret.** "Jeg sætter X i": natten er X's fra svaret og flyttes ikke igen, hvad ugeplanen end finder senere; de
  følgende nætter regnes på skift (kablet flyttet fra spørgsmålets tid). "Behold Y": natten er Y's. Ubesvaret er
  natten bilen i laderens (første punkt), så et ubesvaret spørgsmål koster intet ekstra. Et svar gælder kun den nat,
  der blev spurgt om, og kun til den er slut: et tryk på aftenens spørgsmål næste morgen gør intet.
- **En bil uden kabel lader ikke nu.** Vides den ikke at være sat til, får den ikke den time, der er nu; den får
  besked om at blive sat til og står som ventende, ikke som ladende. Kommer dens time, og kablet stadig ikke sidder
  i, lægges planen igen uden om den.
- **Kablet flyttes ikke i natten** (det tidsrum, brugeren har sat under Insight): en nat er én bils. Lader bilen i
  laderen ikke i natten, eller sidder ingen bil i, foreslår planen natten til den bil, der mangler mest, når den
  næste gang kører, men kun hvis den lader i den. Ellers er natten fri for den anden. En nat, husstanden selv har
  givet en bil (Insights spørgsmål), er dens.
- **En bil uden fast lader.** Når Insight styrer, hører en bil, hvis lader findes hver gang, til den lader, den bruger:
  den, den sidder i nu, ellers den, den er fundet ved flest gange af sine sidste 10 tilslutninger hjemme (ved lige
  mange den seneste). En bil fra før, der ikke har nogen talt endnu, tæller sine sidste ladninger hjemme ved laderens
  navn. Deler den laderen med en anden bil, gælder reglen og aftenens spørgsmål som ved en fast delt lader: bilen i
  laderen har den, og bilens påmindelse beder ikke om at tage stikket fra den bil, der sidder i; spørgsmålet kommer i
  stedet, medmindre en anden lader hjemme er fri (godkendt af brugeren 30/12). Sidder den ved en anden lader (fx en,
  hvis bil er væk), planlægges den dér. En ny bil, der ikke er fundet nogen steder endnu, planlægges som før, som om
  den havde sin egen lader. Uden Insight er intet ændret (regel 0); de fundne ladere gemmes, intet slettes. (30/12:
  tre biler, to ladere bag 16 A; Bil 3's påmindelse kl. 18 tog stikket fra Bil 2 hver aften, og Bil 2 manglede 80 kWh
  på en uge, mod 52 uden Insight.)

Om en bil under sit minimum skal lade med det samme, vælger brugeren under bilens regler ("Lad ved lavt batteri",
regel 14); ellers lades minimum i de billigste timer før afgangen. Uden Insight er det som før (regel 0): inde i
natten beholder bilen i laderen den, og før natten går den til den bil, der mangler mest.

Baggrund: 27/11 sad Mercedesen i laderen på 13 % med minimum 20 % fra 08.23 til 13.44 og ladede aldrig, fordi timen
hver gang gik til Teslaen, som ikke var sat til. Samme aften fik Teslaen natten, uden kabel og uden at lade i den,
og Mercedesen i laderen stod til kl. 7, dyrere end natten. (Regel 17 findes ikke længere; den står her.)

- Test: `tests/test_weekplan.py::test_the_cable_is_not_moved_at_night`
- Test: `tests/test_weekplan.py::test_the_hours_that_are_another_cars`
- Test: `tests/test_weekplan.py::test_the_night_goes_to_the_car_that_lacks_the_most`
- Test: `tests/test_one_plan.py::test_tonights_case_one_plan_and_no_charge_in_the_other_cars_night`
- Test: `tests/test_weekplan.py::test_the_car_in_the_charger_keeps_it_until_the_plug_is_moved`
- Test: `tests/test_insight.py::test_the_cable_decides_who_charges_now_and_every_screen_has_the_cars_own_periods`
- Test: `tests/test_weekplan.py::test_the_car_in_the_charger_has_the_night_it_charges_in`
- Test: `tests/test_weekplan.py::test_a_night_another_car_requires_is_not_kept_for_a_wish`
- Test: `tests/test_weekplan.py::test_a_car_without_the_cable_charges_only_in_a_night_it_is_given`
- Test: `tests/test_weekplan.py::test_waiting_for_the_answer_the_car_in_the_charger_keeps_tonight`
- Test: `tests/test_weekplan.py::test_waiting_for_the_answer_tonight_stays_with_the_car_in_the_charger_also_when_it_needs_nothing`
- Test: `tests/test_weekplan.py::test_the_nights_in_turn_keep_rule_2s_cases`
- Test: `tests/test_weekplan.py::test_the_nights_in_turn_do_not_starve_the_car_without_the_cable`
- Test: `tests/test_weekplan.py::test_a_car_home_all_day_keeps_the_cable_past_midnight`
- Test: `tests/test_weekplan.py::test_a_period_under_way_in_the_charger_is_not_cut_by_the_hand_over` (også regel 15)
- Test: `tests/test_weekplan.py::test_an_answered_night_is_never_moved`
- Test: `tests/test_insight.py::test_the_evening_asks_about_the_swap_when_the_week_plan_gives_the_night_to_the_other_car`
- Test: `tests/test_insight.py::test_the_swap_question_goes_also_with_the_evening_message_off_and_the_plan_waits_for_the_answer`
- Test: `tests/test_insight.py::test_the_nights_are_shared_in_turn_only_when_the_question_can_be_asked`
- Test: `tests/test_weekplan.py::test_the_car_in_the_charger_keeps_the_cable_in_the_hour_it_leaves_in`
- Test: `tests/test_insight.py::test_a_late_answer_to_the_swap_question_is_not_the_next_nights`
- Test: `tests/test_found_charger.py::test_the_charger_found_counts_once_for_each_plug_in_and_is_kept_over_a_restart`
- Test: `tests/test_found_charger.py::test_the_charger_it_uses_is_the_one_it_was_found_at_the_most`
- Test: `tests/test_found_charger.py::test_steered_a_car_found_each_time_shares_the_charger_it_uses`
- Test: `tests/test_found_charger.py::test_steered_a_car_at_another_charger_now_is_planned_at_that_one`
- Test: `tests/test_found_charger.py::test_the_household_counts_the_charger_a_car_found_each_time_is_found_at_and_keeps_it`
- Test: `tests/test_pairing.py::test_the_charger_a_car_found_each_time_uses_is_at_home_and_a_free_one_still_gets_the_reminder`

## Regel 3 – Ingen ladetid, der ikke kan ske

En bil vises ikke med en ladning i timer, hvor laderen er en anden bils. Kan et mål ikke nås, siger appen det
("planen når kun ≈X %"), i stedet for at vise en plan, der ikke kan udføres.

- Test: `tests/test_one_plan.py::test_tonights_case_one_plan_and_no_charge_in_the_other_cars_night`
- Test: `tests_frontend/behaviour.test.mjs` – "a Fast day the plan cannot reach says so"

## Regel 4 – Krav før ønsker

Rækkefølgen i ugeplanen: 1) hver bils minimum ved afgang, 2) faste dagsgrænser (Fast), ture og kalender, 3) ugens
behov, 4) billige ekstra timer. Minimum og Fast er krav: de nås også over prisloftet. De lægges ind *i* ugeplanen,
aldrig ovenpå bagefter. En tur uden sit eget mål (fx "Morgen") kræver det, bilen sigter efter den dag: dagens mål,
ellers bilens (2.5.0b115, godkendt af brugeren 29/11).

- Test: `tests/test_weekplan.py::test_a_fast_days_target_is_a_requirement`
- Test: `tests/test_one_plan.py::test_a_trip_without_its_own_target_is_a_requirement_in_the_week_plan`
- Test: `tests/test_weekplan.py::test_the_price_ceiling_except_for_the_least`
- Test: `tests/test_insight.py::test_the_evening_which_car_and_the_hold`
- Test: `tests/test_day_limit.py::test_a_restart_after_the_departure_does_not_raise_it`

## Regel 5 – Samme tekst alle steder

Forside-uret, "I aften", ugeplanen, bilens side og beskeder fortæller det samme om en bils næste ladning. De læser
alle ugeplanen, når den styrer (`_nextCharge` i panelet, `insight.next_charge` i beskeder).

- Test: `tests_frontend/behaviour.test.mjs` – "the same next charge on Forside, the car's page and I aften"

"I aften" handler om natten: bilen, der har natten, og dens ladning da; dagens ladninger står efter. Hver bils knap
på Forside viser næste afgang som i ugeplanen (et mellemmål småt under). Dagens kort viser efter morgenens afgang
målet for et ophold senere i dag, ellers "kørt". Prisgrafen viser ugeplanens ladninger, og dens mærke nattens
ladning ("billigst" når ingen bil lader om natten).

- Test: `tests_frontend/behaviour.test.mjs` – "I aften tells the night, each car its next departure, and today's goal after the morning (2.5.0b84)"

En ladning i flere dele fortælles som én, når delene ligger højst 3 timer fra hinanden (én nat: 23.00–23.30 og
00.00–05.00 er "lader 23–05"). Ligger de længere fra hinanden, er de hver sin ladning (brugeren 5/12, 2.5.2b2: søndag
07.00–07.45 og mandag 04.00–04.30 stod som "lader 07–04.30").

- Test: `tests/test_insight.py::test_the_cable_decides_who_charges_now_and_every_screen_has_the_cars_own_periods`

## Regel 6 – Ny plan, når noget sker

Ugeplanen laves om, når en bil kommer hjem, kører, sættes i eller tages ud (inden for et minut), når et mål eller en
indstilling ændres, når der er kommet nye priser, og når en afgang er passeret. Ikke hver time (2.5.0b98, godkendt af
brugeren 25/11: timens plan sænkede 26/11 kl. 00.00 Mercedesens mål fra 36 til 33 %, og ladningen kl. 03 forsvandt).
En plan, intet er sket med, laves om efter seks timer.

- Test: `tests/test_insight.py::test_the_week_plan_hour_by_hour_and_what_it_hands_on`

## Regel 7 – Beskeder, når Insight vælger

Kun når brugeren har valgt "Insight" under Beskeder → Hvem vælger, og Læring er slået til. Ellers sendes alt som før
(regel 0). Beskeder at vide (sat i, aftenstatus, ladet, kvittering) samles til én "I aften" og én "I nat" for hele
huset, inden for brugerens tidsrum, højst tre om dagen, og en ny erstatter den gamle (samme tag). Det, der skal svares
på (hvem holder ved laderen, Insights spørgsmål), og fejl sendes straks; "når ikke målet" også i de stille timer.
Live-beskeder, mens bilen lader, røres ikke. Svaret "Behold" på Insights spørgsmål giver den bil nattens strækning i
ugeplanen; ubesvaret gælder regel 2.

Efter aftale med brugeren 28/12 (2.5.2b42): "I aften" og Insights aftenbesked nævner kun de biler, der skal i laderen
i aften (som regel 0), og en gæst, der lader i nat; er der intet at gøre, sendes ingen. Insights aftenbesked siger
ugeplanens egen grund (målet og hvornår), når ugeplanen styrer.

- Test: `tests/test_insight.py::test_the_evening_which_car_and_the_hold`

Ved en delt lader sendes Insights spørgsmål om at flytte stikket, når Insight styrer, også når aftenbeskeden er slået
fra (brugeren 29/12, 2.5.2b44; regel 2): ved aftenbeskedens tid, eller senere samme aften, når en bil kommer hjem eller
sættes i, eller EV Planner er startet igen. Højst ét om aftenen for en lader, aldrig i natten. Det sendes igen, når
nattens bil ikke sidder i, og en anden bil gør, som i 2.5.2b41, men ikke til en bil, der har sit mål (2.5.2b42).

- Test: `tests/test_insight.py::test_the_swap_question_is_asked_when_a_car_comes_home_after_its_time_once_an_evening`
- Test: `tests/test_insight.py::test_the_swap_question_is_asked_after_a_restart_in_the_evening`

- Test: `tests/test_curator.py::test_yesterdays_five_messages_become_three`
- Test: `tests/test_curator.py::test_jeg_vaelger_selv_is_unchanged`
- Test: `tests/test_curator.py::test_live_answers_and_problems_are_never_held`
- Test: `tests/test_curator.py::test_nothing_outside_the_households_hours`

Når Insight styrer, uanset hvem der vælger beskederne (2.5.0b100, godkendt af brugeren 25/11): et ophold har én
besked, når bilen sættes i (planen), og én, når den er ladet. Et stop mellem to af planens perioder sender ingen.
Et stop, planen ikke fortsætter efter, fejl og "når ikke målet" sendes som før, og hver besked kan slås fra.

- Test: `tests/test_notifications.py::test_a_stop_between_two_of_the_week_plans_periods_sends_nothing`
- Test: `tests/test_weekplan.py::test_a_night_the_household_gave_a_car`

Insight lærer (2.5.0b85): "I aften" venter på en bil, der plejer at være hjemme inden natten (regel 8's
hjemkomst), højst til en halv time før natten. "Færre af denne slags" på "I aften"/"I nat" (eller valgt i
beskedcentret) sender dem kun, når der er noget at gøre. Stryges en af dem ofte væk (Android), spørger
beskedcentret – den skifter aldrig af sig selv.

- Test: `tests/test_curator.py::test_fewer_like_this_only_when_there_is_something_to_do`
- Test: `tests/test_curator.py::test_i_aften_waits_for_a_car_on_its_way_home`
- Test: `tests/test_curator.py::test_swiped_away_often_asks_about_fewer`
- Test: `tests_frontend/behaviour.test.mjs` – "Insight can choose the messages, between the household's own times, and shows what it sent"

## Regel 8 – Bilens placering går forud for mønsteret

Er bilen ude nu, regner ugeplanen den ikke hjemme, før den plejer at være tilbage fra en tur, der begyndte på samme
tid (samme slags dag, ±1½ time, mindst tre ture, medianen). Ved for få ture gælder ugedagens mønster fra næste time,
som før.

- Test: `tests/test_insight.py::test_a_car_that_is_out_is_not_home_before_it_is_usually_back`
- Test: `tests/test_insight.py::test_when_a_car_is_usually_back`

## Regel 9 – Dagens kørsel tælles én gang

Det, bilen allerede har kørt i dag, trækkes fra dagens behov: en tur senere i dag skal kun have resten. Afgangens
eget tidspunkt (07.30) er klar-tiden, ikke timen den falder i.

- Test: `tests/test_insight.py::test_todays_driving_is_counted_once`
- Test: `tests/test_insight.py::test_a_cars_own_limits_for_the_week_plan`
- Test: `tests/test_insight.py::test_a_time_in_the_hour_that_is_now_and_at_half_past_is_kept`

## Regel 10 – Kun kendte afgange

Insight regner kun med en afgang ved en klar-tid, en tur, en kalenderaftale, eller når bilen er væk i den time i mindst
lige så mange uger, som husstanden har valgt under "Hvor forsigtig" (2.5.0b91). Er bilen hjemme i en time, hvor den
kun nogle gange er væk, er det ikke en afgang, og der stilles ingen krav til den. En bil, der er hjemme nu, bliver
hjemme, til den vides at køre. (Baggrund: testerens bil sat i kl. 18.24 fik en afgang kl. 19 med Fast 80 % som krav og
ladede til 3,71 kr.; Teslaen fik et nyt "krav" hver time en tirsdag, den var hjemme.)

- Test: `tests/test_insight.py::test_a_car_home_now_stays_until_it_is_known_to_leave`
- Test: `tests/test_weekplan.py::test_only_known_departures_and_a_car_home_now_stays`

Er bilen hjemme i timer, hvor den plejer at være væk, er den ikke kørt som den plejer: resten af den blok er ikke en
afgang (2.5.0b101, godkendt af brugeren 27/11). Egne tider, ture og kalenderaftaler er stadig afgange. (Baggrund:
27/11 stod Teslaen hjemme en fredag og fik en afgang "i næste time" kl. 10, 11, 12, 13 og 14; hver time tog den
laderen fra Mercedesen og fik lagt en ny ugeplan.) Kun når Insight styrer.

- Test: `tests/test_insight.py::test_a_car_home_when_it_is_usually_out_is_not_said_to_leave_in_the_next_hour`

## Regel 11 – Fast og bilens grænse er lofter, og ugeplanen regner som bilen

Et Fast-mål er både krav og loft ved dagens klar-tid; når klar-tiden er passeret, er dagens krav slut. Bilens egen
ladegrænse er loft for ugeplanen (EV Planner hæver den kun til en tur). En tur senere i dag, der ikke er en klar-tid,
får en typisk dags behov, ikke hele den hårde dags. Ugeplanen regner med bilens egen lærte ladehastighed, bånd for bånd,
og med dens lærte buffer før hver afgang, som bilens egen planlægger gør (2.5.0b91), aldrig over den del af
forsyningens grænse, bilen kan få i timen, regnet i batteriet med samme hastighed (regel 41; 2.5.2b44). EV Planner hæver
bilens egen ladegrænse til en tur og til et trin i "Lad ved lav pris", mens trinnet lader, og sætter den tilbage
bagefter (godkendt af brugeren 28/11; regel 18; 2.5.0b110). Et Fast-mål ved dets klar-tid er stadig loft, også for et
trin.

- Test: `tests/test_weekplan.py::test_fast_is_a_ceiling_as_well_as_a_requirement_and_the_cars_own_limit_too`
- Test: `tests/test_weekplan.py::test_the_cars_own_speed_and_buffer`
- Test: `tests/test_weekplan.py::test_a_trip_later_today_takes_a_typical_day`
- Test: `tests/test_insight.py::test_the_buffer_is_taken_off_the_hours_before_a_departure`
- Test: `tests/test_insight.py::test_the_level_a_stay_is_filled_to_is_its_departures`
- Test: `tests/test_car_side.py::test_a_calendar_trips_target_above_the_cars_limit_raises_it_when_insight_steers`
- Test: `tests/test_car_side.py::test_a_low_price_step_above_the_cars_limit_raises_it_while_it_charges`

Dagens eget mål hæver også bilens grænse (brugeren 26/12; 2.5.2b37, EVP-S34N): et mål, husstanden selv har sat
for afgangens dag i ugeplanen (søndag 90 % med bilens grænse på 80 %), hæver bilens grænse som en tur, og grænsen
sættes tilbage efter afgangen (står næste dag også over, bliver den stående). Ikke et niveau, Insight selv regner sig
frem til (en Auto-dag, når Insight styrer): der er bilens grænse stadig loft; en Fast-dag er husstandens egen. Kun hvor
EV Planner kan sætte grænsen. Ændres grænsen i bilens app imens, gælder den nyeste (regel 22): den hæves ikke igen
for den afgang, og intet sættes tilbage over den. En genstart, mens grænsen er hævet, skriver intet.

- Test: `tests/test_day_limit.py::test_a_day_target_above_the_cars_limit_raises_it_and_puts_it_back_after_the_departure`
- Test: `tests/test_day_limit.py::test_two_days_in_a_row_keep_it_raised`
- Test: `tests/test_day_limit.py::test_lowered_in_the_cars_app_while_raised_the_newest_counts`
- Test: `tests/test_day_limit.py::test_a_level_insight_works_out_itself_keeps_the_cars_limit_as_its_ceiling`
- Test: `tests/test_day_limit.py::test_a_restart_while_raised_writes_nothing`
- Test: `tests/test_day_limit.py::test_lowered_in_the_cars_app_without_own_steps_is_not_raised_again`
- Test: `tests/test_day_limit.py::test_no_ready_by_time_any_more_puts_it_back_once_the_departure_has_passed`
- Test: `tests/test_day_limit.py::test_after_a_trip_lowered_in_the_app_the_next_days_target_raises_from_the_apps_value`
- Test: `tests/test_day_limit.py::test_on_the_second_raised_day_a_change_in_the_app_counts_as_well`

Grænsen hæves i det ophold, der slutter med afgangen (brugeren 28/12; 2.5.2b39, testerens tvilling): ikke i opholdet
før. Tirsdag kl. 06.00 blev grænsen hævet til 90 for onsdag, mens bilen stadig var sat i fra mandag aften, og bilen
kørte hele tirsdagen med 90 i sin egen grænse. Har bilen været sat i siden før sidste afgang, hæves grænsen først, når
en ladning til denne afgang begynder (planens periode, "Lad nu" eller lavt batteri; ikke en forsinket ladning til
sidste afgang, en billig time om morgenen før afgang, laderen holdt tændt eller varme fra laderen). Ellers hæves den,
når bilen sættes i. Er grænsen først hævet, bliver den stående som før. Hvornår bilen blev sat i, og sidste afgang,
huskes over en genstart. Imens advares der ikke om, at bilen stopper ved sin grænse: EV Planner hæver den selv.
Ugeplanen planlægger en Fast-dags mål over bilens grænse som en turs (højst til grænsens øverste værdi), når EV
Planner kan sætte grænsen.

- Test: `tests/test_day_limit.py::test_the_next_days_target_is_raised_in_its_own_stay`
- Test: `tests/test_day_limit.py::test_a_late_charge_for_the_last_departure_does_not_raise_for_the_next`
- Test: `tests/test_insight.py::test_the_evening_which_car_and_the_hold`

## Regel 12 – Før Insight kender bilens dage, er kun det sat krav

Indtil bilens kørselsmønster er modent (28 dage), er kun minimum og Fast krav. Den hårde dag og reserven bruges først,
når mønstret er modent (2.5.0b91).

- Test: `tests/test_weekplan.py::test_until_its_days_are_known_only_the_minimum_and_fast_are_required`

## Regel 13 – En bil på Pause eller slukket planlægges ikke

Den lader ikke, så den står ikke i ugeplanen med en ladning og tager ingen nat fra den anden bil. Sættes den tilbage
på Smart, laves ugeplanen om (regel 6) (2.5.0b91).

- Test: `tests/test_insight.py::test_a_car_on_pause_is_not_in_the_week_plan`

## Regel 14 – "Lad straks" er en regel i ugeplanen

Under "Lad ved lavt batteri" lader bilen fra nu, time for time, uanset pris, til niveauet (og margenen). Det ligger i
ugeplanen, så ugeplanens mål aldrig holder bilen under det (2.5.0b92).

- Test: `tests/test_weekplan.py::test_lad_straks_charges_from_now_whatever_the_price`

## Regel 15 – En periode i gang er låst

En periode, der er gået i gang, køres til sin planlagte slutning; en ny ugeplan gælder fra næste periode (2.5.0b98,
godkendt af brugeren 25/11). Ændringer på den anden bil, nye priser og tiden, der går, stopper den ikke. Det går
forud: Pause, Sluk, Lad straks, kablet ud og forsyningsvagten, og bilens eget valg, når det handler om det ophold,
ladningen er til: afgangen er taget væk (Ingen afgang), eller målet er sat under det, bilen har.

- Test: `tests/test_weekplan.py::test_a_period_under_way_is_charged_to_its_end`
- Test: `tests/test_insight.py::test_the_week_plan_hour_by_hour_and_what_it_hands_on`

## Regel 16 – Dagen er Insights, uden afgang, eller en afgang man selv har sat

Når Insight styrer, har hver dag tre valg (2.5.0b99, godkendt af brugeren 26/11): **✦ Insight** (Insight sætter
afgang og mål), **Ingen afgang** og **Afgang**. Et mål hører til en Afgang; ✦ betyder altid "det har Insight sat".
Ingen afgang: Insight lægger ingen lært afgang ind den dag, dagen kræver intet, og kun minimum holdes; billig strøm
til senere ture må stadig lægges den dag. Egne ture og kalenderaftaler gælder stadig. Et tryk gælder den ene dato;
"hver torsdag" vælges ved siden af. En dag uden afgang, hvor bilen stod stille, tæller ikke med i det lærte. Dage, der
før stod uden tid, er Insights dage; intet gemt ændres. Batteriets håndtag på en dag, Insight har sat, gør den dato
til en Afgang med Insights klokkeslæt og brugerens mål (brugerens valg A, 26/11). Uden Insight er alt som før.

- Test: `tests/test_insight.py::test_no_departure_is_a_weekday_or_a_date_and_a_date_of_its_own_goes_by_the_date`
- Test: `tests/test_calibration.py::test_a_day_without_a_departure_that_the_car_stood_still_on_teaches_nothing`
- Test: `tests/test_insight.py::test_a_dates_own_choice_is_that_dates_only`
- Test: `tests/test_weekplan.py::test_a_day_without_a_departure_asks_only_the_minimum`

## Regel 18 – Lad ved lav pris i trin

"Lad ved lav pris" har trin (GitHub #37; 2.5.0b110, godkendt af brugeren 28/11). Det første trin er indstillingen
som før (prisen og "Til"); man kan tilføje op til fire trin mere, hvert "på eller under X kr./kWh → til Y %". Er
prisen på eller under flere trin, gælder det højeste niveau. Trinene behøver ikke stå i rækkefølge. 0 % er bilens
mål. Gælder intet trin, planlægger bilen som før. Slås reglen fra, gemmes trinene; intet gammelt flyttes eller slettes
(regel 0).

- **Kun kendte priser**: en prognosepris tæller aldrig, hverken med ét trin eller flere (brugeren 28/11), i bilens
  egen planlægger og i ugeplanen.
- **Trinene er bånd af bilens niveau** (brugerens aftale 12/12, 2.5.2b24): et trin gælder kun, mens bilen er under
  trinnets niveau, og lader kun op til det, også under målet. Fx 2 kr. → 20 %, 1,2 kr. → 50 %, 0,75 kr. → 100 %: under
  20 % lades ved 2 kr. eller mindre, fra 20 til 50 % ved 1,2 kr., over 50 % ved 0,75 kr. Resten op til målet klarer
  planen. Før lod et trin altid mindst til målet, så "2 kr. → 20 %" ladede til 100 % ved 2 kr.
- **Uden Insight** (bilens egen planlægger): er prisen nu på eller under et trin, og er bilen under trinnets niveau,
  lader den til det niveau, også over målet (brugerens aftale 28/11, regel 0). Lad nu, Pause, Sluk og "hold laderen
  tændt" er som før.
- **Lofter og bilens grænse** (regel 11): et trin lader aldrig over et Fast-mål ved dets klar-tid. Er trinnets niveau
  over bilens egen ladegrænse, hæver EV Planner grænsen til det, mens trinnet lader, og sætter den tilbage bagefter,
  som til en tur (godkendt af brugeren 28/11). Imens er grænsen før stadig bilens mål. En grænse, EV Planner ikke kan
  sætte, er loft.
- **Når Insight styrer**: ugeplanen må i hver time på eller under et trin lade op til det højeste af de trins niveauer,
  i samme rækkefølge som før (regel 4: krav først, så lav pris, så fyld op og billige timer), og over bilens grænse,
  når EV Planner kan hæve den; grænsen hæves til det højeste niveau, opholdets lav-pris-timer når. Trinene ligger i
  ugeplanen, ikke ovenpå i bilens egen planlægger (regel 1): bilens egen planlægger lader ikke ved lav pris, mens
  ugeplanen styrer (2.5.2b24; før ladede det første trins pris til ugeplanens mål ovenpå den).
- **Samme tekst** (regel 5): en ladning ved lav pris siger prisen og trinnet, fx "Lav pris: 0,72 kr. (grænse
  0,75 kr.). Lader til 100 %" (eksemplets ordlyd fra 2.5.0b113, efter brugerens ønske), på bilens side, på Forside og i live-beskeden. Trinene sættes under bilens Regler i "Lad ved lav pris", kun
  når reglen er slået til; forklaringen står bag "?".

- Test: `tests/test_rules.py::test_low_price_steps_without_insight`
- Test: `tests/test_rules.py::test_low_price_steps_are_bands_of_the_cars_level`
- Test: `tests/test_vehicle.py::test_the_low_price_steps_and_their_ceilings`
- Test: `tests/test_weekplan.py::test_low_prices_in_steps_each_hour_to_its_steps_level`
- Test: `tests/test_insight.py::test_the_low_price_steps_go_into_the_week_plan`
- Test: `tests/test_websocket.py::test_the_low_price_steps_are_kept_checked_and_said`
- Test: `tests/test_car_side.py::test_a_low_price_step_above_the_cars_limit_raises_it_while_it_charges`
- Test: `tests_frontend/behaviour.test.mjs` – "Lad ved lav pris in steps: Til and the steps under the rule while it is on, a step added and removed, five at most (2.5.0b110)"
- Test: `tests_frontend/behaviour.test.mjs` – "a charge at a low price says the price and the step, the same on Forside and the car's page (2.5.0b110)"

## Regel 19 – Insight retter prognosen

Prognosen fra husstandens prissensor er udgangspunktet: Energi Data Service (Carnot) eller Strømligning (brugeren 4/12,
2.5.2b1; Strømligning 13/12, 2.5.2b27, tillæg D). Insight gemmer den hver dag
(om morgenen, før morgendagens priser kommer, og igen når de er kommet) og sammenligner hver time med den kendte pris,
når den bliver kendt. Det, prognosen ramte ved siden af, i kr., læres for hvert antal dage frem (1-6) og hver del af
døgnet (nat 21-06, dag 06-17, aften 17-21); de nyeste dage vægter mest (halveres hver 7. dag), og med få dage rettes kun
lidt. Med Insight slået til planlægger ugeplanen og aftenens valg ud fra prognosen plus rettelsen, og prognosens
usikkerhed er den rettede prognoses fejl, dens skævhed medregnet (før talte kun spredningen). Graferne viser prognosen
efter de kendte priser, som Insight retter den.

- **Uden Insight** (regel 0) planlægger bilen med prognosen, som Energi Data Service giver den, som før.
- **Kun kendte priser** (regel 18) gælder stadig: en prognosepris tæller aldrig for Lad ved lav pris, rettet eller ej.

- Test: `tests/test_insight_model.py::test_the_forecast_is_corrected_by_what_it_was_off`
- Test: `tests/test_insight_model.py::test_the_corrected_forecasts_error_counts_its_bias`
- Test: `tests/test_insight.py::test_without_insight_the_forecast_is_energi_data_services`

**Tillæg B (brugeren 7/12, 2.5.2b17):** Insight retter også efter den nyeste dag, hvor både morgenens prognose og den
kendte pris er der (typisk morgendagen fra kl. 13). Det, den rettede prognose ramte ved siden af den dag, for nat, dag og
aften, lægges oven i de følgende dage, aftagende med 30 % pr. dag frem. Kun med Insight.

- Test: `tests/test_insight_model.py::test_the_newest_day_lifts_the_forecast_at_once`

**Prognosens alder (brugeren 12/12, 2.5.2b22):** Rettelsen for "antal dage frem" regnes fra den dag, prognosen i hånden
blev lavet (den nyeste gemte, fra i går eller i dag), ikke fra i dag. Efter midnat er prognosen gårsdagens, indtil
morgenens kommer; regnet fra i dag så hver dag en dag nærmere ud og fik en mindre rettelse (12/12 blev natten til søndag
0,37 kr. billigere kl. 00.00, og nattens ladning flyttede derhen). Er ingen gemt fra i går eller i dag, regnes fra i
dag som før. Kun med Insight.

- Test: `tests/test_insight_model.py::test_a_forecast_is_as_old_after_midnight_as_it_was_before`

**Tillæg D – Kun prissensorens egen prognose (brugeren 13/12, 2.5.2b27):** Hver gemt prognose har den prissensor, den
kom fra, og Insight lærer kun af prognoser fra husstandens prissensor nu. Skifter husstanden sensor, starter rettelsen
forfra; de andres prognoser gemmes, men bruges ikke (de tæller igen, hvis man skifter tilbage). En prognose gemt før
2.5.2b27 regnes som fra sensoren nu, undtagen med Strømlignings sensor, der kan være kommet efter en anden: de bruges
ikke. (13/12: Energi Data Service' rettelse, ca. +1 kr. om natten, blev lagt oven i Strømlignings prognose, som ramte
tæt på; for 14/12 sagde Strømligning 2,46 kr. i snit, Insight 3,34 kr., og prisen blev 2,22 kr.) Kun med Insight.

- Test: `tests/test_insight.py::test_the_forecast_is_learned_from_the_price_sensor_it_came_from`

I Danmark anbefales Strømlignings "Daglige priser" (brugeren 13/12, 2.5.2b27): opsætningen foreslår den, når den
findes, og et kort på Forside anbefaler den, med ét tryk når Strømligning er sat op. Intet skiftes af sig selv (regel 0).

- Test: `tests/test_checks.py::test_stromligning_is_recommended_in_denmark`
- Test: `tests/test_config_flow.py::test_the_price_sensor_that_is_here_is_suggested_whatever_it_is_called`

Strømligning (brugeren 6/12, 2.5.2b3): morgendagen er en prognose, så længe Strømligning siger det (`forecast_data`), og
ikke en kendt pris. Strømlignings egen prognosesensor (dag 3 og frem) læses kun af ugeplanen; bilens egen planlægger
får den ikke, så uden Insight er planen som før (regel 0).

- Test: `tests/test_prices.py::test_stromligning_tomorrow_is_a_forecast_while_it_says_so`
- Test: `tests/test_stromligning.py::test_stromlignings_later_forecast_reaches_only_the_week_plan`

## Regel 19c – En prognose, der kun er tariffer

Brugeren 7/12 (2.5.2b17, #47): Hvor Carnots prognose slutter, fylder Energi Data Service resten af ugen ud med tarifferne
alene (spotpris 0). Ender prognosen med mindst 12 timer i træk, hvor prisen minus timens tarif er den samme (kun
tariffernes få trin, højst 4 forskellige priser) og alle under gennemsnittet af de kendte priser, bruges de timer ikke som priser: Insight bruger i stedet den sædvanlige
pris for ugedagen og timen, og de timer gemmes ikke som prognose at lære af. Kun med Insight (regel 0). En negativ eller
svingende pris bliver aldrig skåret fra, og billig strøm, der slutter igen, er ikke en hale.

- Test: `tests/test_insight_model.py::test_a_forecasts_tail_of_the_tariffs_alone_is_no_price`

## Regel 20 – Lige og ulige uger

Med "Forskellige lige og ulige uger" slået til for en bil (brugeren 6/12, GitHub #48; 2.5.2b4) lærer Insight bilens
hjemme-timer, afgange og kørsel for hver ugedag i lige og ulige uger (ISO-ugen) for sig. Indtil en ugedag er set 3 gange
i den slags uge, gælder ugedagen som før, begge slags uger sammen. Slået fra (standard) er alt som før.

- **Uden Insight** (regel 0) bruges indstillingen ikke.
- Test: `tests/test_insight_model.py::test_even_and_odd_weeks_are_learned_apart_once_seen`

## Regel 21 – Fuldladningen må ske dagen før

Brugeren 7/12 (2.5.2b18): Er bilen sat til "fuld opladning hver N. dag", skal den være fuld senest N dage efter sidst,
den var fuld, og det må ske fra døgnet før. Ugeplanen lægger fuldladningen i det billigste ophold blandt afgangene fra
det døgn, og en planlagt 100 % i det døgn tæller som fuldladningen: ugeplanen fylder ikke til 100 % to nætter i træk.
Kun med Insight (fuldladningen er ugeplanens).

- Test: `tests/test_insight_model.py::test_a_full_charge_is_due_from_the_day_before`

## Regel 22 – En ændring i bilens app gælder næste afgang

Brugeren 12/12 (2.5.2b22, testeren, support #9): Ændres bilens egen ladegrænse i bilens app (en bil, EV Planner kan sætte
grænsen på, med EV Planners egne trin), og har næste afgang sit eget mål (dagens mål i ugeplanen, eller ugeplanens, når
den styrer), bliver ændringen den afgangs mål: en ændring for den dato alene, som ugeplanen viser. Når afgangen er
passeret, sætter EV Planner bilens grænse tilbage til det, planen siger da. Er grænsen ændret igen i mellemtiden, gælder
den nyeste. Har næste afgang ikke sit eget mål, bliver bilens grænse målet som før. En tur eller en kalenderaftale med
eget mål røres ikke. Gælder med og uden Insight (brugerens valg); uden en ændring i bilens app er alt som før (facit
uændret).

- Test: `tests/test_car_side.py::test_a_limit_changed_in_the_car_is_the_next_departures_and_goes_back_after_it`
- Test: `tests/test_car_side.py::test_the_newest_limit_changed_in_the_car_counts`

## Regel 23 – En ladning i gang stoppes ikke af den fælles plan

Brugeren 12/12 (2.5.2b23, GitHub #55, #56): Bag en grænse på forsyningen laves den fælles plan for bilerne om ved hver
ny måling. Lader en bil lige nu i sin plan, beholder den det, den havde i det tidsrum, den lader i nu (en time eller et
kvarter), så vidt den stadig har brug for det, og grænsen giver plads; de andre bilers del af det tidsrum er som før.
Fra næste tidsrum deler den fælles plan som før. Styrer ugeplanen, beholder bilen sin strøm i tidsrummet, til den er
færdig, og et tidsrum lige før mere af dens tid er dens (regel 41; 2.5.2b44). Grænsen og vagten går altid forud. Før
kunne restbehovet lægges i en lidt billigere time senere, så bilen blev stoppet nu og startet igen lidt efter. (Holdt
fast til periodens slutning kunne en bil, planen regnede forkert på, nå for lidt; systemtesten 12/12.) Uden en grænse på
forsyningen, og med Insight slået til uden at styre, er intet ændret; facit er uændret.

- Test: `tests/test_supply.py::test_a_car_charging_now_goes_on_in_the_slot_it_charges_in`
- Test: `tests/test_supply.py::test_a_car_charging_now_gets_no_more_than_the_limit_leaves`
- Test: `tests/test_supply.py::test_a_car_charging_now_keeps_no_more_than_it_had_and_shares_the_rest`

## Regel 24 – Den fælles plan regner hver bil på de faser, den lader på

Brugeren 12/12 (2.5.2b26): Bag en grænse på forsyningen regner den fælles plan hver bil på de faser, den lader på
(bilens indstilling, ellers som målerne har set det, ellers stedets), ikke stedets. En plugin-hybrid, der lader 16 A
på én fase, får en tredjedel af de kWh, den ville på tre, og får derfor tre gange tiden. Før blev den regnet på stedets
tre faser og nåede for lidt (i systemtesten 12/12: 26 nætter ikke klar mod 6 bagefter, intet over grænsen). Uden en
grænse på forsyningen, og for en bil på stedets faser, er intet ændret; facit er uændret.

- Test: `tests/test_supply_ha.py::test_the_joint_plan_counts_a_car_on_the_phases_it_charges_on`

## Regel 25 – En bil i ét stræk lades i ét stræk i den fælles plan

Brugeren 13/12 (2.5.2b28, GitHub #55, #56): Bag en grænse på forsyningen lægger den fælles plan en bil med "Én
periode", eller med "Lad færdig i ét stræk", der har gjort bilens egen plan til én periode, i ét stræk: de samme kWh
fra den første tid, bilen får, tid efter tid, så vidt grænsen tillader, ikke i de billigste tider i perioden med huller
imellem. Den fælles plan bruger bilens egen periode, ikke sin egen del lagt ovenpå (før blev den taget for bilens, og
bilen regnet for delt ved næste måling). Grænsen og vagten går først; må en anden bil have pladsen, kan der stadig
komme en pause. Uden en grænse på forsyningen, og for en delt plan, er intet ændret; facit er uændret.

- Test: `tests/test_supply.py::test_a_car_in_one_go_charges_in_one_stretch_from_its_first_slot`
- Test: `tests/test_supply_ha.py::test_a_car_in_one_period_keeps_its_own_period_when_the_joint_plan_cut_it`

## Regel 26 – Varme fra laderen, mens bilen forvarmer

Brugeren 13/12 og 14/12 (2.5.2b28, GitHub #57): Med "Varme fra laderen" (slået til som standard) er laderen tændt,
mens bilens klima kører, og den er sat i derhjemme, så varmen kommer fra nettet og ikke fra batteriet. Før blev
laderen slukket ved målet, når bilens egen grænse var over målet (Tesla 12/12: mål 67 %, grænse 100 %, forvarmning
kl. 07.45 på batteriet). Bilen lader ikke for det: står den ved sin egen grænse, tager den kun varmen; ellers sættes
grænsen ned til dens niveau, når EV Planner kan sætte den, og tilbage bagefter, men kun hvis den stadig er det, EV
Planner satte (ændret i bilen imens, bliver brugerens). Kan grænsen ikke sættes så lavt, lader bilen kun imens med
"Må lade imens". Ellers, og slået fra, varmer batteriet, og de få procent (højst 3) varmen tager under målet,
starter ikke bilen, mens den varmer (før: start og stop hvert 5. minut); resten lades bagefter. Grænsen før gemmes,
så den sættes tilbage efter en genstart. Ikke ved Fra, Pause, en optaget lader eller ude. Uden klima kørende er
intet ændret; facit er uændret.

- Test: `tests/test_rules.py::test_preconditioning_turns_the_charger_on_where_it_would_pause`
- Test: `tests/test_preheat.py::test_preconditioning_at_the_target_under_the_cars_limit_sets_it_down_and_back`
- Test: `tests/test_preheat.py::test_a_limit_changed_in_the_car_while_it_preconditions_stays`
- Test: `tests/test_preheat.py::test_a_car_whose_limit_cannot_be_set_charges_only_when_allowed`
- Test: `tests/test_preheat.py::test_the_limit_goes_back_when_the_car_is_unplugged_mid_preconditioning`

## Regel 27 – Hold laderen, til bilen er kendt

Brugeren 14/12 (2.5.2b28, GitHub #45, #57): En lader med "Hold laderen, til bilen er kendt" (pr. lader, slået fra som
standard; kræver en kontakt og en føler for, om en bil er sat i) slukkes, når ingen holder den: med det samme, når
bilen tages ud, og for en bil, EV Planner ikke kender, efter to minutter (en bil fra husstanden, der findes lidt
senere eller siger "ude" et øjeblik, stoppes ikke for det). Den tændes igen, når bilen findes (bilens egen plan
bestemmer), er en gæst, eller tillades denne gang (fra beskeden eller laderens side, til den tages ud), eller når
indstillingen slås fra. Aldrig ved et åbent sted eller for en bil fra husstanden, også én sat til Fra. Holdet
huskes over en genstart. Slået fra er intet ændret; facit er uændret.

- Test: `tests/test_pairing.py::test_a_held_charger_is_off_without_a_car_and_holds_a_car_nobody_knows_until_it_is_allowed`
- Test: `tests/test_pairing.py::test_a_car_of_the_household_at_a_held_charger_follows_its_plan`
- Test: `tests/test_pairing.py::test_a_charger_held_for_a_car_nobody_knows_stays_held_over_a_restart`

Med "Ny bil-genkendelse" slået til (brugeren 20/12, D12, D16; 2.5.2b32): holdet starter, så snart ingen af husstandens
biler kan nå at melde sig (deres forsinkelse og 30 s), ikke efter to minutter; det kræver en pause, der kan genoptages
(0 A eller en kontakt, der ikke afslutter ladningen), eller et relæ; der sendes ingen besked, og holdet slippes på
laderens side (rettelsen i panelet), når bilen tages ud, eller når den er kendt. En bil fra husstanden, der selv har
meldt en passende tilslutning, holdes aldrig.

- Test: `tests/test_identify_ha.py::test_the_hold_starts_when_no_household_car_can_still_report`
- Test: `tests/test_identify_ha.py::test_a_household_car_that_told_its_plug_in_is_never_held`

## Regel 28 – "Ude" et øjeblik, mens bilen er sat i, er ikke ude

Brugeren 14/12 (2.5.2b28): En bil, der er sat i ved et af husstandens steder, og hvis sted siger "ude" (eller intet),
regnes først for ude efter to minutter. Teslaens "located at home" faldt af i ca. 7 sekunder 5-7 gange om dagen, og
hver gang blev ladningen sluppet og taget igen. Kablet ud tæller med det samme, og en bil, der ikke er sat i, er ude
med det samme, som før. En bil, der lader ude (fx i sommerhuset), er uændret.

- Test: `tests/test_away.py::test_away_for_a_few_seconds_while_plugged_in_is_not_away`
- Test: `tests/test_away.py::test_the_cable_out_is_unplugged_at_once_and_a_car_away_unplugged_is_away_at_once`

Med "Ny bil-genkendelse" slået til (2.5.2b32) gælder i stedet: en placering tæller først, når den har stået i 30 s; en
bil i en af husstandens ladere er ved laderens sted; det viste sted beholder sin sidste værdi, mens placeringen er
ukendt. (De to minutter går.)

- Test: `tests/test_identify_ha.py::test_a_location_that_flickers_changes_nothing_while_the_car_is_in_its_charger`

## Regel 29 – En bil i ét stræk, der lader nu, med lidt tilbage, lader færdig først

Brugeren 14/12 (2.5.2b28): Bag en grænse på forsyningen, hvor der ikke er plads til to biler på én gang, lader en
bil i ét stræk (regel 25), der lader nu, og som højst mangler resten af tiden nu og en halv time ved sin strøm,
færdig, før den anden bil tager sin tur, når ingen bil ender kortere for det. Før blev den stoppet ved timens
slutning med få minutter tilbage og startet igen timer senere (systemtest: plug-in-hybriden 22-00, 0,9 kWh tilbage,
resten kl. 04). Den anden bil starter, når den første er færdig. En delt plan stopper for en billigere time som
valgt. Uden en grænse, og for én bil, er intet ændret; facit er uændret.

- Test: `tests/test_supply.py::test_a_car_charging_now_with_a_little_left_finishes_before_the_other_takes_its_turn`

"Lader nu" (brugeren 26/12; 2.5.2b36, EVP-V9YY): En bil tæller kun som "lader nu", når EV Planner har sagt lad,
eller når bilens egen periode er begyndt (eller den er i det kvarter, den fælles plan gav den). En bil, laderen selv startede ved tilslutning før perioden (og hvis sensor
siger "lader" et par minutter efter pausen), lader ikke færdig: testerens ene bil blev sat i kl. 18.28 og ladede færdig til
1,02 kr. i stedet for sin periode kl. 23.45 til 0,44 kr. Bilen i sin periode med sensoren bagud lader færdig som før.
Gælder med og uden Insight.

- Test: `tests/test_finish_begun.py::test_a_car_the_charger_started_on_plug_in_waits_for_its_own_period`
- Test: `tests/test_finish_begun.py::test_a_car_in_its_own_period_still_finishes_first`
- Test: `tests/test_finish_begun.py::test_in_the_slot_the_joint_plan_gave_it_the_cars_own_report_still_counts`

## Regel 30 – Bilen ved målet omkring afgangen

Brugeren 20/12 (2.5.2b29, GitHub #55): En 8 kWh-bil stod på 100 % fra natten med laderen holdt tændt. Kl. 06.00 gik
afgangen, kl. 06.18 forvarmede bilen fra laderen og faldt til 99 %; der kom en ny plan "04:00–04:15" (næste nats
kvarter), og laderen fik stop midt i forvarmningen. Bilen havde ingen klima-entitet, så regel 26 vidste ikke, den varmede.

1. **Et ophold slutter ved sin afgang.** Behov, der opstår efter afgangen, hører til det næste ophold, og et kvarter,
   der er gået, bruges aldrig i en plan.
2. **Et lille fald ved målet er ingen ny plan.** Har bilen nået målet, mens den er sat i, starter et fald på højst
   margenen under "Lad ved lavt batteri" ("Og videre", GitHub #38) ikke en ny plan før næste ophold. Står bilen stadig
   ved målet, når afgangen er gået, har den også nået det næste opholds mål; tages den ud, er det forbi. Uden "Lad ved
   lavt batteri" er margenen 0, som før.
3. **Intet stop til en lader, bilen varmer fra.** Har bilen nået målet, mens den er sat i, er laderen tændt, og trækker
   bilen strøm fra den højst en time før eller efter afgangen, er det forvarmning (regel 26), også uden en
   klima-entitet: laderen får intet stop, og bilens grænse og "Må lade imens" virker som i regel 26. En lader, der er
   slukket, tændes ikke for det.

Gælder med og uden Insight (brugerens beslutning 20/12: rettelserne gælder husstande med følere). En bil, der ikke
trækker strøm ved målet omkring afgangen, er uændret; facit er uændret.

- Test: `tests/test_departure.py::test_a_car_at_its_target_that_draws_around_its_departure_is_not_stopped`
- Test: `tests/test_departure.py::test_only_around_the_departure_and_only_a_charger_that_is_on`
- Test: `tests/test_departure.py::test_a_drop_within_the_margin_after_the_target_starts_no_new_plan_before_the_next_stay`
- Test: `tests/test_departure.py::test_a_battery_update_from_100_to_99_after_the_ready_by_time_while_the_car_draws_sends_no_stop`
  (en bruger 21/12, 2.5.2b33: opdateringen 100 → 99 %, med laderens eller kun bilens måler, med og uden ugeplanen)

## Regel 31 – Ukendt er ukendt

Brugeren 20/12 (D15; 2.5.2b30): En stik- eller statussensors tilstand er "bil", "ingen bil" eller "ukendt", efter
sensorens lister ("sat i" og "ikke sat i"), dens integrations kort og de ord, alle integrationer bruger. Fejl, offline,
tom og ukendt er aldrig en bil, heller ikke når en liste siger det. Med en "sat i"-liste er en tilstand, der ikke står
på nogen liste, ukendt; uden én er den en bil som før. Montas `disconnected` er offline; NRGkicks `standby` og go-e
v1's "Charger ready, no vehicle" er ingen bil; V2C's "Pause session" er laderens kontakt, omvendt. Mercedes'
ladestatus: "3" ikke sat i, "8" sat i og lader ikke, "0" lader, "1" sat i og færdig; kobler-status: "0" sat i, "2"
ikke sat i, "1" kun kablet i bilen (ved ingen lader). Et tal er kun effekt med en enhed for effekt eller strøm. Hver
sensor med tekst-tilstande fik én gang sin "sat i"-liste fra sine valgmuligheder og de sidste 7 dages tilstande; intet
blev slettet. En tilstand, EV Planner ikke kender, giver FAIL i Test opsætning og et kort med "Ret".

- Test: `tests/test_catalog.py::test_every_brand_map_reads_faults_as_unknown`
- Test: `tests/test_catalog.py::test_mercedes_numeric_states`
- Test: `tests/test_catalog.py::test_monta_reads_the_cable_not_the_status`
- Test: `tests/test_catalog.py::test_nrgkick_and_go_e_v1_get_a_plug_suggestion`
- Test: `tests/test_catalog.py::test_v2c_pause_switch_is_inverted`
- Test: `tests/test_catalog.py::test_a_power_number_needs_a_power_unit`
- Test: `tests/test_migration.py::test_the_plugged_in_lists_are_added_once_and_nothing_is_deleted`
- Test: `tests/test_checks.py::test_a_plug_state_ev_planner_does_not_know_is_said_and_put_right_with_one_tap`
- Test: `tests/test_checks.py::test_a_mercedes_without_a_plug_sensor_is_offered_its_coupler`

## Regel 32 – Bilens faser læres af laderens egne starter

Brugeren 20/12 (2.5.2b31, GitHub #60): 16/12 kl. 00.01 blev en Nissan Micra lært som 1-faset. Laderen havde givet den
6,5 kW længe; ved midnat steg L1 ca. 6 A fra noget i huset, mens bilens sky sagde, at den begyndte at lade, og bilens
egen (lave) effekt blev brugt som det, den trak. Én måling var nok. Den fælles plan gav den så 16 A på én fase (3,7 kW,
en tredjedel), startede i de dyre timer og sagde, at den ikke kunne nå 90 %; bilens strøm på L2 og L3 blev lært som
husets.

1. **Kun en start, laderen selv viser.** Bilens faser læres kun, når laderens egen måler går fra intet til det, den
   giver, og med laderens egen effekt. Ikke af bilens sky, ikke af en stigning i huset, mens bilen lader videre, og
   ikke når vagten stopper en bil. Uden en måler på laderen læres intet.
2. **Tre ens.** Først når tre starter efter hinanden har vist det samme (samme antal faser, og for én fase den samme),
   bruges det. Indtil da bruges laderens faser: stedets, og én for en lader, der giver mindre end tre faser ved
   mindste strøm (under 4 kW). En bil får aldrig flere faser end sin lader, heller ikke når den er sat til 3, og ved
   en lader med én fase læres intet om bilen. Det, der blev set før 2.5.2b31, gemmes, men bruges ikke.
3. **Bilen trækkes fra på alle sine faser.** Husets forbrug er målerne minus bilens strøm på hver fase, den lader på
   (L1–L3 for en bil på tre faser), også når huset læres til prognosen.
4. **Én oprydning.** Har en bil på Auto været set på én fase før 2.5.2b31, ryddes husets prognose én gang for de steder,
   der har en måler på hver af tre faser, og læres forfra. Intet andet slettes: bilernes indstillinger, planer og det
   sete bliver.

Gælder med og uden Insight (brugerens beslutning 20/12). Uden en grænse på forsyningen er intet ændret; facit er uændret.

- Test: `tests/test_phases_learned.py::test_a_step_in_the_house_while_the_car_charges_on_teaches_no_phases`
- Test: `tests/test_phases_learned.py::test_three_starts_the_charger_shows_alike_are_believed`
- Test: `tests/test_phases_learned.py::test_a_car_is_never_given_more_phases_than_its_charger`
- Test: `tests/test_phases_learned.py::test_the_house_is_the_meters_less_the_car_on_each_phase_it_charges_on`
- Test: `tests/test_phases_learned.py::test_the_forecast_learned_with_one_phase_too_few_is_cleared_once_and_nothing_else`
- Test: `tests/test_phases_learned.py::test_the_forecast_is_kept_once_cleared_and_where_no_car_was_seen_on_one_phase`
- Test: `tests/test_phases_learned.py::test_phases_set_by_hand_keep_the_forecast`

## Regel 33 – Et stop, der afslutter ladningen, er ingen pause

Brugeren 20/12 (D15, D16; 2.5.2b32): En laders stop, der afslutter ladningen (OCPP's "Stop transaction", Monta,
Zaptec), bruges aldrig som pause, for bilen starter ikke igen, før den sættes i på ny. Sådan en lader pauses med 0 A,
når den har en strøm-indstilling; ellers med bilens egen kontakt; ellers pauses den ikke, og tidslinjen siger det én
gang ("refrain"). Har laderen et loft over pauser (Zaptec: én ændring pr. 15 minutter), pauser bilens egen kontakt,
når loftet er nået. Det håndtag, der pausede, starter igen. Når bilen tages ud, gives det tilbage, EV Planner ændrede:
laderens strøm og en grænse, bilen blev pauset med (Mercedes). Gælder med og uden Insight og uanset "Ny
bil-genkendelse". En lader, hvis kontakt pauser, er uændret; facit er uændret.

- Test: `tests/test_control.py::test_a_stop_that_ends_the_session_is_never_used_as_a_pause`
- Test: `tests/test_control.py::test_a_stop_that_ends_the_session_pauses_by_the_car_or_not_at_all`
- Test: `tests/test_control.py::test_a_stop_that_ends_the_session_with_nothing_else_is_no_pause`
- Test: `tests/test_control.py::test_over_the_chargers_pause_budget_the_car_pauses`
- Test: `tests/test_control.py::test_what_ev_planner_changed_is_given_back_when_the_car_leaves`
- Test: `tests/test_control.py::test_a_car_paused_by_its_own_limit_gets_it_back_when_it_leaves`

En pause med 0 A står, til EV Planner selv giver strømmen tilbage (brugeren 26/12; 2.5.2b35, EVP-UXAM): intet
andet i EV Planner sætter en lader, der holdes på 0 A, op imens – heller ikke forsyningens hvile (en lader uden bil
sættes til fuld strøm), som satte en Zaptec ved en sikringsgrænse tilbage til 16 A hvert 5. sekund i otte timer. En
holdt lader, som ingen pause står bag længere (bilen kørte, mens Home Assistant var væk, eller det mislykkedes at give
strømmen tilbage), får strømmen tilbage og prøves igen hvert minut. Ingen test må få en entitet sendt frem og tilbage
(`tests/conftest.py::command_guard`).

- Test: `tests/test_pause_stands.py::test_a_pause_at_0_a_stands_and_the_current_comes_back_once`
- Test: `tests/test_pause_stands.py::test_a_charger_with_no_car_still_rests_at_its_full_current`
- Test: `tests/test_pause_stands.py::test_the_car_leaving_while_home_assistant_is_away_gives_the_current_back`
- Test: `tests/test_pause_stands.py::test_giving_the_current_back_is_tried_again_when_it_failed`

## Regel 34 – Hvilken bil og hvor afgøres af sensorerne, uden spørgsmål

Brugeren 16/12 og 20/12 (D12, D15, D16; 2.5.2b32): "Ny bil-genkendelse (beta)" (Steder, fra som standard for alle).
Slået til afgør EV Planner selv ud fra bilernes og ladernes egne meldinger, hvilken bil der er i hvilken lader, og hvor
bilen er (modellen `identify.py`, analysens model ved revision 16, uændret): den bil, der selv melder sat i og hjemme,
er bilen i laderen; en bil, der intet melder, er bilen, når ingen anden bil kan være det; siger alle husstandens biler
"ikke sat i" eller "et andet sted", er det en gæst, og den styres aldrig som husstandens bil. Beviser retter med det
samme (bilen lader, mens laderen intet giver, eller omvendt). Der spørges aldrig; en rettelse sker på laderens side i
panelet (en bil, en gæst, tillad denne gang, ingen bil her) og gælder, til kablet tages ud. Hvor ingen sensor kan vise
det, gælder opsætningen (en bil uden egen placering er hjemme, når den er sat i; en lader uden sensorer har sin egen
bil). En bil, der selv siger sat i og hjemme, følger sin plan via sin egen kontakt, mens laderen ikke kan bekræfte den,
også ved et ladepunkt, EV Planner ikke ser (testerens bil; undtagelse 11 blev afvist). Planlægningen er uændret: modellen
ændrer kun, hvilken bil der er hvor, om den må styres, og med hvilket håndtag. Slået fra kører modellen ved siden af
uden at styre (regel 37).

- Test: `tests/test_identify.py::test_identify_is_the_frozen_model_unchanged`
- Test: `tests/test_identify.py::test_every_scenario_concludes_as_simulated`
- Test: `tests/test_identify.py::test_every_household_concludes_as_simulated`
- Test: `tests/test_identify_ha.py::test_on_a_late_monta_finds_the_car_that_was_plugged_in_before_it_and_the_plan_stays`
- Test: `tests/test_identify_ha.py::test_the_charger_alone_never_makes_the_households_car_plugged_in_or_home`
- Test: `tests/test_identify_ha.py::test_nothing_is_ever_asked`
- Test: `tests/test_identify_ha.py::test_where_no_sensor_can_tell_the_setup_decides`
- Test: `tests/test_identify_ha.py::test_a_correction_on_the_chargers_side_is_the_car`
- Test: `tests/test_identify_ha.py::test_own_lever_after_guest_at_a_blind_charger`
- Test: `tests/test_identify_ha.py::test_sleeping_tesla_does_not_block_the_silent_car`

## Regel 35 – I tvivl holder EV Planner fingrene væk og siger hvorfor

Brugeren 16/12 (D12; 2.5.2b32), med "Ny bil-genkendelse" slået til: kan sensorerne ikke skelne, hvilken bil der er i
laderen, styres hverken bilen eller laderen. Bilen står som "Styres ikke nu", og hvorfor står bag "?". Den lader, som
den ville uden EV Planner, og afgøres, så snart et bevis kommer. Har alle biler, der kan være i laderen, planen "pause",
og kan en gæst udelukkes, pauses laderen for dem alle. Er bilen fundet ved en præcis samtidig tilslutning, mens en
anden lader på stedet, der melder sent, endnu ikke har meldt sig (eller har meldt en bil, ingen af husstandens biler
forklarer), styres der ikke ved den første lader, før det er afgjort.

- Test: `tests/test_identify_ha.py::test_two_cars_that_fit_are_hands_off_with_the_reason`
- Test: `tests/test_identify_ha.py::test_no_exact_edge_while_a_polled_charger_is_silent`

## Regel 36 – Det, EV Planner vil med et håndtag, sendes igen

Brugeren 20/12 (D15; 2.5.2b32), med "Ny bil-genkendelse" slået til: det, EV Planner vil med en lader eller bil, er en
stående hensigt. En enhed, der var væk (WiFi, sky) og er tilbage, eller som ikke gjorde det, den fik besked på, får
kommandoen igen, højst 3 gange; så siger Test opsætning `command_lost`. Der sendes altid det, der gælder nu.

- Test: `tests/test_identify_ha.py::test_a_command_lost_while_the_charger_was_away_is_sent_again`
- Test: `tests/test_identify_ha.py::test_after_three_lost_commands_the_selftest_says_so`

Vagten er EV Planners eget håndtag (brugeren 21/12; 2.5.2b33): den strøm, forsyningsvagten (og EV Planners pause ved
0 A) sætter, fortælles til den nye genkendelse, også i skyggen. Vagtens 0 A er EV Planners eget stop, ikke "laderen giver
intet"; et trin over en pause, genkendelsen holder på samme håndtag, er ikke en andens start, og pausen sendes igen.

- Test: `tests/test_guard_recognition.py::test_a_guard_step_over_the_models_0_a_pause_is_evps_own_and_the_pause_is_sent_again`
- Test: `tests/test_guard_recognition.py::test_the_guards_0_a_is_no_charger_that_gives_nothing`

## Regel 37 – Ny bil-genkendelse ser med og slår sig aldrig selv til

Brugeren 20/12 (D16; 2.5.2b32): den nye genkendelse kører altid ved siden af ("skygge") for alle husstande, også med
indstillingen fra, og styrer intet da. Hver gang den ville have afgjort andet end i dag (i mindst 3 minutter), skriver
tidslinjen det ("shadow_differs"), og sagen afgøres senere af beviser: bilens batteri steg, mens laderen gav strøm;
bilens og laderens stik gik ud sammen; ingen af husstandens biler steg, mens laderen gav strøm; eller en rettelse på
laderens side. Efter 14 dage uden en sag, hvor den tog fejl og i dag ramte rigtigt (og mindst 3 afgjorte sager),
anbefaler Test opsætning den med én knap: "Ny bil-genkendelse har ramt rigtigt i X af Y tilfælde – anbefales slået
til". Den slår sig aldrig selv til og sender ingen besked om det. Tallene står i supportfilen. Ved opdateringen blev
de gemte parringer og hold dens hukommelse; intet blev slettet.

- Test: `tests/test_identify_ha.py::test_off_a_late_monta_is_as_today_and_the_shadow_says_it_would_have_the_tesla`
- Test: `tests/test_identify_ha.py::test_after_14_days_right_the_selftest_recommends_it_and_it_never_turns_itself_on`
- Test: `tests/test_identify_ha.py::test_the_new_recognition_is_off_by_default_and_its_record_is_kept`
- Test: `tests/test_identify_ha.py::test_stored_pairings_and_holds_become_the_models_memory_and_nothing_is_deleted`

Mens den ser med (slået fra), står der i Test opsætning en info-linje "Ny bil-genkendelse: N dage, X af Y rigtige"
(forklaring bag "?"), talt én gang om dagen (brugeren 21/12; 2.5.2b33). Anbefalingen efter 14 dage står i stedet, når
den kommer.

- Test: `tests/test_identify_ha.py::test_while_it_runs_in_the_shadow_the_selftest_says_how_it_does_once_a_day`

Test opsætning siger også, hvad aflæsningerne viste (PLAN.md §4.1; 2.5.2b33): en sensor, der meldte en tilslutning senere
end sin forsinkelse (`lag_exceeded`, WARN; den nye genkendelse venter så længere på den sensor), to sensorer på samme
bil eller lader, der sagde hver sit i mindst 2 minutter 3 gange på en uge (`contradiction`, WARN), og en bil, der på 3
dage ladede i husstandens lader, mens dens placering sagde et andet sted (`no_zone`, INFO). Planerne er uændrede.

- Test: `tests/test_selftest_seen.py::test_a_car_that_reports_its_plug_in_later_than_its_lag_is_said_and_waited_for`
- Test: `tests/test_selftest_seen.py::test_two_sensors_of_a_car_or_charger_that_contradict_each_other_three_times_a_week`
- Test: `tests/test_selftest_seen.py::test_a_car_that_charges_at_home_while_its_location_says_elsewhere_on_three_days`

## Regel 38 – En bil under 4 kW lader på én fase

Brugeren 20/12 og 21/12 (2.5.2b33, GitHub #55): en brugers plug-in-hybrid (3,6 kW, faser på Auto) står ved en lader,
hvis egen måler aldrig bevæger sig, så den kan ikke lære sine faser efter regel 32 og blev regnet på stedets tre: dens
16 A blev taget for 5 A på hver fase (#49's fejl tilbage). Tre faser kan ikke lade under ca. 4,1 kW (3 × 6 A).
Rækkefølgen for en bils faser: bilens egen indstilling (1 eller 3); på Auto det, laderens egne starter har vist tre
gange ens (regel 32); ellers én fase for en bil, der lader under 4 kW (det lærte eller målte, ellers det indstillede;
ikke det, en lader eller en grænse holdt den nede på); ellers stedets. Aldrig flere end laderens. Vagten regner en bil,
den holder nede, på bilens faser (10 A på én fase er 2,3 kW, ikke 6,9). Gælder med og uden Insight. Uden en grænse på
forsyningen, og for en bil på 4 kW eller mere, er intet ændret; facit er uændret.

- Test: `tests/test_phases_power.py::test_a_car_under_4_kw_on_auto_is_one_phase_and_the_guard_counts_its_16_a_on_one`
- Test: `tests/test_phases_power.py::test_the_cars_own_setting_and_three_starts_go_first_and_a_car_of_4_kw_or_more_is_the_places`
- Test: `tests/test_phases_power.py::test_a_car_of_11_kw_is_the_places_three_phases`

## Regel 39 – Bilens og laderens rigtige grænse planlægges med

Brugeren 20/12 og 21/12 (2.5.2b33, GitHub #59, korsgaard): en Volvo sat ned til 10 A i sin app (6,9 kW, ca. 8 %/t) blev
planlagt med det, den havde lært ved fuld effekt (9,35 kW, 12,3 %/t), og planen var en tredjedel for kort. En Micra på
en dé-lader, hvis strøm kun kan sættes til 10 A, fik 2,1 kW hele natten, men blev planlagt med 3,7 kW og nåede 55 % i
stedet for 90 %.

1. **Det lærte er højst laderens.** Den lærte effekt begrænses af laderens effekt, som den indstillede altid er blevet.
2. **Laderens strøm-indstilling.** Laderens effekt er højst strøm-indstillingens max × laderens faser × 230 V.
3. **Bilens egen grænse.** Et valgfrit felt på bilen, "Bilens maks. ladestrøm (sensor)", også en sensor, der kun kan
   læses; planen bruger det laveste af bilens og laderens grænse (A × bilens faser × 230 V), og den fælles plan og
   vagten regner bilen ved den strøm.
4. **Hastigheden følger det, bilen kan få.** Den lærte hastighed planlægges i forhold til det, bilen kan få nu (bilens
   indstillede effekt, højst grænserne), mod det, den kunne få, da den blev lært (lært før 2.5.2b33: ved sin egen
   laders effekt). Ingen læring pr. lader. En ladning, en grænse holdt nede, lærer bilen hastighed, men ikke effekt.

Gælder med og uden Insight. Uden en strøm-indstilling med et max under laderens effekt, uden bilens grænse og for en bil
ved sin egen lader er intet ændret; intet lært slettes; facit er uændret.

- Test: `tests/test_limits.py::test_the_volvo_set_to_10_a_in_its_app_is_planned_at_10_a`
- Test: `tests/test_limits.py::test_the_micra_on_the_de_charger_is_planned_at_what_its_current_setting_allows`
- Test: `tests/test_limits.py::test_a_speed_learned_at_one_charger_is_planned_in_proportion_at_another`
- Test: `tests/test_limits.py::test_a_charge_held_down_by_a_limit_teaches_its_speed_at_that_power_and_no_power`
- Test: `tests/test_limits.py::test_without_limits_the_power_and_speed_are_as_before`

## Regel 40 – SoC skønnes mellem sene målinger

Brugeren 20/12 og 21/12 (2.5.2b33, GitHub #52, osos): en VW ID.4 læst via VW Groups EU Data Act har en SoC, der kun kan
læses og er 15 minutter til flere timer gammel. Bilen ladede langt over målet, før en måling viste det. Mens bilen lader,
tæller EV Planner det, laderen giver (laderens energimåler, ellers dens effekt, ellers bilens effekt). En måling hører
til et øjeblik før den kom: dens egen tid, når den har én; ellers da den kom minus sensorens forsinkelse (lært af
ladningerne, ellers integrationens), og aldrig senere end der, hvor det givne ville have bragt SoC derop (en gammel
måling, der kommer igen, flytter intet tilbage). Kun en SoC, der kommer 10 minutter eller mere forsinket (lært af
den første stigning i en ladning, ellers integrationens; VW Groups EU Data Act altid), skønnes; en bil, der melder hver
procent inden for få minutter, er som før. Når målingen er ældre end sin forsinkelse (og mindst 5 minutter), er
SoC målingen plus det, laderen har givet siden, × virkningsgraden / batteriets størrelse, aldrig over bilens egen
grænse. Det vises som "ca." og bruges til at stoppe ved målet; en ny måling retter det. Varme fra laderen (regel 26 og
30) tælles ikke. Uden en energi- eller effektsensor siger Test opsætning det (`soc_no_meter`). Gælder med og uden
Insight. En bil, hvis SoC kommer i tide, eller uden noget at tælle med, er som før; facit er uændret.

- Test: `tests/test_soc_estimate.py::test_a_charge_whose_level_comes_an_hour_late_stops_at_the_target`
- Test: `tests/test_soc_estimate.py::test_without_the_estimate_it_charged_far_past_the_target`
- Test: `tests/test_soc_estimate.py::test_a_reading_with_its_own_time_and_an_old_reading_that_comes_again`
- Test: `tests/test_soc_estimate.py::test_the_selftest_says_a_late_level_needs_a_meter_on_the_charger`

## Regel 41 – Ugeplanen regner med den del af forsyningens grænse, bilen kan få

Brugeren 30/12 (2.5.2b44): Når Insight styrer, og husstanden har en grænse på forsyningen, regner ugeplanen hver bil
ved den del af grænsen, den kan få i hver time: grænsen, minus det, den fælles plan holder fri (vagtens margen, mindst
2 A med vagten), minus huset (målerens prognose, ellers reserven) og en gæst, der lader, delt med de biler ved
husstandens andre ladere bag samme grænse, der lader i samme time. En bil, der er ude eller ikke skal lade, tager
ingen del, og ingen time gives ud mere end én gang. Delen er fra nettet; i batteriet regnes den med bilens lærte
hastighed i forhold til dens effekt. Er der ikke plads til, at bilerne lader på én gang (6 A hver), skiftes de i hele
blokke: den bil, der kører først, får de første timer, den anden timerne efter, ikke et skift hver time. En lader, hvis
strøm ikke kan sættes, tager sin fulde strøm eller intet. Aldrig mere end bilen og laderen kan. Det gælder også en bil
alene bag en stram grænse: en bil på én fase ved 16 A bag 16 A, med huset på samme fase, får ikke sine 16 A. En bil
regnes bag grænsen ved sin egen lader, ikke dér, hvor den er nu. Hver times del af bilens perioder lægges ud ved den
times del, så den fælles plan har de timer og den strøm, bilen fik; holdes bilen nede til ikke under sin del, følges
perioderne, som de blev lagt. Grænsen og vagten går altid først. (28/12: to biler bag 16 A valgte begge lørdag nat ved
11 kW; den ene ladede i aftentimerne til 2,14 kr./kWh.)

Når ugeplanen styrer, sendes der ikke flere kommandoer til laderne end nødvendigt (brugeren 30/12, 2.5.2b44; en tester
havde fejl fra for mange kommandoer til en lader, der tæller dem). Bag en grænse på forsyningen regner den fælles plan
en styret bil ved det, den skal have, ikke rundet op til hele kvarterer, og til klar-tiden, ikke en time før (ugeplanen
har sin egen lærte buffer, regel 11). Skal bilen have mere end ugeplanens timer rummer, lægges det først i timerne lige
ved siden af dem, den har, så den lader længere i ét stræk, og først derefter i den billigste time. Lader bilen i sin
time, beholder den sin strøm, til den er færdig, også når det, der mangler, bliver mindre, og den stoppes ikke i en time
uden for ugeplanens timer, når mere af dens tid følger lige efter. I ugeplanens timer får hver styret bil først sin egen
del af timen fra nettet, hvor bilernes dele kan lade på én gang (hver mindst 6 A), så en bil før den i køen ikke tager
den del, ugeplanen gav den anden; ellers skiftes bilerne i timen som før. Uden vagt sættes laderne i hele ampere, og de
rundede strømme tager aldrig mere end pladsen. Har vagtens måler tiet i 5 minutter eller mere, holder vagten laderne på
deres mindste strøm, til den er tilbage; så regner den fælles plan en styret bil ved den mindste strøm, til en halv time
efter måleren sidst var væk, så timerne rækker (29/12: en måler væk natten før en lang lørdag gav en bil 9,5 kWh for
lidt). En plan lavet sådan siger ikke "kan ikke nå X %": beskeden venter på måleren og sendes, når planen med måleren
stadig ikke når målet, eller senest en time før afgangen (30/12: en måler, der melder hvert kvarter, gav 5 sådanne
beskeder om natten, 2 af dem for biler, der kørte med målet). En måler uden tilstand endnu (Home Assistant starter) er
ikke væk. Grænsen og vagten går altid først. Uden Insight, og med Insight slået til uden at styre, er intet ændret;
facit er uændret.

- Test: `tests/test_shared_fuse.py::test_two_cars_behind_16_a_with_insight_cost_no_more_per_kwh_and_are_not_short`
- Test: `tests/test_shared_fuse.py::test_the_room_is_shared_evenly_and_a_car_that_takes_less_leaves_the_rest`
- Test: `tests/test_shared_fuse.py::test_a_cars_share_of_the_supply_caps_what_each_hour_gives_it`
- Test: `tests/test_shared_fuse.py::test_each_cars_share_counts_the_cars_at_home_or_charging_the_house_the_margin_and_a_guest`
- Test: `tests/test_shared_fuse.py::test_a_car_alone_on_one_phase_behind_16_a_is_planned_at_the_room_it_has`
- Test: `tests/test_shared_fuse.py::test_with_the_guard_the_share_leaves_the_joint_plans_margin`
- Test: `tests/test_shared_fuse.py::test_the_share_is_from_the_grid_and_the_battery_gets_it_at_the_cars_rate`
- Test: `tests/test_shared_fuse.py::test_each_hours_part_is_laid_out_at_that_hours_share`
- Test: `tests/test_shared_fuse.py::test_the_shares_never_give_an_hour_out_more_than_the_room`
- Test: `tests/test_shared_fuse.py::test_cars_that_cannot_charge_at_once_take_turns_in_whole_blocks`
- Test: `tests/test_shared_fuse.py::test_a_charger_that_can_only_be_switched_takes_its_most_or_nothing`
- Test: `tests/test_shared_commands.py::test_two_cars_behind_16_a_with_insight_send_no_more_commands_than_without`
- Test: `tests/test_shared_commands.py::test_a_steered_cars_rest_goes_next_to_its_own_hours_not_into_a_new_time`
- Test: `tests/test_shared_commands.py::test_a_steered_car_charging_keeps_its_current_in_the_slot_until_it_is_done`
- Test: `tests/test_shared_commands.py::test_a_steered_car_gets_the_part_of_an_hour_the_week_gave_it`
- Test: `tests/test_meter_gone.py::test_two_cars_behind_25_a_with_the_meter_are_ready_for_a_long_saturday`
- Test: `tests/test_meter_gone.py::test_a_meter_counts_as_gone_after_five_silent_minutes_and_for_half_an_hour_after`
- Test: `tests/test_meter_gone.py::test_cannot_reach_waits_for_a_silent_meter`

## Regel 42 – Ugedagens egne dage bestemmer dens hårde dag

Insight lærer, hvad hver ugedag tager, af bilens egne dage (brugeren 30/12, 2.5.2b44). Er en ugedag set mindst 3 gange
(i den slags uge, når "lige og ulige uger" er slået til, regel 20), vejer dens egne dage tre fjerdedele og alle andre
dage en fjerdedel; nyere uger vejer mest, som før. Indtil da tæller samme ugedag 3 gange så meget som en anden dag, som
før. En fast lang tur samme ugedag hver uge (fx 200 km hver lørdag) er derfor den ugedags hårde og typiske dag på alle
trin under "Hvor forsigtig", og den løfter ikke de andre dages hårde dag. En lang tur en gang imellem (fx hver fjerde
lørdag) er kun ugedagens hårde dag på de forsigtige trin. En tur, mønstret ikke kan kende, sættes som en tur eller i
kalenderen (regel 4). Uden Insight bruges det ikke (regel 0); facit er uændret.

- Test: `tests/test_weekday_learning.py::test_a_long_weekday_every_week_is_that_weekdays_hard_day`
- Test: `tests/test_weekday_learning.py::test_the_week_plan_has_the_car_ready_for_its_long_saturday`
- Test: `tests/test_weekday_learning.py::test_a_trip_now_and_then_is_not_asked_of_every_week`
- Test: `tests/test_weekday_learning.py::test_until_a_weekday_is_seen_often_enough_it_counts_three_times`
- Test: `tests/test_weekday_learning.py::test_alternate_weeks_are_still_learned_apart`
- Test: `tests/test_weekday_learning.py::test_one_long_day_is_a_hard_day_only_at_the_careful_levels_and_not_for_long`

## Vagten

Efter hver planlægning ser `guard_plans.PlanGuard` efter, at bilens plan og ugeplanen er enige (regel 1-3). Er de
ikke, kommer et kort på Forside ("Planerne er uenige"), en linje i tidslinjen ("VAGT: …") og en markering i
supportfilen (`plan_guard`). Kun når ugeplanen styrer (regel 0).
Kun for en bil, der er sat i (eller hvis stik ikke kendes): en bil ude lader ikke, og begge planer laves igen, når
den sættes i (2.5.1b1).
- Test: `tests/test_one_plan.py::test_the_guard_does_not_look_at_a_car_out_of_the_plug`
