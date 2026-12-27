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
  <a href="LICENSE"><img alt="Licence: MIT" src="https://img.shields.io/badge/licence-MIT-97ca00?style=flat-square"></a>
  <a href="https://buymeacoffee.com/dinnsen"><img alt="Buy Me a Coffee" src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-ffdd00?style=flat-square&logo=buymeacoffee&logoColor=black"></a>
</p>

<h3 align="center">Charges your household's electric cars when power is cheapest – and the guest's too.</h3>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=Dinnsen&repository=ha-ev-planner&category=integration"><img alt="Install from the Marketplace" src="https://img.shields.io/badge/Install-from%20the%20Marketplace-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white"></a>
  <a href="docs/GUIDE.md"><img alt="The full guide" src="https://img.shields.io/badge/Read-the%20full%20guide-00B894?style=for-the-badge"></a>
  <a href="https://dinnsen.github.io/ha-ev-planner/"><img alt="How it works" src="https://img.shields.io/badge/See-how%20it%20works-16202A?style=for-the-badge"></a>
</p>

<p align="center">🇩🇰 <a href="README.da.md">Læs på dansk</a></p>

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/tour/en/classic-cars.jpg" width="250" alt="Classic"><br><b>Classic</b><br><sub>simple and manual</sub></td>
<td align="center" width="33%"><img src="docs/images/tour/en/futuristic-front.jpg" width="250" alt="Futuristic"><br><b>Futuristic</b><br><sub>the street, the clock, 3D cars</sub></td>
<td align="center" width="33%"><img src="docs/images/tour/en/modern-cars.jpg" width="250" alt="Modern"><br><b>Modern</b><br><sub>every feature</sub></td>
</tr>
</table>

<p align="center"><sub>Three modes, picked per person. The plans are the same in all three.</sub></p>

## In short

- ⚡ **Cheapest charging** from 15-minute or hourly prices, ready by the time you leave.
- 🚗 **Any number of cars and chargers.** The car or the charger starts and stops – or EV Planner just reminds you.
- 📅 **Departures:** every weekday with its own time and target, or *Morning*, *Weekend*, *Holiday* … once.
- 🧠 **Insight** (opt-in): learns your cars' days and plans the whole week for all of them.
- 🏠 **The whole house:** sun, home battery, heat pump and a shared fuse with a guard.
- 👋 **The guest car:** license plate, price clock and the bill.
- 🔔 **Messages** on the phone, live while it charges, and a receipt in the morning.
- 🇬🇧 🇩🇰 English and Danish, light and dark, in the sidebar and as an app.

## At a glance

