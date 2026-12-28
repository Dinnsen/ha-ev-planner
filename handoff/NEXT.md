# Kommende opgaver efter 2.5.0b68

> **26/11: ugeplanen bygges om.** Det aftalte står i `handoff/UGEPLAN.md` (b96–b101). Læs den først.

Gemt 2026-11-23. Brugeren har valgt rækkefølgen **6 → 1 → 2 → 5 → 4 → 7**. 3D-bilen (punkt 0) er en separat
opgave, som tages, når brugeren beder om den. Hvert punkt udgives som sin egen beta (b69, b70 …) efter
release-workflowet i `handoff/HANDOFF.md`. De stående regler dér gælder: svar på dansk, lidt tekst i UI'et og
forklaringer bag "?", ingen AI-attribution i commits, spørg ikke før en beta bygges og udgives, og testerens
telefonnummer og brugerens e-mail bruges aldrig.

---

## 6. Kompakt tidslinje i supportfilen (b69) — FÆRDIG (2.5.0b69)

**Mål:** Øverst i supportfilen står de sidste 48 timer som én linje pr. hændelse, så en fejl kan følges på
2 minutter. Testerens "00–00"-sag og 100 %-sag er testcases.

```
21:14 Tesla sat i · SoC 42 %
21:15 plan: 00:15–02:40 → 90 % (pris 0,82)
00:15 start 11 kW
02:40 grænse 80→100 % (tur)
06:55 stop · 100 %
07:02 taget ud
```

**Plan**
1. Grundlaget findes allerede. `events.py` logger hændelser i 7 dage (`household.events.add(now, kind, **data)`),
   og `support.py` `async_bundle` lægger dem i filen som `"events"`. Kendte kinds er blandt andet: `command`,
   `car_limit`, `trip`, `trip_over`, `start_waits`, `guard`, `guard_pause`, `climate`, `unplugged`,
   `plugged_note`, `charger_plugged_in`, `late`, `elsewhere`, `charging_elsewhere`, `current_outside`,
   `settings` og `notification`.
2. Lav `timeline.py` med en ren funktion `lines(events, cars, lang, tz) -> list[str]`. Den skal:
   - oversætte hver kind til én kort linje (da/en efter `hass.config.language`) med klokkeslæt i lokal tid
   - bruge bilens navn, men ingen entitets-id'er
   - flette ens hændelser i træk, fx 20 "start_waits" bliver til én linje med "×20"
3. Udfyld huller, så beslutningerne også står der:
   - `plan`: når planen regnes om, med grunden (prisændring, sat i, mål ændret), det valgte vindue, målet og
     gennemsnitsprisen
   - `no_charge`: hvorfor der ikke lades nu (venter på billigere time, mål nået, bilens grænse, vagten), kun
     når grunden skifter
   - `soc`: SoC ved sat i og ved stop
   - Kald disse fra `household.async_recalculate` og fra de steder, hvor start og stop sendes.
4. I `support.async_bundle`: læg `"timeline": lines(...)` som den første nøgle i filen. Rækkefølgen i dict'en
   bevares i JSON. Lav også en ren tekstudgave (`timeline.txt`), hvis supportfilen pakkes som zip.
5. Test i `tests/test_timeline.py`:
   - Testerens forløb skal give "lader 00:15–00:30", ikke "00–00".
   - Grænsen hævet for en tur skal give linjen "grænse 80→100 % (tur)".
   - Fletning af gentagelser.
   - Ingen entitets-id'er og ingen e-mail i output.

## 1. Test din opsætning (b70) — FÆRDIG (2.5.0b70)

**Mål:** En knap "Test opsætning" i Admin, som kører 6–8 tjek på cirka 10 sekunder. Resultatet er en liste med
✓/⚠/✗ og én linje pr. tjek, og "?" forklarer hvert tjek. Testen kører også af sig selv efter første opsætning og
efter en opdatering.

**Plan**
1. Lav `selftest.py` med `async_run(household, *, live: bool) -> list[Check]`, hvor
   `Check = {key, state: ok|warn|fail, detail, hint_key}`. Hvert tjek får en timeout (`asyncio.wait_for`, 3 s),
   og alle køres samtidigt med `asyncio.gather`. Tjekkene er:
   - `charger`: laderens entiteter findes, er ikke `unavailable` og er opdateret inden for X min
   - `soc`: bilens SoC er et tal, og alderen er under 12 t. Er den ældre, er det ⚠.
   - `limit`: bilens grænse kan skrives, dvs. number-entiteten findes og ikke er read-only
   - `prices`: der er priser for i dag. Efter kl. 13:30 skal der også være priser for i morgen, ellers ⚠.
   - `house`: husets måler giver et tal (kun hvis den er sat op)
   - `fuse`: sikring og faser er sat, og laderens maks. strøm er højst sikringen
   - `startstop` (kun med `live=True`, og kun når en bil er sat i og ikke lader): send start, vent op til 30 s på
     at laderen melder "charging", og send stop. Gendan altid den tidligere tilstand, også ved fejl. Log til
     events.
