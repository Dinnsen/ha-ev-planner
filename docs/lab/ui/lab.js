/* "Prøv det med jeres hjem": EV Planner's calculator on the GitHub page.

   A few friendly questions (cars, chargers, main fuse, a meter, how much you drive, the battery tonight), each with
   a default, so there is an answer at once. Then one result: the week without and with Insight side by side, what
   it saves, when the cars charge, tonight in plain words and a night chart, and the app itself in a phone.

   mountLab(root, engine, {theme, lang})
     root:   the page's <div id="lab-root">.
     engine: the engine (Engine API v2, site-contract-v2.md), or a promise of it:
               engine.cars, engine.chargers, engine.choices
               engine.snap(setup)  -> {key, notes:[{da,en}]}
               await engine.result(key) -> Result
     The language follows the page (body.lang-da / lang-en, the `evp:lang` event); the theme the page's `evp:theme`
     event and html[data-theme].
   Every number shown comes from the engine's Result. The development page can hand it the stand-in engine
   (mock-engine-v2.js); the Lab itself never picks it. */

const NS = "http://www.w3.org/2000/svg";
const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const IDS = ["a", "b", "c"];
const CAR_VARS = ["var(--car-a, #14988b)", "var(--car-b, #5263e8)", "var(--lab-car-c)"];
const DRIVE_KM = { little: 15, normal: 45, much: 90 }; // shown as "ca. … km om dagen"
const DAY_LEVELS = [0, 15, 45, 90, 200]; // per-day kilometres: hjemme, lidt, normalt, meget, lang tur

/* ------------------------------------------------------------------ words */
const T = {
  intro: ["Svar på seks små spørgsmål. Svaret står der allerede, og det ændrer sig, mens I vælger.", "Answer six small questions. The answer is already there, and it changes as you choose."],
  step: ["Trin", "Step"],
  of: ["af", "of"],
  next: ["Næste", "Next"],
  back: ["Tilbage", "Back"],
  seeResult: ["Se resultatet", "See the result"],
  q1: ["Hvor mange elbiler har I?", "How many electric cars do you have?"],
  q1car: ["Hvilken bil er det?", "Which car is it?"],
  q2: ["Hvor mange ladere har I?", "How many chargers do you have?"],
  q2ch: ["Hvilken lader?", "Which charger?"],
  q3: ["Hvor stor er husets hovedsikring?", "How big is the house's main fuse?"],
  q3help: ["Den står på jeres elregning eller på tavlen ved elmåleren, fx \"3 × 25 A\". De fleste danske huse har 25 A. Hovedsikringen er grænsen for, hvor meget strøm hele huset må bruge på én gang, så bilerne skal dele med resten af huset.", "It is on your electricity bill or on the board by the meter, e.g. \"3 × 25 A\". Most Danish houses have 25 A. The main fuse is the limit for how much power the whole house may use at once, so the cars share it with the rest of the house."],
  q4: ["Kan EV Planner se, hvor meget strøm huset bruger lige nu?", "Can EV Planner see how much power the house uses right now?"],
  q4help: ["Det kræver en lille måler, fx en læser på elmåleren eller en måler i tavlen. Med den kan bilerne bruge den strøm, huset ikke bruger lige nu. Uden den holder EV Planner altid plads til husets travleste tidspunkt, så bilerne lader lidt langsommere.", "It takes a small meter, e.g. a reader on the electricity meter or a meter in the fuse board. With it, the cars can use the power the house is not using right now. Without it, EV Planner always keeps room for the house's busiest moment, so the cars charge a little slower."],
  meterYes: ["Ja, vi har en måler", "Yes, we have a meter"],
  meterNo: ["Nej, eller ved ikke", "No, or don't know"],
  q5: ["Hvor meget kører I?", "How much do you drive?"],
  q6one: ["Hvor meget strøm har bilen i aften?", "How much charge does the car have tonight?"],
  q6many: ["Hvor meget strøm har bilerne i aften?", "How much charge do the cars have tonight?"],
  little: ["Lidt", "A little"],
  normal: ["Normalt", "Normal"],
  much: ["Meget", "A lot"],
  kmDay: ["ca. {n} km om dagen", "about {n} km a day"],
  perDay: ["Tilpas dagene", "Adjust the days"],
  perDayHelp: ["Tryk på en dag for at skifte, eller brug piletasterne.", "Tap a day to change it, or use the arrow keys."],
  lvl0: ["Hjemme", "Home"], lvl1: ["Lidt", "Little"], lvl2: ["Normal", "Normal"], lvl3: ["Meget", "A lot"], lvl4: ["Lang tur", "Long trip"],
  socLow: ["Næsten tom", "Nearly empty"], socHalf: ["Cirka halv", "About half"], socHigh: ["Næsten fuld", "Nearly full"],
  genericCar: ["En typisk elbil", "A typical electric car"],
  genericCarSub: ["ca. 64 kWh · 11 kW, hvis I ikke kan finde jeres", "about 64 kWh · 11 kW, if you can't find yours"],
  genericCh: ["En almindelig lader", "An ordinary charger"],
  genericChSub: ["11 kW, som de fleste hjemmeladere", "11 kW, like most home chargers"],
  carSearch: ["Søg, fx \"ioniq\" eller \"id.3\"", "Search, e.g. \"ioniq\" or \"id.3\""],
  chSearch: ["Søg, fx \"easee\" eller \"wallbox\"", "Search, e.g. \"easee\" or \"wallbox\""],
  noCar: ["Ingen bil passer. Prøv fx \"ioniq\", eller vælg en typisk elbil.", "No car matches. Try e.g. \"ioniq\", or pick a typical electric car."],
  noCh: ["Ingen lader passer. Vælg en almindelig lader.", "No charger matches. Pick an ordinary charger."],
  results: ["{n} resultater", "{n} results"],
  share: ["Bilerne deler laderen. EV Planner skiftes til at lade dem.", "The cars share the charger. EV Planner takes turns charging them."],
  shareSome: ["To biler deler en lader. EV Planner skiftes til at lade dem.", "Two cars share a charger. EV Planner takes turns charging them."],
  car: ["Bil", "Car"],
  charger: ["Lader", "Charger"],
  house: ["Huset", "The house"],
  fuseShort: ["Hovedsikring", "Main fuse"],
  meter: ["Måler", "Meter"],
  // the result
  resultH: ["Jeres uge med EV Planner", "Your week with EV Planner"],
  howH: ["Sådan har vi regnet", "How we worked it out"],
  without: ["Uden Insight", "Without Insight"],
  with: ["Med Insight", "With Insight"],
  withoutSub: ["Lader hver nat, så bilen er klar næste morgen.", "Charges every night, so the car is ready next morning."],
  withSub: ["Kender jeres uge og lader de billigste nætter.", "Knows your week and charges on the cheapest nights."],
  perWeek: ["for en uges strøm til bilerne", "for a week's power for the cars"],
  perKwh: ["{kwh} kWh · {p} kr pr. kWh", "{kwh} kWh · {p} kr per kWh"],
  okTrips: ["Strøm nok til alle ugens ture", "Enough charge for every trip this week"],
  shortTrips: ["{cars} manglede strøm til en tur", "{cars} ran short on a trip"],
  shortOne: ["{car}: ca. {kwh} kWh for lidt", "{car}: about {kwh} kWh short"],
  save: ["Med Insight koster strømmen {pct} % mindre", "With Insight, power costs {pct} % less"],
  saveSub: ["Det er ca. {kr} mindre på en uge for den samme strøm. Ca. {year} om året, hvis alle uger var som denne.", "That is about {kr} less in a week for the same power. About {year} a year, if every week were like this one."],
  saveNone: ["Her giver Insight næsten det samme", "Here Insight gives almost the same"],
  saveNoneSub: ["Bilerne lader allerede i de billigste timer hver nat, så der er ikke noget at hente.", "The cars already charge in the cheapest hours every night, so there is nothing to gain."],
  more: ["Her koster Insight {pct} % mere", "Here Insight costs {pct} % more"],
  moreSub: ["Det er ca. {kr} mere på en uge for den samme strøm.", "That is about {kr} more in a week for the same power."],
  moreFewer: ["Insight samler opladningen på færre nætter, men med jeres hovedsikring er der ikke plads til at lade så meget i nattens billigste timer.", "Insight gathers the charging on fewer nights, but your main fuse leaves no room to charge that much in the night's cheapest hours."],
  moreSome: ["Sådan bliver det i nogle hjem, mest i hjem med to biler på hver sin lader.", "This happens in some homes, mostly in homes with two cars on a charger each."],
  moreAdvice: ["I et hjem som jeres er det billigst at lade Insight være slået fra. Det er jeres eget valg i appen.", "In a home like yours it is cheapest to leave Insight off. It is your own choice in the app."],
  billLower: ["Regningen er {kr} lavere. En del af det er, at {bat} ender ugen med ca. {kwh} kWh mindre.", "The bill is {kr} lower. Part of that is about {kwh} kWh less left in {bat} at the end of the week."],
  billHigher: ["Regningen er {kr} højere, men {bat} ender også ugen med ca. {kwh} kWh mere.", "The bill is {kr} higher, but there is also about {kwh} kWh more left in {bat} at the end of the week."],
  billMoreLess: ["Regningen er {kr} lavere, men kun fordi {bat} ender ugen med ca. {kwh} kWh mindre. Pr. kWh er strømmen dyrere.", "The bill is {kr} lower, but only because about {kwh} kWh less is left in {bat} at the end of the week. Per kWh the power is dearer."],
  bat1: ["batteriet", "the battery"],
  batN: ["batterierne", "the batteries"],
  shortWarn: ["Bemærk: med Insight manglede {cars} strøm til en af ugens ture i denne beregning.", "Note: with Insight, {cars} ran short on one of the week's trips in this calculation."],
  shortWarnBoth: ["Bemærk: i denne beregning manglede {cars} strøm til en tur, både uden og med Insight. Bilerne kører mere, end de kan nå at lade.", "Note: in this calculation {cars} ran short on a trip both without and with Insight. The cars drive more than they can charge."],
  bothReady: ["Begge planer har strøm nok til alle ugens ture.", "Both plans have enough charge for every trip this week."],
  howSave: ["Sådan er det regnet", "How it is worked out"],
  howSaveText: ["Vi sammenligner prisen pr. kWh, så det er den samme mængde strøm, der bliver regnet på, begge veje. Insight lader nemlig kun det, ugen kræver, plus lidt ekstra, så batterierne kan ende ugen med lidt mere eller mindre end uden.", "We compare the price per kWh, so the same amount of power is counted both ways. Insight charges only what the week takes, plus a little extra, so the batteries can end the week with a little more or less than without."],
  weekH: ["Hvornår bilerne lader", "When the cars charge"],
  weekSub: ["Hver søjle er en nat. Jo højere, jo mere strøm.", "Each column is a night. The taller, the more power."],
  noCharge: ["lader ikke", "no charging"],
  nightOf: ["{d} nat", "{d} night"],
  tonightH: ["I nat", "Tonight"],
  tonightSub: ["Den samme aften, uden og med Insight.", "The same evening, without and with Insight."],
  tnAt: ["kl. {s}–{e}", "{s}–{e}"],
  tnKwh: ["{kwh} kWh · {kr}", "{kwh} kWh · {kr}"],
  tnReady: ["{soc} % kl. {dep}", "{soc} % by {dep}"],
  tnEnough: ["{soc} % kl. {dep}, nok til i morgen", "{soc} % by {dep}, enough for tomorrow"],
  tnShort: ["Kun {soc} % kl. {dep}: for lidt til i morgen", "Only {soc} % by {dep}: too little for tomorrow"],
  tnNone: ["Lader ikke i nat", "No charging tonight"],
  tnNoneOk: ["Strøm nok til i morgen", "Enough for tomorrow"],
  tnLater: ["Strøm nok til i morgen. Lader {day} nat, hvor det er billigere.", "Enough for tomorrow. Charges on {day} night, when it is cheaper."],
  chartPlan: ["Vis natten", "Show the night"],
  chartLabel: ["Nattens plan fra kl. 16 til 10: strømprisen som farve, og hvor meget strøm huset og bilerne bruger under hovedsikringen.", "Tonight's plan from 16:00 to 10:00: the price as colour, and how much power the house and the cars use under the main fuse."],
  cheap: ["billig strøm", "cheap power"],
  dear: ["dyr strøm", "expensive power"],
  ready: ["klar", "ready"],
  tonightOk: ["{car} lader kl. {s}–{e} og er klar kl. {dep} med {soc} %.", "{car} charges {s}–{e} and is ready at {dep} with {soc} %."],
  tonightShort: ["{car} lader kl. {s}–{e} og når {soc} % til kl. {dep}.", "{car} charges {s}–{e} and reaches {soc} % by {dep}."],
  tonightNone: ["{car} har strøm nok og skal ikke lade i nat.", "{car} has enough and does not need to charge tonight."],
  tonightLess: ["Med Insight lader {car} kun {kwh} kWh i nat og tager resten {day} nat, hvor strømmen er billigere.", "With Insight, {car} only charges {kwh} kWh tonight and takes the rest on {day} night, when power is cheaper."],
  tonightLessNone: ["Med Insight venter {car} til {day} nat, hvor strømmen er billigere. Der er strøm nok til i morgen.", "With Insight, {car} waits until {day} night, when power is cheaper. There is enough for tomorrow."],
  tonightMore: ["Med Insight lader {car} {kwh} kWh i nat, fordi strømmen er billigere nu end senere på ugen.", "With Insight, {car} charges {kwh} kWh tonight, because power is cheaper now than later in the week."],
  tonightLessNoneAll: ["Med Insight venter {cars} til {day} nat, hvor strømmen er billigere. Der er strøm nok til i morgen.", "With Insight, {cars} wait until {day} night, when power is cheaper. There is enough for tomorrow."],
  tonightMoreAll: ["Med Insight lader {cars} mere i nat, fordi strømmen er billigere nu end senere på ugen.", "With Insight, {cars} charge more tonight, because power is cheaper now than later in the week."],
  whatInsight: ["Hvad er Insight?", "What is Insight?"],
  insightHelp: ["Insight er den del af EV Planner, der lærer jeres uge at kende: hvornår bilerne kører, og hvor langt. Så lægger den én plan for hele ugen og køber strømmen de billigste nætter i stedet for hver nat, og bilerne er stadig klar, når I skal af sted. Deler bilerne en lader, vælger den, hvilken bil der skal i laderen i aften. Uden Insight lader EV Planner hver bil til næste morgen, som altid.", "Insight is the part of EV Planner that gets to know your week: when the cars drive, and how far. It then makes one plan for the whole week and buys the power on the cheapest nights instead of every night, and the cars are still ready when you leave. When the cars share a charger, it picks which car goes on the charger tonight. Without Insight, EV Planner charges each car for the next morning, as always."],
  factsH: ["Det gjorde Insight anderledes", "What Insight did differently"],
  fNights: ["Lader {n} nætter", "Charges {n} nights"],
  fNightsWas: ["i stedet for {n}", "instead of {n}"],
  fPrice: ["{p} kr pr. kWh", "{p} kr per kWh"],
  fPriceWas: ["i stedet for {p} kr", "instead of {p} kr"],
  fReserve: ["Mindst {n} % på batteriet", "At least {n} % in the battery"],
  fReserveSub: ["hver gang bilen kører hjemmefra", "every time the car leaves home"],
  fCable: ["{car} får laderen i nat", "{car} gets the charger tonight"],
  fCableSub: ["den bil, der har mest brug for den", "the car that needs it most"],
  nightsN: ["{n} nætter", "{n} nights"],
  bothCars: ["begge biler", "both cars"],
  allCars: ["alle bilerne", "all the cars"],
  fuseLine: ["Hovedsikring {a} A", "Main fuse {a} A"],
  details: ["Vis detaljer", "Show details"],
  hideDetails: ["Skjul detaljer", "Hide details"],
  dEnergy: ["Strøm til bilerne", "Power for the cars"],
  dAvg: ["Pris pr. kWh i snit", "Price per kWh on average"],
  dEnd: ["Batteri efter ugen", "Battery after the week"],
  dPeak: ["Højeste forbrug i nat", "Highest use tonight"],
  dPeakV: ["{a} A af {f} A", "{a} A of {f} A"],
  wait: ["Regner …", "Working it out …"],
  sticky: ["Se jeres uge", "See your week"],
  stickySave: ["Insight: {pct} % billigere", "Insight: {pct} % cheaper"],
  stickyMore: ["Insight: {pct} % dyrere", "Insight: {pct} % dearer"],
  dShort: ["Manglede strøm til en tur", "Ran short on a trip"],
  no: ["Nej", "No"],
  test: ["Testtal", "Test numbers"],
  // the app
  app: ["Sådan ser det ud i appen", "This is how it looks in the app"],
  appSub: ["Det er EV Planners rigtige app med jeres valg, i aften kl. 16. Tryk rundt i den.", "It is EV Planner's real app with your choices, tonight at 4 pm. Tap around in it."],
  appTitle: ["EV Planners app med jeres valg", "EV Planner's app with your choices"],
  appWait: ["Appen hentes …", "Getting the app …"],
  classic: ["Klassisk", "Classic"],
  futuristic: ["Futuristisk", "Futuristic"],
  "tab-front": ["Forside", "Home"],
  "tab-cars": ["Biler", "Cars"],
  "tab-home": ["Hjem", "Home"],
  "tab-house": ["Huset", "House"],
  mon: ["Man", "Mon"], tue: ["Tir", "Tue"], wed: ["Ons", "Wed"], thu: ["Tor", "Thu"], fri: ["Fre", "Fri"], sat: ["Lør", "Sat"], sun: ["Søn", "Sun"],
  monL: ["mandag", "Monday"], tueL: ["tirsdag", "Tuesday"], wedL: ["onsdag", "Wednesday"], thuL: ["torsdag", "Thursday"], friL: ["fredag", "Friday"], satL: ["lørdag", "Saturday"], sunL: ["søndag", "Sunday"],
  help: ["Forklaring", "Explanation"],
};

