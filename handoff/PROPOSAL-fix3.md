# Forslag fix3 – ugedagens egne dage bestemmer dens hårde dag

Til brugerens godkendelse. `PLANREGLER.md` er ikke ændret; ordlyden nedenfor er forslaget. Intet er udgivet. Brugerens
valg 29/12: undersøges til bunds og udgives i samme beta som fix1 og fix2. Kun med Insight (regel 0): facit
`tests/golden/without_insight.json` er uændret, og `test_freeze_without_insight` består.

## Hvad der går galt i dag (2.5.2b43)

1. **En fast lang ugedag læres som en almindelig dag.** Insight lærer hver ugedags behov af alle bilens dage, hvor
   samme ugedag kun tæller 3 gange så meget som en anden dag (`insight_model.quantile`, `SAME_WEEKDAY = 3`). En
   ugedag er derfor altid kun omkring en tredjedel af vægten, uanset hvor mange uger den er set. En bil, der kører
   200 km hver lørdag og 80 km på hverdage, får lørdagens hårde dag sat til 13,6 kWh (en hverdag) i stedet for 34 kWh
   på alle trin med et niveau under ca. 0,67. De tilpassede trin under "Hvor forsigtig" vælger mest niveau 0,6.
   I den rigtige integration (testen med 40 dage) kørte bilen lørdag med 27 % og manglede 17,8 kWh. Uden Insight
   manglede den intet.
2. **Den samme lørdag løfter alle andre dage på de forsigtige trin.** Ved niveau 0,9 bliver mandag–søndag alle sat til
   lørdagens 34 kWh, så bilen lader for meget hele ugen (i testen med 90 dage: 0,671 kr/kWh mod 0,675 uden Insight,
   næsten ingen besparelse).

## Forslag til ny regel

### Regel 41 – Ugedagens egne dage bestemmer dens hårde dag

Insight lærer, hvad hver ugedag tager, af bilens egne dage (forslag fix3). Er en ugedag set mindst 3 gange (i den slags
uge, når "lige og ulige uger" er slået til, regel 20), vejer dens egne dage tre fjerdedele og alle andre dage en
fjerdedel; nyere uger vejer mest, som før. Indtil da tæller samme ugedag 3 gange så meget som en anden dag, som før.
En fast lang tur samme ugedag hver uge (fx 200 km hver lørdag) er derfor den ugedags hårde og typiske dag på alle trin
under "Hvor forsigtig", og den løfter ikke de andre dages hårde dag. En lang tur en gang imellem (fx hver fjerde lørdag)
er kun ugedagens hårde dag på de forsigtige trin. En tur, mønstret ikke kan kende, sættes som en tur eller i
kalenderen (regel 4). Uden Insight bruges det ikke (regel 0); facit er uændret.

- Test: `tests/test_weekday_learning.py::test_a_long_weekday_every_week_is_that_weekdays_hard_day`
- Test: `tests/test_weekday_learning.py::test_the_week_plan_has_the_car_ready_for_its_long_saturday`
- Test: `tests/test_weekday_learning.py::test_a_trip_now_and_then_is_not_asked_of_every_week`
- Test: `tests/test_weekday_learning.py::test_until_a_weekday_is_seen_often_enough_it_counts_three_times`
- Test: `tests/test_weekday_learning.py::test_alternate_weeks_are_still_learned_apart`

(Nummeret er det næste ledige i `PLANREGLER.md` på `main`. Bruger fix1/fix2 et nyt nummer, får denne det næste.)

Regel 20's ordlyd er uændret: "Indtil en ugedag er set 3 gange i den slags uge, gælder ugedagen som før, begge slags
uger sammen."

## Ændringer i koden

- Kun `insight_model.py`: `OWN_SHARE = 0.75`; `quantile` giver en ugedag, der er set `PARITY_MIN` (3) gange, 75 % af
  vægten (dens egne dage, ældet som før) og de andre dage 25 %; ellers som før (`SAME_WEEKDAY = 3`).
- Det samme gælder alt, der bruger `quantile`: ugeplanens hårde og typiske dage (`_week_car`), aftenens forventning
  (`CarOutlook`), kalibreringen (`backtest`/`calibrated`) og genafspilningen (`replay_steps`). Ugeplanen
  (`weekplan.py`) og bilens egen planlægger er uændrede.

## Tests, der ændres, og hvorfor

`tests/test_insight_model.py` låste den gamle vægt fast med en uge, hvor hver ugedag tager det samme hver uge
(man 10, tir 20, ons 25, tor 15, fre 5, lør 5, søn 0 kWh):

