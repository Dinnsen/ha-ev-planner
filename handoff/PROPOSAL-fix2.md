# Forslag fix2 – to eller tre biler ved én lader

Til brugerens godkendelse. `PLANREGLER.md` er ikke ændret; ordlyden nedenfor er forslaget. Intet er udgivet.

## Hvad der går galt i dag (2.5.2b43)

1. **Aftenens spørgsmål sendes aldrig** (fejl fra 2.5.2b42, commit 77bcbfb). `plug_needed` siger nej til en bil, hvis
   lader en anden bil sidder i, og `_async_tell` dropper så nattens bil. Spørgsmålet "Sæt X i laderen i aften …" med
   "Jeg sætter X i" / "Behold Y" kan derfor ikke sendes i netop den situation, det findes til. 2.5.2b41 sendte det.
2. **Ugeplanen regner med timer, bilen ikke kan få.** Bilen uden kabel planlægges kl. 17-21, mens den anden bil sidder
   i laderen (ingen bliver bedt om at flytte stikket da). Så ser den ikke ud til at mangle noget, bilen i laderen
   beholder natten for et ønske, og bilen uden kabel kører fx lørdag på en tur på 200 km med for lidt.
3. Undtagelsen fra 1/12 giver natten væk, uden at nogen bliver spurgt, og bilen i laderen lader i stedet om aftenen
   til spidspris.

## Forslag til ny ordlyd, regel 2 (erstatter første punkt og undtagelsen)

- **Bilen i laderen har laderen, også natten, til brugeren flytter stikket.** En bil, der er hjemme uden kabel,
  lader ikke i timerne uden for natten, så længe en anden bil sidder i laderen: ingen bliver bedt om at flytte stikket
  der. Den lader i en nat, den får, og efter natten, til den kører (så sidder kablet i den).
- **Nætterne på skift (når Insight spørger om aftenen):** De næste tre nætter ved en delt lader får én bil hver, nat
  for nat: den bil, der giver færrest afgange uden nok, derefter den laveste pris for ugen; er det lige, beholder bilen,
  kablet sidder i, natten (færre flytninger: en flytning skal spare mindst 3 kr.). Bilen i laderen beholder natten,
  hvis den ellers selv kører uden nok. Senere nætter går som før til den bil, der mangler mest. Får en anden bil end
  den i laderen natten, sender Insights aftenbesked spørgsmålet "Sæt X i laderen i aften …" med "Jeg sætter X i" og
  "Behold Y". Fra spørgsmålets time har nattens bil kablet i planen. Ubesvaret: kommer bilens time uden kabel, lægges
  planen igen, og natten er bilen i laderens.
- Er Insights aftenbesked slået fra, er reglen som før (undtagelsen 1/12 gælder): ingen bliver spurgt, så planen
  flytter ikke stikket på skift.

Punkterne "En bil uden kabel lader ikke nu" og "Kablet flyttes ikke i natten" er uændrede. Uden Insight er alt som før
(regel 0): `plug_needed` og påmindelserne er uændrede, facit er uændret.

Regel 7 ændres ikke: spørgsmålet er et af "Insights spørgsmål", der sendes straks. Det sendes igen, når nattens bil
ikke sidder i, og en anden bil gør (som i 2.5.2b41), men ikke til en bil, der har sit mål (2.5.2b42).

### Tests ud for regel 2

- Test: `tests/test_weekplan.py::test_a_car_without_the_cable_charges_only_in_a_night_it_is_given`
- Test: `tests/test_weekplan.py::test_the_nights_in_turn_keep_rule_2s_cases`
- Test: `tests/test_insight.py::test_the_evening_asks_about_the_swap_when_the_week_plan_gives_the_night_to_the_other_car`

## Til beslutning

1. Insights aftenbesked er slået fra som standard. Uden den spørger ingen om at flytte stikket, og en husstand, der lader
   den samme bil stå i, får aldrig ladet den anden (målt: 80 kWh for lidt på en uge, både med og uden Insight). Skal
   spørgsmålet sendes ved en delt lader, når Insight styrer, også når aftenbeskeden er slået fra?
2. Ignorerer husstanden spørgsmålet, har bilen i laderen nogle gange ladet dyrt om aftenen for at give natten fra sig
   (laboratoriet med prognosefejl og en husstand, der ikke flytter om aftenen: 1,31 mod 0,80 kr./kWh). Skal en
   overdragelse, der kræver aftenladning, først planlægges, når spørgsmålet er besvaret?