/* ------------------------------------------------------------------ small helpers */
const fold = (s) => String(s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ø/g, "o").replace(/æ/g, "ae").replace(/å/g, "a").toLowerCase();
const compact = (s) => fold(s).replace(/[^a-z0-9]/g, "");
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
let uid = 0;
const nextId = (p) => `lab-${p}-${++uid}`;

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
  return el;
}
function s(tag, attrs = {}, parent) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, v);
  if (parent) parent.append(el);
  return el;
}
/* "2026-01-12T22:15:00+01:00" -> minutes after midnight, in the result's own time. */
function wall(iso) {
  const m = /T(\d\d):(\d\d)/.exec(iso || "");
  return m ? +m[1] * 60 + +m[2] : null;
}

/* Search: every word typed must be found (accents and case do not matter; "id4" finds "ID.4"). */
export function searchItems(items, query, text) {
  const words = fold(query).split(/[\s,/]+/).filter(Boolean);
  if (!words.length) return items.slice();
  const scored = [];
  items.forEach((item, i) => {
    const hay = fold(text(item));
    const hayWords = hay.split(/[^a-z0-9.+]+/).filter(Boolean);
    const hayCompact = compact(text(item));
    let score = 0;
    for (const w of words) {
      const wc = compact(w);
      const starts = hayWords.some((x) => x.startsWith(w) || compact(x).startsWith(wc));
      const numeric = /^\d/.test(w);
      if (starts) score += 3;
      else if (!numeric && (hay.includes(w) || (wc && hayCompact.includes(wc)))) score += 1;
      else return;
    }
    scored.push([score, i, item]);
  });
  return scored.sort((a, b) => b[0] - a[0] || a[1] - b[1]).map((x) => x[2]);
}

/* ------------------------------------------------------------------ the Lab */
export function mountLab(root, engineOrPromise, options = {}) {
  const lab = new Lab(root, options);
  Promise.resolve(engineOrPromise)
    .then((engine) => lab.start(engine))
    .catch((err) => {
      console.warn("EV Planner calculator:", err);
      root.dataset.result = "none";
    });
  return lab;
}

class Lab {
  constructor(root, options = {}) {
    this.root = root;
    this.options = options;
    this.lang = options.lang === "en" || options.lang === "da" ? options.lang : this.pageLang();
    this.theme = options.theme === "dark" || options.theme === "light" ? options.theme : this.pageTheme();
    this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.engine = null;
    this.result = null;
    this.key = null;
    this.notes = [];
    this.seq = 0;
    this.stepAt = 0;
    this.appMode = "futuristic";
    this.appTab = "front";
    this.appPlan = "without"; // the app as it is without Insight, or with it
    this.chartPlan = "without"; // the night chart: the plan without Insight, or with it
    this.el = {};
    this.setup = {
      cars: [{ item: null }],
      chargers: [{ item: null }],
      fuse_a: 25,
      meter: true,
      driving: "normal",
      week: null, // {mon: km, …} when the days are adjusted
      soc: "half",
      perDay: false,
    };
    root.classList.add("lab");
    root.dataset.state = "loading";
    this.watch();
  }

