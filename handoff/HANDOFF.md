# Handoff: EV Planner b48 – "alle sider 1:1 som artefakten"

This file is for the next Claude session. Reply to the user in Danish. Do not spawn subagents.

## Standing rules
- Reply in Danish. Little descriptive text in the UI; put explanations behind a "?" button with a small popup.
- Messages for the tester go in a code block, as short bullets. Never store or use a tester's phone number.
- The user's e-mail is private: never send it to external services. The OK Charger config entry title contains a third person's e-mail: never repeat it.
- The user approved building and releasing betas without asking ("spørg ikke igen").
- No AI attribution in commits or PR descriptions (no Co-Authored-By, no session links): the user's own rule.

## Release workflow
1. Run `ruff check .`.
2. Run the frontend tests: `NODE_PATH=$(npm root -g) node --test tests_frontend/*.test.mjs` (about 160 s). Python tests only run in CI, because freezegun is missing locally.
3. Bump `custom_components/ev_household_planner/manifest.json` to 2.5.0bNN.
4. Add a `## [2.5.0bNN] - date` entry at the top of CHANGELOG.md. Run `pytest sim/test_twins.py` (the households'
   twins must pass before a beta reaches them) and `python scripts/build_site.py` (the page's numbers).
5. Create branch `bNN-name`, commit and push. Wait until CI is green on that SHA.
6. `git checkout main && git merge --ff-only <branch> && git push`.
7. The Release workflow publishes the release. Poll with `gh api repos/Dinnsen/ha-ev-planner/releases/tags/v2.5.0bNN -q '.assets|length'`. GraphQL (`gh release view`) is blocked.
8. In HA (HAcdi MCP), call `ha_manage_hacs` `update_information` for repository 1425354122, then `download` with version `v2.5.0bNN`.
9. Call `ha_restart(confirm=true)`. Wait about 3 minutes; calls return Bad Gateway meanwhile.
10. Check the logs with `ha_get_logs` (source `system` and source `error_log`, search `ev_household_planner`).

## Status
- **b69–b71 (2026-11-23):** b69 the support file's timeline (`timeline.py`, first key of the diagnostics). b70 Test
  opsætning (`selftest.py`, ws `selftest` admin-only, auto-run 2 min after a new version, repair issue
  `selftest_failed`, card on Forside, Settings tile `selftest`). b71 the new 3D car everywhere: `cars/<kind>-<white|black>.webp`
  (570x480, 75 px/m, the footprint's middle at 290.7, 297.3) and `cars/<kind>-<paint>-turn.webp` (8x8 sheet of
  380x320 frames at 50 px/m, middle at 193.8, 198.2; frame i = the car turned i/64 round from facing +y; the wheel
  draws the nearest one only, never two blended), all rendered
  from `handoff/car3d/car3d.js` `sprite()` (isometric, parallel rays) with `handoff/car3d/tools/sprites.mjs` + `topng.py` (then a sheet/WebP step)
  headless Chromium; the wheels turn round again (2 min a turn); the car page has the live 3D card
  (`ev-planner-car3d.js`, loaded on demand; `globalThis.EVP_NO_3D` gives the picture, set by the tests' harness).
- **b72 (2.5.0b72):** the wheels draw the nearest of 64 car pictures, whole (blending two looked pale and doubled).
- **b73 (2.5.0b73):** settings checks (`checks.py`: `find`, `Checks` with hidden fingerprints in its own store,
  fix/undo; ws `check` {finding, action: fix|hide|undo}; panel state `checks`; yellow cards on Forside under the
  wheel, `_xCheckCards`; the toast takes an action). Cards on Forside go under the lifted wheel (`.x-lift` pulls up
  96 px on a phone and covers what is above it).
- **b74 (2.5.0b74):** the wheels' cars are the live 3D car: `LIVE` in `ev-planner-wheel.js` (one offscreen `Car3D`
  with `offscreen: true`, `frame()` = isometric render at the exact phi; a 2D cache canvas per car, redrawn when it
  turned > .005 rad, its light changed or its climate moves; `liveTimed`: over 14 ms average -> res .65, then the
  64-picture sheets). The model's cars carry `body3d`, `paint3d`, `clim`. The headlight cones stay the wheel's own.
- **b75 (2.5.0b75):** the house's theme tint is part of `_sceneModel()` (it was missing on open/wake); Look:
  layout segment (Classic / EV Planner) + theme picker, paint and spot per car; a tester's departure pill readable on PC.
  (2.5.0b111: three modes instead, see `handoff/FUNKTIONER.md`: Classic = `simple`, Modern = `classic`, Futuristic =
  `futuristic`; `_mode()`, `_isClassic()` (Modern and Classic), `_isSimple()`, `_simpleBare()`, `SIMPLE_TABS`,
  `_simpleCarsHtml`, `_modeAskMaybe`; backend `household.mode_default_of`, state `mode_default`.)
- **b76 (2.5.0b76):** battery size learned: `learning.capacity_estimate()` (charges with start/end SoC, rise ≥ 20 %,
  energy from meter/power/charger, median of the newest 5), `Vehicle.capacity_learned`, setting `capacity` (over the
  setup's, under the car's own); finding `capacity` in `checks.CAR_CHECKS` (≥ 3 charges, > 8 % off; `same` in a
  finding = what counts for a hidden one coming back: 5 % steps). Shown under Lært.
- **b77 (2.5.0b77):** `house_meter.py` `MeterWatch` (chargers' steps ≥ 1.5 kW vs the house's reading 2-4 min after;
  3 votes decide), kept in the store as `house_meter`, fed in `_async_tick`; setting `house_includes_cars`
  auto/yes/no (Settings → Steder, admin, with a grid sensor); only `HomeInfo.state()` uses it (house_kw), the guard and
  the sun are unchanged; finding `house_meter` (info, no fix) on auto + learned False; event `house_includes`.
- **b78 (2.5.0b78):** Få hjælp phase A: `help.py` (`Scrubber`: entity ids → `domain.#hash` salted with the entry id,
  names → Bil/Lader/Sted/Person n, e-mails, phone numbers; `reference()`; `issue_url()` ≤ 7000 chars), ws
  `help_bundle` {message}; the profile menu's tile `help` (Supportfil is at the bottom of its sheet). Phase B (an
  endpoint/server) is NOT started: ask the user first.
