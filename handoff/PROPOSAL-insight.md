# Forslag: tre rettelser af Insight (svaghed 1, 2 og 3) i én beta

Til brugerens godkendelse. Intet er udgivet, og `PLANREGLER.md` er ikke ændret: reglerne nedenfor er forslaget, ordret.
Grenen `insight-fixes` (oven på `main` 6fc6df8, 2.5.2b43) samler `fix12-combined` (svaghed 1 og 2), `fix12-cmd`
(kommandoerne) og `fix3-weekday` (svaghed 3). Baggrund og flere målinger: `PROPOSAL-fix1.md`, `PROPOSAL-fix2.md`,
`PROPOSAL-fix3.md`.

Uden Insight er intet ændret (regel 0): facit `tests/golden/without_insight.json` er uændret og består, og
simulatorens 94 husstande giver nøjagtig de samme tal som på `main`.

## De tre svagheder og rettelserne

**1. To biler ved hver sin lader bag én grænse på forsyningen.** Ugeplanen regnede hver bil ved fuld effekt, som om den
var alene. Begge valgte samme billigste nat ved 11 kW; grænsen kunne kun give hver omkring halvdelen, og resten blev
ladet i dyre aftentimer, eller bilen kørte med for lidt. *Rettelsen:* ugeplanen regner hver bil ved den del af grænsen,
den kan få i hver time (grænsen minus vagtens margen, huset og en gæst, delt mellem de biler, der lader i timen), og
lægger bilens timer ud ved den strøm. Er der ikke plads til begge, skiftes de i hele blokke. Desuden sendes der ikke
flere kommandoer til laderne end nødvendigt: en styret bil beholder sin strøm i den time, den lader i, og det, den
mangler, lægges lige ved siden af dens egne timer i stedet for i en ny time.

**2. To eller tre biler ved én lader.** Bilen uden kabel blev planlagt i timer, hvor den anden bil sad i laderen, og
ingen blev bedt om at flytte stikket (aftenens spørgsmål kunne ikke sendes siden 2.5.2b42). Så så den ikke ud til at
mangle noget og kørte fx lørdag på en tur på 200 km med for lidt. *Rettelsen:* planen regner aldrig med et kabel, ingen
har lovet at flytte. Bilen i laderen har natten, til husstanden svarer "Jeg sætter X i". Ugeplanen prøver de kommende
nætter på skift og spørger om aftenen, når en anden bil bør have natten.

**3. En fast lang ugedag.** Insight lærte hver ugedag af alle dage, hvor samme ugedag kun vejede 3 gange så meget som
en anden. En bil, der kører 200 km hver lørdag og 80 km på hverdage, fik lørdagen lært som en hverdag og kørte med for
lidt; på de forsigtige trin løftede samme lørdag alle andre dage. *Rettelsen:* er en ugedag set mindst 3 gange, vejer
dens egne dage tre fjerdedele (kun `insight_model.py`).

## Målt på den samlede gren (29/12, den rigtige integration)

Tal: kr./kWh · kWh for lidt (+ kvarterer over grænsen, kommandoer eller flytninger af stikket, hvor det er
målt). "Main" er 2.5.2b43 med Insight. Med Insight lades der tit lidt færre kWh (bilerne ender ved ugens mål, ikke
80 %), så kr./kWh og kWh for lidt skal læses sammen.

**Svaghed 1 – to biler ved hver sin lader, 40 lærte dage, 7 dage**

| Husstand | Uden Insight | Main | Nu |
|---|---|---|---|
| 16 A, almindelig kørsel | 0,787 · 0 | 1,004 · 0 | 0,626 · 0 |
| 16 A, meget kørsel (200 km lørdag) | 0,979 · 0 | 1,043 · 33,9 | 0,740 · 0 |
| 25 A, almindelig kørsel | 0,697 · 0 | 0,601 · 0 | 0,586 · 0 |
| 25 A, meget kørsel | 0,691 · 0 | 0,667 · 34,9 | 0,645 · 0 |
| 16 A, måler, almindelig | 0,869 · 0 · 2 over | 0,824 · 0 | 0,589 · 0 |
| 16 A, måler, meget | 0,957 · 0 | 0,981 · 33,5 · 2 over | 0,688 · 0 |
| 25 A, måler, meget | 0,739 · 0 · 1 over | 0,775 · 34,4 · 2 over | 0,695 · 0 · 1 over |
| 16 A, måler, gæst, almindelig | 0,841 · 0 · 10 over | 1,009 · 0 · 10 over | 0,748 · 0 · 3 over |
| 25 A, måler, gæst, meget | 0,807 · 0 · 4 over | 0,766 · 33,5 · 1 over | 0,704 · 0 · 1 over |
| 25 A, måler, meget, måleren tavs fre. 20 – lør. 08 | 0,740 · 0 · 1 over | 0,779 · 35,3 · 1 over | 0,726 · 0 · 1 over |
| 16 A, gæst, meget | 0,983 · 0 · 24 over | 1,037 · 33,8 · 23 over | 0,781 · 0 · 4 over |