  /* ---------- language, theme, motion ---------- */
  t(key, vars) {
    const v = T[key];
    let text = v ? v[this.lang === "en" ? 1 : 0] : key;
    if (vars) for (const [k, x] of Object.entries(vars)) text = text.split(`{${k}}`).join(x);
    return text;
  }
  pageLang() {
    if (document.body?.classList.contains("lang-en")) return "en";
    if (document.body?.classList.contains("lang-da")) return "da";
    return String(document.documentElement.lang || "da").toLowerCase().startsWith("en") ? "en" : "da";
  }
  pageTheme() {
    const set = document.documentElement.dataset.theme;
    if (set === "dark" || set === "light") return set;
    return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  watch() {
    const check = () => {
      const l = this.pageLang();
      if (l !== this.lang) {
        this.lang = l;
        if (this.engine) {
          this.draw();
          this.key = null;
          this.compute();
        }
      }
    };
    document.addEventListener("evp:lang", () => queueMicrotask(check));
    const mo = new MutationObserver(check);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    if (document.body) mo.observe(document.body, { attributes: true, attributeFilter: ["class"] });
    const themed = () => {
      const t = this.pageTheme();
      if (t !== this.theme) {
        this.theme = t;
        this.sendApp();
      }
    };
    document.addEventListener("evp:theme", (e) => {
      const t = e.detail?.theme;
      if (t === "dark" || t === "light") {
        if (t !== this.theme) {
          this.theme = t;
          this.sendApp();
        }
      } else themed();
    });
    new MutationObserver(themed).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", themed);
    matchMedia("(prefers-reduced-motion: reduce)").addEventListener?.("change", (e) => {
      this.reduced = e.matches;
      this.root.classList.toggle("lab-still", e.matches);
    });
    this.root.classList.toggle("lab-still", this.reduced);
  }

  /* ---------- numbers and times ---------- */
  num(v, d = 0) {
    if (v === null || v === undefined || Number.isNaN(+v)) return "–";
    return (+v).toLocaleString(this.lang === "en" ? "en-GB" : "da-DK", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  kr(v) {
    return `${this.num(Math.round(+v || 0))}\u00a0kr`;
  }
  /* 60 -> "1", 90 -> "1.30" in Danish; "01:00", "01:30" in English */
  clock(min, short = true) {
    if (min === null || min === undefined) return "–";
    const m = ((Math.round(min) % 1440) + 1440) % 1440;
    const hh = Math.floor(m / 60);
    const mm = m % 60;
    if (this.lang === "en") return `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
    return short && !mm ? String(hh) : `${String(hh).padStart(2, "0")}.${String(mm).padStart(2, "0")}`;
  }
  weekday(date, long = false) {
    const [y, m, d] = String(date).split("-").map(Number);
    const wd = (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7;
    return this.t(DAYS[wd] + (long ? "L" : ""));
  }
  carName(i) {
    return `${this.t("car")} ${i + 1}`;
  }
  chargerName(i) {
    return `${this.t("charger")} ${i + 1}`;
  }

  /* ---------- the engine ---------- */
  start(engine) {
    this.engine = engine;
    const C = engine.choices || {};
    this.maxCars = Math.max(...(C.cars || [1, 2, 3]));
    this.maxChargers = Math.max(...(C.chargers || [1, 2]));
    this.fuses = C.fuse_a || [16, 20, 25, 35];
    if (!this.fuses.includes(this.setup.fuse_a)) this.setup.fuse_a = this.fuses.includes(25) ? 25 : this.fuses[Math.floor(this.fuses.length / 2)];
    this.drivings = C.driving || ["little", "normal", "much"];
    this.socs = C.soc || ["low", "half", "high"];
    this.root.dataset.state = "ready";
    if (engine.mock) this.root.dataset.mock = "1";
    this.draw();
    this.compute();
  }

  /* What the engine is asked: model ids plus the numbers, so the nearest answer can be found either way. */
  toSetup() {
    const S = this.setup;
    const car = (c) => {
      const it = c.item;
      return it
        ? { model: it.id, capacity_kwh: it.capacity_kwh, max_ac_kw: it.max_ac_kw, phases: it.phases }
        : { model: null, capacity_kwh: 64, max_ac_kw: 11, phases: 3 };
    };
    const ch = (c) => {
      const it = c.item;
      return it ? { model: it.id, max_kw: it.max_kw, phases: it.phases, current_control: it.current_control } : { model: null, max_kw: 11, phases: 3, current_control: true };
    };
    const out = { cars: S.cars.map(car), chargers: S.chargers.map(ch), fuse_a: S.fuse_a, meter: S.meter, driving: S.driving, soc: S.soc };
    if (S.perDay && S.week) out.week = { ...S.week };
    return out;
  }

  async compute() {
    if (!this.engine) return;
    let snapped;
    try {
      snapped = this.engine.snap(this.toSetup());
    } catch (err) {
      console.warn("EV Planner calculator:", err);
      return;
    }
    this.notes = snapped?.notes || [];
    this.drawNotes();
    if (!snapped?.key || snapped.key === this.key) return;
    this.key = snapped.key;
    const seq = (this.seq += 1);
    this.root.dataset.running = "1";
    let result = null;
    try {
      result = await this.engine.result(snapped.key, { lang: this.lang });
    } catch (err) {
      console.warn("EV Planner calculator:", err);
    }
    if (seq !== this.seq) return;
    delete this.root.dataset.running;
    if (!result || result.error) {
      // Keep what is shown; the next choice tries again.
      this.key = null;
      if (!this.result) this.root.dataset.result = "none";
      return;
    }
    this.result = result;
    this.drawResult(true);
    this.root.dataset.result = "ok";
  }

  /* ------------------------------------------------------------------ the frame */
  draw() {
    const E = this.el;
    const active = document.activeElement && this.root.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
    E.scene = h("div", { class: "lab-scene", "aria-hidden": "true" });
    E.steps = h("div", { class: "lab-steps" });
    E.nav = h("div", { class: "lab-nav" });
    E.progress = h("div", { class: "lab-progress", "aria-hidden": "true" });
    E.sticky = h("button", { type: "button", class: "lab-sticky", hidden: true });
    E.sticky.addEventListener("click", () => E.result.scrollIntoView({ behavior: this.reduced ? "auto" : "smooth", block: "start" }));
    const setup = h("form", { class: "lab-setup", "aria-label": this.lang === "en" ? "Your home" : "Jeres hjem", novalidate: true, onsubmit: (e) => e.preventDefault() },
      E.scene,
      h("p", { class: "lab-intro" }, this.t("intro")),
      E.progress,
      E.steps,
      E.nav,
      E.sticky,
    );
    E.result = h("div", { class: "lab-result", "aria-busy": "true" });
    E.app = h("section", { class: "lab-app", "aria-labelledby": "lab-app-h" });
    this.root.replaceChildren(h("div", { class: "lab-grid" }, setup, h("div", { class: "lab-main" }, E.result, E.app)));
    this.drawSteps();
    this.drawScene();
    if (this.result) this.drawResult(false);
    else this.drawResultShell();
    this.drawApp();
    this.watchSticky();
    if (active) this.root.querySelector(`[data-focus="${active}"]`)?.focus();
  }

  /* ---------- the questions ---------- */
  drawSteps() {
    const E = this.el;
    const S = this.setup;
    const steps = [];
    const many = S.cars.length > 1;

    // 1. cars
    const cars = h("div", { class: "lab-pickers" });
    S.cars.forEach((c, i) => cars.append(this.picker("car", i)));
    steps.push(this.step("cars", this.t("q1"), this.radios("cars", this.range(this.maxCars), S.cars.length, (n) => this.setCount("cars", n), (n) => String(n)), cars));

    // 2. chargers
    const chs = h("div", { class: "lab-pickers" });
    S.chargers.forEach((c, i) => chs.append(this.picker("charger", i)));
    const share = S.cars.length > S.chargers.length ? h("p", { class: "lab-hint" }, this.t(S.chargers.length === 1 ? "share" : "shareSome")) : null;
    steps.push(this.step("chargers", this.t("q2"), this.radios("chargers", this.range(this.maxChargers), S.chargers.length, (n) => this.setCount("chargers", n), (n) => String(n)), chs, share));

    // 3. the main fuse
    steps.push(this.step("fuse", this.t("q3"), this.radios("fuse", this.fuses, S.fuse_a, (v) => this.set({ fuse_a: v }), (v) => `${v}\u00a0A`), null, null, "q3help"));

    // 4. a meter
    steps.push(this.step("meter", this.t("q4"), this.radios("meter", [true, false], S.meter, (v) => this.set({ meter: v }), (v) => this.t(v ? "meterYes" : "meterNo"), { wide: true, icon: (v) => (v ? ICON.meter : ICON.nometer) }), null, null, "q4help"));

    // 5. driving
    const drive = this.radios("driving", this.drivings, S.perDay ? null : S.driving, (v) => this.set({ driving: v, perDay: false, week: null }), (v) => this.t(v), {
      sub: (v) => this.engine.values?.driving?.[v]?.about?.[this.lang] ?? this.t("kmDay", { n: DRIVE_KM[v] ?? "" }),
      icon: (v) => ICON.road[v] || "",
    });
    const perDay = h("button", { type: "button", class: "lab-link", "aria-expanded": String(S.perDay), "data-focus": "perday" }, this.t("perDay"));
    perDay.addEventListener("click", () => {
      S.perDay = !S.perDay;
      if (S.perDay && !S.week) {
        const base = { little: 1, normal: 2, much: 3 }[S.driving] ?? 2;
        S.week = Object.fromEntries(DAYS.map((d, i) => [d, DAY_LEVELS[i === 5 ? Math.min(4, base + 1) : base]]));
      }
      this.drawSteps();
      this.root.querySelector('[data-focus="perday"]')?.focus();
      this.compute();
    });
    steps.push(this.step("driving", this.t("q5"), drive, h("div", { class: "lab-perday" }, perDay, S.perDay ? this.weekBars() : null)));

    // 6. the battery tonight
    steps.push(this.step("soc", this.t(many ? "q6many" : "q6one"), this.radios("soc", this.socs, S.soc, (v) => this.set({ soc: v }), (v) => this.t({ low: "socLow", half: "socHalf", high: "socHigh" }[v] || v), { icon: (v) => ICON.battery(v), sub: (v) => (isFinite(this.engine.values?.soc?.[v]?.pct) ? `${this.lang === "en" ? "about" : "ca."} ${this.engine.values.soc[v].pct} %` : "") })));

    this.stepCount = steps.length;
    this.stepAt = clamp(this.stepAt, 0, steps.length - 1);
    steps.forEach((st, i) => {
      st.dataset.index = String(i);
      const num = st.querySelector(".lab-q-n");
      if (num) num.textContent = String(i + 1);
      if (i === this.stepAt) st.classList.add("is-on");
    });
    const focused = document.activeElement && E.steps.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
    E.steps.replaceChildren(...steps);
    this.drawNav();
    if (focused) E.steps.querySelector(`[data-focus="${focused}"]`)?.focus({ preventScroll: true });
  }

  range(n) {
    return Array.from({ length: n }, (_, i) => i + 1);
  }

  step(name, title, control, extra = null, extra2 = null, help = null) {
    const id = nextId(name);
    const legend = h("legend", { class: "lab-q", id, tabindex: "-1" }, h("span", { class: "lab-q-n", "aria-hidden": "true" }), h("span", { class: "lab-q-t" }, title));
    const fs = h("fieldset", { class: "lab-step", "data-step": name }, legend);
    if (help) {
      const qa = h("p", { class: "lab-qa", id: `${id}-qa`, hidden: true }, this.t(help));
      const q = h("button", { type: "button", class: "lab-qbtn", "aria-expanded": "false", "aria-controls": `${id}-qa`, "aria-label": `${this.t("help")}: ${title}`, "data-focus": `q-${name}` }, "?");
      q.addEventListener("click", () => {
        const open = q.getAttribute("aria-expanded") !== "true";
        q.setAttribute("aria-expanded", String(open));
        qa.hidden = !open;
      });
      legend.append(q);
      fs.append(control, qa);
    } else fs.append(control);
    if (extra) fs.append(extra);
    if (extra2) fs.append(extra2);
    return fs;
  }

  /* A group of native radio buttons, drawn as tiles. */
  radios(name, values, current, onPick, label, opts = {}) {
    const group = h("div", { class: `lab-tiles${opts.wide ? " lab-tiles-wide" : ""}`, "data-n": String(values.length) });
    const gname = nextId(name);
    for (const v of values) {
      const input = h("input", { type: "radio", name: gname, value: String(v), class: "lab-tile-in", "data-focus": `${name}-${v}` });
      input.checked = v === current;
      input.addEventListener("change", () => input.checked && onPick(v));
      const kids = [];
      if (opts.icon) kids.push(h("span", { class: "lab-tile-ic", "aria-hidden": "true", html: opts.icon(v) }));
      kids.push(h("span", { class: "lab-tile-t" }, label(v)));
      if (opts.sub) kids.push(h("span", { class: "lab-tile-s" }, opts.sub(v)));
      group.append(h("label", { class: "lab-tile" }, input, ...kids));
    }
    return group;
  }

  set(patch) {
    Object.assign(this.setup, patch);
    this.drawSteps();
    this.drawScene();
    this.compute();
  }

  setCount(kind, n) {
    const list = this.setup[kind];
    while (list.length < n) list.push({ item: null });
    list.length = n;
    this.drawSteps();
    this.drawScene();
    this.compute();
  }

  /* ---------- the search field (a combobox) ---------- */
  picker(kind, i) {
    const S = this.setup;
    const slot = (kind === "car" ? S.cars : S.chargers)[i];
    const isCar = kind === "car";
    const items = isCar ? this.engine.cars || [] : this.engine.chargers || [];
    const generic = { generic: true };
    const titleOf = (it) => (it.generic ? this.t(isCar ? "genericCar" : "genericCh") : isCar ? [it.brand, it.model].filter(Boolean).join(" ") || it.name : it.name);
    const variantOf = (it) => (isCar && !it.generic ? it.variant || (it.brand || it.model ? "" : "") : "");
    const subOf = (it) => {
      if (it.generic) return this.t(isCar ? "genericCarSub" : "genericChSub");
      if (isCar) return [`${this.num(it.capacity_kwh, it.capacity_kwh % 1 ? 1 : 0)} kWh`, `${this.num(it.max_ac_kw, it.max_ac_kw % 1 ? 1 : 0)} kW`, it.years || null].filter(Boolean).join(" · ");
      return `${this.lang === "en" ? "up to" : "op til"} ${this.num(it.max_kw, it.max_kw % 1 ? 1 : 0)} kW`;
    };
    const textOf = (it) => (isCar ? `${it.brand || ""} ${it.model || ""} ${it.variant || ""} ${it.name || ""} ${it.capacity_kwh} kWh` : `${it.brand || ""} ${it.name || ""} ${it.max_kw} kW`);
    const shown = (it) => (it ? (isCar ? [titleOf(it), it.variant].filter(Boolean).join(" ") : it.name) : this.t(isCar ? "genericCar" : "genericCh"));
    const name = isCar ? this.carName(i) : this.chargerName(i);
    const listId = nextId(`${kind}-list`);
    const inputId = nextId(`${kind}-in`);
    const input = h("input", {
      id: inputId, type: "text", class: "lab-combo-in", role: "combobox", "aria-autocomplete": "list", "aria-expanded": "false",
      "aria-controls": listId, autocomplete: "off", spellcheck: "false", placeholder: this.t(isCar ? "carSearch" : "chSearch"), "data-focus": `${kind}-${i}`,
      enterkeyhint: "done",
    });
    input.value = shown(slot.item);
    const list = h("ul", { class: "lab-combo-list", id: listId, role: "listbox", "aria-label": name, hidden: true });
    const status = h("span", { class: "lab-sr", role: "status" });
    const sub = h("span", { class: "lab-combo-sub" }, subOf(slot.item || generic));
    const dot = isCar ? h("span", { class: "lab-dot", style: `--c:${CAR_VARS[i]}`, "aria-hidden": "true" }) : h("span", { class: "lab-dot lab-dot-ch", "aria-hidden": "true", html: ICON.plug });
    const clear = h("button", { type: "button", class: "lab-combo-btn", tabindex: "-1", "aria-hidden": "true", html: ICON.chevron });
    let matches = [];
    let active = -1;
    let open = false;

    const render = () => {
      const q = input.value === shown(slot.item) ? "" : input.value;
      const found = searchItems(items, q, textOf);
      matches = q ? found : [generic, ...found];
      if (q && !found.length) matches = [generic];
      list.replaceChildren();
      if (q && !found.length) list.append(h("li", { class: "lab-combo-none", role: "presentation" }, this.t(isCar ? "noCar" : "noCh")));
      matches.forEach((it, k) => {
        const chosen = it.generic ? !slot.item : slot.item?.id === it.id;
        const li = h("li", { id: `${listId}-${k}`, role: "option", class: "lab-opt", "aria-selected": String(k === active), "data-chosen": chosen ? "1" : null },
          h("span", { class: "lab-opt-t" }, titleOf(it), variantOf(it) ? h("b", {}, ` ${variantOf(it)}`) : null),
          h("span", { class: "lab-opt-s" }, subOf(it)));
        li.addEventListener("pointerdown", (e) => e.preventDefault());
        li.addEventListener("click", () => pick(it));
        list.append(li);
      });
      status.textContent = this.t("results", { n: found.length });
      setActive(active);
    };
    const setActive = (k) => {
      active = matches.length ? clamp(k, 0, matches.length - 1) : -1;
      list.querySelectorAll(".lab-opt").forEach((li, j) => li.setAttribute("aria-selected", String(j === active)));
      const li = list.querySelector(`#${CSS.escape(listId)}-${active}`);
      if (li) {
        input.setAttribute("aria-activedescendant", li.id);
        li.scrollIntoView?.({ block: "nearest" });
      } else input.removeAttribute("aria-activedescendant");
    };
    const show = (on) => {
      open = on;
      list.hidden = !on;
      input.setAttribute("aria-expanded", String(on));
      wrap.classList.toggle("is-open", on);
      if (on) {
        active = Math.max(0, matches.findIndex((it) => (it.generic ? !slot.item : slot.item?.id === it.id)));
        render();
      } else input.removeAttribute("aria-activedescendant");
    };
    const pick = (it) => {
      slot.item = it.generic ? null : it;
      input.value = shown(slot.item);
      sub.textContent = subOf(slot.item || generic);
      show(false);
      this.drawScene();
      this.compute();
    };
    input.addEventListener("focus", () => {
      input.select();
      show(true);
    });
    input.addEventListener("click", () => !open && show(true));
    input.addEventListener("input", () => {
      active = 0;
      if (!open) show(true);
      render();
    });
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (!open) show(true);
        else setActive(active + 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActive(active - 1);
      } else if (e.key === "Home" && open && e.ctrlKey) setActive(0);
      else if (e.key === "Enter") {
        e.preventDefault();
        if (open && matches[active]) pick(matches[active]);
      } else if (e.key === "Escape") {
        if (open) {
          e.preventDefault();
          input.value = shown(slot.item);
          show(false);
        }
      } else if (e.key === "Tab" && open) {
        input.value = shown(slot.item);
        show(false);
      }
    });
    input.addEventListener("blur", () => {
      input.value = shown(slot.item);
      show(false);
    });
    clear.addEventListener("pointerdown", (e) => e.preventDefault());
    clear.addEventListener("click", () => {
      if (open) {
        input.value = shown(slot.item);
        show(false);
      } else input.focus();
    });
    const wrap = h("div", { class: "lab-combo" },
      h("label", { class: "lab-combo-l", for: inputId }, dot, h("span", {}, name), h("span", { class: "lab-combo-ask" }, ` · ${this.t(isCar ? "q1car" : "q2ch")}`)),
      h("div", { class: "lab-combo-box" }, input, clear),
      sub, list, status);
    return wrap;
  }