<table>
<tr>
<td width="50%" valign="top"><img src="docs/images/features/en/clock.jpg" width="100%" alt="The price clock">
<h4>🕐 The price clock</h4>
<ul><li>when it charges, for how much</li><li>what you save against charging now</li><li>the cheapest quarters before you leave</li></ul></td>
<td width="50%" valign="top"><img src="docs/images/features/en/tonight.jpg" width="100%" alt="Tonight">
<h4>🌙 Tonight</h4>
<ul><li>which car charges when</li><li>the night's price</li><li><i>ready by</i> or <i>has enough</i></li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/en/week.jpg" width="100%" alt="The cars' week">
<h4>📈 The cars' week</h4>
<ul><li>price and each car's level, hour by hour</li><li>Monday to Sunday, every car</li><li>tap a car for its days</li></ul></td>
<td valign="top"><img src="docs/images/features/en/departures.jpg" width="100%" alt="Departures">
<h4>📅 Departures</h4>
<ul><li>each car's next ones, with what it leaves with</li><li><i>Morning</i>, <i>Weekend</i>, <i>Holiday</i> or your own</li><li>once, or every weekday</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/en/low-price.jpg" width="100%" alt="Charge at a low price in steps">
<h4>💸 Charge at a low price, in steps</h4>
<ul><li>up to five steps: price at most → level</li><li>each hour charges to the highest step</li><li>known prices only</li></ul></td>
<td valign="top"><img src="docs/images/features/en/battery.jpg" width="100%" alt="The battery and the modes">
<h4>🔋 The battery and the modes</h4>
<ul><li><i>Smart</i>, <i>Charge now</i>, <i>Pause</i>, <i>Off</i></li><li>drag the target on the battery</li><li>the week plan or a departure</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/en/quick.jpg" width="100%" alt="The quick menu">
<h4>⚡ The quick menu</h4>
<ul><li>charge now, the climate, a ready-by time</li><li>one car or both</li><li>from every page</li></ul></td>
<td valign="top"><img src="docs/images/features/en/wheel.jpg" width="100%" alt="The clock that turns">
<h4>🎡 The clock that turns</h4>
<ul><li>the cars on a 24-hour ring</li><li>their charging hours lit up</li><li>tap a car to open it</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/en/house.jpg" width="100%" alt="The house">
<h4>🏡 The house</h4>
<ul><li>your house as it really is: ten styles</li><li>cars, chargers, sun, battery, heat pump</li><li>move things and draw the wires</li></ul></td>
<td valign="top"><img src="docs/images/features/en/house-wheel.jpg" width="100%" alt="The house's day">
<h4>☀️ The house's day</h4>
<ul><li>what the house draws now</li><li>sun, home battery and grid</li><li>a shared fuse with a guard</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/en/learning.jpg" width="100%" alt="Learning">
<h4>🧠 Learning</h4>
<ul><li>each car's usual day</li><li>its speed and its battery, learned</li><li>Insight's week plan, if you want it</li></ul></td>
<td valign="top"><img src="docs/images/features/en/check.jpg" width="100%" alt="A check with its fix">
<h4>✅ Checks with a fix</h4>
<ul><li>what is known to go wrong</li><li>the fix in one tap, and <i>Undo</i></li><li><i>Test setup</i> in ten seconds</li></ul></td>
</tr>
<tr>
<td valign="top"><img src="docs/images/features/en/guest.jpg" width="100%" alt="The guest">
<h4>👋 The guest</h4>
<ul><li>looks up the license plate</li><li>the plan and the bill</li><li>history per guest</li></ul></td>
<td valign="top"><img src="docs/images/features/en/history.jpg" width="100%" alt="History">
<h4>📊 History</h4>
<ul><li>day, week, month or year</li><li>per car, charger or guest</li><li>export to CSV</li></ul></td>
</tr>
</table>

## How it plans

<img src="docs/images/diagrams/en/how.svg" width="100%" alt="How EV Planner plans a charge">

<img src="docs/images/diagrams/en/order.svg" width="100%" alt="What the week plan fills first">

<img src="docs/images/diagrams/en/ready.svg" width="100%" alt="Ready only when it charges">

<sub>More drawings – one plan with Insight, low price in steps, a night named by its morning, several cars behind one fuse – are in the <a href="docs/GUIDE.md#how-it-plans">guide</a>.</sub>

## Get started

| | |
| --- | --- |
| **1. Install** | *Settings → Marketplace*, search for **EV Planner** – or the button at the top. |
| **2. Prices** | *Settings → Devices & services → Add integration → EV Planner*, and pick your price sensor. |
| **3. Chargers** | *Add charger*: pick its device, and EV Planner fills in the rest (about 40 chargers known). |
| **4. Cars** | *Add car*: the sensors Home Assistant has for it. All are optional. |

Then open **EV Planner** in the sidebar. [The full setup →](docs/GUIDE.md#setup)

**Works with** price sensors from Energi Data Service, Nord Pool, ENTSO-e, GE-Spot and more · chargers from Easee, Zaptec, Wallbox, Peblar, Ohme, OCPP (ABB, Alfen, DEFA …) and more · any car Home Assistant knows. Needs Home Assistant 2026.3 or newer.

## Learn more

| | |
| --- | --- |
| 📖 [The full guide](docs/GUIDE.md) | every setting, rule and screen |
| 🆕 [What's new in 2.5](docs/GUIDE.md#whats-new-in-25) | three modes, Insight, departures and more |
| 🧩 [Dashboard cards](docs/GUIDE.md#dashboard-cards) | twelve cards for your own dashboards |
| 🔔 [Notifications](docs/GUIDE.md#notifications) | reminders, live, receipts |
| ⚙️ [Entities](docs/GUIDE.md#entities) and [actions](docs/GUIDE.md#actions) | for your own automations |
| 🔁 [From EV Smart Charging](docs/GUIDE.md#moving-from-ev-smart-charging) | copies your settings |
| 🛠️ [Troubleshooting](docs/GUIDE.md#troubleshooting) | and *Help and log* in the app |
| 📜 [Changelog](CHANGELOG.md) | every change |

## Thanks

To [EV Smart Charging](https://github.com/jonasbkarlsson/ev_smart_charging) by Jonas Karlsson, which showed the way for price-driven charging in Home Assistant.