Med måler melder måleren hele tiden, som en rigtig måler. I de første målinger (29/12) meldte den kun hvert kvarter;
vagten regner en måler, der har tiet i 5 minutter, som væk og holder laderne på 6 A, til den er tilbage. Så ladede
bilerne næsten hele natten ved 6 A, mens planen regnede med deres del (8,5 A ved 25 A), og ved 25 A, måler, meget
kørsel manglede en bil 13,8 kWh lørdag (den anden 1,4). Det var målingen, ikke planen: med en måler, der melder,
mangler ingen noget. Er måleren virkelig væk natten før den lange dag, manglede en bil dog 9,5 kWh (den anden 0,7)
med Insight og 0 uden: nu regner den fælles plan en styret bil ved dens mindste strøm, så længe vagten ikke har nogen
måling (regel 41), og ingen mangler noget (0,694 → 0,726 kr./kWh i den uge). Kvartererne over grænsen med måler
findes også uden Insight: målingen går et kvarter ad gangen, og vagten skærer først i næste kvarter. Gæsten trækker
10 A uanset grænsen.

**Kommandoer til laderne – angriberens 12 forløb, to biler ved hver sin lader, 3 dage (7, hvor det står), 16 A (ellers som nævnt)**

Tal: kr./kWh · kWh for lidt · kommandoer (· kvarterer over grænsen).

| Forløb | Uden Insight | Main | Nu |
|---|---|---|---|
| Meget kørsel, 7 dage | 0,967 · 0 · 90 | 1,047 · 32,9 · 101 | 0,751 · 0 · 70 |
| Meget kørsel, måler og vagt, 7 dage | 0,896 · 0 · 70 | 1,000 · 32,5 · 83 · 4 over | 0,731 · 0 · 76 |
| Den ene bil væk 2 dage | 0,791 · 0 · 31 | 0,676 · 0 · 28 | 0,629 · 0,3 · 20 |
| Priserne mangler i 18 timer | 1,322 · 0 · 36 · 1 over | 1,147 · 9,7 · 33 | 0,784 · 0,1 · 38 · 1 over |
| Almindelig kørsel | 0,821 · 0 · 39 | 1,257 · 0 · 22 | 0,596 · 0 · 28 |
| Afgang kl. 4 og lang kørsel, 4 dage | 0,991 · 0 · 53 | 0,917 · 0 · 59 | 0,803 · 0 · 30 |
| Huset med spidser, måler og vagt, 7 dage | 0,809 · 0 · 57 · 5 over | 1,068 · 0 · 55 · 2 over | 0,708 · 0 · 47 · 6 over |
| EV Planner genstartet undervejs | 1,080 · 0 · 50 | 1,128 · 0 · 45 | 0,710 · 0 · 36 |
| En bil på én fase, en på tre, 4 dage | 1,207 · 0 · 51 | 1,101 · 0 · 31 | 0,792 · 0 · **53** |
| 25 A, en lader, der kun kan tændes og slukkes, 7 dage | 0,722 · 0 · 70 | 0,680 · 33,4 · 50 | 0,671 · 0 · 44 |
| Én bil på én fase, huset på samme fase, måler, 4 dage | 1,144 · 0 · 23 · 1 over | 1,130 · 0 · 18 · 1 over | 0,906 · 0 · 20 |
| Meget kørsel | 1,080 · 0 · 48 | 1,129 · 3,5 · 36 | 0,689 · 0 · 35 |
| **I alt** | **0,971 · 0 · 618 · 7 over** | **1,005 · 112,0 · 561 · 7 over** | **0,727 · 0,4 · 497 · 7 over** |

De tre forløb med måler er målt med en måler, der melder hele tiden (`ATK_METER_LIVE`). Med en måler, der kun melder
hvert kvarter (som i de første målinger), er vagten blind det meste af tiden; dér koster den fælles plans 6 A for en
styret bil (regel 41): meget kørsel, måler og vagt 0,930 · 0 · 72 → 1,036 · 0 · 106, huset med spidser 0,766 → 0,853
(52 kommandoer begge), én bil på én fase 0,938 · 1,9 · 29 → 1,005 · 0 · 32. Med en måler, der melder, er tallene de
samme med og uden den ændring.

**Svaghed 2 – biler ved én lader, 7 dage** (husstanden flytter stikket, når den bliver bedt om det)

| Husstand | Uden Insight | Main | Nu |
|---|---|---|---|
| 2 biler, 25 A, meget, sætter den tommeste i, svarer | 0,723 · 0 | 0,714 · 34,4 | 0,687 · 0 · 1 flytning |
| – svarer ikke | 0,723 · 0 | 0,714 · 34,4 | 0,687 · 0 |
| 2 biler, 25 A, meget, altid den samme i, svarer | 0,675 · 80,1 | 0,673 · 80,1 | 0,687 · 0 · 3 flytninger |
| – svarer ikke | 0,675 · 80,1 | 0,673 · 80,1 | 0,637 · 80,1 |
| 2 biler, 25 A, almindelig kørsel | 0,733 · 0 | 0,603 · 0 | 0,617 · 0 |
| 2 biler, 16 A, meget, svarer | 0,770 · 0 | 0,963 · 17,1 | 0,762 · 0 · 1 flytning |
| – svarer ikke | 0,770 · 0 | 0,963 · 17,1 | 0,760 · 0 |
| 3 biler, 25 A, meget | 0,745 · 21,2 | 0,910 · 79,5 | 0,746 · 24,1 · 1 flytning |
| 3 biler, 16 A, meget | 0,832 · 19,6 | 0,817 · 92,1 | 0,831 · 23,1 · 1 flytning |