  /* ---------- per-day driving: seven small bars ---------- */
  weekBars() {
    const S = this.setup;
    const box = h("div", { class: "lab-days", role: "group", "aria-label": this.t("perDay") });
    DAYS.forEach((d, i) => {
      const level = () => Math.max(0, DAY_LEVELS.indexOf(nearestLevel(S.week[d])));
      const name = this.t(`${d}L`);
      const bar = h("button", { type: "button", class: "lab-day", role: "slider", "aria-valuemin": "0", "aria-valuemax": "4", "data-focus": `day-${d}` });
      const paint = () => {
        const l = level();
        bar.setAttribute("aria-valuenow", String(l));
        bar.setAttribute("aria-valuetext", `${name}: ${this.t(`lvl${l}`)}`);
        bar.setAttribute("aria-label", name);
        bar.style.setProperty("--l", String(l / 4));
        bar.querySelector(".lab-day-v").textContent = this.t(`lvl${l}`);
      };
      bar.append(h("span", { class: "lab-day-col", "aria-hidden": "true" }, h("i")), h("span", { class: "lab-day-d", "aria-hidden": "true" }, this.t(d)), h("span", { class: "lab-day-v", "aria-hidden": "true" }));
      const setLevel = (l) => {
        S.week[d] = DAY_LEVELS[clamp(l, 0, 4)];
        paint();
        clearTimeout(this.dayTimer);
        this.dayTimer = setTimeout(() => this.compute(), 120);
      };
      bar.addEventListener("click", () => setLevel((level() + 1) % 5));
      bar.addEventListener("keydown", (e) => {
        const map = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 };
        if (e.key in map) {
          e.preventDefault();
          setLevel(level() + map[e.key]);
        } else if (e.key === "Home" || e.key === "End") {
          e.preventDefault();
          setLevel(e.key === "Home" ? 0 : 4);
        }
      });
      box.append(bar);
      paint();
      void i;
    });
    return h("div", {}, h("p", { class: "lab-hint" }, this.t("perDayHelp")), box);
  }

  /* ---------- the phone's one-question-at-a-time ---------- */
  drawNav() {
    const E = this.el;
    const n = this.stepCount;
    const at = this.stepAt;
    E.progress.replaceChildren(...Array.from({ length: n }, (_, i) => h("i", { class: i <= at ? "on" : "" })));
    const back = h("button", { type: "button", class: "lab-btn lab-btn-ghost", "data-focus": "back", disabled: at === 0 }, this.t("back"));
    const count = h("span", { class: "lab-nav-n" }, `${this.t("step")} ${at + 1} ${this.t("of")} ${n}`);
    const last = at === n - 1;
    const next = h("button", { type: "button", class: "lab-btn", "data-focus": "next" }, this.t(last ? "seeResult" : "next"));
    back.addEventListener("click", () => this.go(at - 1));
    next.addEventListener("click", () => {
      if (last) {
        this.el.result.scrollIntoView({ behavior: this.reduced ? "auto" : "smooth", block: "start" });
        this.el.result.querySelector(".lab-r-h")?.focus({ preventScroll: true });
      } else this.go(at + 1);
    });
    E.nav.replaceChildren(back, count, next);
  }

  go(i) {
    const from = this.stepAt;
    this.stepAt = clamp(i, 0, this.stepCount - 1);
    if (from === this.stepAt) return;
    const steps = [...this.el.steps.children];
    steps.forEach((st, k) => {
      st.classList.toggle("is-on", k === this.stepAt);
      st.dataset.dir = k === this.stepAt ? (this.stepAt > from ? "fwd" : "back") : "";
    });
    this.drawNav();
    steps[this.stepAt]?.querySelector(".lab-q")?.focus({ preventScroll: true });
    const top = this.el.steps.getBoundingClientRect().top;
    if (top < 0) this.el.steps.scrollIntoView({ block: "start", behavior: this.reduced ? "auto" : "smooth" });
  }

  /* On a phone the questions come before the answer: a small button at the bottom shows the answer and leads to it. */
  watchSticky() {
    this.stickyIO?.disconnect();
    if (!("IntersectionObserver" in window)) return;
    let resultSeen = false;
    let setupSeen = false;
    const update = () => {
      const on = setupSeen && !resultSeen && !!this.result;
      this.el.sticky.hidden = !on;
    };
    this.stickyIO = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.target === this.el.result) resultSeen = e.isIntersecting;
        else setupSeen = e.isIntersecting;
      }
      update();
    }, { threshold: 0 });
    this.stickyIO.observe(this.el.result);
    this.stickyIO.observe(this.el.steps);
    this.stickyUpdate = update;
  }

  drawSticky() {
    if (!this.result?.week) return;
    const F = this.saving();
    this.el.sticky.replaceChildren(
      h("span", {}, this.t("sticky")),
      F.state === "save" ? h("b", {}, this.t("stickySave", { pct: this.num(F.pct) })) : F.state === "more" ? h("b", { class: "is-more" }, this.t("stickyMore", { pct: this.num(-F.pct) })) : null,
      h("span", { class: "lab-sticky-ar", "aria-hidden": "true", html: ICON.down }),
    );
    this.stickyUpdate?.();
  }

  /* ------------------------------------------------------------------ the driveway */
  drawScene() {
    const S = this.setup;
    const nCars = S.cars.length;
    const nCh = S.chargers.length;
    let svg = this.el.scene.querySelector("svg");
    if (!svg) {
      svg = s("svg", { viewBox: "0 0 544 172", class: "lab-drive", role: "presentation" });
      s("rect", { x: 0, y: 150, width: 544, height: 22, class: "sc-ground" }, svg);
      s("path", { d: "M0 150 H544", class: "sc-groundline" }, svg);
      // the house
      const house = s("g", { class: "sc-house" }, svg);
      s("path", { d: "M14 150 V82 L72 40 L130 82 V150 Z", class: "sc-wall" }, house);
      s("path", { d: "M6 86 L72 36 L138 86", class: "sc-roof" }, house);
      s("rect", { x: 30, y: 98, width: 26, height: 22, rx: 3, class: "sc-win" }, house);
      s("rect", { x: 86, y: 112, width: 24, height: 38, rx: 3, class: "sc-door" }, house);
      const fuse = s("g", { class: "sc-fuse", transform: "translate(30 126)" }, house);
      s("rect", { x: 0, y: 0, width: 40, height: 18, rx: 4 }, fuse);
      this.el.fuseText = s("text", { x: 20, y: 13, "text-anchor": "middle" }, fuse);
      const meter = s("g", { class: "sc-meter", transform: "translate(60 60)" }, house);
      s("circle", { cx: 12, cy: 12, r: 11 }, meter);
      s("path", { d: "M12 12 L18 6", class: "sc-needle" }, meter);
      s("circle", { cx: 12, cy: 12, r: 2, class: "sc-pin" }, meter);
      this.el.meter = meter;
      this.el.chargers = [];
      this.el.cars = [];
      this.el.cables = [];
      for (let i = 0; i < 3; i++) {
        const cable = s("path", { class: "sc-cable", d: this.cablePath(i) }, svg);
        this.el.cables.push(cable);
      }
      for (let i = 0; i < 2; i++) {
        const g = s("g", { class: "sc-charger", transform: `translate(${150 + i * 124} 84)` }, svg);
        s("rect", { x: 0, y: 0, width: 16, height: 66, rx: 4, class: "sc-post" }, g);
        s("rect", { x: 3, y: 8, width: 10, height: 13, rx: 2, class: "sc-screen" }, g);
        s("circle", { cx: 8, cy: 30, r: 2.5, class: "sc-led" }, g);
        this.el.chargers.push(g);
      }
      for (let i = 0; i < 3; i++) {
        const g = s("g", { class: "sc-car", style: `--c:${CAR_VARS[i]}`, transform: `translate(${this.carX(i)} 0)` }, svg);
        const body = s("g", { class: "sc-car-in" }, g);
        s("path", { class: "sc-body", d: "M4 136 C4 128 9 125 17 124 L31 111 C35 107.5 40 106 46 106 L74 106 C80 106 84 108 88 112 L97 123 C103 124 108 127 108 133 L108 139 C108 141 106 142 104 142 L8 142 C6 142 4 140 4 138 Z" }, body);
        s("path", { class: "sc-glass", d: "M36 112 C38 110.5 41 110 45 110 L57 110 L57 123 L24 123 Z M61 110 L73 110 C77 110 80 111.5 82 114 L89 123 L61 123 Z" }, body);
        for (const cx of [26, 86]) {
          s("circle", { cx, cy: 142, r: 9.5, class: "sc-tyre" }, body);
          s("circle", { cx, cy: 142, r: 4, class: "sc-hub" }, body);
        }
        const bat = s("g", { class: "sc-bat", transform: "translate(34 88)" }, body);
        s("rect", { x: 0, y: 0, width: 40, height: 12, rx: 3.5, class: "sc-bat-box" }, bat);
        s("rect", { x: 40.5, y: 3.5, width: 2.5, height: 5, rx: 1, class: "sc-bat-tip" }, bat);
        const fill = s("rect", { x: 2, y: 2, width: 36, height: 8, rx: 2, class: "sc-bat-fill" }, bat);
        const label = s("text", { x: 56, y: 166, "text-anchor": "middle", class: "sc-name" }, g);
        this.el.cars.push({ g, fill, label });
      }
      this.el.scene.replaceChildren(svg);
    }
    this.el.fuseText.textContent = `${S.fuse_a} A`;
    this.el.meter.classList.toggle("is-on", !!S.meter);
    this.el.chargers.forEach((g, i) => g.classList.toggle("is-on", i < nCh));
    const socW = { low: 0.2, half: 0.5, high: 0.85 }[S.soc] ?? 0.5;
    this.el.cars.forEach((c, i) => {
      const on = i < nCars;
      c.g.classList.toggle("is-on", on);
      c.fill.setAttribute("width", String(Math.max(3, 36 * socW)));
      c.fill.classList.toggle("is-low", S.soc === "low");
      c.label.textContent = this.carName(i);
    });
    // plugged: each car on its own charger; a third car (or a second on one charger) waits its turn
    this.el.cables.forEach((p, i) => {
      p.classList.toggle("is-on", i < nCars && i < nCh);
    });
  }
  carX(i) {
    return 172 + i * 124;
  }
  cablePath(i) {
    const x0 = 150 + i * 124 + 8;
    const x1 = this.carX(i) + 14;
    return `M${x0} 116 C${x0} 140 ${x1 - 4} 142 ${x1} 128`;
  }

  /* ------------------------------------------------------------------ the result */
  drawResultShell() {
    const E = this.el;
    E.result.replaceChildren(h("div", { class: "lab-r-wait" }, h("i", { "aria-hidden": "true" }), h("span", {}, this.t("wait"))));
  }

  drawNotes() {
    const box = this.el.notes;
    if (!box) return;
    // how the answers are made (planned ahead and rounded to the nearest), then what was rounded here, then the result's own
    const about = this.engine?.about?.da ? [this.engine.about] : [];
    const notes = [...about, ...(this.notes || []), ...(this.result?.notes || [])];
    const seen = new Set();
    box.replaceChildren(...notes.filter((n) => {
      const k = n.da + n.en;
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    }).map((n) => h("li", {}, this.lang === "en" ? n.en : n.da)));
  }

  /* What Insight saves, honestly: the price per kWh compared, so the same power is counted both ways (Insight may end
     the week with less, or more, in the batteries). A plan that costs more says so, and why when the result shows it. */
  saving() {
    const R = this.result;
    const W = R.week || {};
    const wo = W.without || {};
    const wi = W.with || {};
    const S = R.saving || {};
    const has = (v) => typeof v === "number" && Number.isFinite(v);
    const perKwh = has(S.per_kwh) ? S.per_kwh : has(wo.avg_price) && has(wi.avg_price) ? wo.avg_price - wi.avg_price : null;
    const bill = (wo.cost ?? 0) - (wi.cost ?? 0);
    const kr = perKwh !== null && has(wi.kwh) ? perKwh * wi.kwh : bill;
    const pct = perKwh !== null && wo.avg_price > 0 ? Math.round((perKwh / wo.avg_price) * 100) : wo.cost > 0 ? Math.round((bill / wo.cost) * 100) : 0;
    const state = kr >= 1 && pct >= 1 ? "save" : kr <= -1 && pct <= -1 ? "more" : "same";
    const ids = this.carIds();
    const shortOf = (P) => ids.filter((id) => (P.short_kwh?.[id] || 0) >= 0.5);
    return { kr, pct, perKwh, bill, endKwh: has(S.end_kwh) ? S.end_kwh : 0, state, shortWithout: shortOf(wo), shortWith: shortOf(wi) };
  }

  names(ids) {
    const all = this.carIds();
    const list = ids.map((id) => this.carName(all.indexOf(id)));
    if (list.length < 2) return list[0] || "";
    return `${list.slice(0, -1).join(", ")} ${this.lang === "en" ? "and" : "og"} ${list[list.length - 1]}`;
  }

  drawResult(animate) {
    const E = this.el;
    const R = this.result;
    const W = R.week || {};
    const wo = W.without || {};
    const wi = W.with || {};
    const ids = this.carIds();
    const prev = this.shownCost;
    const F = this.saving();
    E.result.removeAttribute("aria-busy");
    E.result.dataset.saving = F.state;

    // header with "how we worked it out"
    const qaId = nextId("how");
    const q = h("button", { type: "button", class: "lab-qbtn", "aria-expanded": "false", "aria-controls": qaId, "aria-label": this.t("howH"), "data-focus": "how" }, "?");
    E.notes = h("ul", { class: "lab-notes" });
    const qa = h("div", { class: "lab-qa", id: qaId, hidden: true }, h("b", {}, this.t("howH")), E.notes);
    q.addEventListener("click", () => {
      const open = q.getAttribute("aria-expanded") !== "true";
      q.setAttribute("aria-expanded", String(open));
      qa.hidden = !open;
    });
    const head = h("div", { class: "lab-r-head" }, h("h3", { class: "lab-r-h", tabindex: "-1" }, this.t("resultH")), R.mock ? h("span", { class: "lab-badge" }, this.t("test")) : null, q);

    // the two plans: the week's bill, the power and its price, and whether every trip had enough
    const plan = (kind, P) => {
      const short = kind === "with" ? F.shortWith : F.shortWithout;
      const big = h("span", { class: "lab-big", "data-plan": kind }, this.kr(P.cost));
      const trips = short.length
        ? h("span", { class: "lab-trips is-short", title: short.map((id) => this.t("shortOne", { car: this.carName(ids.indexOf(id)), kwh: this.num(P.short_kwh[id]) })).join(" · ") }, h("span", { "aria-hidden": "true", html: ICON.warn }), this.t("shortTrips", { cars: this.names(short) }))
        : h("span", { class: "lab-trips" }, h("span", { "aria-hidden": "true", html: ICON.check }), this.t("okTrips"));
      return h("article", { class: `lab-plan lab-plan-${kind}` },
        h("h4", { class: "lab-plan-h" }, kind === "with" ? h("span", { class: "lab-spark", "aria-hidden": "true", html: ICON.spark }) : null, this.t(kind)),
        h("p", { class: "lab-plan-sub" }, this.t(`${kind}Sub`)),
        big,
        h("span", { class: "lab-plan-per" }, this.t("perWeek")),
        P.avg_price !== undefined ? h("span", { class: "lab-plan-avg" }, this.t("perKwh", { kwh: this.num(P.kwh), p: this.num(P.avg_price, 2) })) : null,
        trips);
    };
    const duo = h("div", { class: "lab-duo" }, plan("without", wo), plan("with", wi));

    // the saving, or what Insight costs here, in plain words
    const insightQ = this.qButton("whatInsight", "insightHelp", "insight");
    const howQ = this.qButton("howSave", "howSaveText", "how-save", true);
    const lines = [];
    let headline;
    if (F.state === "save") {
      headline = this.t("save", { pct: this.num(F.pct) });
      lines.push(this.t("saveSub", { kr: this.kr(F.kr), year: this.kr(Math.round((F.kr * 52) / 50) * 50) }));
    } else if (F.state === "more") {
      headline = this.t("more", { pct: this.num(-F.pct) });
      lines.push(this.t("moreSub", { kr: this.kr(-F.kr) }));
      lines.push(this.nights(wi, ids) < this.nights(wo, ids) ? this.t("moreFewer") : this.t("moreSome"));
    } else {
      headline = this.t("saveNone");
      lines.push(this.t("saveNoneSub"));
    }
    // the bill and the batteries at the end of the week, when they tell a different story than the price
    if (Math.abs(F.bill - F.kr) >= 1 && Math.abs(F.endKwh) >= 1) {
      const kwh = this.num(Math.abs(F.endKwh));
      const bat = this.t(ids.length > 1 ? "batN" : "bat1");
      if (F.bill > 0 && F.endKwh < 0) lines.push(this.t(F.state === "more" ? "billMoreLess" : "billLower", { kr: this.kr(F.bill), kwh, bat }));
      else if (F.bill < 0 && F.endKwh > 0) lines.push(this.t("billHigher", { kr: this.kr(-F.bill), kwh, bat }));
    }
    if (F.state === "more") lines.push(this.t("moreAdvice"));
    const newShort = F.shortWith.filter((id) => !F.shortWithout.includes(id));
    let warn = null;
    if (newShort.length) warn = this.t("shortWarn", { cars: this.names(newShort) });
    else if (F.shortWith.length) warn = this.t("shortWarnBoth", { cars: this.names(F.shortWith) });
    const icon = { save: ICON.coin, more: ICON.warn, same: ICON.equal }[F.state];
    const saving = h("section", { class: `lab-save is-${F.state}`, "aria-label": this.t("whatInsight") },
      h("div", { class: "lab-save-top" },
        h("span", { class: "lab-save-ic", "aria-hidden": "true", html: icon }),
        h("div", { class: "lab-save-txt", role: "status" },
          h("p", { class: "lab-save-h" }, headline),
          ...lines.map((line) => h("p", { class: "lab-save-s" }, line)),
          !warn && !F.shortWithout.length ? h("p", { class: "lab-save-s lab-save-ok" }, this.t("bothReady")) : null,
          howQ.button),
        insightQ.button),
      warn ? h("p", { class: "lab-save-warn" }, h("span", { "aria-hidden": "true", html: ICON.warn }), warn) : null,
      howQ.box,
      insightQ.box,
      this.insightFacts(ids, F));

    // the week
    const week = this.weekStrip(ids);

    // tonight, without and with Insight
    const tonight = h("section", { class: "lab-tonight", "aria-labelledby": "lab-tonight-h" },
      h("div", { class: "lab-sec-top" }, h("h4", { class: "lab-sec-h", id: "lab-tonight-h" }, this.t("tonightH")), h("p", { class: "lab-sec-sub" }, this.t("tonightSub"))),
      this.tonightCompare(ids),
      h("div", { class: "lab-chart-top" }, this.chartSeg()),
      this.nightChart(ids, animate));

    // details
    const det = this.details(ids);

    E.result.replaceChildren(head, qa, duo, saving, week, tonight, det);
    this.el.tonight = tonight;
    if (!this.resultRO) {
      let last = 0;
      this.resultRO = new ResizeObserver(() => {
        const w = this.el.result.clientWidth;
        if (!this.result || !this.el.tonight || Math.abs(w - last) < 16) return;
        last = w;
        if (this.chartW && Math.abs(clamp(w - 34, 280, 900) - this.chartW) < 16) return;
        const old = this.el.tonight.querySelector(".lab-chart");
        old?.replaceWith(this.nightChart(this.carIds(), false));
      });
      this.resultRO.observe(E.result);
    }
    this.drawNotes();
    this.drawSticky();
    if (animate && !this.reduced && prev) this.tween(prev);
    this.shownCost = { without: wo.cost ?? 0, with: wi.cost ?? 0 };
    this.drawAppCtl();
    this.sendApp();
  }

  /* Which plan the night chart shows. */
  chartSeg() {
    const g = this.seg(this.t("chartPlan"), [["without", "without"], ["with", "with"]], this.chartPlan, (v) => {
      if (v === this.chartPlan) return;
      this.chartPlan = v;
      const fresh = this.chartSeg();
      g.replaceWith(fresh);
      fresh.querySelector(`[data-plan="${v}"]`)?.focus();
      this.el.tonight?.querySelector(".lab-chart")?.replaceWith(this.nightChart(this.carIds(), false));
    }, "plan");
    g.classList.add("lab-chart-seg");
    return g;
  }

  /* A row of buttons that work as radio buttons (arrow keys move and pick). */
  seg(label, list, current, onPick, keyOf) {
    const g = h("div", { class: "lab-seg", role: "radiogroup", "aria-label": label });
    for (const [v, key] of list) {
      const on = current === v;
      const b = h("button", { type: "button", role: "radio", "aria-checked": String(on), tabindex: on ? "0" : "-1", [`data-${keyOf}`]: v, "data-focus": `${keyOf}-${v}` }, this.t(key));
      b.addEventListener("click", () => onPick(v));
      g.append(b);
    }
    g.addEventListener("keydown", (e) => {
      const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!d) return;
      e.preventDefault();
      const bs = [...g.querySelectorAll("button")];
      const i = (bs.indexOf(document.activeElement) + d + bs.length) % bs.length;
      bs[i].focus();
      bs[i].click();
    });
    return g;
  }

  /* A "?" and the explanation it opens. */
  qButton(labelKey, textKey, focus, link = false) {
    const id = nextId("qa");
    const button = link
      ? h("button", { type: "button", class: "lab-link lab-qlink", "aria-expanded": "false", "aria-controls": id, "data-focus": focus }, this.t(labelKey))
      : h("button", { type: "button", class: "lab-qbtn", "aria-expanded": "false", "aria-controls": id, "aria-label": this.t(labelKey), "data-focus": focus }, "?");
    const box = h("div", { class: "lab-qa", id, hidden: true }, h("b", {}, this.t(labelKey)), h("span", {}, this.t(textKey)));
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(open));
      box.hidden = !open;
    });
    return { button, box };
  }

  nights(plan, ids) {
    return (plan?.days || []).slice(0, 7).filter((d) => ids.some((id) => (d.cars?.[id]?.kwh || 0) >= 0.5)).length;
  }

  /* What Insight did differently in this result, from the Result's own numbers. */
  insightFacts(ids, F = this.saving()) {
    const W = this.result.week || {};
    const wo = W.without || {};
    const wi = W.with || {};
    const facts = [];
    const n0 = this.nights(wo, ids);
    const n1 = this.nights(wi, ids);
    if (wo.days && wi.days && n1 !== n0) facts.push([ICON.moon, this.t("fNights", { n: n1 }), this.t("fNightsWas", { n: n0 })]);
    if (wo.avg_price !== undefined && wi.avg_price !== undefined && wi.avg_price < wo.avg_price - 0.005) facts.push([ICON.tag, this.t("fPrice", { p: this.num(wi.avg_price, 2) }), this.t("fPriceWas", { p: this.num(wo.avg_price, 2) })]);
    const leaves = wi.leaves && typeof wi.leaves === "object" ? ids.flatMap((id) => (wi.leaves[id] || []).map((x) => x.soc)).filter((v) => typeof v === "number") : [];
    if (leaves.length && !F.shortWith.length) facts.push([ICON.battery("half"), this.t("fReserve", { n: this.num(Math.min(...leaves)) }), this.t("fReserveSub")]);
    if (ids.length > 1 && this.setup.chargers.length === 1 && F.state !== "more") {
      const tonight = ids.map((id, i) => [wi.days?.[0]?.cars?.[id]?.kwh || 0, i]).sort((a, b) => b[0] - a[0]);
      if (tonight[0] && tonight[0][0] >= 0.5) facts.push([ICON.plug, this.t("fCable", { car: this.carName(tonight[0][1]) }), this.t("fCableSub")]);
    }
    if (!facts.length) return null;
    return h("ul", { class: "lab-facts", "aria-label": this.t("factsH") },
      ...facts.map(([icon, big, small]) => h("li", {}, h("span", { class: "lab-fact-ic", "aria-hidden": "true", html: icon }), h("span", {}, h("b", {}, big), h("span", {}, small)))));
  }

  carIds() {
    const R = this.result;
    const have = new Set([...Object.keys(R.tonight || {}), ...Object.keys(R.week?.without?.days?.[0]?.cars || {})]);
    const ids = IDS.filter((id) => have.has(id));
    return ids.length ? ids : IDS.slice(0, this.setup.cars.length);
  }

  /* The big numbers count from what was shown to the new ones. */
  tween(prev) {
    for (const el of this.el.result.querySelectorAll(".lab-big")) {
      const kind = el.dataset.plan;
      const to = this.result.week?.[kind]?.cost ?? 0;
      const from = prev[kind] ?? to;
      if (Math.abs(from - to) < 1) continue;
      const t0 = performance.now();
      const step = (now) => {
        const k = Math.min(1, (now - t0) / 650);
        const e = 1 - Math.pow(1 - k, 3);
        el.textContent = this.kr(from + (to - from) * e);
        if (k < 1 && el.isConnected) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }

  weekStrip(ids) {
    const W = this.result.week || {};
    const plans = ["without", "with"].filter((p) => W[p]?.days?.length);
    let max = 1;
    for (const p of plans) for (const d of W[p].days) for (const id of ids) max = Math.max(max, d.cars?.[id]?.kwh || 0);
    const sec = h("section", { class: "lab-week", "aria-labelledby": "lab-week-h" },
      h("div", { class: "lab-sec-top" }, h("h4", { class: "lab-sec-h", id: "lab-week-h" }, this.t("weekH")), h("p", { class: "lab-sec-sub" }, this.t("weekSub"))));
    const legend = ids.length > 1 ? h("p", { class: "lab-legend" }, ...ids.map((id, i) => h("span", {}, h("i", { style: `--c:${CAR_VARS[i]}` }), this.carName(i)))) : null;
    for (const p of plans) {
      const days = W[p].days.slice(0, 7);
      const row = h("div", { class: `lab-wrow lab-wrow-${p}`, role: "list", "aria-label": this.t(p) });
      days.forEach((d, k) => {
        const parts = ids.map((id, i) => ({ i, kwh: d.cars?.[id]?.kwh || 0, cost: d.cars?.[id]?.cost || 0 }));
        const kr = parts.reduce((a, x) => a + x.cost, 0);
        const kwh = parts.reduce((a, x) => a + x.kwh, 0);
        const label = `${this.t("nightOf", { d: this.weekday(d.date, true) })}: ${kwh < 0.5 ? this.t("noCharge") : parts.filter((x) => x.kwh >= 0.5).map((x) => `${this.carName(x.i)} ${this.num(x.kwh)} kWh`).join(", ") + `, ${this.kr(kr)}`}`;
        const bars = h("span", { class: "lab-wbars", "aria-hidden": "true" }, ...parts.map((x) => h("i", { style: `--c:${CAR_VARS[x.i]};--v:${(x.kwh / max).toFixed(3)};--k:${k}`, class: x.kwh < 0.5 ? "is-zero" : "" })));
        row.append(h("div", { class: `lab-wday${kwh < 0.5 ? " is-off" : ""}`, role: "listitem", "aria-label": label, title: label },
          bars,
          h("span", { class: "lab-wkr", "aria-hidden": "true" }, kwh < 0.5 ? "–" : this.kr(kr)),
        ));
      });
      sec.append(h("div", { class: "lab-wplan" }, h("span", { class: `lab-wname lab-wname-${p}` }, this.t(p), h("small", {}, this.t("nightsN", { n: this.nights(W[p], ids) }))), row));
    }
    const days = (W.without || W.with)?.days?.slice(0, 7) || [];
    sec.append(h("div", { class: "lab-wplan lab-wdays", "aria-hidden": "true" }, h("span", { class: "lab-wname" }), h("div", { class: "lab-wrow" }, ...days.map((d) => h("span", {}, this.weekday(d.date))))));
    if (legend) sec.append(legend);
    return sec;
  }

  /* Tonight for each car, without and with Insight side by side: when it charges, what it costs, and what it has when
     it leaves. "Enough" is the same test for both: enough for tomorrow's driving. */
  tonightCompare(ids) {
    const R = this.result;
    const withT = R.tonight_with || null;
    const grid = h("div", { class: `lab-tn${withT ? "" : " is-one"}`, role: "table", "aria-label": this.t("tonightH") });
    grid.append(h("div", { class: "lab-tn-row lab-tn-head", role: "row" },
      h("span", { role: "columnheader", class: "lab-tn-car" }),
      h("span", { role: "columnheader" }, this.t("without")),
      withT ? h("span", { role: "columnheader", class: "lab-tn-with" }, h("span", { class: "lab-spark", "aria-hidden": "true", html: ICON.spark }), this.t("with")) : null));
    ids.forEach((id, i) => {
      grid.append(h("div", { class: "lab-tn-row", role: "row", style: `--c:${CAR_VARS[i]}` },
        h("span", { class: "lab-tn-car", role: "rowheader" }, h("i", { "aria-hidden": "true" }), this.carName(i)),
        this.tonightCell(R.tonight?.[id], id, "without"),
        withT ? this.tonightCell(withT[id], id, "with") : null));
    });
    return grid;
  }

  tonightCell(T, id, kind) {
    const cell = h("div", { class: `lab-tn-cell lab-tn-${kind}`, role: "cell" });
    if (!T) return cell;
    const dep = this.clock(wall(T.deadline));
    const enough = T.enough !== undefined ? T.enough : T.ready !== false;
    const soc = this.num(T.end_soc);
    if (!T.kwh || T.kwh < 0.5 || !T.start) {
      cell.classList.add("is-none");
      let sub = enough ? this.t("tnNoneOk") : this.t("tnShort", { soc, dep });
      if (enough && kind === "with") {
        const days = this.result.week?.with?.days || [];
        const later = days.slice(1, 7).map((d, k) => [d.cars?.[id]?.kwh || 0, k + 1]).sort((x, y) => y[0] - x[0])[0];
        if (later && later[0] >= 0.5) sub = this.t("tnLater", { day: this.weekday(days[later[1]].date, true) });
      }
      cell.append(h("b", {}, this.t("tnNone")), h("span", { class: enough ? "" : "is-short" }, sub));
      return cell;
    }
    const a = wall(T.start);
    const b = wall(T.end);
    const whole = false; // the same format in both columns, so they compare at a glance
    const status = T.ready ? this.t("tnReady", { soc, dep }) : enough ? this.t("tnEnough", { soc, dep }) : this.t("tnShort", { soc, dep });
    cell.append(
      h("b", {}, this.t("tnAt", { s: this.clock(a, whole), e: this.clock(b, whole) })),
      h("span", {}, this.t("tnKwh", { kwh: this.num(T.kwh), kr: this.kr(T.cost) })),
      h("span", { class: enough ? "is-ok" : "is-short" }, h("span", { "aria-hidden": "true", html: enough ? ICON.check : ICON.warn }), status),
    );
    return cell;
  }

  /* ---------- the night chart: price as colour, the house and the cars under the fuse ---------- */
  nightChart(ids, animate) {
    const R = this.result;
    const withPlan = this.chartPlan === "with" && R.tonight_with;
    // The quarters of the plan shown: each car's amps from cars (without Insight) or cars_with.
    const slots = (R.slots || []).map((sl) => (withPlan && sl.cars_with ? { ...sl, cars: sl.cars_with } : sl));
    const tonightOf = withPlan ? R.tonight_with : R.tonight;
    const wrap = h("figure", { class: "lab-chart", "data-plan": withPlan ? "with" : "without" });
    if (!slots.length) return wrap;
    // drawn at the size it is shown, so the words stay readable on a phone
    const W = Math.round(clamp((this.el.result.clientWidth || 640) - 34, 280, 900));
    const H = W < 520 ? 220 : 240;
    this.chartW = W;
    const pad = { l: 8, r: 8, t: 30, b: 30 };
    const fuse = R.fuse_a || this.setup.fuse_a;
    const peak = Math.max(fuse, ...slots.map((x) => (x.house_a || 0) + ids.reduce((a, id) => a + (x.cars?.[id] || 0), 0)));
    const ymax = Math.ceil((peak * 1.12) / 5) * 5;
    const n = slots.length;
    const x = (i) => pad.l + ((W - pad.l - pad.r) * i) / n;
    const y = (a) => H - pad.b - ((H - pad.t - pad.b) * a) / ymax;
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "lab-night", role: "img", "aria-label": this.t("chartLabel") });
    const clipId = nextId("clip");
    const defs = s("defs", {}, svg);
    const clip = s("clipPath", { id: clipId }, defs);
    s("rect", { x: 0, y: 0, width: W, height: H, class: animate && !this.reduced ? "lab-reveal" : "", style: `--w:${W}px` }, clip);

    // price: a band of colour across the top, and a soft wash behind the plot
    const prices = slots.map((x) => x.price ?? 0);
    const pmin = Math.min(...prices);
    const pmax = Math.max(...prices);
    const level = (p) => (pmax - pmin < 0.01 ? 0.5 : (p - pmin) / (pmax - pmin));
    const band = s("g", { class: "lab-price" }, svg);
    slots.forEach((sl, i) => {
      const l = level(sl.price);
      s("rect", { x: x(i), y: pad.t - 16, width: x(i + 1) - x(i) + 0.4, height: 10, style: `--p:${l.toFixed(3)}`, class: "lab-pcell" }, band);
      s("rect", { x: x(i), y: pad.t, width: x(i + 1) - x(i) + 0.4, height: H - pad.t - pad.b, style: `--p:${l.toFixed(3)}`, class: "lab-pwash" }, band);
    });
    const iMin = prices.indexOf(pmin);
    const iMax = prices.indexOf(pmax);
    const tag = (i, text, cls) => {
      const cx = clamp((x(i) + x(i + 1)) / 2, 40, W - 40);
      s("text", { x: cx, y: pad.t - 20, "text-anchor": "middle", class: `lab-ptag ${cls}` }, svg).textContent = text;
    };
    tag(iMin, this.t("cheap"), "is-cheap");
    if (Math.abs(iMax - iMin) > 6) tag(iMax, this.t("dear"), "is-dear");

    // the stacked areas: the house, then each car
    const plot = s("g", { "clip-path": `url(#${clipId})` }, svg);
    const layers = [{ key: "house", vals: slots.map((x) => x.house_a || 0), cls: "lab-a-house" }, ...ids.map((id, k) => ({ key: id, vals: slots.map((x) => x.cars?.[id] || 0), color: CAR_VARS[k], k }))];
    const base = Array(n).fill(0);
    const placed = [];
    for (const L of layers) {
      const top = base.map((b0, i) => b0 + L.vals[i]);
      let d = "";
      for (let i = 0; i < n; i++) d += `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(top[i]).toFixed(1)} L${x(i + 1).toFixed(1)} ${y(top[i]).toFixed(1)} `;
      for (let i = n - 1; i >= 0; i--) d += `L${x(i + 1).toFixed(1)} ${y(base[i]).toFixed(1)} L${x(i).toFixed(1)} ${y(base[i]).toFixed(1)} `;
      const area = s("path", { d: `${d}Z`, class: `lab-area ${L.cls || "lab-a-car"}` }, plot);
      if (L.color) area.style.setProperty("--c", L.color);
      // a label where the layer is thickest
      let best = -1;
      let bi = 0;
      L.vals.forEach((v, i) => {
        if (v > best) {
          best = v;
          bi = i;
        }
      });
      if (best > 2.5) {
        // find the run around the thickest point for a centred label
        let a = bi;
        let b = bi;
        while (a > 0 && L.vals[a - 1] >= best * 0.8) a -= 1;
        while (b < n - 1 && L.vals[b + 1] >= best * 0.8) b += 1;
        const cx = clamp((x(a) + x(b + 1)) / 2, 30, W - 30);
        // only where the label fits inside the area (a car charging in short bursts has none)
        if (L.key === "house" || x(b + 1) - x(a) >= 38) placed.push({ x: cx, y: y(base[bi] + L.vals[bi] / 2) + 4, text: L.key === "house" ? this.t("house") : this.carName(L.k), cls: L.key === "house" ? "is-house" : "is-car" });
      }
      for (let i = 0; i < n; i++) base[i] = top[i];
    }
    for (const p of placed) s("text", { x: p.x, y: p.y, "text-anchor": "middle", class: `lab-alabel ${p.cls}` }, plot).textContent = p.text;

    // the main fuse
    const fy = y(fuse);
    s("line", { x1: pad.l, x2: W - pad.r, y1: fy, y2: fy, class: "lab-fuse" }, svg);
    const ft = s("text", { x: pad.l + 4, y: fy - 6, "text-anchor": "start", class: "lab-fuse-t" }, svg);
    ft.textContent = this.t("fuseLine", { a: this.num(fuse) });

    // hours along the bottom, and when each car must be ready
    const t0 = wall(slots[0].t) ?? 16 * 60;
    const ax = s("g", { class: "lab-axis" }, svg);
    s("line", { x1: pad.l, x2: W - pad.r, y1: H - pad.b, y2: H - pad.b, class: "lab-base" }, ax);
    for (let i = 0; i <= n; i++) {
      const m = t0 + i * 15;
      if (m % (W < 520 ? 240 : 120) !== 0) continue;
      s("text", { x: x(i), y: H - pad.b + 16, "text-anchor": i === 0 ? "start" : i === n ? "end" : "middle" }, ax).textContent = this.clock(m, true);
    }
    ids.forEach((id, k) => {
      const dl = wall(tonightOf?.[id]?.deadline);
      if (dl === null) return;
      let rel = dl - t0;
      if (rel < 0) rel += 1440;
      const i = rel / 15;
      if (i <= 0 || i >= n) return;
      const g = s("g", { class: "lab-dep", style: `--c:${CAR_VARS[k]}` }, svg);
      s("line", { x1: x(i), x2: x(i), y1: pad.t + 4 + k * 14, y2: H - pad.b, class: "lab-dep-l" }, g);
      s("circle", { cx: x(i), cy: pad.t + 4 + k * 14, r: 3.5 }, g);
      s("text", { x: x(i) - 6, y: pad.t + 8 + k * 14, "text-anchor": "end", class: "lab-dep-t" }, g).textContent = `${this.carName(k)} ${this.t("ready")}`;
    });

    // hover and keys: a line and a small box with the quarter's numbers
    const cross = s("line", { class: "lab-cross", y1: pad.t - 6, y2: H - pad.b, x1: 0, x2: 0, style: "visibility:hidden" }, svg);
    const tip = h("div", { class: "lab-tip", hidden: true });
    const showAt = (i) => {
      i = clamp(i, 0, n - 1);
      this.chartAt = i;
      const sl = slots[i];
      const cx = (x(i) + x(i + 1)) / 2;
      cross.setAttribute("x1", cx);
      cross.setAttribute("x2", cx);
      cross.style.visibility = "visible";
      const rows = [h("b", {}, `${this.lang === "en" ? "" : "kl. "}${this.clock(t0 + i * 15, false)}`), h("span", {}, `${this.num(sl.price, 2)} kr/kWh`), h("span", {}, `${this.t("house")}: ${this.num(sl.house_a, 0)} A`)];
      ids.forEach((id, k) => {
        if ((sl.cars?.[id] || 0) > 0) rows.push(h("span", {}, h("i", { style: `--c:${CAR_VARS[k]}` }), `${this.carName(k)}: ${this.num(sl.cars[id], 0)} A`));
      });
      tip.replaceChildren(...rows);
      tip.hidden = false;
      const box = svg.getBoundingClientRect();
      const px = (cx / W) * box.width;
      tip.style.left = `${clamp(px, 70, box.width - 70)}px`;
      svg.setAttribute("aria-valuetext", tip.textContent);
    };
    const hide = () => {
      tip.hidden = true;
      cross.style.visibility = "hidden";
    };
    const fromEvent = (e) => {
      const box = svg.getBoundingClientRect();
      const vx = ((e.clientX - box.left) / box.width) * W;
      return Math.floor(((vx - pad.l) / (W - pad.l - pad.r)) * n);
    };
    svg.addEventListener("pointermove", (e) => showAt(fromEvent(e)));
    svg.addEventListener("pointerdown", (e) => showAt(fromEvent(e)));
    svg.addEventListener("pointerleave", hide);
    svg.setAttribute("tabindex", "0");
    svg.dataset.focus = "chart";
    svg.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1, PageDown: 4, PageUp: -4 }[e.key];
      if (step) {
        e.preventDefault();
        showAt((this.chartAt ?? -1) + step);
      } else if (e.key === "Escape") hide();
    });
    svg.addEventListener("blur", hide);
    wrap.append(h("div", { class: "lab-chart-in" }, svg, tip));
    return wrap;
  }

  details(ids) {
    const R = this.result;
    const W = R.week || {};
    const id = nextId("det");
    const btn = h("button", { type: "button", class: "lab-link lab-more", "aria-expanded": String(!!this.detailsOpen), "aria-controls": id, "data-focus": "details" }, this.t(this.detailsOpen ? "hideDetails" : "details"));
    const row = (label, a, b) => h("tr", {}, h("th", { scope: "row" }, label), h("td", {}, a), h("td", {}, b));
    const tbody = h("tbody", {},
      row(this.t("dEnergy"), `${this.num(W.without?.kwh, 0)} kWh`, `${this.num(W.with?.kwh, 0)} kWh`),
      row(this.t("dAvg"), `${this.num(W.without?.avg_price, 2)} kr`, `${this.num(W.with?.avg_price, 2)} kr`),
      ...ids.map((cid, i) => row(`${this.t("dEnd")} · ${this.carName(i)}`, `${this.num(W.without?.end_soc?.[cid])} %`, `${this.num(W.with?.end_soc?.[cid])} %`)),
      row(this.t("dShort"), ...["without", "with"].map((p) => {
        const short = ids.map((cid, i) => [W[p]?.short_kwh?.[cid] || 0, i]).filter(([v]) => v >= 0.5);
        return short.length ? short.map(([v, i]) => `${this.carName(i)}: ${this.num(v)} kWh`).join(", ") : this.t("no");
      })),
    );
    const table = h("table", { class: "lab-table" }, h("thead", {}, h("tr", {}, h("td"), h("th", { scope: "col" }, this.t("without")), h("th", { scope: "col" }, this.t("with")))), tbody);
    const fuse = this.num(R.fuse_a ?? this.setup.fuse_a);
    const peak = R.peak_a !== undefined
      ? h("p", { class: "lab-peak" }, `${this.t("dPeak")}: `, h("b", {}, this.t("dPeakV", { a: this.num(R.peak_a, 0), f: fuse })), R.peak_a_with !== undefined ? ` ${this.lang === "en" ? "without" : "uden"} · ` : null, R.peak_a_with !== undefined ? h("b", {}, this.t("dPeakV", { a: this.num(R.peak_a_with, 0), f: fuse })) : null, R.peak_a_with !== undefined ? ` ${this.lang === "en" ? "with Insight" : "med Insight"}` : null)
      : null;
    const notes = h("ul", { class: "lab-notes" }, ...(R.notes || []).map((n) => h("li", {}, this.lang === "en" ? n.en : n.da)));
    const body = h("div", { class: "lab-details", id, hidden: !this.detailsOpen }, table, peak, notes);
    btn.addEventListener("click", () => {
      this.detailsOpen = !this.detailsOpen;
      btn.setAttribute("aria-expanded", String(this.detailsOpen));
      btn.textContent = this.t(this.detailsOpen ? "hideDetails" : "details");
      body.hidden = !this.detailsOpen;
    });
    return h("div", { class: "lab-detwrap" }, btn, body);
  }

  /* ------------------------------------------------------------------ the app in a phone */
  drawApp() {
    const E = this.el;
    let frame = this.frame;
    if (!frame) {
      frame = h("iframe", { class: "lab-frame", title: this.t("appTitle"), tabindex: "0", loading: "lazy" });
      this.frame = frame;
      this.appReady = false;
      addEventListener("message", (e) => {
        if (!this.frame || e.source !== this.frame.contentWindow) return;
        if (e.data?.type === "evp-app-ready") {
          this.appReady = true;
          this.sendApp();
        }
        if (e.data?.type === "evp-app-shown") {
          this.root.dataset.app = `${e.data.mode}:${e.data.tab}:${e.data.lang}`;
          this.el.phone?.classList.add("is-shown");
        }
      });
    } else frame.title = this.t("appTitle");
    const load = () => {
      if (frame.getAttribute("src")) return;
      const url = new URL("./app.html", import.meta.url);
      if (this.root.dataset.appBase) url.searchParams.set("app", this.root.dataset.appBase);
      frame.src = url.href;
    };
    const wait = h("div", { class: "lab-phone-wait" }, h("i", { "aria-hidden": "true" }), h("span", {}, this.t("appWait")));
    E.phoneClock = h("span", {}, this.phoneClock());
    const bar = h("div", { class: "lab-phone-status", "aria-hidden": "true" }, E.phoneClock,
      h("span", { class: "lab-phone-icons", html: '<svg viewBox="0 0 18 12"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1"/><rect x="10" y="3" width="3" height="9" rx="1"/><rect x="15" y="0" width="3" height="12" rx="1"/></svg><svg viewBox="0 0 27 12"><rect x=".5" y=".5" width="22" height="11" rx="3.2" fill="none" stroke="currentColor" opacity=".5"/><rect x="2.5" y="2.5" width="14" height="7" rx="1.6"/><rect x="24" y="4" width="2" height="4" rx="1" opacity=".5"/></svg>' }));
    const screen = h("div", { class: "lab-phone-screen" }, bar, wait, frame);
    const phone = h("div", { class: `lab-phone${this.root.dataset.app ? " is-shown" : ""}`, "data-theme": this.theme }, h("span", { class: "lab-phone-notch", "aria-hidden": "true" }), screen);
    E.phone = phone;
    E.appCtl = h("div", { class: "lab-app-ctl" });
    E.app.replaceChildren(
      h("div", { class: "lab-app-text" },
        h("h3", { class: "lab-app-h", id: "lab-app-h" }, this.t("app")),
        h("p", { class: "lab-app-sub" }, this.t("appSub")),
        E.appCtl),
      h("div", { class: "lab-app-phone" }, phone),
    );
    this.drawAppCtl();
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((es) => {
        if (es.some((x) => x.isIntersecting)) {
          io.disconnect();
          load();
        }
      }, { rootMargin: "600px 0px" });
      io.observe(E.app);
    } else load();
    this.phoneRO?.disconnect();
    this.phoneRO = new ResizeObserver(() => this.scalePhone());
    this.phoneRO.observe(screen);
    this.scalePhone();
  }

  drawAppCtl() {
    if (!this.el.appCtl) return;
    const modes = this.seg("Layout", [["simple", "classic"], ["futuristic", "futuristic"]], this.appMode, (m) => {
      if (m === this.appMode) return;
      this.appMode = m;
      if (m === "simple" && !["cars", "home"].includes(this.appTab)) this.appTab = "cars";
      if (m === "futuristic" && this.appTab === "home") this.appTab = "front";
      this.drawAppCtl();
      this.el.appCtl.querySelector(`[data-mode="${m}"]`)?.focus();
      this.sendApp();
    }, "mode");
    const list = this.appMode === "simple" ? [["cars", "tab-cars"], ["home", "tab-home"]] : [["front", "tab-front"], ["cars", "tab-cars"], ["home", "tab-house"]];
    if (!list.some(([t]) => t === this.appTab)) this.appTab = list[0][0];
    const tabs = this.seg(this.t("app"), list, this.appTab, (t) => {
      this.appTab = t;
      this.drawAppCtl();
      this.el.appCtl.querySelector(`[data-tab="${t}"]`)?.focus();
      this.sendApp();
    }, "tab");
    const plans = this.result?.app_with
      ? this.seg(this.t("app"), [["without", "without"], ["with", "with"]], this.appPlan, (p) => {
          if (p === this.appPlan) return;
          this.appPlan = p;
          this.drawAppCtl();
          this.el.appCtl.querySelector(`[data-appplan="${p}"]`)?.focus();
          this.sendApp();
        }, "appplan")
      : null;
    this.el.appCtl.replaceChildren(...[plans, modes, tabs].filter(Boolean));
  }

  phoneClock() {
    return this.clock(wall(this.result?.app?.now) ?? 16 * 60, false);
  }

  scalePhone() {
    const screen = this.el.phone?.querySelector(".lab-phone-screen");
    if (!screen) return;
    const k = screen.clientWidth / 390;
    if (k > 0) screen.style.setProperty("--k", k.toFixed(4));
  }

  /* The app's state with neutral names, whatever the engine sent. */
  appState() {
    const state = (this.appPlan === "with" && this.result?.app_with) || this.result?.app;
    if (!state) return null;
    const out = JSON.parse(JSON.stringify(state));
    const chNames = new Map();
    (out.chargers || []).forEach((c, i) => {
      chNames.set(c.id, this.chargerName(i));
      c.name = this.chargerName(i);
    });
    const carNames = new Map();
    (out.vehicles || []).forEach((v, i) => {
      carNames.set(v.name, this.carName(i));
      v.name = this.carName(i);
      if (v.charger && typeof v.charger === "object") v.charger.name = chNames.get(v.charger.id) || v.charger.name;
    });
    (out.chargers || []).forEach((c) => {
      if (c.holder && carNames.has(c.holder)) c.holder = carNames.get(c.holder);
    });
    return out;
  }

  sendApp() {
    if (this.el.phone) this.el.phone.dataset.theme = this.theme;
    const state = this.appState();
    if (!state || !this.frame?.contentWindow || !this.appReady || !this.frame.src) return;
    if (this.el.phoneClock) this.el.phoneClock.textContent = this.phoneClock();
    const target = new URL(this.frame.src, location.href).origin;
    this.root.dataset.appSent = String((+this.root.dataset.appSent || 0) + 1);
    this.frame.contentWindow.postMessage({ type: "evp-lab-state", state, insight: this.result?.app_insight || null, lang: this.lang, mode: this.appMode, tab: this.appTab, dark: this.theme !== "light" }, target);
  }
}

