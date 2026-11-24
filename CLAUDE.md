# EV Planner – for Claude

Læs `handoff/HANDOFF.md` (arbejdsgang og status), `handoff/NEXT.md` (planer) og **`handoff/PLANREGLER.md`** først.

## Planreglerne

- `handoff/PLANREGLER.md` er brugerens regler for planlægning. **Ændr, slet eller omgå ingen af dem uden at spørge
  brugeren først**, heller ikke for at få en test til at bestå.
- Uden Insight ændres intet (regel 0): `tests/golden/without_insight.json` er facit for husstande uden Insight. Fejler
  `test_freeze_without_insight`, er det koden, der er forkert, ikke facit. Facit ændres kun efter aftale.
- Ingen brugers indstillinger eller planer slettes af en ny version.
- En ny regel får en test, og testen skrives ind ud for reglen. `tests/test_planregler.py` holder øje.
- Når ugeplanen styrer, er den den eneste plan. Læg aldrig nye regler ovenpå i bilens egen planlægger eller i
  panelet: læg dem ind i ugeplanen (`weekplan.py`, `insight._week_car`).

## Faste regler fra brugeren

- Svar på dansk. Lidt tekst i appen; forklaringer bag "?".
- Ingen AI-signatur i commits eller PR'er (ingen Co-Authored-By, ingen sessionslinks).
- Telefonnumre og e-mails må aldrig bruges eller sendes nogen steder hen.
- Hver opgave udgives som sin egen beta efter arbejdsgangen i HANDOFF.md. Spørg ikke før en beta udgives.
- Beskeder til testeren skrives i en kodeblok som korte punkter.
