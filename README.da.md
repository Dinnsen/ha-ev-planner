<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.png">
    <img src="docs/images/logo.png" alt="EV Planner" width="420">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/Dinnsen/ha-ev-planner/releases"><img alt="Version" src="https://img.shields.io/github/v/release/Dinnsen/ha-ev-planner?style=flat-square&label=version&color=00B894"></a>
  <a href="https://github.com/Dinnsen/ha-ev-planner/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/Dinnsen/ha-ev-planner/total?style=flat-square&label=downloads&color=00B894"></a>
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=Dinnsen&repository=ha-ev-planner&category=integration"><img alt="Marketplace" src="https://img.shields.io/badge/Marketplace-default-41BDF5?style=flat-square&logo=homeassistant&logoColor=white"></a>
  <img alt="Home Assistant 2026.3+" src="https://img.shields.io/badge/Home%20Assistant-2026.3%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white">
  <a href="https://github.com/Dinnsen/ha-ev-planner/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/Dinnsen/ha-ev-planner/tests.yml?branch=main&style=flat-square&label=tests"></a>
  <a href="LICENSE"><img alt="Licens: MIT" src="https://img.shields.io/badge/licens-MIT-97ca00?style=flat-square"></a>
  <a href="https://buymeacoffee.com/dinnsen"><img alt="Buy Me a Coffee" src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-st%C3%B8t-ffdd00?style=flat-square&logo=buymeacoffee&logoColor=black"></a>
</p>

<h3 align="center">Lader husstandens elbiler, når strømmen er billigst – og gæstens med.</h3>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=Dinnsen&repository=ha-ev-planner&category=integration"><img alt="Installér fra Marketplace" src="https://img.shields.io/badge/Install%C3%A9r-fra%20Marketplace-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white"></a>
  <a href="docs/GUIDE.da.md"><img alt="Hele guiden" src="https://img.shields.io/badge/L%C3%A6s-hele%20guiden-00B894?style=for-the-badge"></a>
  <a href="https://dinnsen.github.io/ha-ev-planner/"><img alt="Sådan virker det" src="https://img.shields.io/badge/Se-s%C3%A5dan%20virker%20det-16202A?style=for-the-badge"></a>
</p>

<p align="center">🇬🇧 <a href="README.md">Read in English</a></p>

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/tour/da/classic-cars.jpg" width="250" alt="Classic"><br><b>Classic</b><br><sub>enkel og manuel</sub></td>
<td align="center" width="33%"><img src="docs/images/tour/da/futuristic-front.jpg" width="250" alt="Futuristic"><br><b>Futuristic</b><br><sub>gaden, uret, 3D-biler</sub></td>
<td align="center" width="33%"><img src="docs/images/tour/da/modern-cars.jpg" width="250" alt="Modern"><br><b>Modern</b><br><sub>alle funktioner</sub></td>
</tr>
</table>

<p align="center"><sub>Tre modes, valgt for hver person. Planerne er de samme i alle tre.</sub></p>

## Kort fortalt

- ⚡ **Billigste ladning** ud fra kvarters- eller timepriser, klar til I kører.
- 🚗 **Lige så mange biler og ladere, I vil.** Bilen eller laderen starter og stopper – eller EV Planner minder jer bare om det.
- 📅 **Afgange:** hver ugedag med sin egen tid og sit eget mål, eller *Morgen*, *Weekend*, *Ferie* … som engangsvalg.
- 🧠 **Insight** (slås til): lærer bilernes dage og planlægger hele ugen for dem alle.
- 🏠 **Hele huset:** sol, husbatteri, varmepumpe og en fælles sikring med vagt.
- 👋 **Gæstebilen:** nummerplade, prisur og regning.
- 🔔 **Beskeder** på telefonen, live mens den lader, og en kvittering om morgenen.
- 🇩🇰 🇬🇧 Dansk og engelsk, lyst og mørkt, i sidemenuen og som app.

## Overblik