2. Lav ws-kommandoen `ev_household_planner/selftest` med `{live: bool}`. Admin-krav: samme tjek som de andre
   admin-kommandoer.
3. Kør automatisk. Gem `last_selftest_version` i storage. Ved opstart, hvor manifestets version er en anden,
   eller efter første opsætning, kører testen uden live-delen 2 minutter efter start. Resultatet gemmes. Er der ✗,
   oprettes et repair-issue og et kort i appen. Resultatet kommer også med i supportfilen.
4. Frontend (Admin): knappen "Test opsætning", derefter en liste med en spinner pr. række, så ✓/⚠/✗ og en linje.
   "?" pr. række viser en lille popup. Start/stop-testen kræver et ekstra ja i en lille bekræftelse.
5. Test: `tests/test_selftest.py` med hvert tjek i ok, warn og fail, timeout på ét tjek, og at start/stop
   gendanner tilstanden. Frontend: en behaviour-test af listen.

## 2. Indstillingstjek med rettelse i ét tryk — FÆRDIG (2.5.0b73)

**Mål:** Planneren holder løbende øje med kendte fejlkombinationer. Hvert fund vises som et lille gult kort med
én knap, og kortet kan skjules.

**Plan**
1. Lav `checks.py` med rene funktioner `find(household, now) -> list[Finding]`, hvor
   `Finding = {id, car_id|None, key, vars, fix: {kind, value} | None}`. Genbrug de regler, der allerede laver
   repair-issues i `household.py` (omkring linje 768–804 og 2414), så de to ikke bliver uenige. Start med:
   - bilens grænse er lavere end turmålet eller dagens mål → fix "Sæt grænse til 100 %" (eller slå
     `trip_limit_from` til)
   - laderens maks. strøm er højere end sikringen → fix "Brug {n} A"
   - ingen prisentitet → fix: åbn opsætningen, intet automatisk
   - ladevinduet (tidligste start → klar kl.) er kortere end den tid, opladningen kræver → fix: "Start fra {tid}"
   - SoC-sensoren har været stille i over 24 t → ingen fix, kun forklaring
   - fund fra punkt 5 (batteristørrelse) og punkt 4 (bil i husets måler) lander også her: læg en kilde i
     `household.checks.sources` (en funktion af now, der giver `Finding`s)
2. Læg `checks` i panelets state. Tilføj ws `ev_household_planner/fix` (`{id}`), som anvender fix'et via de
   eksisterende settings-services, og ws `ev_household_planner/dismiss` (`{id}`). Et skjult fund gemmes med en
   hash af dets værdier, så det kommer igen, hvis værdierne ændrer sig.
3. Frontend: gule kort på Forside under toppen, højst 2 synlige og "+N" til resten. Hvert kort har én linje, én
   knap og "Skjul". Efter et tryk kommer et toast "Rettet" med "Fortryd" i 5 s.
4. Test: hvert fund i `tests/test_checks.py`, at fix ændrer den rigtige indstilling, at skjul og gen-vis virker,
   og en frontend-test af kortet og knappen.

## 5. Lær bilens batteristørrelse fra ladninger — FÆRDIG (2.5.0b76)

**Mål:** Hver ladning giver to tal: kWh fra laderen og hvor mange procent SoC steg. Batteriet er så cirka
kWh × virkningsgrad ÷ (ΔSoC/100). Planneren foreslår en rettelse; den retter aldrig i stilhed.

**Plan**
1. Lav i `learning.py` funktionen `capacity_estimate(history, efficiency=0.9) -> (kwh, n) | None`:
   - brug kun ladninger med `start_soc` og `end_soc`, ΔSoC ≥ 20 %, energi > 0 og ikke `elsewhere`
   - tag medianen af de sidste 5
   - brug den lærte virkningsgrad, hvis den findes (`charge_speed`-læringen), ellers 0,9
2. Hvis |estimat − capacity| / capacity > 8 % og n ≥ 3, bliver det et `Finding` i `checks.py`, fx "Din bil ser ud
   til at have 72 kWh, ikke 77". Fix'et sætter `capacity`. Skjules det, kommer det først igen, når estimatet
   flytter sig mere end 5 %.
3. Vis estimatet på bilens side under Lært ("Batteri ca. 72 kWh, lært af 5 ladninger").
4. Test med syntetiske ladninger: præcise tal, støj, for få ladninger og ladninger under 20 %.