**Svaghed 3 – faste ugedage, 7 dage** (63 A, 200 km lørdag, 80 km på hverdage, 90 lærte dage med 10 % spredning)

| Husstand | Uden Insight | Main | Nu |
|---|---|---|---|
| Én bil | 0,675 · 0 | 0,671 · 0 | 0,628 · 0 |
| Én bil, 40 dage uden spredning | 0,673 · 0 | 0,579 · 17,8 | 0,598 · 0 |
| To biler | 0,678 · 0 | 0,679 · 0 | 0,655 · 0 |
| To biler, den ene væk 2 dage | 0,653 · 0 | 0,652 · 0 | 0,611 · 0 |
| To biler, almindelig kørsel | 0,692 · 0 | 0,599 · 0 | 0,598 · 0 |

**Delt lader og aftenens spørgsmål – angriberens sidste runde (29/12), 7 dage**

Tre biler, 16 A, måler, der melder hele tiden, meget kørsel (200 km lørdag); Bil 1 har sin egen lader, Bil 2 og Bil 3
deler en. Husstanden sætter den tommeste bil i, når bilerne kommer hjem, og svarer "Jeg sætter X i" med det samme,
medmindre andet står. Tal: kr./kWh · kWh for lidt · kommandoer (· flytninger af stikket). "Før" er grenen før de tre
rettelser nedenfor (`insight-fixes` og måleren; samme tal på begge).

| Husstand | Uden Insight | Main | Før | Nu |
|---|---|---|---|---|
| Som beskrevet | 0,849 · 0 · 107 | 0,910 · 48,0 · 93 | 0,811 · 0 · 102 | 0,860 · 0 · 98 · 1 |
| Bil 2 sættes altid i (vane) | 0,792 · 80,1 · 87 | 0,831 · 97,4 · 95 | 0,811 · 0 · 99 · 3 | 0,812 · 0 · 104 · 3 |
| – svarer ikke | | | 0,767 · 80,1 · 58 | 0,761 · 80,1 · 56 |
| – svarer efter 4 t 40 min (efter midnat) | | | 0,892 · 0 · 91 · 3 | 0,848 · 0 · 88 · 3 |
| – svarer først næste morgen | | | 0,794 · 80,1 · 84 | 0,761 · 80,1 · 56 |
| – genstartet tirsdag 19.45 | | | 0,803 · 0 · 83 · 3 | 0,812 · 0 · 104 · 3 |
| – Insights aftenbesked slået fra | | | 0,811 · 0 · 99 · 3 | 0,812 · 0 · 104 · 3 |
| En gæst lader to nætter ved den delte lader | 1,318 · 0,2 · 95 | 1,127 · 40,9 · 76 | 1,047 · 3,8 · 109 · 2 | **1,092 · 16,6 · 118 · 3** |
| Priserne mangler i 18 timer | 1,168 · 0,2 · 121 | 0,916 · 46,4 · 96 | 0,833 · 13,4 · 105 | 0,898 · 0,2 · 87 |
| Bil 1 væk 2 dage | 0,801 · 0 · 81 | 0,863 · 33,2 · 70 | 0,794 · 0 · 69 | 0,794 · 0 · 69 |
| 25 lærte dage | 0,849 · 0 · 107 | 0,920 · 51,9 · 110 | 0,849 · 0 · 97 | 0,857 · 0 · 89 |
| Bil 3 uden fast lader ("findes hver gang") | 0,841 · 52,4 · 124 · 6 | 0,945 · 101,4 · 88 · 8 | 0,714 · 80,1 · 84 · 8 | 0,714 · 80,1 · 84 · 8 |
| Opgraderet onsdag 19.45 fra main, 1 dag | | | 0,965 · 13,6 · 2 (intet spørgsmål onsdag) | 1,088 · 0 · 12 · 1 |

Rettet i denne runde (regel 2 og 7, ordlyden nedenfor):

- **Timen, bilen i laderen kører i** (kl. 7.30: timen 7-8), regnede ugeplanen som fri, så bilen uden kabel blev
  planlagt kl. 7-8 ved sin fulde del, ingen satte den i, og den så ikke ud til at mangle noget: intet spørgsmål, og
  den kørte med for lidt (priserne mangler: 13,4 kWh for lidt → 0,2, som uden Insight). Timen er nu bilen i laderens.
- **Genstartet mellem 19.30 og 21:** den første ugeplan blev lavet, før aftenens biler var set, timen efter lavede
  ingen ny plan (regel 6), og fra kl. 21 var det nat: spørgsmålet kom aldrig, og Bil 3 kørte torsdag med 0 %. Nu ses
  aftenens biler først, og spørgsmålet kommer ved første tik efter starten (en genstart giver nu samme forløb som ingen
  genstart). Det ændrer også, hvilke biler trinene på "Hvor forsigtig" tilpasses efter den første dag efter en start
  (som de andre dage): derfor 0,679 → 0,710 kr./kWh i forløbet "EV Planner genstartet undervejs" ovenfor.
- **Et svar næste morgen** gav næste nat væk: ingen satte bilen i, og bilen i laderen fik intet (kørte torsdag med
  57 % mod 80 %). Et svar gælder nu kun den nat, der blev spurgt om (torsdag: 80 %).

Ikke løst (målt, ikke rettet):

