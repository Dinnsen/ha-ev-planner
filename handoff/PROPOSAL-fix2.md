# Forslag fix2 – to eller tre biler ved én lader

Til brugerens godkendelse. `PLANREGLER.md` er ikke ændret; ordlyden nedenfor er forslaget. Intet er udgivet. Brugerens
valg 29/12: spørgsmålet sendes altid ved en delt lader, når Insight styrer; planen venter på svaret; udgives sammen med
fix1 (andel) i én beta.

## Hvad der går galt i dag (2.5.2b43)

1. **Aftenens spørgsmål sendes aldrig** (fejl fra 2.5.2b42). `plug_needed` siger nej til en bil, hvis lader en anden
   bil sidder i, og aftenbeskeden dropper så nattens bil. "Sæt X i laderen i aften …" med "Jeg sætter X i" /
   "Behold Y" kan ikke sendes i netop den situation, det findes til. 2.5.2b41 sendte det.
2. **Ugeplanen regner med timer, bilen ikke kan få.** Bilen uden kabel planlægges kl. 17-21, mens den anden bil sidder
   i laderen, og ingen bliver bedt om at flytte stikket. Så ser den ikke ud til at mangle noget, og den kører fx
   lørdag på en tur på 200 km med for lidt.
3. Undtagelsen fra 1/12 giver natten væk, uden at nogen bliver spurgt, og bilen i laderen lader i stedet om aftenen
   til spidspris.

## Forslag til ny ordlyd, regel 2 (erstatter første punkt og undtagelsen fra 1/12)

- **Bilen i laderen har laderen, også natten, til brugeren flytter stikket.** Indtil husstanden har svaret "Jeg sætter
  X i", er aftenens nat bilen i laderens, så længe den er hjemme i natten, også når den ikke lader i den: planen
  regner aldrig med et kabel, som ingen har sagt, de vil flytte. En bil, der er hjemme uden kabel, lader ikke, mens en
  anden bil sidder i laderen og er hjemme. En dag, bilen i laderen er hjemme hele dagen, beholder den kablet over
  midnat.
- **Nætterne på skift (forslag fix2, brugeren 29/12).** Kan aftenens spørgsmål sendes (Insight styrer, der er
  telefoner, beskeden er ikke slået fra, bilernes dage er lært, og spørgsmålets tid ligger før natten), regner
  ugeplanen de kommende nætter på skift: de næste tre nætter (to ved tre biler) prøves sammen, og ugeplanen vælger den
  fordeling, der giver færrest afgange uden nok inden de nætter, der ikke er fordelt, derefter mindst for lidt,
  derefter den laveste pris for ugen; hver flytning af stikket skal spare mindst 3 kr. Bilen i laderen beholder altid
  en nat, den ellers selv kører uden nok efter, næste gang den kører. Kablet regnes flyttet fra spørgsmålets tid,
  rundet op til hel time (kl. 19.30: fra kl. 20), og aldrig før en periode i gang er slut (regel 15); en periode i
  gang, der løber ind i natten, gør natten til bilens. Kan spørgsmålet ikke sendes, regnes nætterne ikke på skift:
  bilen i laderen har laderen som i første punkt, og de nætter, den ikke lader i, går efter behov som før.
- **Spørgsmålet.** Vil nætterne på skift give aftenens nat til en anden bil, så den lader i natten eller i opholdet
  efter, mens bilen i laderen er hjemme, spørger Insight "Sæt X i laderen i aften: ugeplanen lader den til N % inden
  kl. …" med "Jeg sætter X i" og "Behold Y". Det sendes, når Insight styrer, også når Insights aftenbesked er slået
  fra; ved aftenbeskedens tid, eller senere samme aften, når en bil kommer hjem eller sættes i (eller EV Planner er
  startet igen); højst ét spørgsmål om aftenen for en lader, aldrig i natten, ikke for en nat, der er svaret for, og
  ikke til en bil, der har sit mål.