## 4. Bilen tælles med i husets forbrug — FÆRDIG (2.5.0b77)

**Mål:** Mange husmålere måler også laderen, så huset ser ud til at bruge 11 kW, mens bilen lader. Planneren
finder ud af det selv og trækker bilens effekt fra.

**Plan**
1. Lav indstillingen `house_includes_cars`: `auto` (standard), `yes` eller `no`. Gem den lærte værdi
   `house_includes_learned: bool | None` med tæller.
2. Detektion i `supply.py` eller `home.py`: ved start og stop af en ladning gemmes husets effekt 1 min før og
   2–3 min efter, sammen med laderens effekt.
   - Hvis Δhus ≈ Δlader (inden for ±25 % og over 1,5 kW) i 3 ladninger, sættes learned til True.
   - Hvis Δhus ≈ 0 i 3 ladninger, sættes den til False.
   - Skriv en event, når den skifter.
3. Hvor husets forbrug bruges (husets kort, flows, Huset-billedet og supply-vagten), bruges
   `house − cars`, når includes er sandt. Tjek vagtens semantik først: læser den hovedmåleren (totalen), må der
   ikke trækkes fra dér.
4. Admin: en kontakt "Bilen er med i husets måler" med Auto/Ja/Nej, og "?" som forklarer. Når auto skifter, kommer
   et fund i `checks.py` til orientering.
5. Test: detektion med syntetiske serier, fratrækning i flows, og at vagten er uændret.

## 7. "Få hjælp" i appen — fase A FÆRDIG (2.5.0b78); fase B FÆRDIG (2.5.0b79/b80, Worker evp-help)

**Mål:** Fra profilmenuen kan man skrive en linje, vedhæfte et skærmbillede og sende. Der laves en supportpakke
med tidslinjen fra punkt 6 og en referencekode (`EVP-7K3Q`). Brugeren ser præcis, hvad der sendes, og intet
sendes automatisk.

**Plan, fase A (uden server, kan bygges nu)**
1. Tilføj "Få hjælp" i profilmenuen. Arket har et tekstfelt, "Vedhæft skærmbillede" (`<input type=file
   accept=image/*>`) og "Se hvad der sendes", som åbner en læsevisning af pakken.
2. Backend ws `ev_household_planner/help_bundle` returnerer pakken:
   - tidslinjen og versioner
   - indstillinger gennem `support.redact`
   - ingen navne, ingen e-mail og ingen lokation
   - entitets-id'er erstattes af korte hashes, også dem med personnavne
   - referencekoden: 4 tegn fra et alfabet uden 0/O/1/I
3. Send = telefonens del-menu (`navigator.share` med filen `EVP-7K3Q.json` og billedet). Uden del-menu
   downloades filen. Koden vises, så brugeren kan skrive den til udvikleren.

**Fase B (kræver brugerens beslutning om hosting, så spørg først)**
- Valget står mellem et lille endpoint (fx en Cloudflare Worker, som brugeren ejer), der opretter et issue i et
  privat GitHub-repo, og et issue direkte. Et GitHub-token må aldrig ligge i klienten.
- Udviklerens svar hentes på referencekoden og vises i appen som en besked.
- Spørg brugeren om hosting og privatliv, før noget sendes ud af huset.

## 0. 3D-bil (b71) — FÆRDIG (2.5.0b71): alle bilbilleder fra 3D-modellen, uret drejer hele vejen rundt, levende 3D på bilens side

**Status:** Den 3D-model, de nuværende billeder blev lavet fra, findes ikke længere; brugeren har heller ikke
filen. Den skal laves igen. Det kan lade sig gøre, fordi bilerne allerede er beskrevet i 3D i koden:
`BODIES` i `ev-planner-panel.js` (mini, sedan, suv, estate, van) har længde, bredde, hjul og en
længdeprofil `pts = [u, h, inset]`. Den tegnes i dag kun fra én vinkel (`car()` i ClayScene).

**Prøve lavet 2026-11-23 (realtid):** `handoff/car3d/car3d.js` og `handoff/car3d/index.html`. Prøven bruger WebGL2 og
tegner en blød clay-form ud fra `BODIES` med ray-marching, altså ingen mesh og intet bibliotek. Den har:
- profilen glattet til 80 punkter
- afrundede kanter, hjulkasser, fælge, spejle, lysbånd for og bag samt glas efter profilens zoner
- blød skygge og ambient occlusion på en gennemsigtig jord
- træk for at dreje, knib for at zoome, dobbelttryk for at nulstille og langsom egen drejning