function nearestLevel(km) {
  return DAY_LEVELS.reduce((a, b) => (Math.abs(b - (km ?? 0)) < Math.abs(a - (km ?? 0)) ? b : a));
}

/* ------------------------------------------------------------------ icons (generic shapes) */
const ICON = {
  moon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg>',
  tag: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12V4.5A1.5 1.5 0 0 1 4.5 3H12l9 9-9 9z"/><circle cx="7.5" cy="7.5" r="1.4"/></svg>',
  chevron: '<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8l4 4 4-4"/></svg>',
  down: '<svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 4v12M5 11l5 5 5-5"/></svg>',
  plug: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 2v4M13 2v4M5 6h10v3a5 5 0 0 1-10 0zM10 14v4"/></svg>',
  spark: '<svg viewBox="0 0 20 20" fill="currentColor"><path d="M10 1.5l1.9 5.1 5.1 1.9-5.1 1.9L10 15.5l-1.9-5.1L3 8.5l5.1-1.9z"/><path d="M16 13l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z" opacity=".7"/></svg>',
  check: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 10.5l3.5 3.5 7.5-8"/></svg>',
  warn: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5 2.8 19.5h18.4z"/><path d="M12 10v4.2M12 17.2v.1"/></svg>',
  equal: '<svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="14" cy="14" r="11"/><path d="M9.5 11.5h9M9.5 16.5h9"/></svg>',
  coin: '<svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="14" cy="14" r="11"/><path d="M17.5 10.2c-.8-1-2-1.5-3.5-1.5-2 0-3.5 1-3.5 2.6 0 3.6 7.3 1.8 7.3 5.4 0 1.7-1.6 2.7-3.8 2.7-1.6 0-2.9-.6-3.7-1.6M14 6.5v2.2M14 19.4v2.1"/></svg>',
  meter: '<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="5" y="4" width="22" height="24" rx="5"/><path d="M10 16a6 6 0 0 1 12 0"/><path d="M16 16l3-3.5"/><path d="M11 22h10"/></svg>',
  nometer: '<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="5" y="4" width="22" height="24" rx="5" stroke-dasharray="3 3.2"/><path d="M13 13.5a3 3 0 1 1 4.2 2.8c-.8.4-1.2 1-1.2 1.9v.6M16 22.3v.2"/></svg>',
  road: {
    little: '<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="25" r="2"/><path d="M7.5 25H8.5" stroke-dasharray="0.1 3.6"/><path d="M11 24c-3-3.4-4.6-5.8-4.6-7.8a4.6 4.6 0 0 1 9.2 0c0 2-1.6 4.4-4.6 7.8z"/><circle cx="11" cy="16.2" r="1.3" fill="currentColor"/></svg>',
    normal: '<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="25" r="2"/><path d="M7.5 25H15.5" stroke-dasharray="0.1 3.6"/><path d="M18 24c-3-3.4-4.6-5.8-4.6-7.8a4.6 4.6 0 0 1 9.2 0c0 2-1.6 4.4-4.6 7.8z"/><circle cx="18" cy="16.2" r="1.3" fill="currentColor"/></svg>',
    much: '<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="25" r="2"/><path d="M7.5 25H24.5" stroke-dasharray="0.1 3.6"/><path d="M27 24c-3-3.4-4.6-5.8-4.6-7.8a4.6 4.6 0 0 1 9.2 0c0 2-1.6 4.4-4.6 7.8z"/><circle cx="27" cy="16.2" r="1.3" fill="currentColor"/></svg>',
  },
  battery(level) {
    const w = { low: 3.5, half: 8, high: 13.5 }[level] ?? 8;
    return `<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="5" y="10" width="20" height="12" rx="3"/><path d="M27.5 14v4" stroke-linecap="round"/><rect x="8" y="13" width="${w}" height="6" rx="1.2" fill="currentColor" stroke="none" class="${level === "low" ? "is-low" : ""}"/></svg>`;
  },
};

export default mountLab;