- **Gæsten:** 3,8 → 16,6 kWh for lidt (Bil 3 lørdag; uden Insight 0,2). To årsager. (1) Den fælles plan fulgte ikke
  altid ugeplanens timer: Bil 2 fik torsdag nat 5,1 af de 13,6 kWh, ugeplanen gav den (dens timer 23-01 kom kl. 5-7).
  Rettet 30/12, se næste afsnit: 0 kWh for lidt. (2) En fri lader om aftenen (bilen i den er kørt om morgenen) regnes
  for den bil, ugeplanen vælger, også når husstanden sætter en anden i. Ikke rettet; målt, se næste afsnit.
- **En bil uden fast lader ved den delte lader** regnes som sin egen lader: regel 2 og spørgsmålet gælder ikke, og
  dens påmindelse kl. 18 tager stikket fra Bil 2 hver aften (også uden Insight). Bil 2 mangler 80,1 kWh med Insight
  mod 52,4 uden (main 68,0): ugeplanen lægger Bil 2 i nattens billige timer, som den aldrig får, hvor bilens egen plan
  uden Insight tager lidt kl. 16-18. Uændret af denne runde; en rettelse kræver, at ugeplanen ved, hvilken lader bilen
  bruger.
- **En måler, der kun melder hvert kvarter** (3 biler, meget kørsel): uden Insight 1,212 · 10,8 · 96 og 8 beskeder
  "kan ikke nå X %" (3 om natten), main 1,103 · 72,8 · 76 (8, 4 om natten), nu 1,254 · 2,0 · 133 (9, 5 om natten).
  Beskederne kommer, når vagten holder laderne på 6 A; at sende dem om natten er en regel om beskeder, ikke rettet her.
- **Modsigelsen 19.30 "… 64 % inden kl. 8" og 21.30 "kan ikke nå 68 %"** fandtes kun med en måler, der melder hvert
  kvarter; med en måler, der melder, kommer den ikke i målingerne.
- **Kommandoerne med gæst** (+43 % mod main): main mangler 40,9 kWh; mod uden Insight er det 118 mod 95. Bil 1 lader
  i to blokke om natten også uden Insight (de to billigste timer).

### Den fælles plan følger ugeplanens timer (30/12)

Bag en grænse på forsyningen gav den fælles plan den første bil i køen hele pladsen i en time, ugeplanen havde delt
mellem to biler; den anden bils timer blev lagt et andet sted (Gæsten: Bil 2's 23-01 blev kl. 5-7, ugeplanen blev lavet
igen kl. 4, og bilen fik 5 af 14 kWh). Nu får en styret bil først sin egen del (fra nettet) af hver af sine timer, hvor
bilernes dele kan lade på én gang (hver mindst 6 A); ellers skiftes bilerne i timen som før. Derefter dens egne timer,
timerne ved siden af og til sidst den billigste time, som før. Uden vagt sættes laderne efter planen i hele ampere: hvor
de rundede strømme ville tage mere end pladsen i en time, rundes ned (25 A uden måler gav ellers 20 og 39 kvarterer over
grænsen, 9,5 + 9,5 A sat til 10 + 10 A). Starter to styrede biler i samme minut, regnes en bil, der lige er startet og
endnu ikke trækker strøm, ikke af målerens tal som huset (ellers startede den anden ved 14 A ved siden af den førstes
10 A: 26 A på 25 A). Uden Insight er intet ændret: facit består, simulatorens 94 husstande giver samme tal.

Angriberens husstande (3 biler, 16 A, måler, der melder hele tiden, meget kørsel), 7 dage. Tal: kr./kWh · kWh for
lidt · kommandoer (· flytninger af stikket). "Planafvigelse": kWh, nætternes timer afveg fra planen kl. 21 i alt.

| Husstand | Uden Insight | Før | Nu | Planafvigelse før → nu |
|---|---|---|---|---|
| Som beskrevet | 0,849 · 0 · 107 | 0,860 · 0 · 98 · 1 | 0,874 · 0 · 98 · 1 | 242 → 184 |
| Bil 2 sættes altid i (vane) | 0,792 · 80,1 · 87 | 0,812 · 0 · 104 · 3 | 0,812 · 0 · 84 · 3 | 219 → 183 |
| – svarer ikke | | 0,761 · 80,1 · 56 | 0,771 · 80,1 · 75 | 234 → 162 |
| – svarer efter 4 t 40 min | | 0,848 · 0 · 88 · 3 | 0,833 · 0 · 86 · 3 | 351 → 334 |
| – svarer først næste morgen | | 0,761 · 80,1 · 56 | 0,771 · 80,1 · 75 | 234 → 162 |
| – genstartet tirsdag 19.45 | | 0,812 · 0 · 104 · 3 | 0,812 · 0 · 84 · 3 | 220 → 184 |
| – Insights aftenbesked slået fra | | 0,812 · 0 · 104 · 3 | 0,812 · 0 · 84 · 3 | 219 → 183 |
| En gæst lader to nætter ved den delte lader | 1,318 · 0,2 · 95 | 1,092 · 16,6 · 118 · 3 | **0,988 · 0 · 124 · 1** | 277 → 157 |
| Priserne mangler i 18 timer | 1,168 · 0,2 · 121 | 0,898 · 0,2 · 87 | 0,889 · 0,2 · 90 | 219 → 181 |
| Bil 1 væk 2 dage | 0,801 · 0 · 81 | 0,794 · 0 · 69 | 0,794 · 0 · 66 | 204 → 152 |
| 25 lærte dage | 0,849 · 0 · 107 | 0,857 · 0 · 89 | 0,850 · 0 · 98 | 252 → 178 |
| Bil 3 uden fast lader | 0,841 · 52,4 · 124 · 6 | 0,714 · 80,1 · 84 · 8 | 0,715 · 80,1 · 88 · 8 | 364 → 370 |
| Opgraderet onsdag 19.45 fra main, 1 dag | | 1,088 · 0 · 12 · 1 | 1,169 · 0 · 6 · 1 | |

