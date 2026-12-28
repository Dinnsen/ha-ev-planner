<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/logo-dark.png">
    <img src="images/logo.png" alt="EV Planner" width="420">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/Dinnsen/ha-ev-planner/releases"><img alt="Version" src="https://img.shields.io/github/v/release/Dinnsen/ha-ev-planner?style=flat-square&label=version&color=00B894"></a>
  <a href="https://github.com/Dinnsen/ha-ev-planner/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/Dinnsen/ha-ev-planner/total?style=flat-square&label=downloads&color=00B894"></a>
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=Dinnsen&repository=ha-ev-planner&category=integration"><img alt="Marketplace" src="https://img.shields.io/badge/Marketplace-default-41BDF5?style=flat-square&logo=homeassistant&logoColor=white"></a>
  <img alt="Home Assistant 2026.3+" src="https://img.shields.io/badge/Home%20Assistant-2026.3%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white">
  <a href="https://github.com/Dinnsen/ha-ev-planner/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/Dinnsen/ha-ev-planner/tests.yml?branch=main&style=flat-square&label=tests"></a>
  <a href="../LICENSE"><img alt="Licence: MIT" src="https://img.shields.io/badge/licence-MIT-97ca00?style=flat-square"></a>
  <a href="https://buymeacoffee.com/dinnsen"><img alt="Buy Me a Coffee" src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-ffdd00?style=flat-square&logo=buymeacoffee&logoColor=black"></a>
</p>

# EV Planner – the full guide

Everything in detail. The quick overview is the [README](../README.md).

🇩🇰 [Læs på dansk](GUIDE.da.md)

EV Planner charges your household's electric cars when power is cheapest, and still handles the guest who arrives with an electric car. It reads the electricity prices, each car's charge level and charge limit, and when the car must be ready, and plans the cheapest charging. Then it starts and pauses the charging through the car or the charger – or, for a car neither can control, it plans, reminds and tells you.

