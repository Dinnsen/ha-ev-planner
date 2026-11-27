# Ugeplanen: det, der er aftalt 25.–26. november 2026

Læs denne før noget bygges på ugeplanen. Artefakten med den levende model: "EV Planner: ugeplanen"
(slug `54d56898-1486-4373-aad4-153943e10129`, kilde uden for repoet). Brugeren har sagt: **byg det hele i én
kørsel, én beta ad gangen, og stop og spørg ved tvivl.**

## Rammen

- **Kun når Insight styrer.** Uden Insight ændres intet: hverken planlægning, felter eller vælger (regel 0; facit
  `tests/golden/without_insight.json` og `with_supply.json` skal bestå uændret).
- **Tre skærme bygges som i artefaktens model:** Bilernes uge (Biler), Afgange på bilens side, og Læring ·
  Opladning (oversigt og graf). **Andre kort røres ikke.** Skal noget på et andet kort ændres, stoppes der, og
  brugeren spørges med et billede af løsningen.
- **Ingen funktion må gå tabt:** rullemenuen (Week plan, Morning, Midday, Afternoon, Evening, Tomorrow afternoon,
  Weekend, Holiday), "Use the forecast"/"Known prices", kalenderture, Smart, Lad straks, Pause, Sluk, klima.
  Før ombygningen laves en funktionsliste fra koden med en test for hver.

## Beslutningerne

1. **Én plan i kvarterer, direkte til laderen** (ændrer beslutningen 25/11 kl. 08.22). Bilens egen planlægger,
   `PlanGuard` ("planerne er uenige"), `week_target`/`week_deadline` som mellemled og `quarters.lay_out` forsvinder,
   når Insight styrer.
2. **Dagen har tre valg: ✦ Insight, Ingen afgang, Afgang.** Et mål hører til en Afgang. På ✦ Insight sætter Insight
   målet (ingen Mål-række), på Ingen afgang er der intet mål. Under Afgang er målet brugerens eller ✦ Insight.
   Knapperne Standard og Fast findes ikke i den nye vælger. Et gammelt Fast-mål på en dag uden egen tid gemmes,
   bruges ikke (som i dag, når Insight styrer), og står i skyderen, når brugeren vælger Afgang.
   ✦ betyder altid "det har Insight sat". Vælgeren bliver åben, til brugeren trykker Færdig.
3. **Ingen afgang:** Insight lægger ingen lært afgang ind den dag (regel 10 udvides). Kun minimum holdes. Billig
   strøm til senere ture må stadig lægges den dag. Egne ture og kalenderaftaler gælder stadig. Et tryk gælder den
   ene dato; "hver torsdag" vælges ved siden af. Dagen tæller ikke med i det lærte, medmindre bilen kører alligevel.
   Senere afgange tæller stadig.
4. **En periode i gang er låst** (regel 6 ændres, ny regel 15): den køres til sin planlagte slutning, og en ny plan
   gælder fra næste periode. Går forud: Pause, Sluk, Lad straks, kablet ud, forsyningsvagten, og Ingen afgang på
   den dag, ladningen er til. Sænkes målet til under det, bilen har, stopper den. Ændringer på andre dage eller på
   den anden bil rører ikke perioden. Ændringer samles i 20 sekunder. Under minimum lades der videre til minimum.
   "Lader bilen?" læses fra laderen/bilen, ikke fra planen.
5. **Gamle Ingen-dage (`none`) læses som ✦ Insight, når Insight styrer.** Intet gemt ændres. Kun dage, brugeren
   sætter til Ingen afgang efter opdateringen, er Ingen afgang (ny gemt værdi).
6. **Én besked pr. ophold** (regel 7 ændres): én, når bilen sættes i (planen), og én, når opholdet er slut
   (kvitteringen). Start og stop undervejs sender ingen. Kan slås fra som i dag; stille timer gælder. Fejl og "når
   ikke målet" straks.