Andre målinger på grenen (før → nu): to biler ved hver sin lader (18 forløb) er uændrede eller bedre undtagen 16 A,
måler, meget kørsel, måleren tavs fre.-lør. (0,688 → 0,717, 0 for lidt); 25 A, måler, meget kørsel 0,695 → 0,627 og
med måleren tavs 0,726 → 0,695 (1 → 0 kvarterer over); 16 A, måler, gæst 0,748 → 0,740. Biler ved én lader (9) og
faste ugedage (5): samme tal (±0,005). Kommandoforløbene (15): samme tal i 11; en lader, der kun kan tændes og slukkes
0,671 · 44 → 0,678 · 47; meget kørsel med måler, der melder 0,731 · 76 → 0,715 · 63; én bil på én fase med måler
0,906 · 20 → 0,847 · 29 kommandoer; meget kørsel, 7 dage 70 → 73 kommandoer (0,751 begge).

Prøvet og ikke valgt (en fri lader om aftenen, årsag 2): (a) en fri lader regnes for ingen bil, før en bil sidder i
den: som beskrevet 0,795 · 0 · 78 og gæsten 1,052 · 0, men priserne mangler: 12,0 kWh for lidt (Bil 2 lørdag); ugeplanen
så for lidt plads og valgte nætterne forkert. (b) Den første bil hjem, den tommeste, regnes sat i: 9-13 kWh for lidt i
tre husstande (planens niveauer ved hjemkomst rammer ikke husstandens valg). (c) Et spørgsmål, når bilerne kommer hjem
til en fri lader: husstanden i målingerne sætter en bil i, i samme øjeblik bilerne kommer hjem, før en besked kan nå
frem; det kræver en ny regel om beskeder (regel 7) og er ikke lavet. Med rettelsen ovenfor mangler gæsten intet.

Ikke løst her, løst bagefter (se "Løst før udgivelsen"): en bil uden fast lader ved den delte lader, "kan ikke nå X %"
om natten med en måler, der kun melder hvert kvarter, og to starter i samme minut uden Insight. Stadig uændret: en gæsts
plan holder i målingen laderen fra aftenen før (bilen i den står "laderen optaget" mandag nat, også uden Insight), og
ugeplanen regner med den nat.

Tidligere målinger gentaget på grenen med de tre rettelser: to biler ved hver sin lader (18 forløb), biler ved én
lader (9) og faste ugedage (5) giver nøjagtig samme tal som før; angriberens 12 kommandoforløb ligeså, undtagen
genstarten (ovenfor). Simulatorens husstande uden Insight er uændrede.

## Løst før udgivelsen (30/12, efter brugerens svar)

Tal: kr./kWh · kWh for lidt · kommandoer · flytninger af stikket. 3 biler, 16 A, måler, meget kørsel, 7 dage.

**En bil uden fast lader** (regel 2, nyt punkt):

| Husstand | Uden Insight | Med Insight før | Med Insight nu |
|---|---|---|---|
| Bil 3 uden fast lader, ny (ingen historik) | 0,841 · 52,4 · 124 · 6 | 0,715 · 80,1 · 88 · 8 | **0,760 · 0 · 86 · 1** |
| – svarer ikke på spørgsmålet | 0,841 · 52,4 · 124 · 6 | 0,715 · 80,1 · 88 · 8 | 0,760 · 0 · 86 · 1 |
| – fundet ved Carporten før (eller historik fra før) | 0,841 · 52,4 · 124 · 6 | 0,715 · 80,1 · 88 · 8 | 0,817 · 0 · 95 · 1 |
| – Bil 1 væk tirs.–tors. | 0,787 · 26,8 · 99 · 8 | 0,856 · 34,1 · 117 · 10 | **0,733 · 0 · 83 · 3** |
| – Bil 1 væk, Bil 3 tager den frie Garage | 0,804 · 13,2 · 112 · 6 | 0,900 · 21,1 · 156 · 8 | 0,727 · 8,7 · 85 · 3 |
| – Bil 2 sættes altid i (vane), svarer | 0,841 · 52,4 · 124 · 7 | 0,715 · 80,1 · 88 · 8 | 0,749 · 18,3 · 83 · 3 |
| – Bil 2 sættes altid i, svarer aldrig | 0,841 · 52,4 · 124 · 7 | 0,715 · 80,1 · 88 · 8 | **0,721 · 59,1 · 86 · 1** |

Den første aften uden historik er som før (påmindelsen kl. 20.15, stikket flyttes, bilen findes ved Carporten); fra
næste dag hører den til Carporten. Den sidste række er dårligere end uden Insight: husstanden følger påmindelserne,
men svarer aldrig på spørgsmålet, og efter regel 2 beholder bilen i laderen så natten (som ved en fast delt lader,
hvor det er 80,1 med og uden Insight). De 12 andre husstande, de 18 forløb med to biler ved én lader og simulatorens 94
husstande giver nøjagtig samme tal som før.