EV Planner is built from [EV Guest](https://github.com/Dinnsen/EV-Guest) (the planner, the price clock and the guest flow) and does everything [EV Smart Charging](https://github.com/jonasbkarlsson/ev_smart_charging) does, and more.

**Contents:** [What's new in 2.5](#whats-new-in-25) · [A tour](#a-tour) · [How it plans](#how-it-plans) · [Features](#features) · [Requirements](#requirements) · [Installation](#installation) · [Setup](#setup) · [Moving from EV Smart Charging](#moving-from-ev-smart-charging) · [The panel](#the-panel) · [Dashboard cards](#dashboard-cards) · [Notifications](#notifications) · [Widgets](#widgets) · [Entities](#entities) · [Actions](#actions) · [How it works](#how-it-works) · [Limitations](#known-limitations) · [Troubleshooting](#troubleshooting) · [Removal](#removing-the-integration) · [Thanks](#thanks)

## What's new in 2.5

2.5 is the biggest update since EV Planner began: 125 betas since 2.3, tested by real households every day. The short version:

- **Three modes – Classic, Modern and Futuristic.** Classic is back to basics: simple, manual, the car cards first. Modern has every feature. Futuristic is the new look with the street, the clock and 3D cars. Each person picks their own; the plans are the same in all three. [See the tour](#a-tour).
- **Insight and the week plan.** EV Planner learns each car's days, when it is home and how far it drives, and can plan the whole week for all the cars at once – which car gets which night, and the cheapest hours for each. When it steers, it is *the* plan: the same on every screen and in every message. Without it nothing changes. [How it plans](#how-it-plans).
- **Departures.** One list for the household (*Morning*, *Midday*, *Evening*, *Tomorrow afternoon*, *Weekend*, *Holiday* and your own). Pick one on a car for once – *Until Mon 07:00, then the week plan* – or set each weekday with its own time and target.
- **Charge at a low price, in steps.** E.g. under 1.00 to 50 %, under 0.75 to 80 % and under 0.50 to 100 %.
- **"Ready" only when it charges.** *Ready by 07:00* when a charge comes before the departure, *enough for 07:00* when none is needed – in the app and in the messages. A night's charge is named by its morning: *charges the night before Thu*.
- **The house's day.** The Home tab draws the house with its cars, chargers, sun, battery and heat pump, what it draws now and today, and lets you set it up the way your house really is.
- **Help and log.** One tap makes a support file of what EV Planner saw and did, and can send it with a message and a picture.
- **Settings checks and Test setup.** Yellow cards say what is known to go wrong – a car's own limit below the target, a fuse the cars can exceed, an OCPP charger read by the wrong status – each with its fix in one tap, and *Undo*.
- **Fewer messages from the start.** A new household gets the messages that matter; a household from before keeps exactly the ones it had.
- **More chargers and cars:** an Easee charger can pause by holding its current at 0 A instead of switching off (chosen per charger), the trip is a select on every car for automations, and an ABB Terra AC on OCPP is read by its connector.

Every change is in the [changelog](../CHANGELOG.md).

## A tour

The pictures are made by the tests from the app itself, so they show it as it is.

### Futuristic

<table>
<tr>
<td align="center" width="33%"><img src="images/tour/en/futuristic-front.jpg" width="240" alt="Front"><br><sub><b>Front.</b> Good evening, what charges tonight, and the clock that turns with the cars.</sub></td>
<td align="center" width="33%"><img src="images/tour/en/futuristic-front-departures.jpg" width="240" alt="Departures on Front"><br><sub><b>Departures.</b> Each car's next ones, with what it leaves with.</sub></td>
<td align="center" width="33%"><img src="images/tour/en/futuristic-quick.jpg" width="240" alt="The quick menu"><br><sub><b>Quick menu (⚡).</b> Charge now, the climate, a ready-by time – for one car or both.</sub></td>
</tr>
<tr>
<td align="center"><img src="images/tour/en/futuristic-cars.jpg" width="240" alt="Cars"><br><sub><b>Cars.</b> Tonight: which car charges when, the night's price and the next day's prices.</sub></td>
<td align="center"><img src="images/tour/en/futuristic-week.jpg" width="240" alt="The cars' week"><br><sub><b>The cars' week.</b> Price and each car's level, hour by hour, Monday to Sunday.</sub></td>
<td align="center"><img src="images/tour/en/futuristic-car.jpg" width="240" alt="A car's page"><br><sub><b>A car.</b> The 3D car, the next departure and its plan.</sub></td>
</tr>
<tr>
<td align="center"><img src="images/tour/en/futuristic-car-departures.jpg" width="240" alt="A car's departures"><br><sub><b>A car's departures.</b> Every day with its time and target; tap one to change it.</sub></td>
<td align="center"><img src="images/tour/en/futuristic-house.jpg" width="240" alt="House"><br><sub><b>House.</b> The house, its power and its things, by day and by night.</sub></td>
<td align="center"><img src="images/tour/en/futuristic-learning.jpg" width="240" alt="Learning"><br><sub><b>Learning.</b> The cars' usual day, and what EV Planner has learned.</sub></td>
</tr>
</table>

### Classic

<table>
<tr>
<td align="center" width="33%"><img src="images/tour/en/new-household.jpg" width="240" alt="A new household"><br><sub><b>A new household.</b> Get started, step by step.</sub></td>
<td align="center" width="33%"><img src="images/tour/en/classic-cars.jpg" width="240" alt="Cars in Classic"><br><sub><b>Cars.</b> A card per car, then the cars' week.</sub></td>
<td align="center" width="33%"><img src="images/tour/en/classic-car.jpg" width="240" alt="A car in Classic"><br><sub><b>A car.</b> The price clock: when it charges, for how much, and what you save.</sub></td>
</tr>
<tr>
<td align="center"><img src="images/tour/en/classic-rules.jpg" width="240" alt="Rules"><br><sub><b>Rules.</b> Price, battery, time, climate and messages, each in its own sheet.</sub></td>
<td align="center"><img src="images/tour/en/classic-low-price.jpg" width="240" alt="Charge at a low price in steps"><br><sub><b>Low price in steps.</b> One row per step: the price at most, and the level.</sub></td>
<td align="center"><img src="images/tour/en/classic-settings.jpg" width="240" alt="Settings"><br><sub><b>Settings.</b> Departures, calendar, messages, look, places, guests, the app.</sub></td>
</tr>
</table>

### Modern, the guest and the history

<table>
<tr>
<td align="center" width="33%"><img src="images/tour/en/modern-cars.jpg" width="240" alt="Cars in Modern"><br><sub><b>Modern.</b> Tonight, the cars and the next day's prices.</sub></td>
<td align="center" width="33%"><img src="images/tour/en/modern-house.jpg" width="240" alt="Home in Modern"><br><sub><b>Home.</b> The house at night with its power.</sub></td>
<td align="center" width="33%"><img src="images/tour/en/guest.jpg" width="240" alt="Guest"><br><sub><b>Guest.</b> The license plate, the plan and the bill.</sub></td>
</tr>
<tr>
<td align="center"><img src="images/tour/en/history.jpg" width="240" alt="History"><br><sub><b>History.</b> By day, week, month or year, per car, charger or guest.</sub></td>
<td align="center"><img src="images/tour/en/modern-car.jpg" width="240" alt="A car in Modern"><br><sub><b>A car.</b> Now, Rules and History.</sub></td>
<td align="center"><img src="images/tour/en/futuristic-settings.jpg" width="240" alt="Settings in Futuristic"><br><sub><b>Settings</b> in Futuristic.</sub></td>
</tr>
</table>

## How it plans

<img src="images/diagrams/en/how.svg" width="100%" alt="How EV Planner plans a charge">

EV Planner reads the prices, each car's level and limit, whether it is plugged in and home, and when it must be ready. Your rules decide what it may do; the plan is the cheapest quarters of an hour before the ready-by time. Then it starts and pauses the car or the charger – or reminds you – and checks that the charging really started.

<img src="images/diagrams/en/modes.svg" width="100%" alt="Three modes">

The mode is only how the app looks: the plans are the same in all three. A new household starts in Classic; *Look* in the profile menu or under *Settings* changes it.

<img src="images/diagrams/en/one-plan.svg" width="100%" alt="One plan with Insight">

**Insight** logs each car's days – when it leaves, how far it drives, when it is back – and the prices and the forecast. Turn on *Let the week plan steer* under *Settings → Insight*, and the week plan decides for every car: one night is one car's (the cable is not moved at night), the car that needs most gets it, and each car's own page, the Front page, the clock and every message show the same plan. It is experimental and learns all the time: *Help and log* sends what it saw.

<img src="images/diagrams/en/order.svg" width="100%" alt="What the week plan fills first">

Requirements before wishes. The minimum at each departure comes first, also over the price ceiling. Then the days you have fixed, your trips and calendar events – a trip without its own target (e.g. *Morning*) asks the target the car has that day. Then the driving the cars usually do, and last the cheap hours that are extra.

<img src="images/diagrams/en/low-price.svg" width="100%" alt="Charge at a low price in steps">

*Charge at a low price* charges whenever the price is at or under your limit, to the level you choose (0 % is the car's target). Add up to four more steps: each hour charges to the highest step its price reaches. The steps are known prices only.

<img src="images/diagrams/en/ready.svg" width="100%" alt="Ready only when it charges">

*Ready by 07:00* is said only when a charge comes before the departure. Without one, and with what it aims for, the car has *enough for 07:00* – in the app, the evening message, the message when it is plugged in, and the morning receipt (*At 07:00: 64 %. Nothing charged – it had enough.*).

<img src="images/diagrams/en/night.svg" width="100%" alt="A night is named by its morning">

A charge at night is named by the morning it ends in: Wednesday 22:00 and Thursday 04:00 are both *the night before Thu*.

<img src="images/diagrams/en/supply.svg" width="100%" alt="Several cars behind one fuse">

Behind one fuse the cars are planned together under the limit per phase, shared in line or by need. The *guard* reads the house's meter and turns the cars down within the minute when the house needs more. See [Shared supply](#shared-supply).

## Features

- **Any number of cars and chargers.** Cars and chargers are added on the integration's page. Cars on the same charger share it: the one that must be ready first gets it first, and a guest has it during the guest session.
- **You choose who starts and stops charging, per car:** the car (its charge switch), the charger (its switch), or neither – then EV Planner plans, reminds and publishes a *Charger control* sensor for your own automations.
- **The cheapest plan** from 15-minute or hourly prices: in whole quarters of an hour (like EV Smart Charging), one period or the cheapest periods, with the cost. A car stops by itself at its limit, so the quarter it does not need in full costs nothing.
- **Learns how fast each car charges.** Plans are made from the charging speed in % per hour that the car itself shows, so a car that draws less than its setting, or a battery that is not the size you expected, still gets a plan that is long enough. Nothing to set: no efficiency, no guessing.
- **Ready by** a time, per weekday (with its own target if you like, e.g. Friday 100 %), or by a trip in a calendar ("Elroq 7:15 80% klima 21,5": ready at 7.15 with 80 %, the car warmed to 21.5° – see [Trips from a calendar](#trips-from-a-calendar)).
- **Departures** on the car's page: a dropdown with *Morning*, *Midday*, *Evening*, *Tomorrow afternoon*, *Weekend* (only at the cheapest prices, ready Monday morning), *Holiday* (only the cheapest hours, ready the day you are home) and your own – once, then the week plan again. The list is the household's, under *Settings → Departures*.
- **The car's climate:** a button on the car's page, and by itself before a calendar trip or a preset when it is cold (opt-in).
- **Learns the car's charging curve:** many cars charge slower near the top, so the speed is learned per band of the charge level (0–50, 50–80, 80–90, 90–100 %), and a plan to 100 % gives the last per cent the time they take. A morning the car was not quite ready makes the next plans finish a little earlier (in quarters, at most an hour); three mornings on time bring it back.
- **Prefer early:** the plan that is done soonest while it costs at most a few øre per kWh more than the cheapest – prices that are almost the same do not push the charge late into the night.
- **Top up before departure:** charge to e.g. 80 % at the cheapest prices and the rest just before the ready-by time, so the car does not stand at 100 % all night.
- **A plan that does not move for a few øre:** a new price or reading keeps the plan from before unless a new one saves more than 0.50 (or 2 %).
- **Rules from EV Smart Charging:** minimum level whatever the price, price ceiling (a fixed price, or the average up to the ready-by time plus a percentage), charge at a low price, charge at a low battery, opportunistic charging (lower the ceiling when cheap prices are coming, or follow the last known price), earliest start, keep the charger on after the plan (precondition from the grid).
- **Finish in one go:** when charging on now, or in one period, costs at most a set amount more per kWh than the cheapest plan (e.g. 0.05), the car is charged in one go instead of stopping at dawn and finishing the next night for a few øre less. Another car plugged in on the same charger keeps the hours it has planned; a car that is not plugged in reserves nothing, since on a charger with one cable the car that is plugged in charges in its own plan.
- **Modes:** Smart, Charge now (back to Smart when full or unplugged), Pause, Off.
- **Checks that charging started:** tries again after 6 and 12 minutes, then tells you, and keeps trying now and then. At most 12 commands per car per hour. A car that does not charge again after a pause in the plan (some cars must be plugged in again) is learned, and then charges in one go.
- **Without prices, still ready:** waiting for prices, a car with a ready-by time has a plan that ends just before it, in case the prices never come. Real prices replace it.
- **Plug-in reminder** with *Charge now* and *Follow the plan* buttons, **live notifications** while charging (Live Activities on iPhone, Live Updates on Android), a **message when charged**, and a **morning receipt** at the ready-by time with a warning when the car cannot make it – all with icons.
- **The guest car** exactly as in EV Guest: license plate lookup, price clock, bill and history. A plan in two periods is billed for both, and planning again while the guest charges keeps what was charged.
- **History per plug-in:** with a plug sensor, a charge goes to the history when the car is unplugged – one entry with its charging periods, not one per pause.
- **Statistics:** energy, cost and charges per car and month.
- **Places:** the home, and a summer house with chargers of its own. A car that uses several chargers is found at the one it is plugged in to, by its location, the plugs and the chargers' power, and you are asked when it cannot be told.
- **A shared supply:** several cars behind one fuse are planned together under a limit per phase, shared in line or by need, with a *guard* that turns the cars down within the minute when the meter shows the house needs more.
- **The sun and the home battery:** a car can charge on the surplus, amp by amp, with the home battery first; the surplus is sold instead when that pays more than the night costs.
- **Known prices or the forecast:** a plan for a ready-by time days ahead can use the price forecast, or only the prices that are published, with what the other would cost on the button.
- **Panel** in the sidebar and as an app on the home screen, in English and Danish, light and dark. Each car's page says at a glance when it is ready, to what, for how much and when it charges, and why it does what it does now; the price graph shows when it really charged. *Simple*, *Smart* and *Expert* show fewer or more choices.

- **Insight and the week plan:** learns each car's days and plans the whole week for all the cars; when it steers it is the only plan, on every screen and in every message. Opt-in under *Settings → Insight*.
- **Charge at a low price in steps:** up to five steps, each a price at most and a level.
- **Help and log:** a support file of what EV Planner saw and did, sent from the app with a message and a picture.
- **Settings checks and Test setup:** what is known to go wrong, each with its fix in one tap and *Undo*; and a test of the chargers, cars and prices in ten seconds.
- **Three modes:** Classic, Modern and Futuristic, per person.

## Requirements

- Home Assistant 2026.3 or newer (live notifications: 2026.7 or newer and the companion app).
- A price sensor with today's and tomorrow's prices: **Energi Data Service**, **Nord Pool**, **ENTSO-e**, **GE-Spot**, or any sensor with a list of prices (`prices`, `data`, `today`/`tomorrow`) whose items have a start (`start`, `time`, `hour`, `start_time`, `startsAt`, `datetime`) and a price (`price`, `value`, `total`, `price_ct_per_kwh`). For Home Assistant's own Nord Pool integration, make a template sensor with such a list, as for EV Smart Charging.
- For each car, whatever Home Assistant knows about it: charge level, charge limit, plugged in, at home, charging, and a charge switch. All are optional.

## Installation

[![Open EV Planner in the Marketplace in your Home Assistant.](https://img.shields.io/badge/Open%20in-Marketplace-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Dinnsen&repository=ha-ev-planner&category=integration)

1. **Settings → Marketplace**, search for **EV Planner** and install it (or use the button above).
2. Restart Home Assistant if it asks you to.

Before Home Assistant 2026.11 the Marketplace was called HACS: search for **EV Planner** there and download it.

Manually: download `ev_household_planner.zip` from the [latest release](https://github.com/Dinnsen/ha-ev-planner/releases) and unzip it into `config/custom_components/ev_household_planner`.

### Updating from EV Planner 1.x

From version 2.0 EV Planner's domain is `ev_household_planner` (it was `ev_planner`, which another integration in the Marketplace uses). The name, the panel, the cards and the entity ids stay the same.

1. Update EV Planner in the Marketplace and restart Home Assistant. EV Planner 1.x goes on working until the next step.
2. **Settings → Devices & services → Add integration → EV Planner.** EV Planner offers to move the 1.x household: the setup, cars, chargers, settings, plans, history, learning and photos, and the entities with their entity ids, so dashboards and automations that use the entities go on working.
3. Delete the folder `config/custom_components/ev_planner` and restart Home Assistant. A repair reminds you while it is there.

Actions are now called `ev_household_planner.*` instead of `ev_planner.*`: change automations and scripts that call them.

## Setup

[![Open your Home Assistant instance and start setting up EV Planner.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ev_household_planner)

1. **Settings → Devices & services → Add integration → EV Planner.** Choose the price sensor and the currency. The MotorAPI key is only for looking up guest cars by license plate.
2. On EV Planner's page, **Add charger** for each charge point. Pick its device in Home Assistant (Easee, Zaptec, Wallbox, Peblar, Ohme, OCPP, ...) and/or its brand and model: EV Planner then fills in the power, the switch, the energy meter and the *car plugged in* sensor for you to check. About 40 chargers are known, plus a wall charger, a charging post, a portable charger and a household socket.
3. **Add car** for each car:

| Setting | |
| --- | --- |
| Battery capacity | Usable capacity in kWh – or a sensor with it, for cars that report it (Wh and MWh are converted). |
| Charge level, Charge limit | The car's sensors. A *number* charge limit is also changed when you change the target in EV Planner. Without a charge level sensor you set the level yourself. |
| Plugged in, States that mean unplugged | E.g. a cable binary sensor, or a status sensor where `3` means unplugged. |
| At home, Charging | Optional. EV Planner only acts at home; *Charging* is used to check that charging started. |
| Charging power (sensor) | Optional. The car's own charging power sensor in kW (W is converted), e.g. `sensor.model3_charger_power`. EV Planner learns the power from it and counts the energy with it. |
| Charging power, Charger | What the car draws at home – a starting point until the car has shown it – and the charger it uses. |
| Who starts and stops charging | **The car** (choose its charge switch), **the charger** (the charger needs a switch), or **neither**. |

The car's climate is found on its device; another can be chosen in the panel under *Rules → Climate*. The calendars are the household's, in the panel under *Settings → Calendar*.

4. **Configure** (options): the currency. The phones, an amount added to every price and the iOS widgets are set in the panel under *Settings*.
5. Optional, on the same page: **Add solar panels**, **Add home battery** and **Add heat pump**, and **Add place** for a summer house. Your home is the place *Home*, made for you; open it for its shared supply (the limit, the phases and a meter). With more than one place, each charger has a *Place*.

## Moving from EV Smart Charging

When you add a car, EV Planner offers to start from a car in EV Smart Charging: it copies the sensors, the charge switch, the charging speed in % per hour and the settings (price ceiling, minimum level, low price, low battery, opportunistic, keep charger on, ready by, earliest start). EV Smart Charging is not changed.

Run both for a while with **who starts and stops charging** set to *neither* in EV Planner and compare the plans in the panel. Then set it to the car or the charger, turn off *Smart charging activated* in EV Smart Charging, and remove EV Smart Charging when you are happy.

## The panel

**EV Planner** in the sidebar has five tabs:

- **Cars:** a card per car with a small price clock, the charge level and target, the status and the mode. Tap a car for its page in three views: *Now* (the large price clock, the plan, the battery with handles, ready by and the weekday schedule, and the next two days' prices), *Rules* (tiles for price, battery, time, messages and more, each opening as a sheet) and *History* (what EV Planner has learned about the car, and its charges).
- **Home:** the house as a clay model with the cars, chargers, sun, battery and heat pump it has, by day and by night; what the home draws right now, tonight's plans over the prices, today's use of the whole house, and the chargers.
- **Guest:** the guest car, as in EV Guest.
- **History:** by day, week, month or year, for all, one car, one charger, the guests or the whole house; and *Learned*: what EV Planner has learned. *Export CSV* saves the period you are looking at, one line per charge, for a spreadsheet or your employer.
- **Settings:** billing guests, notifications, house and supply, data sources, and the home-screen app (`/ev_planner_app/app.html`). Under *House* you choose the picture in the Home tab: the *classic* house, the *angle house* (an L-shaped house with the garage nearest), or one of eight more: long house, T-house, H-house, functionalist, wooden summer house, hipped bungalow, storey and a half and terraced house. With more than one place, each place has its own house, and the Home tab has a button for each place. An administrator can tap *Edit* on the picture to move the chargers, the box where the current comes in, the home battery and the heat pump, draw the wires' way, put up or take down solar panels on the roofs and move the labels out of the way. It is saved for each house and seen the same on every device.

**Three modes** (chosen per person under *Look*, from the profile menu or *Settings*; nothing is deleted when you switch, and the plans are the same in all three):

- **Classic:** back to basics, simple and manual. The car charges in the cheapest known hours to the targets you set, by the ready-by time. The tabs are *Cars* (the car cards, then the cars' week), *Home*, *Guest*, *History* and *Settings*. Insight is not shown until you let its week plan steer under *Settings → Insight* (*Let the week plan steer*, which turns learning on with it); then its things (the *Learning* tab, the week plan on the car pages) come as in Modern. Learning alone shows nothing in Classic.
- **Modern:** every feature, the pages as the earlier *Classic* layout had them.
- **Futuristic:** the newer pages with the street, the clock and the 3D cars (earlier called *EV Planner*).

A new household, and one updated from 2.3, starts in Classic with the week plan not steering. Insight's learning (*Log and learn*) is on for every household from 2.5.0b112, also one that updates (once: turned off, it stays off); learning alone changes no plan and shows nothing in Classic. When the week plan is made to steer, from any place, a short pop-up says what Insight is, what it has learned so far, that it is experimental, and has a button to *Help and log* (also behind "?" by the switch). A household that ran the 2.4/2.5 betas keeps Futuristic, and a person who had chosen the old Classic is asked once whether they want Classic or Modern.

The Home tab and the whole house's history read the Energy dashboard by themselves: the grid's power and energy, the sun, the home battery and the devices with their power.

Each page has its own address, so you can link straight to it: `/ev-planner/car/<id>`, `/ev-planner/charger/<id>`, `/ev-planner/guest`, `/ev-planner/history` and `/ev-planner/settings`. A charger's page (tap its name on the overview) shows what it is doing, who is next and the cars that use it. In the home-screen app the same pages open with `app.html#car/<id>` and so on.

<img src="images/panel-home-en.png" alt="The Home tab" width="48%"> <img src="images/panel-home-angle-en.png" alt="The Home tab with the angle house at night" width="48%">

## Dashboard cards

<img src="images/cards-en.png" alt="EV Planner's cards on a phone dashboard, and the pop-up for a car" width="100%">

EV Planner brings twelve cards for your own dashboards. They come with the integration – there is no resource to add and nothing else to install – and are under **Add card** (search for *EV Planner*), with a visual editor where you pick the car or the charger. They use the panel's own drawing, so they look and update exactly like it.

| Card | | Size |
| --- | --- | --- |
| **Household** `custom:ev-planner-household-card` | All cars, the guest and the chargers on one line, each with its charge level and status. For a front page with little room. | Full width |
| **Car** `custom:ev-planner-car-card` | One car: battery, target, when it charges and the cost. | Half width |
| **Car, large** `custom:ev-planner-car-large-card` | The car card from EV Planner's overview: small price clock, battery and the mode buttons, which work on the card. | Full width |
| **Guest** `custom:ev-planner-guest-card` | *Add guest* when there is none, then the plate, the car, the plan and the cost, with *Stop charging* while it charges and *Bill* when it is done. | Half width |
| **Charger** `custom:ev-planner-charger-card` | One charger: what it is doing, for whom, and who is next. | Half width |
| **Bubble** `custom:ev-planner-bubble-card` | A car, the guest or a charger as one [Bubble Card](https://github.com/Clooos/Bubble-Card) button, to sit among your Bubble cards. See below. | One row |
| **Climate** `custom:ev-planner-climate-card` | The car's climate: the clay car with its air, the temperature, inside and outside, on and off, and when it starts by itself. | Full width |
| **Climate, small** `custom:ev-planner-climate-tile-card` | The climate as a square: a tap turns it on and off, holding opens the car. | Half width |
| **Climate, Bubble** `custom:ev-planner-climate-bubble-card` | The climate as a Bubble Card button: the fill shows how far it has come, with the minutes before a departure and on/off. | One row |
| **What it learned** `custom:ev-planner-learning-card` | What EV Planner has learned about a car: its speed, when it is plugged in, how much it charges and how often the plan held. | Full width |
| **Place** `custom:ev-planner-place-card` | A place's house with its live numbers and its chargers; a tab for each place, or `place:` for one. | Full width |
| **The whole planner** `custom:ev-planner-app-card` | All of EV Planner in a view of your dashboard (choose the view type *Panel*), with its own tabs: for a wall tablet or a phone without Home Assistant's sidebar, which then goes back with the dashboard's own tabs. `view:` opens it at a page (`home`, `guest`, `history`, `car/<id>`). | Whole view |
| **Car, new design** `custom:ev-planner-car-next-card` | As the car in EV Planner: the next departure, the clock with the car, the battery and the modes. `vehicle:` picks the car. | Full width |
| **Tonight** `custom:ev-planner-tonight-card` | The cars by the house, who charges tonight and the night's prices, as under Cars. | Full width |
| **The clock** `custom:ev-planner-wheel-card` | The price clock with the cars, as on the front page. | Full width |
| **Week plan** `custom:ev-planner-week-card` | The week's charges for every car over the price, as under Cars. | Full width |

**Tapping a card** opens a pop-up with that car's, the guest's or the charger's page: the price clock, the battery with handles, ready by, the weekly plan and the plan type for a car; everything for the guest; and the cars on a charger, which you can tap to go on. Rules and notifications stay in EV Planner – the pop-up's **Open in EV Planner** goes there. The pop-up is Home Assistant's own dialog, so it opens above everything (also from inside a Bubble Card pop-up) and closes with the back button or by pulling it down on a phone.

```yaml
type: custom:ev-planner-car-card
vehicle: 01M59TAC12D9P50SH4HK4RN1JA   # the editor fills this in
name: Tesla                           # optional
tap_action: popup                     # popup (default), panel or none
```

`tap_action: panel` opens EV Planner on that car, charger or the guest instead of the pop-up. The household card has `show_cars`, `show_guest` and `show_chargers` (all `true` by default), and `place:` to show one place only. The Bubble card for a car takes `climate: true` for a climate button.

### The Bubble card

<img src="images/bubble-en.png" alt="EV Planner's Bubble cards for two cars, the guest and a charger in a Theme Studio theme, light and dark" width="100%">

The Bubble card has Bubble Card's measures (one 50 px row, round icon, name and state, sub-buttons on the right) and reads the same `--bubble-*` variables, so a theme that styles Bubble Card styles it too. Bubble Card does not have to be installed.

- **A car:** the charge level fills the button like a Bubble slider, a thin line marks the target, and a light runs through the fill while it charges. The sub-buttons are the plan's cost and the mode, which opens a menu with *Smart*, *Charge now*, *Pause* and *Off*.
- **The guest:** *Add* when there is none; then the plate, the car, the status and the levels, with *Stop* while it charges and *Bill* when it is done.
- **A charger:** whom it charges for, or who is next, and the power while it charges – then the whole button is filled, like a Bubble switch that is on.

```yaml
type: custom:ev-planner-bubble-card
vehicle: 01M59TAC12D9P50SH4HK4RN1JA   # or charger: <id>, or guest: true
```

### Themes

The cards follow your theme without card-mod:

- **Home Assistant's own variables** for the cards (`--ha-card-background`, `--ha-card-border-radius`, `--ha-card-box-shadow`, `--ha-card-border-*`) and the pop-up (`--ha-dialog-surface-background`, `--ha-dialog-border-radius`, `--ha-dialog-scrim-backdrop-filter`, `--mdc-dialog-scrim-color`).
- **Bubble Card's variables** for the Bubble card and the mode menu (`--bubble-main-background-color`, `--bubble-button-main-background-color`, `--bubble-accent-color`, `--bubble-sub-button-background-color`, `--bubble-border-radius`, `--bubble-box-shadow`, `--bubble-border`, ...), and `--bubble-pop-up-background-color` and `--bubble-pop-up-border-radius` for the pop-up, so it matches your Bubble pop-ups.
- **[Theme Studio](https://github.com/Dinnsen/theme-studio)'s variables:** the glass blur (`--theme-studio-card-backdrop-filter`) on the cards (not the Bubble card, as Bubble Card has none) and the pop-up, the raised surface (`--theme-studio-soft-background-color`) and the chip radius (`--theme-studio-chip-radius`) for the chips and icons inside the cards, and the pop-up's border and shadow (`--theme-studio-popup-border-css`, `--theme-studio-popup-shadow-css`).

Without them, the cards look as in Home Assistant's default theme.

## Notifications

Everything about messages is in the panel under **Settings → Messages**: at the top what is for all cars (all messages on or off, quiet hours, the phones and the language), then each car's own. A car's *Rules → Messages* tile leads there, with that car open. Per car:

- **Plug-in reminder** (`switch.<car>_plug_in_reminder`): at the reminder time, when the car is home, not plugged in and below the level, with tonight's cheapest window and buttons *Charge now* and *Follow the plan*.
- **Live notification** (`switch.<car>_live_notification`): while the car charges, a Live Activity (iPhone, iOS 17.2+) or Live Update (Android) with the charge level, the target and a countdown to the end of the charging period. It ends when charging stops. iOS ends Live Activities after 8 hours and may delay frequent updates; EV Planner updates at most every 5 minutes.
- **Message when charged** (`switch.<car>_notify_when_charged`): what was charged and what it cost.
- **Morning receipt and warnings** (`switch.<car>_morning_receipt_and_warnings`): at the ready-by time, the level the car got to, what it cost and whether it was on time; and once per ready-by time a warning (with *Charge now*) when a plugged-in car cannot reach its target in time.
- A message when a car should charge but does not, even after trying again.

**Fewer messages from the start** (2.5.0b112): a new household, and a car added later, has *plugged in*, the morning receipt, the messages while the car is away and the evening status (22:00) off, as *charged*, the live message and the reminder already were. Problems, the warning that a car will not reach its target, and the questions about which car is at a charger stay on. A household from before keeps exactly the messages it had.

Notify actions that are not the companion app get the text only.

## Widgets

An integration cannot add widgets to a phone, but the companion app's widgets can show EV Planner:

- **iOS:** add a Home Assistant widget (*Custom*, *Gauge* or *Sensors*) and pick e.g. `sensor.<car>_summary` ("03.00-04.10 · 12,45 kr."), `sensor.<car>_status`, `sensor.<car>_plan_cost` and the car's battery level. Turn on **Refresh iOS widgets** in the panel under *Settings → App on the home screen* to refresh them when a status changes.
- **Android:** add an *Entity* or *Template* widget with the same entities.

## Entities

Per car (e.g. `tesla`):

| Entity | |
| --- | --- |
| `select.tesla_mode` | Smart, Charge now, Pause, Off. |
| `select.tesla_trip` | The trip, as the dropdown under *Charging* on the car's page: `none` (the week plan), one of the household's departures (`morning`, `midday`, `afternoon`, `evening`, `tomorrow_afternoon`, `weekend`, `holiday`, or your own by its name). Choosing one does what choosing it in the panel does. The holiday needs its day home: set it with the `set_trip` action and a `date`. |
| `sensor.tesla_status` | Planned, charging, waiting for prices, not plugged in, charged … Attributes: reason, deadline, calendar trip, ceiling, limited, control error, and `charger`/`charger_id`: the charger the car is in (`other` at a charger EV Planner does not know; empty when it is in none; from 2.5.2b34). |
| `sensor.tesla_charger_control` | `charge`, `pause` or `released`, for automations (see the blueprint). |
| `binary_sensor.tesla_charge_now` | With `charging_schedule` and `raw_two_days` like EV Smart Charging, so ApexCharts cards keep working. |
| `sensor.tesla_plan_start`, `_plan_end`, `_ready_by`, `_plan_cost`, `_energy_needed`, `_charging_time`, `_planned_level`, `_summary` | The plan. `sensor.tesla_saved_this_month` (`sensor.tesla_savings` in a setup from before 2.5.2b41): saved this month against each day's mean price, as the History's receipt. |
| `sensor.tesla_energy_this_month`, `_cost_this_month` | Statistics. |
| `binary_sensor.tesla_charging_problem` | On when the car should charge but does not. |
| `number.tesla_target`, `_minimum_level`, `_price_ceiling`, `_low_price`, `_low_battery_level`, … | Settings. |
| `switch.tesla_ready_by`, `_price_ceiling`, `_charge_at_low_price`, `_charge_at_low_battery`, `_keep_charger_on`, `_finish_in_one_period`, … | Rules and notifications. |
| `time.tesla_ready_by`, `_earliest_start`, `_reminder_time` | Times. |

Per charger: `sensor.<charger>_charger_control` (what the charger should do, and for whom) and, from 2.5.2b34, `sensor.<charger>_connected_car`: the car in it by its name, `guest`, `unknown_car` (a car EV Planner cannot tell), `none`, or unknown when the charger cannot say whether it has a car (attributes `vehicle_id`, `found_by`, `since`, `car_connected`). It is what the plans use, only shown. The guest car: the EV Guest entities under the device *Guest car* (`sensor.guest_car_status`, `button.guest_car_make_plan`, …).

## Actions

- `ev_household_planner.set_mode` – set a car's mode (`vehicle`: the car's device, `mode`).
- `ev_household_planner.recalculate` – plan every car again now.
- `ev_household_planner.guest_lookup` with a `license_plate` looks that plate up and returns the result as response data (`brand`, `model`, `variant`, `model_year`, `fuel_type`, `fuel_type_text`, `battery_capacity`, `battery_source`, `match_score`, `source`), without writing anything to the guest car. Without it, the guest car's own plate is looked up and the guest car updated, as before.
- `fuel_type`, in that response and as an attribute of the guest car sensor, is one of `electric`, `plug_in_hybrid`, `hybrid`, `petrol`, `diesel`, `other` (or empty when the registers say nothing), whichever register it came from. `fuel_type_text` is the register's own word. A car with both a fuel and electricity is `plug_in_hybrid` only when a register says plug-in; otherwise it is `hybrid`.
- `ev_household_planner.guest_lookup`, `ev_household_planner.guest_plan`, `ev_household_planner.guest_charge_now`, `ev_household_planner.guest_stop`, `ev_household_planner.new_guest` – the guest car. *Charge now* charges right away to the target, whatever the price, and is saved in the history like a plan. *Stop* ends a charge that is running: the history gets what was charged, and the charger stays paused until the guest car is unplugged (without a plugged-in sensor: until the charge would have ended).

## Photos

Tap the picture of a car (on its page) or a charger (on the overview) to add your own photo; the cross removes it. Photos are stored by Home Assistant's own image upload, shrunk on the phone first, and also shown as the picture of `sensor.<car>_status` and `sensor.<charger>_charger_control`. EV Planner ships no manufacturer photos – a charger without a photo gets a drawing of its kind.

The blueprint **EV Planner – charger follows the plan** (`blueprints/automation/ev_planner/charger_follows_plan.yaml`) starts and pauses a charger with any actions, for chargers EV Planner cannot switch itself.

## Replacing Node-RED flows and EV Smart Charging helpers

Typical flows around a car are built in, for any car and charger:

| Flow | In EV Planner |
| --- | --- |
| Tell EV Smart Charging the cable is connected (`ev_connected` switches) | Not needed: EV Planner reads the car's or charger's own *plugged in* and *at home* entities. |
| Stop the car when it starts by itself on plug-in, start it when the plan says so | *Who starts and stops charging*: **the car** (its charge switch) or **the charger**. For a few minutes after plug-in the decision is sent again. |
| Turn the switch on/off again if it did not take, and notify | Checks a few minutes after every start **and pause**, tries once more, then notifies the phones and turns on `binary_sensor.<car>_charging_problem`. A full car is not a problem. |
| 16:00: low battery, not plugged in, cheap power coming → notify | *Plug-in reminder*: time, days, level, repeat, *only at a low price* (limit and how many hours ahead), and the message has the cheapest price and time, with *Charge now* / *Follow the plan* buttons. Choose the phones per car. |
| Only act when the car is at home | The car's *at home* entity. Away – or an unknown location – EV Planner leaves charging alone. |

Cars that Home Assistant cannot start or stop (choose **neither**) still get plans, reminders, statistics and the *Charger control* sensor.

## How it works

A car without a ready-by time looks at most 24 hours ahead, and price forecasts (such as Energi Data Service's week ahead) are never used for opportunistic charging.

Every car is planned again when prices, its charge level, target, connection or settings change, and when a plan ends. A plan that is charging right now is kept until its period ends, so it never moves away under the car; any other plan is kept when a new one would save at most 0.50 (or 2 %), unless a setting changed. Cars on the same charger are planned in order of their deadline; the periods of the first are not used by the next, and *Finish in one go* never takes the planned periods of another car that is plugged in. Each minute EV Planner decides what each car should do now – charge for a low level or a low price, follow the plan, keep the charger on, or pause – and switches only when that changes, or for a few minutes after the car is plugged in (many cars start charging by themselves). A charge you start yourself is left alone until the plan changes.

### Charging speed

The charging time comes from the charging speed in % per hour, the way EV Smart Charging plans:

1. **Before the car has shown anything:** the charging power against the battery capacity, less 10 % lost on the way (11 kW and 77 kWh is 12.9 %/h), or the speed a car imported from EV Smart Charging had.
2. **Learned:** after a charge in which the level rose at least **30 %**, the speed it showed is learned. It is measured over the time the car actually charged, so a plan in several periods counts as one charge. A new charge moves the learned speed 30 % of the way, so one odd night does not take over.
3. **While charging:** once the charge going on has risen 30 %, the plan follows the speed it shows, so a car charged with another current is followed the same night.

4. **Per band:** the speed is also learned in each band of the charge level (0–50, 50–80, 80–90 and 90–100 %) from a rise of at least 5 % inside the band, and the plan uses a band's own speed there. A car that slows down above 80 % then gets the time it needs.

A rise of 30 % or more is needed because charge levels come in steps: over a few percent, a car that reports whole percent can be far off. Changing the car's battery capacity or charging power in its setup starts learning over. The status sensor shows the speed and where it comes from (`charge_speed`, `charge_speed_source`: `estimated`, `imported`, `learned` or `measuring`, and `charge_speed_learned_from`).

The energy and cost are the charging time at the charging power – what the car draws, losses included. With the car's charging power sensor, the power is learned too (`charge_power`, `charge_power_source`), and the energy per month is counted from that sensor. Without it, the energy comes from the rising charge level, and without a charge level sensor from the charging time; the level you set yourself is then moved forward at the charging speed.

### History

With a plug sensor (`connected_entity`), a charge goes to the history when the car has been unplugged for two minutes (or has left home): one entry from the first charging to the unplug, with its charging periods and charging time. A plan in two periods, and the few minutes a car charges by itself when it is plugged in, are part of the same entry. Without a plug sensor, an entry ends when charging stops; a blip of less than 0.5 kWh without a rise in the level is joined to the next charge within six hours, or left out. Energy is counted for the seconds the car charged.

## Trips from a calendar

Choose your calendars under *Settings → Calendar* in the panel: any calendars in Home Assistant – Google, Outlook/Office 365, iCloud (CalDAV), a local calendar – as many as you like. EV Planner reads the next 36 hours every 15 minutes.

**Where:** write in the event's **title** or its **description**, with the car's **word**: the first word of its name (`Tesla`, `Elroq`) unless you set another under *Settings → Calendar*. Events without it are not the car's – so a shared family calendar works. The word `*` makes every event the car's.

**The short way:** `Elroq 7:15 80% klima 21,5` – ready at 7.15 with 80 %, the car warmed to 21.5°. Each part is optional, in any order:

| You write | It means |
| --- | --- |
| *(nothing)* | The car must be ready at the event's start. |
| `7:15` or `7.15` | Ready at 7.15 on the event's day instead (a meeting at 9, leaving at 7.15). Works in an all-day event too. |
| `80%` | Charge to 80 % for this trip (10–100). `fuld` or `full` is 100 %. |
| `klima` | Warm (or cool) the car before leaving, at the temperature under *Rules → Climate*. `forvarm`, `climate` and `preheat` work too. |
| `klima 21,5` | … at 21.5° (rounded to the car's own steps, e.g. halves from 16 to 29.5). |

**Examples:**

- `Elroq Aarhus 90%` at 06:00 – ready at 06:00 with 90 %.
- `Møde Odense – Elroq 7:15 fuld klima 21` at 09:00 – ready at 07:15 with 100 %, the car warmed to 21° from 07:00.
- An all-day event `Elroq 6:30 80%` – ready at 06:30 that day with 80 %.

**Good to know:** an all-day event without a time is ignored. The trip comes before the week plan and a preset when it is earlier. The climate starts *Before leaving* minutes ahead (default 15) and once for each trip; the calendar's word starts it whatever the weather, while the automatic climate (*Rules → Climate*) needs it to be cold and, unless you turn it off, the car plugged in. The calendar does not set the climate's temperature on the car for good – only for that start.

## Departures and the climate

**Departures** on the car's page set a one-off ready-by time; when it has passed, the week plan is used again. The list is the household's, under *Settings → Departures* in the panel, and every car has it. Each departure has a name, a day (*Next time*, *Today*, *Tomorrow* or a weekday), a time, how cheaply it charges, and maybe a target of its own:

- **Cheapest before leaving** (the default): as any ready-by time.
- **Lowest price only**: only when the price is at most X % above the lowest published price (*Weekend*: 10 %, ready Monday morning).
- **Cheapest hours only**: only in the cheapest X % of the hours until leaving (*Holiday*: 10 %).

Change, delete, move or add your own (*Tomorrow afternoon 17:00*, *Football Saturday 9:30*). *Week plan* and *Holiday* are always there; *Holiday* asks for the day you are home. The minimum level still applies, and a calendar trip that comes first still wins. The action `ev_household_planner.set_trip` takes a departure's id, or `week`.

**The climate:** the car's climate is found on its device (a Tesla's or a Skoda's climate entity); another can be chosen under *Rules → Climate*, also a switch, button or script that starts it. The car's page then has a climate button. A climate entity is set to its heating mode (e.g. *heat_cool*) at the temperature under *Rules → Climate*; a switch, button or script is just started. Under *Rules → Climate*, *Start the climate by itself* starts it before a calendar trip or a departure when the weather at the place says it is colder than your limit (default 5°), and by default only while the car is plugged in, so it runs on the grid.

## Known limitations

- A car with neither control is only planned: it charges whenever it is plugged in unless the car itself waits.
- Prices for tomorrow usually arrive early in the afternoon; until then a plan for tomorrow morning shows *Waiting for prices*.
- Two cars on one charger with no *plugged in* sensors cannot be told apart; both are planned. With *Found each time*, EV Planner asks on your phones instead.
- A car whose only way to pause is a charge limit (some Mercedes set up with *max state of charge*) cannot be paused below the lowest limit the car takes, often 50 %.
- The guard reacts within a minute, not in milliseconds, and is not a fuse: keep your charger's own load balancing on.
- License plate lookup is Danish (MotorAPI). Elsewhere, choose *Other country* in the setup; the guest's battery and charging power are then entered by hand.

## Troubleshooting

- **No plan:** check `sensor.<car>_status` and its attributes (`plan_error`, `deadline`). *Waiting for prices* is normal before tomorrow's prices arrive.
- **The car does not start:** `binary_sensor.<car>_charging_problem` and the status attribute `control_error` say why. Check that the charge switch works in Home Assistant.
- **A repair says the car cannot be controlled:** three commands in a row failed. EV Planner keeps trying, with longer and longer waits (1, 2, 5, 10 and 15 minutes), so a car maker's cloud that is down is not hammered; the repair goes away by itself at the first command that works. A stop from the guard is always sent at once.
- **A charger shows *Unknown car*:** EV Planner cannot tell which car is plugged in. Say which on the charger's page, and give the car an *Ask the car now* entity if it reports slowly.
- **Export the log** under *Settings → Log and support* (or *Download diagnostics* on the integration's page – the same file) for a question or a bug report: the settings, plans, what was learned, a week of events, the log and every entity EV Planner uses with 48 hours of history. Locations, number plates, VINs and keys are left out.

## Removing the integration

Remove EV Planner under **Settings → Devices & services**. Its settings, plans and history are deleted with it. Remove it in the Marketplace and restart Home Assistant. Your cars and chargers are not changed.

## Several chargers, and a summer house

**A car that finds its charger.** In the car's setup, choose *Found each time* as its charger when it uses more than one. When a charger gets a car, EV Planner finds out which one it is: the car that is at the charger's place, says it is plugged in, and is not at another charger. It needs the charger's *Car plugged in* entity and the car's *Plugged in* and *At home* entities.

- **A car that reports slowly** (many car makers' clouds only ask the car every ten minutes): give the car an *Ask the car now* entity, a button or script that makes its integration ask the car at once, or any of the car's entities (EV Planner then updates it). It is used when a charger has a car nobody has told which, at most twice for one plug-in.
- **Two cars it could be:** the charger's *Power now* tells them apart, when one of them charges.
- **When it cannot be told,** you get a question on your phones after five minutes (twelve when no car could be asked): which car, or a guest. Until then the charger shows *Unknown car* and is left alone. You can also answer on the charger's page in the panel, and change what EV Planner found.
- **A charger without a plug sensor** is the car's charger when it is the only such charger at the place, and no charger with a sensor is waiting for its car.
- A car with a charger of its own keeps it. Nothing changes for a household where every car has one.

**Places.** Your home is a place (*Home*), and a place with chargers besides it, a summer house say, is added under the integration (*Add place*): its zone in Home Assistant, its own supply limit and meter if you want one, and its own price sensor if it is in another price area (a summer house in DK1 when home is in DK2): a car there is planned at that place's prices. The guard and how the cars share a place's supply are set in the panel under *Settings → Places*. **A place you let out:** turn on *Open charger* there. The charger is then left on whenever no car of yours has it, so a renter's car charges as soon as it is plugged in, and nobody is asked which car it is; your own cars are still found and follow their plans. The guard cannot turn down a car it does not know: keep the charger's own limit or load balancing on. Solar panels, a home battery and a heat pump are parts of their own, added the same way, each at a place. Choose the place in each charger's settings (the field is there once there is more than one place). A car is at the place when its location shows that zone; it is then planned on that place's supply, and a car with a charger of its own at home finds the charger at the place it is at. Each place has its own picture and house in the Home tab.

**The charger starts and pauses, the car is the backup.** A new car is started and paused by its charger when the chargers have a switch, as a charger is more often there to answer than a car; with *The other one is the backup*, the car's own switch steps in when the charger does not answer (and the other way round). What paused the car is what starts it again, since a car paused by one cannot be started by the other.

**Peblar (also the chargers Peblar builds for OK), Zaptec and others.** Choosing the charger's device fills in its switch, current limit, power, energy meter and status sensor. Peblar's local API must be on for Home Assistant to see the charger; without it the charger has no entities, and the car's own switch controls charging. Peblar takes three pauses in ten minutes, so EV Planner waits with a start when the next pause would be one too many; Zaptec's current is raised at most every 15 minutes (lowered at once).

**Sharing by need.** Under *Settings → Places*, *When there is not room for all* can be set to *By need*: when there is not room for all the cars in an hour, they share it by the kWh each lacks, never less than 6 A each, instead of the first taking what it needs. It is only used when it leaves no car further from what it must have.

## Shared supply

Several cars behind one fuse, or two chargers on one circuit: on the place (the integration, *Home*), under *Shared supply*, set the most the house may draw per phase (for example 23 A on a 25 A supply), the phases, and a meter if you have one. EV Planner then plans the plugged-in cars together under that limit, cheapest slots first. The house comes first (learned from the meter, or a fixed reserve), every car first gets what it must have by its ready-by time, and then they fill up by priority. A car or charger with a current setting gets its share in amps; one that can only be switched on and off takes its turn. Plans aim to be done an hour early. EV Planner does not protect the fuse; keep your charger's own load balancing on.

An Easee charger needs no number: pick any sensor of the charger as its charging current, and EV Planner uses Easee's own action (with a 30-minute time limit, renewed, so the charger falls back by itself if Home Assistant stops). **Pause by current limit** (an option per Easee charger with a charging current, in the panel under *Settings → Places*, off by default): a pause in the plan sets the charger to 0 A instead of turning its switch off, and a start gives back the current it had (or what the guard gives the car, never more). For cars that do not start again after a pause by the switch, such as Škoda cars on Easee. Without an Equalizer, you can turn on the *guard* (in the panel, *Settings → Places*, with how long it waits after a peak, 5–30 minutes): it watches the meter and turns the cars down at once when the house needs more, and puts them at the least current if the meter stops reporting. A small overload (up to 20 % over the limit) must last 30 seconds before it acts, so an oven's element is waited out; a car gets back what the guard took as soon as the meter has shown room for three minutes. A charger with no car charging is set to what the place has room for, so a car plugged in later starts there. It reacts in seconds, not milliseconds, and is not a fuse. The *Home* tab in the panel shows the house, the cars and who gets the current through the night.

### Weather and heat pump

Under *Shared supply* you can also pick a weather entity: EV Planner learns how much more the house draws when it is colder and counts on the night's forecast. A heat pump's power is shown in the Home tab; with a switch that holds it back (SG Ready or a blocking contact, on = held back), the guard holds it back for at most 15 minutes, twice a night, before it stops a car.

## The rules and their times

What EV Planner does by itself, and how long it waits. None of these are settings: they are chosen so that a fuse holds, a charger's cloud is not worn out, and a passing cloud does not start and stop a car.

**The cars and the shared supply**

| What | Rule |
|---|---|
| The meter | All phases are chosen; the busiest one counts. A meter that has not reported for 5 minutes is not trusted: the cars go to the least current until it is back. |
| The limit | What you set per phase (for example 23 A on a 25 A fuse). The plan keeps the house and the cars under it hour by hour. |
| The least current | 6 A for a car with a current setting. A car is never given less: it waits instead. |
| Sharing an hour there is not room in | *In line*: the car that must be ready first takes what it needs. *By need*: by the kWh each lacks, never under 6 A; used only when it leaves no car worse off. |
| Down (the guard) | At once when the meter is over the limit, the car last in line first. Then the heat pump is held back (if chosen), and at last a car is paused. The meter is looked at again every minute. |
| A cut counts as done for | 60 seconds, while the charger and the meter catch up. |
| Up again after a cut | No sooner than 2 minutes after the guard lowered the car. |
| Up, how often | At most every 5 minutes. **Zaptec: at most every 15 minutes**, as Zaptec asks. Changes under 1 A are not sent. |
| Up, how far | To what the meter shows is free now, less 1 A, in one step; never more than the plan gave the car. |
| A car the guard paused | Waits at least 5 minutes, then until the meter shows room for it. |
| The heat pump held back | 15 minutes at a time, at most twice a night. |
| Easee | Easee's own dynamic limit with a 30-minute time limit, renewed every 15 minutes: the charger falls back by itself if Home Assistant stops. |

**The sun**

| What | Rule |
|---|---|
| Start on the sun | When there has been enough for 6 A for 1 minute. |
| Stop | When there has been too little for 4 minutes. |
| Down | At once when the house would buy. |
| Up | When there has been room for 2 minutes, at most every 5 minutes (**Zaptec: 15**), and only to what the sun has given most of the last 10 minutes. |
| One or three phases | Changed at most every 15 minutes. |
| Kept back | 0.1 kW, so the house does not buy for the car by a small margin. |
| The forecast | The plan counts on at most half of the sun the forecast promises before the ready-by time. |

**Starting and pausing**

| What | Rule |
|---|---|
| A start or a pause is checked | After 6 minutes, and tried again; a car that still does not follow is shown as a problem and you are told. |
| Commands | At most 12 per car per hour, and not the same one twice within 60 seconds. |
| Pauses | At most 3 in 10 minutes for a charger that minds (Peblar): a start waits when the next pause would be one too many. |
| A car that has just been plugged in | Many cars start by themselves: for 3 minutes the pause is sent again if the car charges anyway. |
| Finding the charger | By the car's location, the plugs and the charger's power. Still unsure after 5 minutes (12 for a car that reports slowly): the phones are asked, and the charger is left alone until then. |
| Keep the charger on | Only when the car stops at the target by itself: the target is 100 %, or the car's own limit is the target. |

## The sun and the home battery

Under the integration, **Add solar panels** (and **Add home battery**) at the place: a sensor for the power to and from the grid (positive when the house buys), the panels' power, and the price you sell for. Each car then has a *Solar* setting: *Off*, *Sun and plan* (charge on the surplus when the sun shines; the plan sees to the rest by the ready-by time) or *Only sun*. A car with a current setting follows the surplus; with a phase switch it charges on one phase when the sun is small. With a home battery, the battery comes first up to the level you choose. With a solar forecast in the Energy dashboard, *Sun and plan* buys less at night when the next day looks sunny. The history shows how much of each charge came from the sun. When a kWh is sold for more than a car's plan pays for one, a car on *Sun and plan* leaves the surplus to the grid and charges in its cheap hours instead; set the price you sell for under the place's solar panels.

## Prices

EV Planner reads the prices from one price sensor (Energi Data Service, Nordpool, Stromligning and others with the day's prices as an attribute). If your sensor shows the spot price without tariffs and taxes, set *Added to every price* in the panel under *Settings → Billing guests*: an amount per kWh that is added to every hour. With solar panels you can set what you get for a kWh you sell, as a number or a sensor (under the place's solar panels): a charge's kWh from the sun are then counted at that price instead of as free, so the history shows what the charge really cost you.

## How careful it is with the car

- At most twelve commands an hour to a car or charger; the last one is kept for a stop.
- After a pause the car rests two minutes before it is started again (not when you ask by hand).
- When a command fails, the next try waits longer and longer; see *Troubleshooting*.
- What EV Planner has held back (a heat pump, a charger's current, the phases) is remembered across a restart and released again.
- A supply meter that has not reported for five minutes is not trusted: the cars go to the least current.

## Thanks

To [EV Smart Charging](https://github.com/jonasbkarlsson/ev_smart_charging) by Jonas Karlsson, which showed the way for price-driven charging in Home Assistant. Several of the rules and *Moving from EV Smart Charging* build on its ideas.