<table>
<tr>
<td width="50%" valign="top"><img src="docs/images/features/da/clock.jpg" width="100%" alt="Prisuret">
<h4>🕐 Prisuret</h4>
<ul><li>hvornår den lader, og for hvad</li><li>hvad I sparer mod at lade nu</li><li>de billigste kvarterer før I kører</li></ul></td>
<td width="50%" valign="top"><img src="docs/images/features/da/tonight.jpg" width="100%" alt="I aften">
<h4>🌙 I aften</h4>
<ul><li>hvilken bil lader hvornår</li><li>nattens pris</li><li><i>klar kl.</i> eller <i>har nok</i></li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/da/week.jpg" width="100%" alt="Bilernes uge">
<h4>📈 Bilernes uge</h4>
<ul><li>pris og hver bils niveau, time for time</li><li>mandag til søndag, alle biler</li><li>tryk på en bil for dens dage</li></ul></td>
<td valign="top"><img src="docs/images/features/da/departures.jpg" width="100%" alt="Afgange">
<h4>📅 Afgange</h4>
<ul><li>hver bils næste, med det den kører med</li><li><i>Morgen</i>, <i>Weekend</i>, <i>Ferie</i> eller jeres egne</li><li>én gang eller hver ugedag</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/da/low-price.jpg" width="100%" alt="Lad ved lav pris i trin">
<h4>💸 Lad ved lav pris, i trin</h4>
<ul><li>op til fem trin: pris højst → niveau</li><li>hver time lader til det højeste trin</li><li>kun kendte priser</li></ul></td>
<td valign="top"><img src="docs/images/features/da/battery.jpg" width="100%" alt="Batteriet og tilstandene">
<h4>🔋 Batteriet og tilstandene</h4>
<ul><li><i>Smart</i>, <i>Lad nu</i>, <i>Pause</i>, <i>Fra</i></li><li>træk målet på batteriet</li><li>ugeplanen eller en afgang</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/da/quick.jpg" width="100%" alt="Hurtigmenuen">
<h4>⚡ Hurtigmenuen</h4>
<ul><li>lad nu, klima og klar-tid</li><li>én bil eller begge</li><li>fra alle sider</li></ul></td>
<td valign="top"><img src="docs/images/features/da/wheel.jpg" width="100%" alt="Uret, der drejer">
<h4>🎡 Uret, der drejer</h4>
<ul><li>bilerne på en døgnring</li><li>deres ladetimer lyser</li><li>tryk på en bil for at åbne den</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/da/house.jpg" width="100%" alt="Huset">
<h4>🏡 Huset</h4>
<ul><li>jeres hus, som det er: ti stilarter</li><li>biler, ladere, sol, batteri, varmepumpe</li><li>flyt tingene og tegn ledningerne</li></ul></td>
<td valign="top"><img src="docs/images/features/da/house-wheel.jpg" width="100%" alt="Husets døgn">
<h4>☀️ Husets døgn</h4>
<ul><li>hvad huset bruger nu</li><li>sol, husbatteri og net</li><li>en fælles sikring med vagt</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/da/learning.jpg" width="100%" alt="Læring">
<h4>🧠 Læring</h4>
<ul><li>hver bils normale dag</li><li>hastighed og batteri, lært</li><li>Insights ugeplan, hvis I vil</li></ul></td>
<td valign="top"><img src="docs/images/features/da/check.jpg" width="100%" alt="Et tjek med rettelse">
<h4>✅ Tjek med rettelse</h4>
<ul><li>det, der vides at gå galt</li><li>rettelsen i ét tryk, og <i>Fortryd</i></li><li><i>Test opsætning</i> på ti sekunder</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/da/guest.jpg" width="100%" alt="Gæsten">
<h4>👋 Gæsten</h4>
<ul><li>slår nummerpladen op</li><li>planen og regningen</li><li>historik pr. gæst</li></ul></td>
<td valign="top"><img src="docs/images/features/da/history.jpg" width="100%" alt="Historik">
<h4>📊 Historik</h4>
<ul><li>dag, uge, måned eller år</li><li>pr. bil, lader eller gæst</li><li>eksportér til CSV</li></ul></td>
</tr>
</table>

## Sådan planlægger den

<img src="docs/images/diagrams/da/how.svg" width="100%" alt="Sådan planlægger EV Planner en ladning">

<img src="docs/images/diagrams/da/order.svg" width="100%" alt="Det ugeplanen fylder først">

<img src="docs/images/diagrams/da/ready.svg" width="100%" alt="Klar kun når den lader">

<sub>Flere tegninger – én plan med Insight, lav pris i trin, en nat efter sin morgen, flere biler bag én sikring – står i <a href="docs/GUIDE.da.md#sådan-planlægger-den">guiden</a>.</sub>

## Kom i gang

| | |
| --- | --- |
| **1. Installér** | *Indstillinger → Marketplace*, søg efter **EV Planner** – eller knappen øverst. |
| **2. Priser** | *Indstillinger → Enheder og tjenester → Tilføj integration → EV Planner*, og vælg jeres prissensor. |
| **3. Ladere** | *Tilføj lader*: vælg dens enhed, så udfylder EV Planner resten (ca. 40 ladere kendes). |
| **4. Biler** | *Tilføj bil*: de sensorer, Home Assistant har for den. Alle er valgfrie. |

Åbn så **EV Planner** i sidemenuen. [Hele opsætningen →](docs/GUIDE.da.md#opsætning)

**Virker med** prissensorer fra Energi Data Service, Nord Pool, ENTSO-e, GE-Spot m.fl. · ladere fra Easee, Zaptec, Wallbox, Peblar, Ohme, OCPP (ABB, Alfen, DEFA …) m.fl. · enhver bil, Home Assistant kender. Kræver Home Assistant 2026.3 eller nyere.

## Læs mere

| | |
| --- | --- |
| 📖 [Hele guiden](docs/GUIDE.da.md) | alle indstillinger, regler og skærme |
| 🆕 [Nyt i 2.5](docs/GUIDE.da.md#nyt-i-25) | tre modes, Insight, afgange og mere |
| 🧩 [Kort til dashboards](docs/GUIDE.da.md#kort-til-dashboards) | tolv kort til jeres egne dashboards |
| 🔁 [Fra EV Smart Charging](docs/GUIDE.da.md#fra-ev-smart-charging) | kopierer jeres indstillinger |
| 🛠️ [Fejlfinding](docs/GUIDE.da.md#fejlfinding) | og *Hjælp og log* i appen |
| ⚙️ [Entiteter og handlinger](docs/GUIDE.md#entities) | på engelsk |
| 📜 [Changelog](CHANGELOG.md) | alle ændringer |

## Tak til

[EV Smart Charging](https://github.com/jonasbkarlsson/ev_smart_charging) af Jonas Karlsson, som viste vejen for prisstyret opladning i Home Assistant.