**"Kan ikke nå" med en måler, der kun melder hvert kvarter** (regel 41): opladningen er den samme (1,254 · 2,0 · 133).
Beskederne 9 → 3, om natten 5 → 0. De 3, der er tilbage, kommer kl. 6 og passer alle (bilen kørte med 70, 78 og 53 %
mod 80, 80 og 67 %). Af de 6, der ikke sendes, var 4 for biler, der kørte med 1-5 % under målet eller med målet, og 2
(lør. og søn. 19.30) for Bil 3, som husstanden samme aften tog stikket fra for Bil 2's nat. Uden Insight uændret
(8 beskeder, 3 om natten).

**To biler, der starter i samme minut** (vagten, alle husstande): testen viser 12 + 12 A ved siden af husets 3 A på 25 A
før, nu inden for grænsen. Facit uændret, simulatorens 94 husstande og alle målingerne uden Insight giver samme tal
(målingerne rammer ikke to starter i samme minut uden Insight).

## Det, husstanden mærker

- **Hver sin lader bag en grænse:** ingen nye beskeder. Bilerne lader tit samtidig ved lavere strøm og i længere tid,
  i stedet for at den ene lader fuldt og den anden i aftentimerne. Færre kommandoer til laderne end i dag (497 mod 561
  i de 12 forløb) og færre end uden Insight (618).
- **Én lader til flere biler:** et nyt spørgsmål om aftenen, når ugeplanen vil give natten til bilen uden kabel:
  "Sæt X i laderen i aften: ugeplanen lader den til N % inden kl. …" med "Jeg sætter X i" og "Behold Y". Det kommer,
  når Insight styrer, også når Insights aftenbesked er slået fra; højst ét om aftenen for en lader, aldrig i natten.
  Svares der ikke, beholder bilen i laderen natten, og planen er som uden Insight. I målingerne flyttede husstanden
  stikket 1 gang om ugen (den tommeste i) eller 3 gange (altid den samme i).
- **Faste ugedage:** ingen nye beskeder; bilen er klar til sin faste lange dag.

## Det, det koster, og det, der ikke er løst

- **25 A, måler, meget kørsel (13,8 kWh for lidt i de første målinger):** løst; det var målingens måler, der kun
  meldte hvert kvarter (se under svaghed 1). En måler, der er væk natten før den lange dag, gav 9,5 kWh for lidt;
  den fælles plan regner nu en styret bil ved dens mindste strøm, mens måleren er væk (regel 41).
- **En måler, der kun melder hvert kvarter** (vagten er blind det meste af tiden, også uden Insight): med regel 41's
  6 A for en styret bil mangler ingen noget, men det koster: meget kørsel bag 16 A 0,930 → 1,036 kr./kWh og 72 → 106
  kommandoer (80 uden Insight i samme måling).
- **En bil på én fase og en på tre:** 53 kommandoer mod 51 uden Insight (31 i dag). Med måler, der melder, sender
  Insight 76 kommandoer mod 70 uden ved meget kørsel bag 16 A. Ellers færre end uden Insight.
- **Tre biler ved én lader** kan heller ikke nås uden Insight (21 kWh for lidt); med Insight mangler 24 kWh, 3 mere
  end uden, til samme pris.
- **En husstand, der aldrig svarer,** får spørgsmålet de fleste aftener (6 beskeder på 7 dage i målingen) og ingen
  gevinst: planen er som uden Insight.
- **Laboratoriet** (tidligere kørsler, ikke gentaget på den samlede gren; prognosefejl, hjemmetider ikke lærte): to
  biler ved hver sin lader manglede 44 kWh i alt i 162 husstande med Insight, også med rettelserne (0 uden). Med
  svaghed 1's første udkast var Insight stadig dyrere pr. kWh end uden i 18 af 432 husstande (i dag 73).
- **Svaghed 3:** en lang tur, der holder op, glemmes langsommere (op til 8 uger på de forsigtige trin; i laboratoriet
  +1 til +1,6 kr. pr. husstand over 8 uger, højst +14,5 kr.). Én lang tur på en hverdag er ugedagens hårde dag ved
  90 % i nogle uger. Ugedage med lidt kørsel får en lav hård dag, så en tur, mønstret ikke kender, kan mangle lidt mere
  (7 af 246 husstande i laboratoriet manglede 1-3,5 kWh mere; samlet mangler de mindre end i dag).
- **En test, der vogter regel 4, 7 og 11, er ændret:** `test_the_evening_which_car_and_the_hold` har fået en
  forudsætning (den anden bil har sit mål), fordi nætterne på skift ellers giver den natten. Testen siger det samme som
  før. Tre tests i `tests/test_insight_model.py` er rettet til den nye vægt (se `PROPOSAL-fix3.md`).

## Forslag til ændringer i PLANREGLER (ordret)

### Ny regel 41 – Ugeplanen regner med den del af forsyningens grænse, bilen kan få

Brugeren dd/mm (2.5.2bNN): Når Insight styrer, og husstanden har en grænse på forsyningen, regner ugeplanen hver bil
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