Prøven har også `state({ night, lights, clim, plug, soc })`:
- nat
- forlygter med lyskegle på jorden og blænding, og stærkere baglygter
- klima (brugerens valg 2026-11-23; ingen is, dug eller drypvand):
  - varme: rødlig damp der stiger op fra tag og ruder, og ruderne der varmes op (rød-orange glød bag glasset)
  - kulde: en kold, blå luftstrøm der flyder hen over bilen forfra og bagud, og blåligt glas
  - skyggerne på jorden påvirkes ikke (ingen glød, dis eller flimmer ved jorden)
  - toner ind over 4 s (`climAge` = sekunder klimaet har kørt)
- lader: stander og kabel, lys der løber i kablet, ladebånd langs sidebunden fyldt til SoC, og portring
- fuldt opladt: samme båndet, der ånder grønt

Brugeren er tilfreds med prøven (2026-11-23).

Næste skridt: byg den ind på bilens side med billedet som reserve. Koblingen er:
- `lights`: om natten, og når bilen kører
- `clim`: fra `_climateModel(v).mode`, og `climAge` fra hvor længe klimaet har kørt
- `plug`: fra `connected`/`charging`/`completed`
- `soc`: fra `v.soc`
- `night`: fra `_xDark()` Bygges den ind, bliver den en dynamisk indlæst fil på bilens side
med billedet som fallback. Planen nedenfor var alternativet med mesh.

**Plan**
1. Lav en mesh-generator `carMesh(kind, paint)`, der bygger modellen ud fra `BODIES`:
   - profilen ekstruderes i bredden med insets, så taget bliver smallere
   - glasflader, hjul som cylindre med fælge, lygter og nummerplade
2. Lav en lille WebGL-renderer i en ny fil `ev-planner-car3d.js`, der indlæses først, når bilens side åbnes.
   Der er intet bibliotek, fordi netværket er slået fra for npm. Vil brugeren have three.js, skal den lægges ind
   som en fil (~650 KB). Rendereren skal have:
   - clay-lys som i Huset: hemisfærelys, blødt skyggefelt under bilen, let ambient occlusion i hjørnerne
   - temaets farvetone
   - træk for at dreje, knib for at zoome og dobbelttryk for at nulstille
   - langsom drejning, når siden står stille (ikke med `prefers-reduced-motion`)
3. Lav kvaliteten som en prøve først: render alle 5 karrosserier i begge lakker og sammenlign med de nuværende
   billeder i en side-om-side-PNG til brugeren. Spørg derefter, om 3D skal erstatte billedet eller kun være en
   knap ("Drej bilen").
4. Alternativet, hvis realtid ikke er pænt nok: render 24–36 vinkler pr. karrosseri og lak ud fra samme mesh
   (headless Chromium via playwright) som WebP-sprites på cirka 2–5 MB i alt. Så drejer man mellem faste
   vinkler i den nuværende kvalitet.
5. Test: mesh-generatoren giver lukkede flader for alle 5 kroppe, siden åbner og drejer uden fejl, og en
   fallback til billedet, hvis WebGL ikke findes.

---

## Prompt til næste Claude-session

```
Du arbejder videre på EV Planner (Home Assistant-integration, repo Dinnsen/ha-ev-planner). Svar på dansk.

1. Klon repoet, hvis det ikke er her, og læs handoff/HANDOFF.md (stående regler og release-workflow) og
   handoff/NEXT.md (de kommende opgaver med plan).
2. Tag opgaverne i rækkefølgen 6 → 1 → 2 → 5 → 4 → 7 fra NEXT.md, én beta pr. punkt (b69, b70 …). Start med
   punkt 6 (kompakt tidslinje i supportfilen), medmindre jeg siger andet.
3. For hvert punkt: følg planen i NEXT.md, men tjek koden først (filnavne og linjer kan have flyttet sig). Skriv
   Python-tests og frontend-tests, kør ruff check, ruff format --check og frontend-testene lokalt, bump versionen,
   skriv CHANGELOG, lav en branch, vent på grøn CI, merge ff-only til main, vent på releasen, installér via HACS
   (repo 1425354122), genstart HA og tjek loggen. Spørg ikke, før du udgiver en beta.
4. Lidt tekst i UI'et; forklaringer bag "?" i en lille popup. Ingen AI-attribution i commits. Testerens
   telefonnummer og min e-mail må aldrig bruges eller sendes nogen steder.
5. Punkt 7 fase B (server/endpoint) og punkt 0 (3D-bilen) starter du ikke uden at spørge mig.
6. Når et punkt er udgivet: skriv kort på dansk, hvad der er nyt. Hvis testeren skal teste noget, så skriv det i en
   kodeblok som korte punkter. Opdatér statuslinjen i handoff/HANDOFF.md og markér punktet som færdigt i
   handoff/NEXT.md.
```