- **Svaret.** "Jeg sætter X i": natten er X's fra svaret og flyttes ikke igen, hvad ugeplanen end finder senere; de
  følgende nætter regnes på skift (kablet flyttet fra spørgsmålets tid). "Behold Y": natten er Y's. Ubesvaret er
  natten bilen i laderens (første punkt), så et ubesvaret spørgsmål koster intet ekstra.

Punkterne "En bil uden kabel lader ikke nu" og "Kablet flyttes ikke i natten" er uændrede. Uden Insight er alt som før
(regel 0): `plug_needed`, påmindelserne og facit er uændrede.

### Regel 7, tilføjelse

Ved en delt lader sendes Insights spørgsmål om at flytte stikket, når Insight styrer, også når aftenbeskeden er slået
fra (brugeren 29/12; regel 2): ved aftenbeskedens tid, eller senere samme aften, når en bil kommer hjem eller sættes i,
eller EV Planner er startet igen. Højst ét om aftenen for en lader, aldrig i natten. Det sendes igen, når nattens bil
ikke sidder i, og en anden bil gør, som i 2.5.2b41, men ikke til en bil, der har sit mål (2.5.2b42).

### Tests ud for regel 2 (og 7)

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
- Test: `tests/test_insight.py::test_the_swap_question_is_asked_when_a_car_comes_home_after_its_time_once_an_evening`
  (regel 7)

## Målt (29/12, efter angriberens gennemgang)

Rigtig integration, to biler ved én lader, 25 A, meget kørsel (200 km lørdag), en uge (kr./kWh · kWh for lidt). "Før"
er kandidat (c); "nu" er denne gren (med fix1's andel). De ca. 17 kWh for lidt med Insight er lørdagens tur, som
Insight lærer som en almindelig dag (svaghed 3): med svaghed 3's udkast lagt på er de væk (sidste to kolonner).

| Husstand | Uden Insight | Før, svarer | Før, svarer ikke | Nu, svarer | Nu, svarer ikke | Nu + svaghed 3, svarer / svarer ikke |
|---|---|---|---|---|---|---|
| Sætter den tommeste bil i | 0,72 · 0 | 0,77 · 15 | 0,76 · 0 | 0,70 · 18 | 0,66 · 17 | 0,67 · 0 / 0,67 · 0 |
| Sætter altid den samme bil i | 0,68 · 80 | 0,76 · 15 | 0,67 · 80 | 0,70 · 18 | 0,64 · 80 | 0,67 · 0 / 0,64 · 80 |

Før + svaghed 3: den tommeste 0,73 · 0; altid den samme, svarer 0,77 · 36 (nu 0,67 · 0).

Normal kørsel, 25 A: uden Insight 0,73 · 0, nu 0,60 · 0 (før 0,70 · 0). 16 A, meget kørsel: uden Insight 0,77 · 0,
nu svarer 0,76 · 4, svarer ikke 0,71 · 16 (svaghed 3). Tre biler ved én lader, meget kørsel (kan ikke nås uden
Insight heller: 21 kWh for lidt): nu 0,74 · 26, før 0,73 · 28.

Laboratoriet (prognosefejl, hjemmetider ikke lært, husstanden flytter kun stikket, når den bliver bedt om det;
324 husstande, kr./kWh · kWh for lidt):

| Husstande | Uden Insight | Før, svarer | Nu, svarer | Nu, svarer ikke |
|---|---|---|---|---|
| To biler, én lader (108) | 0,71 · 3.115 | 0,74 · 1.824 | 0,73 · 247 | 0,67 · 3.115 |
| Tre biler, én lader (18) | 0,66 · 1.014 | 0,79 · 607 | 0,72 · 257 | 0,67 · 1.014 |
| Tre biler, to ladere (36) | 0,68 · 1.014 | 0,66 · 676 | 0,65 · 6 | 0,61 · 1.014 |
| To biler, hver sin lader (162) | 0,81 · 0 | 0,82 · 44 | 0,82 · 44 | 0,82 · 44 |

Svares der aldrig, er det som uden Insight (planen regner ikke med et kabel, ingen har lovet at flytte).
Ugeplanen tager lige så lang tid som før (ca. 50 ms pr. plan for to biler).