Når ugeplanen styrer, sendes der ikke flere kommandoer til laderne end nødvendigt (brugeren dd/mm, 2.5.2bNN; en tester
havde fejl fra for mange kommandoer til en lader, der tæller dem). Bag en grænse på forsyningen regner den fælles plan
en styret bil ved det, den skal have, ikke rundet op til hele kvarterer, og til klar-tiden, ikke en time før (ugeplanen
har sin egen lærte buffer, regel 11). Skal bilen have mere end ugeplanens timer rummer, lægges det først i timerne lige
ved siden af dem, den har, så den lader længere i ét stræk, og først derefter i den billigste time. Lader bilen i sin
time, beholder den sin strøm, til den er færdig, også når det, der mangler, bliver mindre, og den stoppes ikke i en time
uden for ugeplanens timer, når mere af dens tid følger lige efter. I ugeplanens timer får hver styret bil først sin
egen del af timen fra nettet, hvor bilernes dele kan lade på én gang (hver mindst 6 A), så en bil før den i køen ikke
tager den del, ugeplanen gav den anden; ellers skiftes bilerne i timen som før. Uden vagt sættes laderne i hele ampere,
og de rundede strømme tager aldrig mere end pladsen. Har vagtens måler tiet i 5 minutter eller mere, holder
vagten laderne på deres mindste strøm, til den er tilbage; så regner den fælles plan en styret bil ved den mindste
strøm, til en halv time efter måleren sidst var væk, så timerne rækker (29/12: en måler væk natten før en lang lørdag
gav en bil 9,5 kWh for lidt). En plan lavet sådan siger ikke "kan ikke nå X %": beskeden venter på måleren og sendes,
når planen med måleren stadig ikke når målet, eller senest en time før afgangen (30/12: en måler, der melder hvert
kvarter, gav 5 sådanne beskeder om natten, 2 af dem for biler, der kørte med målet). En måler uden tilstand endnu
(Home Assistant starter) er ikke væk. Grænsen og vagten går
altid først. Uden Insight, og
med Insight slået til uden at styre, er intet ændret; facit er uændret.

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

### Regel 0, tilføjelse

I afsnittet om forsyningsgrænsen, efter "Med Insight holder grænsen altid, huset først (2.5.0b92).": "Ugeplanen regner
hver bil ved den del af grænsen, den kan få (regel 41)."

Og under Vagten (godkendt af brugeren 30/12, for alle husstande, også uden Insight): "Starter to biler i samme minut,
regnes en bil, der lige er startet og endnu ikke trækker strøm, ikke af målerens tal som husets: huset er målerens tal
minus de ladere, der trækker. (Før startede den anden bil, som om huset intet brugte: 12 + 12 A ved siden af 3 A i
huset på 25 A, til vagten skruede ned.)"

- Test: `tests/test_idle_share.py::test_a_car_started_a_moment_ago_is_not_taken_off_the_meter_as_the_house`

### Regel 1, tilføjelse

Efter "Holdes laderen nede for huset (forsyningsgrænsen), lægges opholdet ud igen ved den strøm, der er.": "Bag en
grænse på forsyningen er hver time af opholdet lagt ud ved bilens del af grænsen i den time; holdt nede til ikke under
den følges perioderne (regel 41)."

### Regel 11, tilføjelse

Efter "Ugeplanen regner med bilens egen lærte ladehastighed, bånd for bånd, ...": "aldrig over den del af forsyningens
grænse, bilen kan få i timen, regnet i batteriet med samme hastighed (regel 41)."

### Regel 23, tilføjelse

Efter "Fra næste tidsrum deler den fælles plan som før.": "Styrer ugeplanen, beholder bilen sin strøm i tidsrummet, til
den er færdig, og et tidsrum lige før mere af dens tid er dens (regel 41)."

### Regel 2, ny ordlyd (erstatter første punkt og undtagelsen fra 1/12)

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

Punkterne "En bil uden kabel lader ikke nu" og "Kablet flyttes ikke i natten" er uændrede. Uden Insight er alt som før
(regel 0). De otte tests, der står ud for regel 2 i dag, består uændret og bliver stående.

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

### Regel 2, nyt punkt: en bil uden fast lader

- **En bil uden fast lader.** Når Insight styrer, hører en bil, hvis lader findes hver gang, til den lader, den bruger:
  den, den sidder i nu, ellers den, den er fundet ved flest gange af sine sidste 10 tilslutninger (ved lige mange den
  seneste). En bil fra før, der ikke har nogen talt endnu, tæller sine sidste ladninger hjemme ved laderens navn. Deler
  den laderen med en anden bil, gælder reglen og aftenens spørgsmål som ved en fast delt lader: bilen i laderen har
  den, og bilens påmindelse beder ikke om at tage stikket fra den bil, der sidder i; spørgsmålet kommer i stedet.
  Sidder den ved en anden lader (fx en, hvis bil er væk), planlægges den dér. En ny bil, der ikke er fundet nogen
  steder endnu, planlægges som før, som om den havde sin egen lader. Uden Insight er intet ændret (regel 0); de fundne
  ladere gemmes, intet slettes. (30/12: tre biler, to ladere bag 16 A; Bil 3's påmindelse kl. 18 tog stikket fra Bil 2
  hver aften, og Bil 2 manglede 80 kWh på en uge, mod 52 uden Insight.)

