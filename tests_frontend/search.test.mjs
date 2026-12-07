/* The search field in the quick menu (2.5.2b9): book a charge away, set a departure, ask why, find a setting. The
   field keeps what is typed while the results change below it. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { PHONE, fixture, launch, openPage, serve } from "./lib/setup.mjs";

const DOMAIN = "ev_household_planner";

async function withQuick(change, run) {
  const browser = await launch();
  const server = await serve();
  const state = fixture("two-cars");
  change(state);
  const opened = await openPage(browser, server.url, { now: state.now, size: PHONE, lang: "da" });
  const { page } = opened;
  try {
    await page.evaluate((d) => { window.harness.userData = d; }, { ev_planner_layout: "futuristic", ev_planner_mode_asked: "futuristic" });
    await page.evaluate((s) => window.harness.mountPanel(s, { lang: "da" }).then(() => null), state);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".qfab"));
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".qfab").click());
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-qsearch .x-qhints i"), null, { timeout: 5000 });
    const field = page.locator("ev-planner-panel .x-qsearch input");
    const type = async (text) => { await field.fill(""); await field.type(text, { delay: 5 }); await page.waitForTimeout(150); };
    const hits = () => page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-qres .x-qhit")].map((el) => el.textContent.replace(/\s+/g, " ").trim()));
    const tapHit = (i) => page.evaluate((n) => window.harness.panel.shadowRoot.querySelectorAll('.x-qres [data-q="hit"]')[n].click(), i);
    const calls = (type) => page.evaluate((t) => window.harness.calls.filter((c) => c.type === t), `${DOMAIN}/${type}`);
    await run({ page, state, field, type, hits, tapHit, calls });
    assert.deepEqual(opened.errors, [], "nothing in the console");
    assert.deepEqual(await page.evaluate(() => window.harness.unknown), [], "every command had an answer");
  } finally {
    await opened.context.close();
    await browser.close();
    await server.close();
  }
}

test("an amount books a charge away: the charges away without a price to pick from, and Undo", async () => {
  await withQuick((s) => {
    const tesla = s.vehicles.find((v) => v.id === "tesla_model_y");
    const away = { id: "away", start: "2026-11-09T14:10:00+01:00", end: "2026-11-09T14:52:00+01:00", energy: 32, start_soc: 27, end_soc: 70, place: "Clever Kolding" };
    tesla.outside_open = [away];
    tesla.history = [{ ...away, cost: null, elsewhere: true }, ...(tesla.history || [])];
  }, async ({ page, field, type, hits, tapHit, calls }) => {
    // The hints change in the field, and are gone once something is typed.
    assert.ok((await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-qhints i").length)) >= 6);
    const before = await field.elementHandle();
    await type("189");
    const found = await hits();
    assert.match(found[0], /Tesla .* 14[.:]10.*Clever Kolding.*32 kWh.*5,91/);
    assert.match(found[1], /Ny ladning ude: 189/);
    // The field is the same one: what is typed and the caret stay.
    assert.equal(await page.evaluate((el) => el.isConnected && el === window.harness.panel.shadowRoot.querySelector(".x-qsearch input"), before), true);
    assert.equal(await field.inputValue(), "189");
    await tapHit(0);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-qdone"));
    const sent = await calls("outside_price");
    assert.deepEqual([sent[0].vehicle_id, sent[0].history_id, sent[0].cost, sent[0].kind], ["tesla_model_y", "away", 189, "paid"]);
    assert.match(await page.locator("ev-planner-panel .x-qdone").innerText(), /189,00\skr\.\skonteret på Tesla/);
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-qdone [data-q="undo"]').click());
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/outside_price").length === 2);
    const undo = (await calls("outside_price"))[1];
    assert.equal(undo.cost, null);
    // With the kWh: a charge away written in.
    await type("150 kr 20 kWh");
    await tapHit((await hits()).findIndex((h) => /Ny ladning ude/.test(h)));
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "ev_household_planner/outside_add"));
    const added = (await calls("outside_add"))[0];
    assert.equal(added.energy, 20);
    assert.equal(added.cost, 150);
  });
});

test("a day and a time set a departure, once or every week; no departure a day", async () => {
  await withQuick(() => {}, async ({ page, type, hits, tapHit, calls }) => {
    await type("tesla fredag 6.30 90 %");
    const found = await hits();
    assert.match(found[0], /Kun fredag: klar kl\. 06[.:]30.*Tesla · 90 %/);
    assert.match(found[1], /Hver fredag: klar kl\. 06[.:]30/);
    await tapHit(0);
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "ev_household_planner/vehicle_trip"));
    const trip = (await calls("vehicle_trip"))[0];
    assert.equal(trip.vehicle_id, "tesla_model_y");
    assert.equal(trip.kind, "once");
    assert.equal(trip.time, "06:30");
    assert.equal(trip.target, 90);
    assert.equal(new Date(`${trip.date}T12:00:00`).getDay(), 5);
    await type("tesla fredag 6.30");
    await tapHit(1);
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "ev_household_planner/vehicle_set"));
    const weekly = (await calls("vehicle_set"))[0];
    assert.equal(weekly.settings.schedule.fri, "06:30");
    await type("ingen afgang lørdag tesla");
    assert.match((await hits())[0], /Ingen afgang lørdag/);
    await tapHit(0);
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/vehicle_set").length === 2);
    assert.equal((await calls("vehicle_set"))[1].settings.schedule.sat, "none");
  });
});

test("questions get answers from the plan: why split, why then, the price, what was spent; and settings are found", async () => {
  await withQuick((s) => {
    const tesla = s.vehicles.find((v) => v.id === "tesla_model_y");
    tesla.plan = { ...tesla.plan, segments: [{ start: "2026-11-11T01:00:00+01:00", end: "2026-11-11T02:00:00+01:00" }, { start: "2026-11-11T03:00:00+01:00", end: "2026-11-11T05:00:00+01:00" }], start: "2026-11-11T01:00:00+01:00", end: "2026-11-11T05:00:00+01:00" };
    tesla.status = "planned";
    tesla.months = { "2026-11": { energy: 100, cost: 120, sessions: 4, out_energy: 30, out_cost: 180, out_sessions: 1 } };
    tesla.km_months = { "2026-11": 600 };
  }, async ({ page, type, hits, tapHit }) => {
    const answer = async (text) => {
      await type(text);
      await tapHit(0);
      await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-qans"));
      return page.locator("ev-planner-panel .x-qans").innerText();
    };
    assert.match(await answer("hvorfor er teslas ladning delt op?"), /Tesla lader i 2 perioder: 01[.:]00–02[.:]00 og 03[.:]00–05[.:]00/);
    assert.match(await answer("hvorfor er teslas ladning delt op?"), /Imellem koster strømmen/);
    assert.match(await answer("hvorfor lader tesla i det tidsrum"), /Næste ladning/);
    assert.match(await answer("hvad koster strømmen nu"), /Strømmen koster .* nu\.[\s\S]*Billigst/);
    assert.match(await answer("hvad har vi brugt i måneden"), /Denne måned: kørslen har kostet [\d.,]+\skr\.\n[\s\S]*ude 180,00\skr\.\n[\s\S]*600 km kørt · [\d,]+\skr\. pr\. km/);
    assert.match(await answer("hvor er tesla"), /Tesla/);
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('[data-q="ans-back"]').click());
    await type("lige og ulige");
    assert.match((await hits())[0], /Forskellige lige og ulige uger/);
    await type("strømgrænse");
    assert.ok((await hits()).length >= 1);
    await type("xyzzy blå hest");
    assert.match((await hits())[0], /Det forstod jeg ikke/);
  });
});

test("the words in any order, and the climate with the departure: once or every week", async () => {
  await withQuick((s) => {
    s.vehicles.find((v) => v.id === "tesla_model_y").climate = { entity: "climate.tesla_model_y", on: false, started_at: null };
  }, async ({ page, type, hits, tapHit, calls }) => {
    for (const text of ["tesla fredag 6.30 klima 21", "klima 21 fredag 6.30 tesla", "6.30 fredag tesla 21 grader", "fredag kl 6.30 21° klima tesla"]) {
      await type(text);
      const found = await hits();
      assert.match(found[0], /Kun fredag: klar kl\. 06[.:]30.*Tesla.*klima 21°/, text);
      assert.match(found[1], /Hver fredag: klar kl\. 06[.:]30.*klima 21°/, text);
      assert.ok(!found.some((h) => /Klima i Tesla/.test(h)), `${text}: not the climate on its own as well`);
    }
    await tapHit(0);
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "ev_household_planner/vehicle_trip"));
    const trip = (await calls("vehicle_trip"))[0];
    assert.equal(trip.time, "06:30");
    assert.equal(trip.climate, 21);
    await type("klima tesla fredag 7");
    assert.match((await hits())[0], /Kun fredag: klar kl\. 07[.:]00.*klima 21°/);
    await type("fredag 6.30 tesla klima 19,5");
    await tapHit(1);
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "ev_household_planner/vehicle_set"));
    const weekly = (await calls("vehicle_set"))[0];
    assert.equal(weekly.settings.schedule.fri, "06:30");
    assert.equal(weekly.settings.day_climate.fri, 19.5);
    // An amount in any order.
    await type("tesla kr 189");
    assert.match((await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-qhead")?.textContent)) || "", /189/);
  });
});

test("it need not be written exactly: letters off, other words for the same, the time as it is said", async () => {
  await withQuick((s) => {
    s.vehicles.find((v) => v.id === "tesla_model_y").climate = { entity: "climate.tesla_model_y", on: false, started_at: null };
  }, async ({ type, hits }) => {
    // Two letters swapped, "halv 7", and "varm" for the climate.
    await type("tesal fredga halv 7 varm bilen 20");
    const found = await hits();
    assert.match(found[0], /Kun fredag: klar kl\. 06[.:]30.*Tesla.*klima 20°/);
    // An ending on the car's name, "kvart over", and "forvarm".
    await type("forvarm teslaen torsdag kvart over 6");
    assert.match((await hits())[0], /Kun torsdag: klar kl\. 06[.:]15.*Tesla/);
    await type("kvart i 7 tesla mandag");
    assert.match((await hits())[0], /Kun mandag: klar kl\. 06[.:]45/);
    // A question without the question word, in other words.
    await type("elprisen nu");
    assert.match((await hits())[0], /Hvad koster strømmen/);
    await type("tesla delt op");
    assert.match((await hits())[0], /Hvorfor er Teslas ladning delt op/);
    await type("regnskab november");
    assert.match((await hits())[0], /Hvad har kørslen kostet/);
    // A setting misspelt, and "not" is not in "notifikationer".
    await type("strømgrænce");
    assert.ok((await hits()).some((h) => /strømgrænse/i.test(h)));
    await type("notifikationer");
    assert.match((await hits())[0], /^\W*Notifikationer/);
    // Nothing for all the words: what comes closest.
    await type("hjælp ladekabel");
    assert.match((await hits())[0], /Mente du/);
  });
});

test("why a car charges to 100 % three times: the week plan's charges, each with its reason, and the bars over the charge (2.5.2b18)", async () => {
  await withQuick((s) => {
    s.settings = { ...(s.settings || {}), insight: true, insight_use: true };
    const tesla = s.vehicles.find((v) => v.id === "tesla_model_y");
    tesla.settings = { ...(tesla.settings || {}), full_charge: true, full_level: 100, full_days: 7 };
    const at = (day, h) => `2026-11-${day}T${String(h).padStart(2, "0")}:00:00+01:00`;
    s.week = {
      start: at(10, 21),
      groups: [["tesla_model_y"]],
      cars: {
        tesla_model_y: {
          steer: true, target: 100, deadline: at(11, 7),
          charges: [
            { start: at(11, 0), end: at(11, 4), kwh: 37.6, cost: 63.9, price: 1.62, why: "need", level: 100, run: 1 },
            { start: at(11, 22), end: at(12, 0), kwh: 9.9, cost: 21.9, price: 2.21, why: "full", level: 100, run: 2 },
            { start: at(14, 3), end: at(14, 5), kwh: 18, cost: 40.2, price: 2.23, why: "cheap", level: 100, run: 3 },
          ],
        },
      },
    };
  }, async ({ page, type, hits, tapHit }) => {
    await type("Hvorfor lader Tesla til 100% tre gange");
    const found = await hits();
    assert.match(found[0], /Hvorfor lader Tesla så højt i ugen/);
    await tapHit(0);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-qans"));
    const said = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-qans b, .x-qans p")].map((el) => el.textContent.replace(/\s+/g, " ").trim()));
    assert.match(said[0], /Tesla lader til 100\s%\s3 gange i ugeplanen/);
    assert.match(said[1], /00[.:]00–04[.:]00 → 100\s%: strømmen til de næste dage, købt i de billigste timer \(63,90/);
    assert.match(said[2], /22[.:]00–00[.:]00 → 100\s%: den faste fuldladning/);
    assert.match(said[3], /03[.:]00–05[.:]00 → 100\s%: billigere end dagene efter/);
    assert.ok(said.includes("Fuldladningen er sat til hver 7. dag under bilens regler."));
    assert.ok(said.includes("Procenterne er Insights valg, ikke et mål, du har sat."));
    // The picture is a day of hours with the charge lit in it (not 24 quarters, which were six hours).
    const lit = await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-qbars i.on").length);
    const all = await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-qbars i").length);
    assert.ok(lit >= 3 && all >= 12, `lit ${lit} of ${all}`);
  });
});