- **b79 (2.5.0b79):** Få hjælp phase B: `support-worker/` (Cloudflare Worker `evp-help`: POST /report files an issue
  + `reports/<code>/` in the private repo `Dinnsen/ev-planner-support`; GET /reply with the package's key; KV `LIMITS`),
  `help.Help` (store `.help`: the codes and keys sent; ws `help_send` {reference, message, full_log, image},
  `help_replies`), `HELP_ENDPOINT` in const.py (empty = not set up: the app hides Send). Also: Insight settings from
  the Insight popup, learned battery in Insight's Lært, car page title on one line (`--n` + container query), the 3D
  car never swipes the page (`.x-car3d` in `busy`), the wheel's tag line in two lines.
- **b80 (2.5.0b80):** `HELP_ENDPOINT` = https://evp-help.c-dinnsen.workers.dev (the user's Worker, live).
- **b81 (2.5.0b81):** Få hjælp's buttons (ICONS.send/ext; ICONS.post never existed), GitHub link opens
  `bug_report.yml` with `what`, `version`, `ha_version`, `logs` filled. Send verified end to end (issue #1, EVP-FJVQ).
- **b82 (2.5.0b82):** ONE PLAN – read `handoff/PLANREGLER.md` before touching planning. With the week plan steering
  (`insight.steers`): `Vehicle.target` = week target (no min lift; Fast days are `WeekCar.required` in the week plan);
  `plan_one` blocks `insight.not_for()` (the other car's `taken` hours, and for the week's own target every hour not
  in the week's charges). `guard_plans.PlanGuard` after each recalculation (finding `plans_disagree`, event, support).
  Frozen behaviour without Insight: `tests/golden/without_insight.json`.
- **b83 (2.5.0b83):** MESSAGES – `curator.Curator` (settings `messages_by` self|insight, `messages_from/_to`).
  `Notifier.send` asks `curate(kind, key, …)` first; plug/evening are held for "I aften" (tag `evp_summary_evening`),
  done/receipt for "I nat" (`evp_summary_morning`); `_async_evening` is skipped when the curator is active. Insight's
  question has buttons `EV_PLANNER_KEEP_NIGHT_<car>` (→ `insight.async_keep_night` → `plan_week(owners=…)`) and
  `EV_PLANNER_SWAP_NIGHT_<car>`. Rule 7 in PLANREGLER.md. Log in `panel_state.messages_log`.
- **b84 (2.5.0b84):** REALITY – `insight._home`: a car out now is away until `insight_model.back_home` (median
  outing from the same clock time) – rule 8; `_left_today` takes today's driven kWh off day 0's need – rule 9;
  `_ready_times` gives the departure's own minute to the hand-off deadline. Frontend: `_nightSpan`, "I aften" from the
  night's charge, `x-tag` = next departure from `_xDeps` (+`x_first`), today's cell `d.stay`, `_chargeAt` reads the
  week plan when steered.
- **b85 (2.5.0b85):** INSIGHT LEARNS – `Curator.coming_home` (insight._back) delays "I aften"; setting
  `messages_fewer` (evening/morning) + action `EV_PLANNER_FEWER_<which>`; `mobile_app_notification_cleared` →
  `Curator.swipe` → `suggest` → `panel_state.messages_suggest`.
- **b86 (2.5.0b86):** Forside: `x-lift` (the clock) before `_xIssueCard`/self test/checks. `plan_one`: steered and not
  `own_target` → `rules` without ceiling (rule 1).
- **b87 (2.5.0b87):** `_xWheelModel`: charger index from `v.charger`, else the free one; `place` via `_carPlace(v)`
  (a charger of another site) → wheel `_away` "i {place}"; `more` → ".more" "+1 bil". Test with pictures:
  `EVP_PICTURES=/tmp/pics node --test --test-name-pattern="two chargers" tests_frontend/behaviour.test.mjs`.
- **b88 (2.5.0b88):** the car page's dial → `.x-wheel-host.x-carwheel[data-mode=car][data-car]`; `_xWheelMount` keys
  "car" (element mode "cars"), `_xWheelModel("car", id)` = that car alone; wheel `_slot(k)`: one car in the middle.
- **b89 (2.5.0b89):** CALM – `plan_one` steered: `car.target = soc` when < `STEER_CLOSE` (1 %) short and not
  charging; `async_recalculate` re-holds the week plan first when a `week_deadline` has passed (`_rehold` guard);
  `_async_notify_stopped`: no "done" under `DONE_LEAST_KWH` when steered. Self test: Zaptec switch unavailable while
  the charger says no car → WARN `why=no_car`; `vehicle.other_charger_at` (set in `_check_elsewhere`, stored) →
  row `other_charger` for 7 days.
- **Next:** nothing pending. (artifact idea 3), when the user says go. – see the plan in the chat of 24/11 (in NEXT.md).
  The car page on its own clock (idea 3 in Forside's style in
  the artifact "Bilen på sit ur" (the user chose 3), waiting for go-ahead to build).
- **Tvillinger og siden (27/12, ingen ny version):** `sim/twins.py` + `sim/test_twins.py`: en testers husstand (to
  biler, to Zaptec-ladere der pauser med 0 A, 25 A med måler og vagt, efter behov, vent 15, klar 06.00, 90 % søndag,
  lav pris 0,42) og udviklerens (Tesla, EQB, én OK-lader uden strøm og stik). Verdenen svarer hvert 30. s og tæller
  kommandoer, stop, starter, frem og tilbage, aftenladning, sikring, bilens grænse. Bekræftet: på 2.5.2b33 2.109
  kommandoer på én nat; på 2.5.2b36 bil 1 10 A, bil 2 startet 15 gange, søndagens 90 ikke hævet; alt består på b38.
  Kendt fund (xfail strict, `test_twin_starts_at_its_share`): to biler, der starter samtidig: den første startes ved
  16 A og skrues ned i samme minut. Rettelsen venter på brugerens godkendelse. Siden "Sådan virker EV Planner":
  `scripts/build_site.py` + `scripts/site/template.html` -> `docs/index.html` (GitHub Pages fra main /docs,
  https://dinnsen.github.io/ha-ev-planner/); en ny regel kræver et resumé i `RULES` (`tests/test_site.py`).
  Siden er animeret: natten (two-cars-26-december), "ét minut", vagten at lege med, reglerne, kommando-vagten,
  simulatoren, tvillingerne før/efter og arbejdsgangen. Nætterne på den nyeste version optages af build_site.py
  (`TWIN_TRACE_DIR`); nætterne før rettelserne (b33, b36) ligger i `scripts/site/data/`.
- **2.5.2b44 (Insight bag en fælles sikring, delt lader, ugedage; godkendt 30/12):** regel 41 (`share.py`,
  `insight._supply_rooms`, ugeplanens loft `supply[h]×rate/power`, `quarters.lay_out power_at`, hele blokke; den fælles
  plan følger ugeplanens timer: `SharedCar.week` fra `Insight.week_grid()`, `whole` uden vagt; færre kommandoer;
  `SupplyControl.meter_gone`/`METER_GONE_HOLD`: en styret bil regnes ved mindste strøm, og "kan ikke nå" venter på
  måleren, `household.SHORT_HOLD_BEFORE`). Regel 2 ny ordlyd (`plan_week(wait=True)`, nætter på skift, spørgsmålet
  `_swap_needed`/`_proposal`/`async_swap_night`/`_handover_hour`/`_async_ask_late`, `_asked_tonight`; en bil, hvis lader
  findes hver gang: `Vehicle.found_at`/`usual_charger`, `Household.week_charger`, `Insight.groups`). Regel 42
  (`insight_model.OWN_SHARE`/`PARITY_MIN`). For alle husstande: to starter i samme minut (`_start_shares`: huset er
  målerens tal minus de ladere, der trækker). Forslag og målinger: `handoff/PROPOSAL-insight.md`.
- **2.5.2b42 (udvikleren, 28/12):** `Household.plug_needed` er det ene svar for påmindelse, aftenbesked, "I aften"
  og Insights aftenbesked (regel 0 og 7, aftalt 28/12); `_guest_tonight`; `Notifier.send` dropper `FOR_TONIGHT` i
  de stille timer. Ikoner: `notifications.icon_data` (iPhone: farvet glyf, ingen `group`; Android: som før, med
  `group`), `battery_icon`. Test: `tests/test_notifications.py` (`..._tonight`, `..._each_phone_...`).
- **2.5.2b41 (en bruger, #62, 28/12):** én "Sparet": `Vehicle.add_energy` lægger `(kwh - sol) * (snit - pris)` i
  `months[...]["saved"]`; gamle måneder får den fra historikken (`_seed_saved`, `mean_cost - cost`); sensoren er
  `vehicle.month_saved`. Panelet: `_savedOf(e)` bruges af kvitteringen og Insights 30 dage (`_xSaved30` -> `{saved,
  days}`, `_xSavedLine`); planens "Du sparer" fjernet; indstillingen `show_savings` (`_savingsOn`). Test:
  `tests/test_vehicle.py::test_one_saved_the_month_counts_as_the_receipt`.
- **2.5.2b40 (tvillingen both-charge-now, 28/12):** `Household._async_evaluate` beslutter alle biler før
  nogen udføres og fylder `household.coming` én bil ad gangen; `SupplyControl._coming` holder plads til de biler, der
  starter samme minut (en med strøm ved sin andel, en der kun tændes ved hele sin strøm), og `free_to_start` trækker
  dem fra for en bil, der kun tændes, og for en bil, vagten stoppede. Test: `tests/test_idle_share.py`
  (`..._room_for_one_the_second_waits`), `tests/test_start_mixed.py`.
- **2.5.2b39 (testeren, 28/12):** grænsen hæves i det ophold, der slutter med afgangen (`_async_trip_limit`, `stayed`,
  `FOR_THIS_DEPARTURE`); ellers `Vehicle.limit_pending` (ingen advarsel i `check_limit`/panelet).
  `connected_since` og `last_deadline` gemmes. Ugeplanen løfter en Hurtig dag til grænsens højeste trin
  (`insight._week_car`). Test: `tests/test_day_limit.py`, regel 11.
- **2.5.2b38 (EVP-ZLBS, 27/12):** `SupplyControl.idle` (IDLE_AFTER 10 min, 20 med kun bilens sensor):
  udelukket fra den fælles plan, kanalens want = low, sat til low én gang (`_async_idle`, why "idle"); `_async_adjust`
  regner en kanals want, ikke dens værdi, når want er lavere. `_async_verify`: efter problemet sendes der kun igen, når
  `_problem_state` har ændret sig. `async_hold`: vist 0 A fornyes hver time (HOLD_RENEW), Easee hvert 15. min.
  Test: `tests/test_idle_share.py`. Garageladerens "for mange stop" skyldtes ~2.500 skift 25.–26/12 (før b35).
- **2.5.2b37 (EVP-S34N, 26/12):** `Household._async_trip_limit` hæver også bilens grænse til dagens eget mål
  (`Vehicle.trip_target_free` + `day_target`, ikke Insights Auto-niveau), event `car_limit` by="day"; sætter ikke
  tilbage over en ændring i bilens app (`limit_sent` bekræftet og forskellig). Test: `tests/test_day_limit.py`.
- **2.5.2b36 (EVP-V9YY, 26/12):** `SupplyControl.shared_car`: `finishing` (regel 29) tæller bilens egen
  "lader" kun, når dens egen periode er begyndt (`begun`). Laderen startede den ene bil ved tilslutning kl. 18.28, og den
  fælles plan lod den lade færdig til aftenpris. Test: `tests/test_finish_begun.py`. Bemærk: den fælles plan
  (`replan`) ændrer bilens segmenter uden en "plan"-linje på tidslinjen.
- **2.5.2b35 (EVP-UXAM, 26/12):** forsyningens hvile (`SupplyControl._async_rest`) satte en lader, der holdes
  på 0 A for en pause (Zaptec/OCPP ved sikringsgrænse), op til 16 A igen og igen → `_held_knobs()` springer dem over,
  men kun mens pausen står (`Household.hold_live`); en forældreløs hold gives tilbage (`_async_recognition_renew`,
  `_hold_orphaned`) – fundet af den uafhængige gennemgang. En holdt lader med pause er aldrig "stray".
  Regel 33 har fået tillæg. Nyt: `Household._note_wrong_charger`/`wrong_charger_now` + `checks.check_fixed_charger` ("Find selv"; vist først efter
  10 min, kun mens det stadig passer, ikke når en anden af husstandens biler har den anden lader).
  Vagt i alle tests: `tests/conftest.py::command_guard` fejler ved frem-og-tilbage på én entitet;
  `tests/test_command_matrix.py` (5 håndtag × 3 forsyninger × bilens kontakt × genkendelse); simulatoren `_fight`.
- **2.5.2b34 (Tilsluttet bil, 25/12, testeren):** `sensor.<lader>_connected_car` (`ConnectedCarSensor`, ENUM: bilens navn,
  `guest`, `unknown_car`, `none`, ukendt) og `charger`/`charger_id` på bilens status (`other` ved en lader EV Planner
  ikke kender). Begge læser `Household.connected_car`/`car_charger` = `pairing.occupant` (samme svar som planerne, også
  med ny genkendelse). Kun visning. Test: `tests/test_connected_car.py`, sidst i `tests/test_pairing.py`; simulatoren
  tjekker hvert minut, at sensor og status siger det samme som planerne (`sim/runner._shown_wrong`).
- **2.5.2b33 (resten som én beta, 21/12):** regel 38 (bil under 4 kW = én fase: `Vehicle.own_power`, `SupplyControl.car_phases`;
  `held_kw` på bilens faser), regressionstest for #55's 100→99 % (`tests/test_departure.py`), regel 39 (#59:
  `Household.power_cap`/`nominal_power`/`car_current_limit`, `CONF_CAR_CURRENT_LIMIT`, `Learned.speed_at`,
  `Vehicle.speed_ratio`, `ChargeMeter.limited`), vagten → ny genkendelse (`Recognition.guard`, `_async_set(own=)`),
  Test opsætning `recognition_progress`, `lag_exceeded`/`contradiction`/`no_zone` (`Recognition._observe*`, gemt under
  `seen`/`lags`), regel 40 (#52: `soc_estimate.py`, `Household._guess_soc`/`_soc_came`, `soc_no_meter`, "ca." i panelet).
- **2.5.2b32 (bil-genkendelse, β2-β5 som én beta, D15/D16):** regel 33 (stop der afslutter ladningen: `catalog.stop_kind`,
  `STOP_ENDS` ocpp/monta/zaptec, `PAUSE_BUDGETS`; `Household.zero_amp_entity`/`ends_current_entity`, `_pause_sources`,
  `_over_budget`, `_async_give_back_car`; `Vehicle.refrained`). Test opsætning `selftest.check_sensors` (fund fra planens
  §4.1, tilstand `info`) og `Household.recognition_checks`. Stedsvalget `other_charge_points`. `identify.py` = analysens
  `model.py` r16 byte for byte (md5 i `tests/test_identify.py`; optagede kørsler i `tests/fixtures/identify`, lavet af
  `sim/identify_record.py`; ruff/mypy/coverage undtaget). Adapteren `pairing.Recognition`: profil, signaler, R0-A/R0-B
  (syntetisk placering/stik), skygge (`shadow_differs`, sager og bevis, `recommend`), styring bag `recognition`
  (`SET_RECOGNITION`, fra): `write_vehicle`/`write_charger`, `Household.async_recognition_act`, `_async_apply` pauser ikke
  selv (start som i dag), ingen spørgsmål/verify/hold/hand back fra den gamle vej; rød hold 15 R1 (`_own_step`), R8
  (`_asleep_step`), R11 (`_veto`). Regel 34-37, ændringer under regel 27/28, undtagelse 4-5. Status `hands_off`.
- **2.5.2b31 (faser, GitHub #60):** PLANREGLER regel 32 og regel 0-undtagelse 3. `SupplyControl._learn_phases` lærer kun
  ved en start, laderens egen måler viser (`_charger_kw` fra under `CHARGES_KW` til over), med laderens effekt; ikke ved
  vagtens stop. `PHASES_SEEN_ENOUGH` = 3, og kun observationer med `by: "charger"` tæller (`seen_phases`); det gamle
  gemmes. `charger_phases`: en lader under `CHARGER_ONE_PHASE_BELOW` (4 kW) har én fase, og `car_phases` er aldrig
  flere end laderens. `Household._phases_forecast_once` (markør `phases_forecast_cleared`) rydder husets prognose én
  gang, hvor en bil på Auto var set på én fase før. Tests: `tests/test_phases_learned.py`.
- **2.5.2b30 (β1 aflæsning):** ukendt er ukendt (PLANREGLER regel 31, regel 0-undtagelse 1 og 2): `catalog.read_plug`
  (fejl/offline aldrig bil; lister, så `PLUG_MAPS` pr. integration/nøgle, så `GENERIC_PLUG`), `read_charging` (tal kun
  med W/kW/A-enhed; `CHARGING_MAPS` for Mercedes), `inverted_switch` (V2C `paused`). Ny `plugged_states` pr. bil/lader,
  udfyldt én gang af `Household._async_plug_states_once` (markør `plug_states_added`; kun tilføjet). `plug_seen` (7
  dage) i husstandens fil; fund `car_plug_states`/`charger_plug_states` (FAIL, "Ret") og `car_plug` (Mercedes'
  kobler-status, fix-type `car_setup`) i `checks.py` og Test opsætning.
- **2.5.2b29:** bilen ved målet omkring afgangen (PLANREGLER regel 30, GitHub #55): `Vehicle.reached_for` (opholdet,
  bilen stod ved målet for, sat efter beslutningen i `_note_reached`, ryddet ved kablet ud), `Vehicle.last_deadline`
  (sat i `_read_deadline`), `Vehicle.restart_margin` (#38-margenen, kun med "Lad ved lavt batteri"). `plan_one`: fald
  ≤ margenen i samme ophold giver ingen plan. `_preheat`: `_draws_at_departure` (laderen tændt, bilen trækker, ±1 t
  fra afgangen, `AROUND_DEPARTURE`) tæller som klima kørende (regel 26). Tests: `tests/test_departure.py`.
- **2.5.2b27:** prognosens kilde (PLANREGLER regel 19 D): hver gemt prognose har `source` (= `household.price_entity`),
  `Insight.kept_forecasts()` giver kun den nuværende sensors (brugt i `forecast_quality`, `corrected`, `fresh`);
  `_tag_forecasts()` ved load giver gamle uden kilde sensoren nu, men `""` med Strømlignings sensor. Strømligning
  anbefales i Danmark: `stromligning.daily_sensor()`, foreslået først i opsætningen, kortet `use_stromligning`
  (ét tryk, fix kind `price`) / `use_stromligning_get` (uden knap). Grundlag: sammenligningen 8.-14/12 i HA's
  `www/evp-prognoser/` (Strømligning 0,31 kr./t i snit, EDS 0,87 og 1,16 kr. for lav om natten).
- **2.5.2b2:** `Insight._periods.share`: dele af én ladning, der ligger mere end `CHARGE_GAP` (3 t) fra hinanden, får
  hver sit `run`, så skærmene ikke fortæller "07–04.30" (regel 5).
- **2.5.2b1:** Insight retter prisprognosen (PLANREGLER.md regel 19): `insight_model.forecast_pairs/forecast_correction/
  forecast_quality/corrected_price` (kr pr. dage frem 1-6 × nat/dag/aften, halveringstid 7 dage, n/(n+2)-krympning,
  walk-forward-måling), `Insight.forecast_quality(now)` (cache), `Insight.corrected(slots, now)` (kun med Insight),
  brugt i `week_hours` og `_all_prices`; morgen-snapshot `forecasts["<dag>e"]` med `made`. Panelets `prices` via
  `household.shown_slots` (+ prognose til 49 t frem, `raw` = EDS' egen). Bilens prisgraf stribet efter kendte priser;
  Læring → Priser: kortet "Prognosen" (`fq()` i ev-planner-insight.js, data `detail().forecast`), godkendt af brugeren.
- **b112 (2.5.0b112):** færre beskeder som standard for nye husstande (`const.DEFAULT_VEHICLE_SETTINGS` notify_plug/
  receipt/away False, `household.EVENING_DEFAULT["on"]` False; `Household._keep_messages` skriver de gamle værdier ind
  én gang for en husstand fra før, markør `messages_defaults_kept`); Læring til for alle én gang
  (`Household._learning_once`, markør `learning_on`; hvor den var fra: `insight_use`, `insight_notify` fra og
  `messages_by` "self"); pop-up om Insight, når styringen slås til (`_steerInfoOpen`, kaldt fra `_saveSettings`, når
  `insight && insight_use` går fra falsk til sand; "?" med `data-act="steer-info"`/`data-ins="why"`; `_openHelpLog`).
- **b64–b68 (2.5.0b64–b68):** b64 quick menu fixed at the bottom, climate panel, wheels in the theme with the picture
  cars, Husets hjul redesigned, house design only in Look. b65 a tester's fixes (handle below the battery, the car's
  limit raised for a trip target: `SET_TRIP_LIMIT_FROM`, `_async_trip_limit`; "lader 00–00" → minutes) and the
  camera bar. b66 the week editor no longer pops in again (`_patch` morph). b67 the profile menu inside the phone's
  screen. b68: the cars' usual day (`_xLearnedCard`: home share from Insight `detail().cars[id].home`, plugged in,
  the battery from the SoC statistics; patched in place by `_xLearnedPatch` while Insight stays), a car's climate in
  the clay picture (`climateFx`, `.cs-clim`), the house and the wheel in the page's own day/night (`_sceneLight`
  binary in a theme; the wheel's `themed()` takes `theme.now` at now), the sub-menus as a dock beside the quick
  button (`--evp-subbar`, `--evp-subright`, `--evp-subh`; end of `THEME_STYLE`).
- **b63 (2.5.0b63): one world in the tops.** `_xStreetMount` keeps one street (`this._world`, built by `_xWorldBuild`,
  drawn wider than the top by `pad` on each side) and moves it into each page's top slot; its clay house is
  `_sceneObj()` (a plain one while Huset is edited). Cameras per kind of page (`front`, `home`, `cars`, `car`, `sub`):
  `_xCam` → `_xHouseFit` (labels ≥16 px, measured by offsetLeft/Top) / `_xDriveCam` / custom; `_xAim` glides (class
  `moving`). The top's height is animated in `_render` (FLIP). Hand-set cameras: `layout[<house key>].cameras[view] =
  [fx, fy, k]` (layout.py `CAMERAS`), set in `_xCamStart`/`_xCamMove`/`_xCamSave`, the bar `_xCamBar` floats in `.content`.
- **b62 (2.5.0b62): the five themes** from `handoff/themes/THEMES.md` (branch `themes-spec`). `X_THEMES`, `X_LIGHTS`,
  `X_PAL`, `X_TINT`, `xThemeVars` (the palette as CSS variables, set inline on the panel by `_applyTheme`), `xTinter`
  and `xTintSvg` (the street and the clay house tinted where their colours are written). User data keys:
  `ev_planner_theme` (nordlys|sand|grafit|fjord|skumring) and `ev_planner_light` (sun|day|night); the old theme values
  auto/light/dark/sky map to the light. The sub pages' one top is `_xSmallTop` (class `x-top small sub`, street slot
  `.x-street.drive`, camera in `_xDriveCamera`); the car page uses it with `car`. Huset's camera is `_xHouseFit`
  (labels ≥16 px from the edge). CSS: `THEME_STYLE`, appended after `NEXT_STYLE`.
- **b48 is released (2.5.0b48)**: every page as drawn, the top as the header, PC/tablet/phone. The draft `b48-pages.js` is merged into `ev-planner-panel.js` (the `_x*` methods and `X_STYLE`).
- **b44–b47 are released and installed.** b47 is running, and its logs are clean.
  - b46: Auto/Fast targets (`day_fixed` setting), and the battery level line over the price graph.
  - b47: the quick menu, `now_target` (Lad nu to a level), the profile menu as tiles from the top, and "Toppen" under Look.
- **The user is unhappy with b44–b47.** Their feedback (2026-11-20):
  1. The header is wrong. A separate app bar still shows the logo, menu and profile above the hero. The header must be the top itself: logo, menu and profile inside the hero, exactly like Middagsro and Hverdagsro. See `Dinnsen/ha-middagsro` `middagsro-panel.js`, around line 3971 (`header.hdr` with toolbar, `hdr-body` and `nav.tabs`) and CSS around line 9765.
     - PC: the tabs are glass pills at the bottom of the header; the active one is white.
     - Phone (≤700 px): the tabs are a floating glass bar at the bottom.
  2. The PC menu layout is not what they asked for (see point 1).
  3. It must work on PC, tablet and iPhone. Today it only works on iPhone.
  4. Every page must be **1:1 the artifact's layout and design**: Huset, Biler, bilens egen side, Quick-menu, Insight-popup, Profilmenu and Look.
     - The sub-pages' small top looks bad on PC: dots stretched across the whole width, and the house tiny at the far right.
     - Insight-popup does not exist yet. Today the hero pill goes to the Læring tab.
  5. Also in b48: the week plan editor (Klar kl. Ingen/Standard/Andet, Mål Auto/Fast, Gælder Kun dd/mm / Hver ugedag, Klima), climate per departure in Afgange, the Insight bars explained, and Regler/Historik as cards.

## The design (the source of truth)
- The design artifact: https://claude.ai/artifact/UArez7pjthNpsMrYpSqm5U
- A copy of the files is in `handoff/design/*.dc.html`. Each file has inline styles plus a `renderVals()` script; read both.
- The boards are 390 px wide (phone):

  | Board | Page |
  |---|---|
  | Main | Huset |
  | Biler | Biler |
  | Bil | Bilens egen side |
  | Quick | Quick-menu |
  | Insight | Insight-popup |
  | Menu | Profilmenu |
  | Udseende | Look |

- Palette: bg #0d1014, card #161a21 (radius 26, border rgba(255,255,255,.07)), ink #eef2f5, soft #a3adb8, accent #2fd3a3 / #6fe8c4, violet #c3b5ff, warn #f5b94a, brand gradient #19b6a5→#6e4aff.
- Fonts: Bricolage Grotesque for display, Inter for text.
- PC/tablet: the same design language inside a centred column of at most 1180 px. The cards sit in a grid, and the top follows Middagsro's big/small header.

## Work in progress (not committed to main)
### Backend, uncommitted in the working tree on branch `b48-wip`
- `TRIP_ONCE = "once"` (const.py). `vehicle_trip` takes `time` (HH:MM); with kind `once` plus `date` and `time`, it sets a one-off departure on that day (household.py `async_set_trip`).
- A test is added in `tests/test_trips.py`. It has not been run locally; CI will run it.

### Frontend draft
`handoff/b48-pages.js` is a big `Object.assign(EvPlannerPanel.prototype, {...})` draft with all the new page renderers:
- **Shell:** `_xPark` / `_xDock` move the persistent `.bar` (brand, menu, profile) into `.x-top .x-dock`, and `nav.tabs` into `.x-tabs` on PC.
- **Tops:** `_xHomeTop`, `_xSmallTop`, `_xCarTop`.
- **Huset:** `_xHomeHtml` (I aften-link, I dag, Hvem får strømmen).
- **Biler:** `_xCarsHtml` (issue card, I aften, Bilernes uge with graph and grid, editor `_xEditorHtml`/`_xEditorAct`/`_xEditorTime`, `_xDeps`).
- **Car page:** `_xCarHtml` (views, Næste afgang card with dial, slider and modes; `_xPriceHtml`; `_xDepsHtml`; `_xHistCard`; `_xRulesHtml`).
- **Popups and Look:** `_xQuickHtml` / `_renderQuick` / `_onQuickClick`, `_xInsightHtml`, `_xProfHtml`, `_xLookHtml`.

The draft is not wired in and not tested. Known fixes needed:
- `_xDayShort` must accept a Date as well as an ISO string.
- Remove the odd expression in the "Kun …" label.

### Still to do
1. Paste the draft into `custom_components/ev_household_planner/frontend/ev-planner-panel.js`, after the class and before `const STYLE`. It uses `EvPlannerPanel`, `TABS`, `CAR_VIEWS`, `ClayScene`, `miniFit`, `isoWeek`, `dayNow`, `ZD`, `znow`, `esc`, `isNum`, `clamp`, `hasSegments`, `WEEKDAYS`, `ICONS` and `MARK`.
2. **Shell (`_renderShell`, ~line 6230):**
   - The bar becomes menu slot + `button.brand` (XMARK + "EV Planner") + spacer + `prof-wrap`.
   - Move `nav.tabs` out of the bar into `.app`.
   - Add a persistent `button.qfab` with `data-act="quick-open"`, and click handling on `.app` for it.
   - The profile menu uses `_xProfHtml()` with a scrim.
   - Register a `matchMedia("(min-width:701px)")` listener that calls `_xDock`.
   - Load `_xFonts()` for the evp look.
3. **`_render` (~6503):**
   - Call `_xPark()` before content is replaced.
   - Use `_xHomeHtml`, `_xCarsHtml` and `_xCarHtml`; other pages go through `_xPage(title, oldHtml)`; Settings with `_sheet === "look"` goes to `_xLookHtml`.
   - Then call `_xDock()`, mount the scene (`.scene-slot`), `_xMountMini` (`.x-pic`), `_paintTonight` (`.tn-pic`, now on both Huset and Biler) and `_xMountLook`.
   - Remove the old `.qfab` insert and the mini-hero insert.
   - `_renderTabs` uses `_xTabsHtml()`.
4. **`_renderCarPage` / `_renderCarLive`:**
   - `_patch` `.x-nexthead` with `_xNextHead(v, shown)`, `.x-price-body` with `_xPriceHtml(v, shown)` and `.x-deps-body` with `_xDepsHtml(v)`.
   - Call `_xSlider(this._batteryModel())` after `_renderBattery`.
   - `_renderRules` outputs `_xRulesHtml(v, s, groups)` into `.tiles`.
   - The mode buttons are now `.x-modes button` (`aria-pressed`).
   - Remove `.car-head`.
5. **`_batteryModel`:** when `v.mode === "charge_now"`, `limit` = `now_target`, and moving the handle sets `now_target`.
6. **`_onClick`, new actions:**
   - Navigation: `x-tab` (`_setTab(button.dataset.tab)`), `insight-open` (`_xInsightOpen`), `x-pop` (toggle `this._xPop`, then render).
   - Biler week editor: `x-cell` (`this._xSel = {car, k}`), `x-ed-close`, and the edits `x-kind`, `x-mode`, `x-step`, `x-scope`, `x-clim`, `x-make-std` (all go to `_xEditorAct`).
   - Car page departures: `x-dep` (`this._xDepOpen = {car, k}` toggle).
   - Look: `x-body` (`_xSet(v, {body})`), `x-theme` (`_setTheme`), `x-look-back`, `x-look-light`.
   - `_onChange`: `[data-x-time]` goes to `_xEditorTime`.
7. **Theme:**
   - Add the new look `"evp"` (default) to `_looks()`.
   - `_applyTheme` reads the user data key `ev_planner_theme` and sets the `xlight` attribute plus `dark`/`light` from `_xDark()`.
8. **CSS:** a large new block is still to write.
   - Tokens `--x-*` on `:host`, with a light variant under `:host([look="evp"][xlight])`. Other looks map `--x-*` to `--evp-*`.
   - Classes used in the draft: `.x-top` (big/small/car/look, day/night), `.x-in`, `.x-dock`, `.x-tabs`, `.x-hello`, `.x-stage`, `.x-arc`/`.x-bead`/`.x-lab`, `.x-house`, `.x-card`, `.x-hero-card`, `.x-head`, `.x-seg`, `.x-sw`, `.x-ed`, `.x-cell`, `.x-wk`, `.x-dep`, `.x-quick`, `.x-qtile`, `.x-insight`, `.x-look`, and the others.
   - Phone sizes come from the design files; PC sizes follow Middagsro.
9. **Texts:** all new keys (`x_*`, `look_evp`, `x_theme_*`, …) in both da and en. `tests_frontend/texts.test.mjs` checks that both languages have them.
10. **Tests:** update the frontend tests that use old classes (`.tn-card`, `.wk-cell`, `.week-more`, `.target-label .tgt-chip`, `.qfab`, `.pop-quick`, `.prof-tiles`, `.ev-top`, `.mini-hero`, `.charging h2 .steer-pill`, `.timeline .tl-level`), and add tests for the new pages.
11. **Visual check:**
    - Screenshot at 390, 820 and 1440 px wide, in both light and dark.
    - The harness is `tests_frontend/harness.html`; there is a screenshots script in `tests_frontend/screenshots.mjs`.
    - Compare with the design boards.
12. Release b48 with the workflow above, then tell the user in a few short lines.