7. **Mandag–søndag med skift til næste uge** på de tre skærme; engangsdage 14 dage frem (`vehicle.week_days` har
   `range(7)`). Feltets tekst må ændre sig på Insight-dage, så ✦ Insight og Ingen afgang kan skelnes.
8. **Ny plan kun, når noget sker:** nye priser, bil hjem/sat i/kørt, en afgang passeret, brugeren har gemt. Ikke
   hver time. (25/11 kl. 00.00 faldt Mercedesens mål fra 36 til 33 %, og ladningen kl. 03 forsvandt.)
9. **Regel 2 står.** Den gælder kun natten; om dagen kan kablet flyttes. Appen viser allerede "No cable swap".

Ikke aftalt: **klima ud fra vejrudsigten** (b101) er en ny regel, som brugeren skal spørges om først.
Vejrudsigten hentes allerede time for time i `supply_control` (husets forbrug).

## Rækkefølge

| Beta | Indhold |
| --- | --- |
| b96 | Stopfejlen fra b94 (`quarters.remaining`), de sidste minutter af en time, 99 % = nået. |
| b97 | FÆRDIG: funktionslisten (`handoff/FUNKTIONER.md`). Bilernes uge og bilens Afgange: mandag–søndag og ugeskift (`_xFrom`, `_xWeekNo`, `_xDepAt` i panelet). |
| b97 (fortsat) | FÆRDIG: Læring · Opladning (`ugeplan()` i `ev-planner-insight.js`): mandag–søndag med ugeskift (`S.wkNo`, `PLAN.weekly`), en nat står under den dag, den ender. Tidslinjen under er uændret. |
| b98 | FÆRDIG: låst periode (regel 15: `WeekCar.held`, `Insight._under_way`, `_same_stay`, `_free`) og ny plan kun, når noget sker (regel 6: `Insight._due`, `WEEK_KEPT_HOURS`). Ikke bygget: at en ny plan kun vinder, hvis den er 1 kr. billigere; ændringer samlet i 20 s; én besked pr. ophold. |
| b99 | FÆRDIG: dagens vælger (regel 16). Ny indstilling `day_off` (ugedag eller dato); ✦ Insight = `none` uden `day_off`. Panelet: `_xEditorHtml`/`_xEditorAct` har en gren for `_xWeekly()`, `d.off`/`d.learned` i `_xDeps`, `_xOnceFor` + `day_as_once` i `_vcommit` (batteriets håndtag, valg A), `_xTiming` (tidsvælgeren bliver åben). `week_brief` har `leaves`. Ikke bygget: at `_home` lærer hjemme-timer uden om Ingen afgang-dage (kun kørslen springes over). |
| b100 | FÆRDIG: én besked pr. ophold (`stop_notice` i `household.py`, regel 7). Ikke bygget: at en ny plan kun vinder, hvis den er 1 kr. billigere; ændringer samlet i 20 s. De hører til b101. |
| b101 | FÆRDIG (27/11, efter en formiddag hvor planerne ikke var ens): **kablet bestemmer** (regel 17: `WeekCar.plugged`, `plan_week(keep=True)`; en bil uden kabel får ikke timen nu, bilen i laderen beholder sine timer, til stikket flyttes; `_due` lægger planen igen, når en bil uden kabel når sin time), **ingen opfundet afgang** (regel 10, `Insight._home`), **én plan på alle skærme** (regel 1: `Insight.week_live`/`_periods`; `week_brief` og Læring får perioderne, laderen følger). Minimum med det samme er brugerens eget valg: "Lad ved lavt batteri" (regel 14). Panelet er ikke ændret. Ikke bygget: ugeplanen regnet direkte i kvarterer; ny plan kun hvis 1 kr. billigere; ændringer samlet i 20 s; at fejlen `limit_not_above_soc` ("Ladet til målet") også bruges, når de sidste minutter af en time ikke startes. |
| b102 | FÆRDIG (27/11, fundet ved kontrol af b101 i drift): et ophold over flere dage beholder sine første timer (`quarters.driven`, regel 1). Kendt og ikke rettet: en bil, der er ude nu, står med en lært afgang "i næste time" i `leaves` (`gone[0]` er altid False i `Insight._home`); den kræver intet, men dagens felt kan vise et ✦-klokkeslæt for en bil, der allerede er kørt. |
| b103 | FÆRDIG (27/11 aften, godkendt af brugeren): **én regel for laderen** (regel 2 rummer nu regel 17): bilen i laderen har laderen, også natten (`plan_week(keep=True)` gør de nætter, den lader i, til dens egne); en nat givet efter behov til en bil, der ikke lader i den, er fri (`free`, planen lægges igen). Dagens felt viser niveauet ved afgangen (`leaves[].level`, `_xDeps.levelAt`). |
| b104 | FÆRDIG (27/11 aften, godkendt af brugeren): **én plan**: `make_week` lægger hvert ophold ud i kvarterer én gang (`car["laid"]`, `_lay_stay`), `Insight.lay_out` følger dem (`_follow`), skærmene får de samme perioder (`charges` i ugeplanen selv; `week_live` returnerer bare ugeplanen). Brugt op før målet: planen lægges igen én gang (`ran_out`). Vagten står stadig som stille sikkerhed. Den gamle udregning fra `parts` bruges kun, når laderen holdes nede for huset. |
| b104 (rettelser) | Tre gennemlæsninger 27/11 aften (ugeplan mod regler, plan til lader, skærme mod plan). Rettet: mål = opholdets top (`max(soc_typical)` over ladetimerne), `keep` kun for `WHY_NEED`, én lader/ét kabel (`plugged=None` → False når en anden bil sidder i; holder kun hjemme), bil ude nu har `gone[0]=True`, aftenbeskeden vælger bilen med natten (`week_pick`), ny plan ved stik i ved timeskift / kalender / flyttede perioder, soc-udfald holder planen (`last_soc_seen`), lavt batteri + margen, sommertid (UTC), `run` og `end_of_day` til skærmene, `typical` i `week_brief`, Læring i minutter. **Ikke rettet (næste runde):** klar-tid i den time, der er nu, droppes (07.00–07.30); xx:30 bruger ikke halvtimen før; kun dagens første afgang tæller, og en tur senere samme dag får ikke sin egen afgang; et Fast-mål løfter "preferred" hele ugedagen; en engangsdato rammer samme ugedag ugen efter (time 158–167); "Ingen afgang"-dage kræver reserven; `use_ready_by=false` + dagens vælger; prisgrafen på bilens side viser kun opholdet; turmål over bilens grænse hæves ikke for kalenderture; genstart midt i en periode mister regel 15; Forside viser ikke Insights lærte afgange (spørg brugeren med billede). |
| b101 | Ugeplanen i kvarterer, direkte til laderen, med forsyningsgrænsen. Mellemleddene fjernes. Nyt facit fra rigtige nætter. |
| b106 | Vejrudsigt i Insights behov, klima i planen (spørg først). |

## Tests fra modellen, der skal ind i koden (skrives først, skal fejle først)

✦ vises ikke uden Insight · mål kan kun sættes på en Afgang · Ingen afgang fjerner den lærte afgang · dagens felt
kan altid ændres · en periode i gang er låst, når den anden bil ændres · låsen holder også anden gang · Ingen afgang
på dagen stopper perioden · en nat har kun én bil · bilen uden kabel lader ikke i den nat, der er i gang · ingen
løse perioder (1 kr. pr. ny periode gælder på tværs af afgange) · batteriet mellem 0 og 100 % · forsyningsgrænsen
sænker farten.

## Det, modellen lærte os

- "Lader bilen?" må ikke læses ud af planen: den nye plan kender ikke fortiden.
- Strøm til en senere afgang skal lægges i forlængelse af en periode, ikke som en løs halv time.
- Dagens felt skal kunne ændres, også når dagens afgang er passeret.
- Ved genstart sendes intet, før ugeplanen er læst (`_async_after_start`); linjerne "frigivet … plan mod 100 %" i
  tidslinjen 25/11 kl. 20.18–22.34 var brugerens genstarter og gav ingen kommandoer.