- Test: `tests/test_found_charger.py::test_the_charger_found_counts_once_for_each_plug_in_and_is_kept_over_a_restart`
- Test: `tests/test_found_charger.py::test_the_charger_it_uses_is_the_one_it_was_found_at_the_most`
- Test: `tests/test_found_charger.py::test_steered_a_car_found_each_time_shares_the_charger_it_uses`
- Test: `tests/test_found_charger.py::test_steered_a_car_at_another_charger_now_is_planned_at_that_one`
- Test: `tests/test_found_charger.py::test_the_household_counts_the_charger_a_car_found_each_time_is_found_at_and_keeps_it`

### Regel 7, tilføjelse

Ved en delt lader sendes Insights spørgsmål om at flytte stikket, når Insight styrer, også når aftenbeskeden er slået
fra (brugeren 29/12; regel 2): ved aftenbeskedens tid, eller senere samme aften, når en bil kommer hjem eller sættes i,
eller EV Planner er startet igen. Højst ét om aftenen for en lader, aldrig i natten. Det sendes igen, når nattens bil
ikke sidder i, og en anden bil gør, som i 2.5.2b41, men ikke til en bil, der har sit mål (2.5.2b42).

- Test: `tests/test_insight.py::test_the_swap_question_is_asked_when_a_car_comes_home_after_its_time_once_an_evening`
- Test: `tests/test_insight.py::test_the_swap_question_is_asked_after_a_restart_in_the_evening`

### Ny regel 42 – Ugedagens egne dage bestemmer dens hårde dag

Insight lærer, hvad hver ugedag tager, af bilens egne dage (brugeren dd/mm, 2.5.2bNN). Er en ugedag set mindst 3 gange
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

Alle 38 tests ovenfor findes og består på grenen (30/12).

## Når reglerne er godkendt

- Reglerne skrives ind i `PLANREGLER.md` med dato og betanummer; `tests/test_planregler.py` holder øje med testene.
- Et resumé af regel 41 og 42 i `RULES` i `scripts/build_site.py` (`tests/test_site.py`).
- Betanummeret sættes i kommentarerne, der siger "2.5.2bNN": `supply_control.py` (3 steder), `supply.py` (2),
  `tests/test_shared_commands.py` (1). Kommentarer, der siger "proposal fix2", "(fix2)" eller "fix 3", rettes til
  regel 2, 7 og 42: `insight.py`, `weekplan.py`, `household.py`, `insight_model.py`.
- `manifest.json` og `CHANGELOG.md` (teksten nedenfor). Betanummeret også i `supply_control.py`'s to nye kommentarer
  om en måler, der er væk (`METER_GONE_HOLD`, `shared_car`).

## Udkast til CHANGELOG (2.5.2b44)

```markdown
## [2.5.2b44] - 2026-12-DD

### Fixed
- **Two cars on their own chargers behind one supply limit no longer pick the same night** (PLANREGLER rule 41): with
  Insight steering, the week plan counted each car at its full power, as if it were alone. Both chose the cheapest
  night at 11 kW; the limit could give each only about half, and the rest was charged in the evening's dear hours, or
  a car left short (a week at 16 A: 1.00 kr/kWh with Insight against 0.79 without). Each car is now planned at its
  share of the room in every hour – the limit, less the guard's margin, the house and a guest – and its hours are laid
  out at that current. With no room for both at once, they take turns in whole blocks. While the guard's meter has been
  silent for 5 minutes or more, the joint plan counts a steered car at its least current, as the guard holds it.
- **No more commands to the chargers than needed** (rule 41): behind a supply limit, a steered car keeps its current in
  the hour it charges in until it is done, and what it still needs goes next to its own hours, not into a new one. In
  twelve test weeks: 497 commands against 561 before (618 without Insight).
- **One charger, two or three cars: the evening question is sent again** (rules 2 and 7; it was never sent since
  2.5.2b42). The week plan no longer counts on a cable nobody has said they will move: the car in the charger keeps
  the night until the household answers "Jeg sætter X i". The coming nights are tried in turn, and Insight asks in the
  evening when another car should have the night – also with Insight's evening message off, also after a restart in
  the evening, at most once an evening for a charger, never in the night. An answer counts only for the night it was
  asked about, and the hour the car in the charger leaves in is still its own. Unanswered, the plan is as without Insight. Before, a car without the cable could
  be planned for hours it could not have and leave for a long trip with too little.
- **A long weekday every week is learned as that weekday** (rule 42): a weekday seen three times or more is learned
  from its own days (three quarters of the weight). A car that drives 200 km every Saturday was planned for an ordinary
  day and left with too little; at the careful levels the same Saturday raised every other day.
- **A car whose charger is found each time shares the charger it uses** (rule 2): with Insight steering, it belongs to
  the charger it is in, else the one it was found at the most in its last ten plug-ins. Its reminder no longer asks to
  take the cable from the car in that charger every evening; the evening question comes instead. Before, the other car
  never got the night the week plan had given it (80 kWh short in a test week, 52 without Insight; now none).
- **"Cannot reach X %" waits for a silent meter** (rule 41): a plan made while the guard's meter is silent counts the
  car at its least current, and its warning now waits for the meter, at most until an hour before the departure. A
  meter that reports every quarter gave five such messages at night, two for cars that left at their target.

### Changed
- **Two cars starting in the same minute, with the guard's meter, in every household** (the owner's approval): a car just
  started that draws nothing yet is no longer taken off the meter's reading as the house, so the two start within the
  limit instead of over it until the guard turns them down.

Without Insight nothing else has changed (rule 0).
```
