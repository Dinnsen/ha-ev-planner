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

- **Bilen i laderen har laderen, også natten, til brugeren flytter stikket.** En bil, der er hjemme uden kabel, lader
  ikke i timerne uden for natten, så længe en anden bil sidder i laderen: ingen bliver bedt om at flytte stikket der.
- **Spørgsmålet om aftenen (forslag fix2, brugeren 29/12).** Ved en delt lader regner ugeplanen nætterne på skift:
  natten går til den bil, der giver færrest afgange uden nok, derefter den laveste pris for ugen; er det lige, beholder
  bilen i laderen natten (en flytning skal spare mindst 3 kr.), og den beholder den altid, hvis den ellers selv kører
  uden nok. Skal en anden bil have natten, spørger Insight ved aftenbeskedens tid (kl. 19.30) "Sæt X i laderen i
  aften: ugeplanen lader den til N % inden kl. …" med "Jeg sætter X i" og "Behold Y". Spørgsmålet sendes, når Insight
  styrer, også når Insights aftenbesked er slået fra; højst én gang om aftenen, aldrig i natten, ikke for en nat, der
  er svaret "Behold" for, og ikke til en bil, der har sit mål.
- **Planen venter på svaret.** Indtil "Jeg sætter X i" er svaret, er natten bilen i laderens, når den lader i den, og
  den anden bil planlægges ikke uden for natten. Ubesvaret koster altså intet ekstra. De følgende nætter regnes på
  skift, så bilen i laderen lader nok i nat til de dage, en anden bil får natten. Svares "Jeg sætter X i", er natten
  X's fra svaret, og nætterne fordeles på skift derfra (bilen i laderen kan lade, til stikket flyttes). Svares
  "Behold Y", er natten Y's som før.

Punkterne "En bil uden kabel lader ikke nu" og "Kablet flyttes ikke i natten" er uændrede. Uden Insight er alt som før
(regel 0): `plug_needed`, påmindelserne og facit er uændrede.

### Regel 7, tilføjelse

Ved en delt lader sendes Insights spørgsmål om at flytte stikket, når Insight styrer, også når aftenbeskeden er slået
fra (brugeren 29/12; regel 2). Det sendes igen, når nattens bil ikke sidder i, og en anden bil gør, som i 2.5.2b41,
men ikke til en bil, der har sit mål (2.5.2b42).

### Tests ud for regel 2 (og 7)

- Test: `tests/test_weekplan.py::test_a_car_without_the_cable_charges_only_in_a_night_it_is_given`
- Test: `tests/test_weekplan.py::test_waiting_for_the_answer_the_car_in_the_charger_keeps_tonight`
- Test: `tests/test_weekplan.py::test_the_nights_in_turn_keep_rule_2s_cases`
- Test: `tests/test_insight.py::test_the_evening_asks_about_the_swap_when_the_week_plan_gives_the_night_to_the_other_car`
- Test: `tests/test_insight.py::test_the_swap_question_goes_also_with_the_evening_message_off_and_the_plan_waits_for_the_answer`

## Målt

Rigtig integration, to biler ved én lader, 25 A, meget kørsel (200 km lørdag), en uge (kr./kWh, kWh for lidt):

| Husstand | Uden Insight | I dag med Insight | Forslaget, svarer | Forslaget, svarer ikke |
|---|---|---|---|---|
| Sætter den tommeste bil i | 0,72 · 0 | 0,71 · 34 | 0,77 · 16 | 0,76 · 0 |
| Sætter altid den samme bil i | 0,68 · 80 | 0,67 · 80 | 0,76 · 16 | 0,67 · 80 |

Laboratoriet med prognosefejl, hjemmetider ikke lært og en husstand, der kun flytter stikket, når den bliver bedt om
det (324 husstande): i dag 0,85 kr./kWh og 5.186 kWh for lidt; forslaget sammen med fix1 0,71 og 3.078; svares der
aldrig, 0,68 og som uden Insight.