- `test_quantile_weighs_the_same_weekday_and_newer_weeks`: "Wednesdays pull the middle up" forventede, at en typisk
  onsdag var 15 kWh, selvom bilen kører 25 kWh hver onsdag, og en søndag 5 kWh, selvom den aldrig kører søndag. Det er
  netop fejlen. Nu er en typisk onsdag 25 og en søndag 0. Testen siger nu også, at en mandag ved 90 % er 15 (ikke
  onsdagens 25), og at en ugedag, der er set under 3 gange, tæller 3 gange som før.
- `test_a_cars_floor_and_how_long_it_can_wait`: mandagens hårde dag er nu en mandags (15) i stedet for onsdagens 25,
  så 46 kWh rækker to nætter (til onsdag) i stedet for én.
- `test_which_car_gets_the_charger`: "begge under grænsen" brugte 25 og 20 kWh, der lå under den gamle grænse på
  31 kWh. Grænsen er nu 21 kWh, så testen bruger 18 og 15 kWh og prøver det samme.

## Undersøgt og ikke foreslået

- **SAME_WEEKDAY hævet til 10**, eller **kun ugedagens egne dage**: virker lige så godt på den faste lørdag. Kun egne
  dage er dårligere for biler uden mønster (37,8 mod 20,5 kWh manglende), fordi 6–13 dage af én ugedag er få. Andel
  0,75 holder en fjerdedel af alle dage med.
- **Andel 0,65 eller 0,85** i stedet for 0,75: 103 og 104 mod 88 kWh manglende.
- **Kalibrering pr. ugedag** (et niveau, der hæves for en ugedag, der aldrig holder): langsom (kræver 4 af ugedagens
  dage efter de første 28) og dyrere; 206 mod 88 kWh manglende.
- **Trin tilpasset begge biler ved hver sin lader** (i dag tilpasses trinene den første bils dage, også for bil nr. 2):
  lille virkning (292 → 246 kWh), og det ændrer, hvordan grupperne bruges. Kan tages senere.
- **Trinene spillet over de loggede dage** (i dag tæller en dag før loggen begyndte som 0 kWh i `insight._style_cars`,
  så en bil med 40 dage i loggen ser ud til at køre under halvt så meget). Rigtigt i sig selv og en stor hjælp uden
  rettelsen (292 → 148 kWh manglende), men oven på den gør det intet godt: 129 → 160 kWh manglende (kun ture,
  mønstret ikke kan kende), samme pris (0,621 → 0,620). Ligger klar på den lokale gren `fix3-fitwindow`.
- **Den korte dag, der logges som det mindre forbrug** (bilen løb tør): ingen målelig virkning over 8 uger (291,5 kWh
  med og uden). En bil, der lader undervejs, logger desuden hele faldet. Ingen ændring.

## Målinger

**Laboratoriet** (`learnlab.py`: den rigtige læring – `needs`, `quantile`, `backtest`/`calibrated`, `fitted_styles` som
`_style_cars` – og den rigtige `weekplan.plan_week`, dag for dag i 8 uger; 246 husstande: én eller to biler ved hver sin
lader, 14/40/90 dages log, spredning 0/10/25 %, to prisprofiler; trinene tilpasset hver dag; et frø, der ikke blev
brugt til at vælge løsningen):

| | manglende kWh | dage | husstande, der manglede | kr/kWh (uden Insight 0,701) | kWh ladet |
|---|---|---|---|---|---|
| I dag | 232,1 | 72 | 38 | 0,626 | 179.314 |
| Forslaget | 128,8 | 30 | 22 | 0,621 | 179.334 |

Husstande med en fast lang ugedag (200 km hver lørdag, 150 km hver onsdag, lørdag hver anden uge, en lang dag, der
flytter sig): 65,0 kWh manglende → 0. Almindelig og lidt kørsel: 0 → 0, lidt billigere. Det, der stadig mangler, er kun
ture, mønstret ikke kan kende (250 km den første lørdag i måneden, tilfældige lange ture): 167 → 129 kWh. Ingen husstand
blev dyrere pr. kWh end uden Insight.

**Den rigtige integration** (7 dage, én og to biler ved hver sin lader, 63 A, 80 km på hverdage og 200 km om lørdagen):

| | i dag | forslaget | uden Insight |
|---|---|---|---|
| 40 dage, ingen spredning, én bil | manglede 17,8 kWh, 0,579 kr/kWh | 0 kWh, 0,594 | 0, 0,673 |
| 90 dage, 10 % spredning, én bil | 0, 0,671 | 0, 0,622 | 0, 0,675 |
| 90 dage, to biler | 0, 0,679 | 0, 0,644 | 0, 0,678 |
| 90 dage, to biler, den ene væk 2 dage (250 km) | 0, 0,652 | 0, 0,608 | 0, 0,653 |
| Almindelig kørsel, to biler | 0, 0,599 | 0, 0,599 | 0, 0,692 |

Simulatoren (`pytest sim`): 99 bestået, de 94 husstandes resultater er de samme som på `main`. Hele testsuiten består.
