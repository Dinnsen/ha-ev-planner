/* EV Planner's search field in the quick menu (2.5.2b9).

   One field for everything: book a charge away ("189 kr"), set a departure ("Tesla fredag 6.30"), do something
   ("lad nu", "klima kl. 7"), ask ("hvorfor lader Tesla i det tidsrum?", "hvad har vi brugt i november?"), or find
   any page, setting, car, charger or explanation. It runs on what the panel already has: nothing leaves the house,
   and the answers say what the plan says (PLANREGLER.md, rule 5).

   search(panel, text, TEXT) gives { head, hits }: each hit { icon, title, sub, act, run }, where run(panel) does it
   and gives back { toast, undo } or { answer: { q, head, lines, bars, fix } }, or nothing. */

const T = {
  da: {
    hints: ["189 kr – kontér en ladning ude", "Hvorfor lader {car} i det tidsrum?", "Hvorfor er ladningen delt op?", "{car} fredag 6.30", "Ingen afgang lørdag", "Hvad har vi brugt i måneden?", "Hvad koster strømmen nu?", "Lige og ulige uger"],
    book_head: "Kontér {amount} – hvilken ladning ude?", free_head: "Gratis – hvilken ladning ude?", book: "Kontér", pick: "Vælg", booked: "{amount} konteret på {car}", booked_free: "{car}: gratis", undo: "Fortryd",
    none_open: "Ingen ladninger ude mangler pris", new_out: "Ny ladning ude: {amount}", new_out_sub: "{car} · i dag · {kwh}", new_out_need: "Skriv også kWh, fx “{amount} 32 kWh”", added: "Ladning ude skrevet ind for {car}",
    dep_clim: " · klima {temp}°", dep_once: "Kun {day}: klar kl. {time}", dep_week: "Hver {day}: klar kl. {time}", dep_none: "Ingen afgang {day}", dep_sub: "{car}{pct}", set: "Sæt", done_dep: "{car}: klar {day} kl. {time}", done_week: "{car}: hver {day} kl. {time}", done_none: "{car}: ingen afgang {day}", auto: " · Insight sætter målet",
    now: "Lad {car} nu", now_to: "Lad {car} nu til {pct}", smart: "Følg planen for {car}", stop: "Sæt {car} på pause", clim: "Klima i {car}", clim_sub: "Tænd nu", start: "Start", on: "Tænd", did: "{what} – gjort",
    meant: "Mente du: {what}?", open: "Åbn", go: "Gå dertil", read: "Læs", answer: "Svar", why: "Hvorfor", nothing: "Det forstod jeg ikke", nothing_sub: "Prøv et beløb, en afgang, “hvorfor …” eller et ord fra en indstilling",
    q_split: "Hvorfor er {car}s ladning delt op?", q_now: "Hvorfor lader {car} i det tidsrum?", q_not: "Hvorfor lader {car} ikke nu?", q_target: "Hvorfor {pct} på {car}?", q_week: "Hvorfor lader {car} så højt i ugen?", q_ready: "Hvornår er {car} klar?", q_price: "Hvad koster strømmen?", q_spent: "Hvad har kørslen kostet?", q_last: "{car}s sidste ladning", q_range: "Hvor langt kan {car} køre?", q_charger: "Hvem er ved laderen?", q_insight: "Hvad gør Insight?", q_guest: "Gæsten", q_where: "Hvor er {car}?", q_soc: "Hvor meget har {car}?",
    where_away: "{car} er ude.", where_at: "{car} er sat i ved {charger}.", where_home: "{car} er hjemme, men ikke sat i.", soc_is: "{car} har {pct} – ca. {kwh}.",
    split_one: "{car} lader i én periode: {when}.", split_many: "{car} lader i {n} perioder: {when}.", split_gap: "Imellem koster strømmen {gap}/kWh, mod {chosen}/kWh i de valgte timer.", split_save: "Pausen sparer ca. {save} mod at lade i ét stræk.", split_rule: "Planen må dele ladningen, fordi Én periode er slået fra.", split_steer: "Insight styrer: ugeplanen lægger timerne efter prisen og bilernes afgange.", split_fix: "Lad i én periode", split_fixed: "{car} lader nu i én periode",
    when_next: "Næste ladning: {when}{cost}.", no_next: "Der er ingen ladning planlagt.", avg: "Gennemsnit {price}/kWh – døgnets gennemsnit er {day}.", target_is: "Målet er {pct}{by}.", by_trip: " (sat for afgangen)", by_auto: " (Insight · Auto)", by_fast: " (fast)", by_user: " (din indstilling)", need_kwh: "Den skal have ca. {kwh} for at nå det.",
    wk_head: "{car} lader {n} gange i ugeplanen.", wk_head_pct: "{car} lader til {pct} {n} gange i ugeplanen.", wk_line: "{when} → {pct}: {why} ({cost}).",
    wk_why: { need: "strømmen til de næste dage, købt i de billigste timer", full: "den faste fuldladning", cheap: "billigere end dagene efter", low_price: "under din grænse for billig strøm", fill: "fylder op, mens prisen er lav" },
    wk_full: "Fuldladningen er sat til hver {days}. dag under bilens regler.", wk_auto: "Procenterne er Insights valg, ikke et mål, du har sat.", wk_none: "{car} har ingen ladninger i ugeplanen.",
    steer_why: { need: "Den skal bruge strømmen før næste afgang.", full: "Den skal være fuld til afgangen.", low_price: "Prisen er under din grænse for at lade billigt.", cheap: "Det er ugens billigste timer.", fill: "Den fylder op, mens den er hjemme og prisen er lav." },
    status_is: "Status: {status}.", ready_at: "{car} skal være klar {when}.", ready_soc: "Den har ca. {pct} til den tid.", no_dep: "{car} har ingen afgang sat.",
    price_now: "Strømmen koster {price}/kWh nu.", price_cheap: "Billigst inden for et døgn: kl. {time}, {price}/kWh.", price_dear: "Dyrest: kl. {time}, {price}/kWh.", price_none: "Der er ingen priser endnu.",
    spent: "{period}: kørslen har kostet {total}.", spent_split: "Hjemme {home}, ude {out}.", spent_km: "{km} km kørt · {perkm} pr. km.", spent_open: "{n} ladninger ude mangler pris.", month_word: "Denne måned", year_word: "I år",
    last: "{when}: {kwh} for {cost}.", last_out: "{when}: {kwh} ude{place}.", no_last: "{car} har ingen ladninger endnu.",
    range: "Med {pct} kan {car} køre ca. {km} km.", range_how: "Regnet med {use} kWh pr. 100 km.",
    charger_is: "{charger}: {who}.", charger_free: "ledig", charger_car: "{car} er sat i",
    insight_on: "Insight styrer: ugeplanen bestemmer, hvornår bilerne lader.", insight_learn: "Insight lærer, men styrer ikke.", insight_off: "Insight er slået fra.", insight_open: "Åbn Insight",
    guest_is: "Gæsten: {status}.", help_head: "Hjælp",
    pages: { front: "Forside", home: "Huset", cars: "Biler", guest: "Gæst", history: "Læring", past: "Historik", settings: "Indstillinger" },
    page_sub: "Side", setting_sub: "Indstilling", car_sub: "Bil", charger_sub: "Lader", rule_sub: "{car} · Regler", msg_sub: "Beskeder",
    days: ["mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag"], today: "i dag", tomorrow: "i morgen",
  },
  en: {
    hints: ["189 kr – book a charge away", "Why does {car} charge then?", "Why is the charge split up?", "{car} Friday 6.30", "No departure Saturday", "What did we spend this month?", "What does power cost now?", "Even and odd weeks"],
    book_head: "Book {amount} – which charge away?", free_head: "Free – which charge away?", book: "Book", pick: "Pick", booked: "{amount} booked on {car}", booked_free: "{car}: free", undo: "Undo",
    none_open: "No charge away is waiting for a price", new_out: "New charge away: {amount}", new_out_sub: "{car} · today · {kwh}", new_out_need: "Add the kWh too, e.g. “{amount} 32 kWh”", added: "Charge away written in for {car}",
    dep_clim: " · climate {temp}°", dep_once: "Only {day}: ready at {time}", dep_week: "Every {day}: ready at {time}", dep_none: "No departure {day}", dep_sub: "{car}{pct}", set: "Set", done_dep: "{car}: ready {day} at {time}", done_week: "{car}: every {day} at {time}", done_none: "{car}: no departure {day}", auto: " · Insight sets the target",
    now: "Charge {car} now", now_to: "Charge {car} now to {pct}", smart: "Follow the plan for {car}", stop: "Pause {car}", clim: "Climate in {car}", clim_sub: "Turn on now", start: "Start", on: "Turn on", did: "{what} – done",
    meant: "Did you mean: {what}?", open: "Open", go: "Go there", read: "Read", answer: "Answer", why: "Why", nothing: "I did not get that", nothing_sub: "Try an amount, a departure, “why …” or a word from a setting",
    q_split: "Why is {car}'s charge split up?", q_now: "Why does {car} charge then?", q_not: "Why is {car} not charging now?", q_target: "Why {pct} on {car}?", q_week: "Why does {car} charge so high this week?", q_ready: "When is {car} ready?", q_price: "What does power cost?", q_spent: "What did the driving cost?", q_last: "{car}'s last charge", q_range: "How far can {car} go?", q_charger: "Who is at the charger?", q_insight: "What does Insight do?", q_guest: "The guest", q_where: "Where is {car}?", q_soc: "How much does {car} have?",
    where_away: "{car} is away.", where_at: "{car} is plugged in at {charger}.", where_home: "{car} is home, not plugged in.", soc_is: "{car} has {pct} – about {kwh}.",
    split_one: "{car} charges in one period: {when}.", split_many: "{car} charges in {n} periods: {when}.", split_gap: "In between power costs {gap}/kWh, against {chosen}/kWh in the hours chosen.", split_save: "The pause saves about {save} against charging in one go.", split_rule: "The plan may split the charge, as One period is off.", split_steer: "Insight steers: the week plan lays the hours by the price and the cars' departures.", split_fix: "Charge in one period", split_fixed: "{car} now charges in one period",
    when_next: "Next charge: {when}{cost}.", no_next: "No charge is planned.", avg: "Average {price}/kWh – the day's average is {day}.", target_is: "The target is {pct}{by}.", by_trip: " (set for the departure)", by_auto: " (Insight · Auto)", by_fast: " (fixed)", by_user: " (your setting)", need_kwh: "It needs about {kwh} to get there.",
    wk_head: "{car} charges {n} times in the week plan.", wk_head_pct: "{car} charges to {pct} {n} times in the week plan.", wk_line: "{when} → {pct}: {why} ({cost}).",
    wk_why: { need: "the power for the next days, bought in the cheapest hours", full: "the set full charge", cheap: "cheaper than the days after", low_price: "under your limit for cheap power", fill: "fills up while the price is low" },
    wk_full: "The full charge is set to every {days} days in the car's rules.", wk_auto: "The levels are Insight's choice, not a target you set.", wk_none: "{car} has no charges in the week plan.",
    steer_why: { need: "It needs the power before its next departure.", full: "It is to be full for the departure.", low_price: "The price is under your limit for charging cheaply.", cheap: "These are the week's cheapest hours.", fill: "It fills up while home and the price is low." },
    status_is: "Status: {status}.", ready_at: "{car} is to be ready {when}.", ready_soc: "It will have about {pct} by then.", no_dep: "{car} has no departure set.",
    price_now: "Power costs {price}/kWh now.", price_cheap: "Cheapest within a day: at {time}, {price}/kWh.", price_dear: "Dearest: at {time}, {price}/kWh.", price_none: "There are no prices yet.",
    spent: "{period}: the driving cost {total}.", spent_split: "At home {home}, away {out}.", spent_km: "{km} km driven · {perkm} per km.", spent_open: "{n} charges away have no price.", month_word: "This month", year_word: "This year",
    last: "{when}: {kwh} for {cost}.", last_out: "{when}: {kwh} away{place}.", no_last: "{car} has no charges yet.",
    range: "With {pct} {car} goes about {km} km.", range_how: "Counted at {use} kWh per 100 km.",
    charger_is: "{charger}: {who}.", charger_free: "free", charger_car: "{car} is plugged in",
    insight_on: "Insight steers: the week plan decides when the cars charge.", insight_learn: "Insight learns but does not steer.", insight_off: "Insight is off.", insight_open: "Open Insight",
    guest_is: "The guest: {status}.", help_head: "Help",
    pages: { front: "Front", home: "House", cars: "Cars", guest: "Guest", history: "Learning", past: "History", settings: "Settings" },
    page_sub: "Page", setting_sub: "Setting", car_sub: "Car", charger_sub: "Charger", rule_sub: "{car} · Rules", msg_sub: "Messages",
    days: ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"], today: "today", tomorrow: "tomorrow",
  },
};
const WD = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
// The days by name. The short English names only in English: "sat" and "man" are words in Danish.
const DAY_WORDS = {
  da: [/(?<![a-zæøå])(man|mandag)(?![a-zæøå])/, /(?<![a-zæøå])(tir|tirs|tirsdag)(?![a-zæøå])/, /(?<![a-zæøå])(ons|onsdag)(?![a-zæøå])/, /(?<![a-zæøå])(tor|tors|torsdag)(?![a-zæøå])/, /(?<![a-zæøå])(fre|fredag)(?![a-zæøå])/, /(?<![a-zæøå])(lør|lørdag)(?![a-zæøå])/, /(?<![a-zæøå])(søn|søndag)(?![a-zæøå])/],
  en: [/\b(mon|monday)\b/, /\b(tue|tues|tuesday)\b/, /\b(wed|wednesday)\b/, /\b(thu|thurs|thursday)\b/, /\b(fri|friday)\b/, /\b(sat|saturday)\b/, /\b(sun|sunday)\b/],
};
const QUESTION = /(?<![a-zæøå])(hvorfor|hvordan|hvornår|hvad|hvor|hvem|hvilken|hvilke|why|how|when|what|where|who|which)(?![a-zæøå])|\?$/;
const SECTIONS = ["departures", "calendar", "notifications", "look", "days", "places", "billing", "app", "insight", "selftest", "help"];

// "kr." at the end of a sentence takes no second full stop.
/* Forgiving (2.5.2b9): what you write need not be exact. A word one or two letters off is the word meant, many
   words mean the same, and the time can be said as it is spoken ("halv 7"). */
function lev(a, b) {
  // Two letters swapped ("tesal", "fredga") count as one mistake.
  if (Math.abs(a.length - b.length) > 2) return 9;
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j += 1) d[0][j] = j;
  for (let i = 1; i <= a.length; i += 1) {
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
  }
  return d[a.length][b.length];
}
// The word meant: the same, the start of it ("merc"), it with an ending ("teslaen", "laderen"), or a letter or two off.
const near = (w, word) =>
  w === word || (w.length >= 3 && word.startsWith(w)) || (word.length >= 4 && w.startsWith(word) && w.length - word.length <= 3) || (w.length >= 4 && lev(w, word) <= (w.length >= 8 ? 2 : 1));
// Words that mean the same: when one is written, the word the search reads is added.
const SAME = [
  ["lader", ["oplad", "opladning", "ladning", "ladningen", "lade", "lad", "strøm på", "charging", "charge", "charges"]],
  ["afgang", ["afsted", "af sted", "kører", "køre", "skal ud", "ud af døren", "skal være klar", "klar til", "leave", "leaves", "depart", "departure", "ready"]],
  ["klima", ["varm", "varme", "varmen", "forvarm", "forvarme", "opvarm", "opvarme", "varm op", "klimaanlæg", "aircon", "ac", "køl", "køle", "climate", "heat", "preheat", "cool"]],
  ["pris", ["elpris", "strømpris", "elprisen", "strømmen", "takst", "koster", "price", "prices", "tariff"]],
  ["brugt", ["udgift", "udgifter", "forbrug", "regnskab", "kostet", "betalt", "spent", "spend", "cost us", "bill"]],
  ["hvorfor", ["forklar", "hvordan kan det", "hvad sker der", "how come", "explain", "why's"]],
  ["delt", ["split", "opdelt", "delt op", "stykker", "afbrudt", "pause i", "pauser", "huller", "gaps", "pieces"]],
  ["batteri", ["procent", "niveau", "soc", "battery", "level", "charge level"]],
  ["ude", ["udenfor", "out", "away", "hurtiglader", "lynlader", "supercharger", "clever", "ionity", "e.on", "circle k", "fastned"]],
];
const KNOWN = ["mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "hvorfor", "hvornår", "klima", "afgang", "gratis", "kontér", "lader", "laderen", "regnskab", "historik", "indstillinger", "insight", "pause", "rækkevidde", "januar", "februar", "marts", "april", "juni", "juli", "august", "september", "oktober", "november", "december", "january", "february", "march", "october"];
const MONTHS = [["jan", "januar", "january"], ["feb", "februar", "february"], ["mar", "marts", "march"], ["apr", "april"], ["maj", "may"], ["jun", "juni", "june"], ["jul", "juli", "july"], ["aug", "august"], ["sep", "september"], ["okt", "oct", "oktober", "october"], ["nov", "november"], ["dec", "december"]];

function understand(raw, cars) {
  let q = ` ${raw.replace(/[!¡"“”'’()[\]{}]/g, " ")} `;
  // The time as it is spoken.
  const hour = (h) => String(((Number(h) + 23) % 24) || 0);
  q = q.replace(/\bhalv\s+(\d{1,2})\b/g, (_, h) => ` ${hour(h)}.30 `)
    .replace(/\bkvart over\s+(\d{1,2})\b/g, (_, h) => ` ${h}.15 `)
    .replace(/\bkvart i\s+(\d{1,2})\b/g, (_, h) => ` ${hour(h)}.45 `)
    .replace(/\bhalf past\s+(\d{1,2})\b/g, (_, h) => ` ${h}.30 `)
    .replace(/\bquarter past\s+(\d{1,2})\b/g, (_, h) => ` ${h}.15 `)
    .replace(/\bquarter to\s+(\d{1,2})\b/g, (_, h) => ` ${hour(h)}.45 `)
    .replace(/\bklokken\b/g, " kl ").replace(/\bat\s+(\d{1,2})\b/g, " kl $1");
  // A word a little off is the word meant: the days, the cars, the words the search reads.
  const names = cars.flatMap((v) => tokens(v.name)).filter((w) => w.length > 2 && !/^\d+$/.test(w));
  q = q.replace(/[a-zæøå]{4,}/g, (w) => {
    if (KNOWN.includes(w) || names.includes(w)) return w;
    const hit = [...names, ...KNOWN].find((k) => k.length >= 4 && lev(w, k) <= (w.length >= 8 ? 2 : 1));
    return hit || w;
  });
  // Words that mean the same.
  const extra = SAME.filter(([word, list]) => !q.includes(` ${word} `) && list.some((x) => new RegExp(`(?<![a-zæøå])${x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![a-zæøå])`).test(q))).map(([word]) => word);
  return norm(`${q} ${extra.join(" ")}`);
}

const fill = (text, vars = {}) => String(text).replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? "")).replace(/\.\./g, ".");
const norm = (s) => String(s || "").toLowerCase().normalize("NFC").replace(/\s+/g, " ").trim();
const tokens = (s) => norm(s).split(/[^a-zæøå0-9%]+/i).filter((w) => w.length > 1);

/* The animated hints in the field, with a car's name in them. */
export function hintsFor(panel) {
  const t = T[panel._lang === "da" ? "da" : "en"];
  const car = (panel._cars[0]?.name || "Tesla").split(" ")[0];
  return t.hints.map((h) => fill(h, { car }));
}

export function search(panel, raw, TEXT) {
  const p = panel;
  const lang = p._lang === "da" ? "da" : "en";
  const t = T[lang];
  const cars = p._cars;
  if (!norm(raw)) return { hits: [] };
  const q = understand(norm(raw), cars);
  const said = tokens(q);
  const named = cars.filter((v) => tokens(v.name).some((w) => w.length > 2 && !/^\d+$/.test(w) && said.some((x) => near(x, w))));
  const both = /\b(begge|alle|both|all)\b/.test(q);
  const chosen = both ? cars : named.length ? named : p._xQuickCars?.() || cars.slice(0, 1);
  const car = chosen[0] || cars[0];
  const short = (v) => (v?.name || "").split(" ")[0];
  const money = (v) => p._money(v);
  const pct = (v) => p._pct(v);

  // The climate, with or without a temperature, anywhere in it ("klima 21", "21 grader", "21° klima"): its number is
  // taken out before the rest is read, so the words can come in any order (2.5.2b9).
  const climate = /klima|forvarm|varm bilen|opvarm|climate|preheat|precondition|\d\s*°|grader|degrees/.test(q);
  const tempM = q.match(/(\d{2}(?:[.,]\d)?)\s*(?:°c?|grader|degrees)/) || q.match(/(?:klima\w*|climate|varm\w*|heat\w*)(?:\s+[a-zæøå]+){0,3}\s+(\d{2}(?:[.,]\d)?)(?![.:]\d)(?!\s*(?:kr|dkk|kwh|%))/) || q.match(/(?<![.:\d])(\d{2}(?:[.,]\d)?)\s+(?:klima|climate)/);
  const temp = tempM && Number(tempM[1].replace(",", ".")) >= 10 && Number(tempM[1].replace(",", ".")) <= 32 ? Number(tempM[1].replace(",", ".")) : null;
  const rest = temp !== null ? q.replace(tempM[0], (m) => m.replace(tempM[1], " ")) : q;
  // What is in it: an amount, kWh, a per cent, a day, a time.
  const kwhM = rest.match(/(\d+(?:[.,]\d+)?)\s*kwh/);
  const pctM = rest.match(/(\d{1,3})\s*%/);
  const timeM = rest.match(/\bkl\.?\s*(\d{1,2})(?:[.:](\d{2}))?\b/) || rest.match(/(?<![\d,])(\d{1,2})[.:](\d{2})(?![\d,])(?!\s*(?:kr|dkk|kwh))/);
  // An amount: with "kr", or a lone number when nothing else is said with it (no time, per cent, kWh or climate).
  const moneyM = rest.match(/(\d+(?:[.,]\d+)?)\s*(?:kr\.?|dkk|,-)/) || rest.match(/(?:kr\.?|dkk)\s*(\d+(?:[.,]\d+)?)/) || (!timeM && !pctM && !kwhM && !climate ? rest.match(/(?<![\d.,])(\d+(?:[.,]\d+)?)(?![\d.,:])/) : null);
  let day = null;
  if (/\b(i dag|today)\b/.test(q)) day = 0;
  else if (/\b(i overmorgen)\b/.test(q)) day = 2;
  else if (/\b(i morgen|tomorrow)\b/.test(q)) day = 1;
  else {
    const found = DAY_WORDS[lang].findIndex((re) => re.test(q));
    if (found >= 0) day = { wd: found };
  }
  const now = new Date(Date.now());
  const dateOf = (d) => {
    if (d === null) return null;
    if (typeof d === "number") { const x = new Date(now.getFullYear(), now.getMonth(), now.getDate() + d); return { date: x, wd: WD[(x.getDay() + 6) % 7], label: d === 0 ? t.today : d === 1 ? t.tomorrow : t.days[(x.getDay() + 6) % 7] }; }
    const ahead = ((d.wd - ((now.getDay() + 6) % 7)) + 7) % 7;
    const x = new Date(now.getFullYear(), now.getMonth(), now.getDate() + ahead);
    return { date: x, wd: WD[d.wd], label: t.days[d.wd] };
  };
  const when = dateOf(day);
  const hhmm = timeM ? `${String(Math.min(23, Number(timeM[1]))).padStart(2, "0")}:${String(Math.min(59, Number(timeM[2] || 0))).padStart(2, "0")}` : null;
  const shown = (hm) => p._hhmm ? p._hhmm(hm) : hm;
  const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const hits = [];
  let head = "";

  // ---------------------------------------------------------------- questions
  // Asked ("hvorfor …", "?"), or the words are about something to know rather than to do ("pris nu", "tesla delt").
  const asks = QUESTION.test(q);
  const answer = (title, make) => hits.push({ icon: "?", title, sub: "", act: t.answer, kind: "why", run: () => ({ answer: { q: title, ...make() } }) });
  const on = (re) => new RegExp(`(?<![a-zæøå])(?:${re.source})`).test(q);
  const askAll = () => {
    const v = car;
    // "Hvorfor lader Tesla til 100 % tre gange": the week plan's charges with their reasons (2.5.2b18).
    const week = v && p._steered?.(v) && (pctM || on(/fuld|full|gange|times|så højt|so high|hver dag|every day|ugen|week/));
    if (week) answer(fill(t.q_week, { car: short(v) }), () => weekAnswer(p, v, t, pctM ? Number(pctM[1]) : null));
    if (v && on(/delt|del op|opdelt|stykker|perioder|pause|holder|to gange|ledning|split|pieces|gaps|stops/)) answer(fill(t.q_split, { car: short(v) }), () => splitAnswer(p, v, t));
    if (v && !week && on(/lader|lade\b|charg/) && !on(/ikke|not\b|delt|del op|split/)) answer(fill(t.q_now, { car: short(v) }), () => nowAnswer(p, v, t));
    if (v && on(/ikke|not\b|venter|wait/)) answer(fill(t.q_not, { car: short(v) }), () => notAnswer(p, v, t));
    if (v && (pctM || on(/mål|procent|target|percent/))) answer(fill(t.q_target, { car: short(v), pct: pctM ? `${pctM[1]} %` : pct(v.target) }), () => targetAnswer(p, v, t));
    if (v && on(/klar|afgang|ready|leave|depart/)) answer(fill(t.q_ready, { car: short(v) }), () => readyAnswer(p, v, t));
    if (on(/pris|koster|billig|dyr|strøm|price|cost|cheap|dear|power/) && !on(/brugt|kostet|spent|month|måned|år|year/)) answer(t.q_price, () => priceAnswer(p, t));
    const month = MONTHS.findIndex((names) => names.some((m) => new RegExp(`(?<![a-zæøå])${m}(?![a-zæøå])`).test(q)));
    const last = on(/sidste måned|forrige måned|last month/);
    if (on(/brugt|kostet|regnskab|måned|år|spent|month|year|total|km/) || month >= 0) if (!on(/rækkevidde|langt|range|far/)) answer(t.q_spent, () => spentAnswer(p, t, on(/(?:år|year)(?![a-zæøå])/) && month < 0, last ? -1 : month >= 0 ? month : null));
    if (v && on(/sidste|seneste|last/)) answer(fill(t.q_last, { car: short(v) }), () => lastAnswer(p, v, t));
    if (v && on(/rækkevidde|langt|range|far/)) answer(fill(t.q_range, { car: short(v) }), () => rangeAnswer(p, v, t));
    if (on(/lader(en)?\b.*(hvem|ledig)|hvem|ledig|who|charger/)) answer(t.q_charger, () => chargerAnswer(p, t));
    if (on(/insight|lær|learn/)) answer(t.q_insight, () => insightAnswer(p, t));
    if (v && on(/hvor er|hvor står|where is|where's/)) answer(fill(t.q_where, { car: short(v) }), () => ({
      head: v.home === false ? fill(t.where_away, { car: short(v) }) : v.connected === true ? fill(t.where_at, { car: short(v), charger: v.charger?.name || "–" }) : fill(t.where_home, { car: short(v) }),
      lines: [nextLine(p, v, t)],
    }));
    if (v && on(/batteri|hvor meget|niveau|battery|how much|level/) && !on(/koste|brugt|cost|spent/)) answer(fill(t.q_soc, { car: short(v) }), () => ({
      head: fill(t.soc_is, { car: short(v), pct: p._pct(v.soc), kwh: p._kwh(((Number(v.soc) || 0) / 100) * (Number(v.capacity) || 0)) }),
      lines: [rangeAnswer(p, v, t).head, nextLine(p, v, t)],
    }));
    if (on(/gæst|guest/)) answer(t.q_guest, () => ({ head: fill(t.guest_is, { status: p._guest ? p._t(`gstatus_${p._guest.status}`) || p._guest.status : "–" }), lines: [] }));
  };
  if (asks) askAll();

  // ---------------------------------------------------------------- book a charge away
  const free = /\b(gratis|free)\b/.test(q);
  const work = /\b(arbejd\w*|employer|work)\b/.test(q);
  const sub = /\b(abonnement|subscription)\b/.test(q);
  if (!asks && (moneyM || free || /\bkontér|konter|ude\b|away|book\b/.test(q)) && !(timeM && when)) {
    const amount = free ? 0 : moneyM ? Number(moneyM[1].replace(",", ".")) : null;
    const kind = free ? "free" : work ? "work" : sub ? "sub" : "paid";
    const open = cars.filter((v) => !named.length || named.includes(v)).flatMap((v) => (v.outside_open || []).map((e) => ({ v, e })));
    if (amount !== null || free) head = free ? t.free_head : fill(t.book_head, { amount: money(amount) });
    for (const { v, e } of open.slice(0, 4)) {
      const per = amount && Number(e.energy) > 0.05 ? ` · ${money(amount / e.energy)}/kWh` : "";
      hits.push({
        icon: short(v)[0], color: p._carColor(cars.indexOf(v)), title: `${short(v)} · ${p._xDayShort ? p._xDayShort(e.start).toLowerCase() : ""} ${p._time(e.start)}`,
        sub: [e.place, `+${p._kwh(e.energy)}`].filter(Boolean).join(" · ") + per, act: amount !== null || free ? t.pick : t.book, kind: "book",
        run: async () => {
          if (amount === null && !free) return { answer: { q: t.book, head: fill(t.book_head, { amount: "…" }), lines: [fill(t.new_out_need, { amount: "189 kr" })] } };
          await p._ws("ev_household_planner/outside_price", { vehicle_id: v.id, history_id: e.id, cost: amount, kind });
          return { toast: free ? fill(t.booked_free, { car: short(v) }) : fill(t.booked, { amount: money(amount), car: short(v) }), undo: () => p._ws("ev_household_planner/outside_price", { vehicle_id: v.id, history_id: e.id, cost: null, kind: null }) };
        },
      });
    }
    if (amount !== null && amount > 0) {
      const kwh = kwhM ? Number(kwhM[1].replace(",", ".")) : null;
      hits.push({
        icon: "+", title: fill(t.new_out, { amount: money(amount) }), sub: kwh ? fill(t.new_out_sub, { car: short(car), kwh: p._kwh(kwh) }) : fill(t.new_out_need, { amount: `${amount} kr` }), act: kwh ? t.book : "", kind: "new",
        run: kwh ? async () => {
          await p._ws("ev_household_planner/outside_add", { vehicle_id: car.id, start: new Date(Date.now()).toISOString(), energy: kwh, cost: amount, kind });
          return { toast: fill(t.added, { car: short(car) }) };
        } : null,
      });
    } else if (!open.length && (free || /kontér|konter|ude\b/.test(q))) hits.push({ icon: "✓", title: t.none_open, sub: "", act: "", kind: "none" });
  }

  // ---------------------------------------------------------------- departures
  if (!asks && car && /\b(ingen afgang|ikke afsted|no departure|stay home|bliver hjemme)\b/.test(q) && when) {
    for (const v of chosen) hits.push({ icon: "↗", title: fill(t.dep_none, { day: when.label }), sub: short(v), act: t.set, kind: "dep", run: async () => {
      const s = p._vs(v);
      await p._ws("ev_household_planner/vehicle_set", { vehicle_id: v.id, settings: { schedule: { ...(s.schedule || {}), [when.wd]: "none" } } });
      return { toast: fill(t.done_none, { car: short(v), day: when.label }) };
    } });
  } else if (!asks && car && (when || (hhmm && /afgang|klar|kør|ready|leave|depart|kl\b|kl\./.test(q))) && !moneyM) {
    const d = when || dateOf(1);
    const hm = hhmm || "07:00";
    const target = pctM ? Math.min(100, Number(pctM[1])) : null;
    for (const v of chosen) {
      // The climate before it, when asked for: at the temperature said, else the car's own.
      const warm = climate && v.climate ? temp ?? (Number(p._vs(v).climate_temperature) || 21) : null;
      const subline = fill(t.dep_sub, { car: short(v), pct: target ? ` · ${target} %` : p._steered?.(v) ? t.auto : "" }) + (warm !== null ? fill(t.dep_clim, { temp: p._num(warm, warm % 1 ? 1 : 0) }) : "");
      hits.push({ icon: "↗", title: fill(t.dep_once, { day: d.label, time: shown(hm) }), sub: subline, act: t.set, kind: "dep", run: async () => {
        await p._ws("ev_household_planner/vehicle_trip", { vehicle_id: v.id, kind: "once", date: isoDate(d.date), time: hm, target, climate: warm });
        return { toast: fill(t.done_dep, { car: short(v), day: d.label, time: shown(hm) }) };
      } });
      if (typeof day === "object" && day) hits.push({ icon: "↻", title: fill(t.dep_week, { day: d.label, time: shown(hm) }), sub: subline, act: t.set, kind: "dep", run: async () => {
        const s = p._vs(v);
        const settings = { use_ready_by: true, schedule: { ...(s.schedule || {}), [d.wd]: hm } };
        if (warm !== null) settings.day_climate = { ...(s.day_climate || {}), [d.wd]: warm };
        await p._ws("ev_household_planner/vehicle_set", { vehicle_id: v.id, settings });
        return { toast: fill(t.done_week, { car: short(v), day: d.label, time: shown(hm) }) };
      } });
    }
  }

  // ---------------------------------------------------------------- do something
  if (!asks && car) {
    const act = (title, subline, label, settings) => hits.push({ icon: "⚡", title, sub: subline, act: label, kind: "act", run: async () => {
      for (const v of chosen) await p._ws("ev_household_planner/vehicle_set", { vehicle_id: v.id, settings });
      return { toast: fill(t.did, { what: title }) };
    } });
    const who = chosen.length > 1 ? chosen.map(short).join(" + ") : short(car);
    if (/\b(lad nu|lad .*nu|start|charge now|fuld|full|100 ?%)\b/.test(q) || (/\blad\b|charge/.test(q) && pctM)) {
      const to = pctM ? Math.min(100, Number(pctM[1])) : /fuld|full/.test(q) ? 100 : null;
      act(to ? fill(t.now_to, { car: who, pct: `${to} %` }) : fill(t.now, { car: who }), p._statusText(car), t.start, to ? { mode: "charge_now", now_target: to } : { mode: "charge_now" });
    }
    if (/\b(følg planen|smart|follow)\b/.test(q)) act(fill(t.smart, { car: who }), p._statusText(car), t.set, { mode: "smart" });
    if (/\b(pause|stop|stands)\b/.test(q)) act(fill(t.stop, { car: who }), p._statusText(car), t.set, { mode: "pause" });
    if (climate && !hits.some((h) => h.kind === "dep")) {
      const able = chosen.filter((v) => v.climate);
      if (able.length) hits.push({ icon: "°", title: fill(t.clim, { car: able.map(short).join(" + ") }), sub: hhmm ? `${t.dep_once.split(":")[0]} · ${shown(hhmm)}` : t.clim_sub, act: t.on, kind: "act", run: async () => {
        if (hhmm) for (const v of able) await p._ws("ev_household_planner/vehicle_trip", { vehicle_id: v.id, kind: "once", date: isoDate((when || dateOf(hhmm < `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}` ? 1 : 0)).date), time: hhmm, climate: temp ?? true });
        else for (const v of able) await p._ws("ev_household_planner/vehicle_climate", { vehicle_id: v.id, on: true });
        return { toast: fill(t.did, { what: fill(t.clim, { car: able.map(short).join(" + ") }) }) };
      } });
    }
  }

  if (!asks && !hits.length) askAll();

  // ---------------------------------------------------------------- find: pages, settings, cars, chargers, help
  if (hits.length < 6) for (const found of find(p, q, t, TEXT, lang)) if (hits.length < 8) hits.push(found);
  // Nothing for all the words: what comes closest, as "Did you mean".
  if (!hits.length) for (const found of find(p, q, t, TEXT, lang, true).slice(0, 3)) hits.push({ ...found, title: fill(t.meant, { what: found.title }) });
  if (!hits.length) hits.push({ icon: "?", title: t.nothing, sub: t.nothing_sub, act: "", kind: "none" });
  return { head, hits: hits.slice(0, 8) };
}

/* Everything that can be found: the pages, the settings and their explanations, the cars, the chargers. */
function find(p, q, t, TEXT, lang, loose = false) {
  const words = tokens(q).filter((w) => w.length > 2 && !QUESTION.test(w) && !/^\d+$/.test(w));
  if (!words.length) return [];
  const text = TEXT?.[lang] || {};
  const items = [];
  const close = () => p._closeQuick?.();
  for (const [tab, name] of Object.entries(t.pages)) items.push({ title: name, sub: t.page_sub, icon: "→", run: () => { close(); p._setTab(tab); } });
  p._cars.forEach((v, i) => items.push({ title: v.name, sub: `${t.car_sub} · ${p._statusText(v)}`, icon: v.name[0], color: p._carColor(i), run: () => { close(); p._openCar(v.id, { render: false }); p._setTab("cars"); } }));
  for (const c of p._chargers || []) items.push({ title: c.name, sub: t.charger_sub, icon: "⚡", run: () => { close(); p._openCharger(c.id); } });
  for (const key of SECTIONS) {
    const title = text[`settings_${key}`] || text[`${key}_title`] || text[`set_${key}`];
    if (title) items.push({ title, sub: t.setting_sub, icon: "⚙", run: () => { close(); p._xSetOpen ? p._xSetOpen(key) : p._setTab("settings"); } });
  }
  const first = (p._xQuickCars?.() || [])[0] || p._cars[0];
  for (const [key, value] of Object.entries(text)) {
    if (typeof value !== "string") continue;
    const base = key.replace(/_(hint|help)$/, "");
    if (/_(hint|help)$/.test(key) && !/_help$/.test(key)) continue;
    if (/^rule_[a-z_]+$/.test(key) && !/_help$/.test(key) && first) {
      items.push({ title: value, sub: fill(t.rule_sub, { car: first.name.split(" ")[0] }), more: `${text[`${key}_hint`] || ""} ${text[`${key}_help`] || ""}`, icon: "⚙", run: () => { close(); p._openCar(first.id, { render: false }); p._carView = "rules"; p._setTab("cars"); p._render(); } });
    } else if (/^notify_[a-z_]+$/.test(key) && !/_help$/.test(key)) {
      items.push({ title: value, sub: t.msg_sub, more: text[`${key}_hint`] || "", icon: "✉", run: () => { close(); p._xSetOpen ? p._xSetOpen("notifications") : p._setTab("settings"); } });
    } else if (!/^(rule|notify)_/.test(key) && !/_(hint|help)$/.test(key) && value.length <= 40 && !value.includes("{") && (text[`${key}_hint`] || text[`${key}_help`])) {
      // Any other setting with an explanation: read here, and Settings to change it.
      items.push({ title: value, sub: t.setting_sub, more: `${text[`${key}_hint`] || ""} ${text[`${key}_help`] || ""}`, icon: "⚙", answer: { q: value, head: value, lines: [text[`${key}_hint`], text[`${key}_help`]].filter(Boolean) } });
    } else if (/_help$/.test(key) && value.length > 40) {
      // An explanation behind a "?": read here.
      const title = text[base] || text[`${base}_title`] || t.help_head;
      items.push({ title: String(title).slice(0, 60), sub: t.help_head, more: value, icon: "?", answer: { q: String(title), head: String(title), lines: [value] } });
    }
  }
  const scored = [];
  for (const item of items) {
    if (String(item.title).includes("{")) continue;
    const hay = tokens(`${item.title} ${item.sub} ${item.more || ""}`);
    const title = tokens(item.title);
    // Each word found in it, a little off allowed (or, when nothing fits, most of them).
    const found = words.filter((w) => hay.some((x) => near(w, x)));
    if (loose ? found.length < Math.max(1, Math.ceil(words.length / 2)) : found.length < words.length) continue;
    const score = (title[0] && near(words[0], title[0]) ? 4 : 0) + words.filter((w) => title.some((x) => near(w, x))).length * 2 + found.length + (item.answer ? 0 : 1);
    scored.push([score, item]);
  }
  scored.sort((a, b) => b[0] - a[0]);
  const seen = new Set();
  return scored.filter(([, item]) => !seen.has(item.title) && seen.add(item.title)).slice(0, 6).map(([, item]) => ({
    icon: item.icon, color: item.color, title: item.title, sub: item.sub, act: item.answer ? t.read : t.open, kind: item.answer ? "why" : "find",
    run: item.answer ? () => ({ answer: item.answer }) : () => { item.run(); return { closed: true }; },
  }));
}

// -------------------------------------------------------------------- the answers

function nextLine(p, v, t) {
  const c = p._nextCharge(v);
  return c ? fill(t.when_next, { when: p._whenSpan(c), cost: Number.isFinite(Number(c.cost)) ? ` · ${p._money(c.cost)}` : "" }) : t.no_next;
}

/* 24 hours of prices from the hour of ``from`` (now): quarters made hours, so a day is a day (2.5.2b18: 24 quarters
   were 6 hours, and a night's charge was not in the picture). */
function hours24(p, from = Date.now()) {
  const first = new Date(from);
  first.setMinutes(0, 0, 0);
  const end = first.getTime() + 24 * 3600e3;
  const by = new Map();
  for (const x of p._prices?.() || p._state.prices || []) {
    const at = new Date(x.start);
    at.setMinutes(0, 0, 0);
    const key = at.getTime();
    if (key < first.getTime() || key >= end || !Number.isFinite(Number(x.price))) continue;
    if (!by.has(key)) by.set(key, []);
    by.get(key).push(Number(x.price));
  }
  return [...by.keys()].sort((a, b) => a - b).map((key) => ({ start: new Date(key).toISOString(), end: new Date(key + 3600e3).toISOString(), price: by.get(key).reduce((a, x) => a + x, 0) / by.get(key).length }));
}

/* The prices of the next day as bars, the hours charged lit (the answer's picture): from now, or from a little before a
   charge further on, so the charge is in it. */
function bars(p, segments) {
  const first = (segments || []).map((s) => new Date(s.start).getTime()).sort((a, b) => a - b)[0];
  const from = first && first > Date.now() + 18 * 3600e3 ? first - 4 * 3600e3 : Date.now();
  const prices = hours24(p, from);
  if (!prices.length) return null;
  const top = Math.max(...prices.map((x) => Number(x.price) || 0), 0.01);
  const low = Math.min(...prices.map((x) => Number(x.price) || 0));
  const on = (x) => (segments || []).some((s) => new Date(x.start) < new Date(s.end) && new Date(x.end || new Date(new Date(x.start).getTime() + 3600e3)) > new Date(s.start));
  return { items: prices.map((x) => ({ h: Math.max(6, Math.round(((Number(x.price) - low * 0.9) / (top - low * 0.9)) * 100)), on: on(x) })), from: p._time(prices[0].start), to: p._time(prices.at(-1).start) };
}

function chargedSegments(p, v) {
  if (p._steered?.(v)) {
    const runs = p._weekRuns ? p._weekRuns(v) : p._weekCharges(v);
    const first = runs[0];
    if (first) return (p._weekCharges(v) || []).filter((c) => (first.run ?? null) === null ? c.start === first.start : c.run === first.run);
  }
  const plan = p._livePlan?.(v) || v.plan;
  return (plan?.segments || []).filter((s) => new Date(s.end) > new Date(Date.now()));
}

function avgPrice(p, segments) {
  const prices = p._state.prices || [];
  const inside = prices.filter((x) => segments.some((s) => new Date(x.start) >= new Date(s.start) && new Date(x.start) < new Date(s.end)));
  return inside.length ? inside.reduce((a, x) => a + Number(x.price || 0), 0) / inside.length : null;
}

function splitAnswer(p, v, t) {
  const segs = chargedSegments(p, v);
  const name = v.name.split(" ")[0];
  if (!segs.length) return { head: t.no_next, lines: [fill(t.status_is, { status: p._statusText(v) })] };
  if (segs.length < 2) return { head: fill(t.split_one, { car: name, when: p._windows(segs) }), lines: [nextLine(p, v, t)], bars: bars(p, segs) };
  const gaps = segs.slice(1).map((s, i) => ({ start: segs[i].end, end: s.start }));
  const gap = avgPrice(p, gaps);
  const chosen = avgPrice(p, segs);
  const lines = [];
  if (gap !== null && chosen !== null) lines.push(fill(t.split_gap, { gap: p._money(gap), chosen: p._money(chosen) }));
  const hours = gaps.reduce((a, g) => a + (new Date(g.end) - new Date(g.start)) / 3600e3, 0);
  const kw = Number(v.power) || 11;
  if (gap !== null && chosen !== null && gap > chosen) lines.push(fill(t.split_save, { save: p._money((gap - chosen) * Math.min(hours * kw, Number(v.capacity) || 60)) }));
  const steered = p._steered?.(v);
  lines.push(steered ? t.split_steer : t.split_rule);
  return {
    head: fill(t.split_many, { car: name, n: segs.length, when: p._windows(segs) }), lines, bars: bars(p, segs),
    fix: steered || p._vs(v).continuous ? null : { label: t.split_fix, run: async () => { await p._ws("ev_household_planner/vehicle_set", { vehicle_id: v.id, settings: { continuous: true } }); return { toast: fill(t.split_fixed, { car: name }) }; } },
  };
}

function nowAnswer(p, v, t) {
  const segs = chargedSegments(p, v);
  const lines = [];
  const why = p._whyText?.(v, p._livePlan?.(v) || v.plan);
  const week = p._steered?.(v) ? p._weekCharges(v)[0] : null;
  if (week?.why && t.steer_why[week.why]) lines.push(t.steer_why[week.why]);
  else if (why) lines.push(why);
  const avg = avgPrice(p, segs);
  const day = hours24(p);
  if (avg !== null && day.length) lines.push(fill(t.avg, { price: p._money(avg), day: p._money(day.reduce((a, x) => a + Number(x.price || 0), 0) / day.length) }));
  if (v.deadline) lines.push(fill(t.ready_at, { car: v.name.split(" ")[0], when: `${p._xDayShort ? p._xDayShort(v.deadline).toLowerCase() : ""} ${p._time(v.deadline)}` }));
  return { head: nextLine(p, v, t), lines, bars: bars(p, segs) };
}

function notAnswer(p, v, t) {
  const lines = [fill(t.status_is, { status: p._statusText(v) })];
  const why = p._whyText?.(v, p._livePlan?.(v) || v.plan);
  if (why) lines.push(why);
  return { head: nextLine(p, v, t), lines, bars: bars(p, chargedSegments(p, v)) };
}

/* The week plan's charges of a car, each with its level and its reason: why it charges to 100 % three times. */
function weekAnswer(p, v, t, asked) {
  const name = v.name.split(" ")[0];
  const runs = p._weekRuns ? p._weekRuns(v) : [];
  if (!runs.length) return { head: fill(t.wk_none, { car: name }), lines: [nextLine(p, v, t)] };
  const day = (iso) => (p._xDayShort ? p._xDayShort(iso).toLowerCase() : "");
  const lines = runs.slice(0, 6).map((r) => fill(t.wk_line, { when: `${day(r.start)} ${p._time(r.start)}–${p._time(r.end)}`, pct: p._pct(r.level), why: t.wk_why[r.why] || t.wk_why.need, cost: p._money(r.cost) }));
  if (runs.some((r) => r.why === "full")) lines.push(fill(t.wk_full, { days: Number(p._vs(v).full_days) || 7 }));
  lines.push(t.wk_auto);
  const many = asked !== null && asked !== undefined ? runs.filter((r) => Number(r.level) >= asked - 0.5).length : null;
  return {
    head: many ? fill(t.wk_head_pct, { car: name, n: many, pct: p._pct(asked) }) : fill(t.wk_head, { car: name, n: runs.length }),
    lines,
    bars: bars(p, [{ start: runs[0].start, end: runs[0].end }]),
  };
}

function targetAnswer(p, v, t) {
  const s = p._vs(v);
  const by = v.trip?.target ? t.by_trip : p._steered?.(v) ? (s.insight_mode === "fast" ? t.by_fast : t.by_auto) : t.by_user;
  const kwh = Math.max(0, ((Number(v.target) || 0) - (Number(v.soc) || 0)) / 100 * (Number(v.capacity) || 0));
  return { head: fill(t.target_is, { pct: p._pct(v.target), by }), lines: [kwh > 0.05 ? fill(t.need_kwh, { kwh: p._kwh(kwh) }) : "", nextLine(p, v, t)].filter(Boolean) };
}

function readyAnswer(p, v, t) {
  const name = v.name.split(" ")[0];
  if (!v.deadline) return { head: fill(t.no_dep, { car: name }), lines: [nextLine(p, v, t)] };
  const c = p._nextCharge(v);
  return { head: fill(t.ready_at, { car: name, when: `${p._xDayShort ? p._xDayShort(v.deadline).toLowerCase() : ""} ${p._time(v.deadline)}` }), lines: [fill(t.ready_soc, { pct: p._pct(c?.soc ?? c?.level ?? v.target) }), nextLine(p, v, t)] };
}

function priceAnswer(p, t) {
  const prices = hours24(p);
  if (!prices.length) return { head: t.price_none, lines: [] };
  const cheap = prices.reduce((a, x) => (Number(x.price) < Number(a.price) ? x : a));
  const dear = prices.reduce((a, x) => (Number(x.price) > Number(a.price) ? x : a));
  return { head: fill(t.price_now, { price: p._money(prices[0].price) }), lines: [fill(t.price_cheap, { time: p._time(cheap.start), price: p._money(cheap.price) }), fill(t.price_dear, { time: p._time(dear.start), price: p._money(dear.price) })], bars: bars(p, [{ start: cheap.start, end: cheap.end || new Date(new Date(cheap.start).getTime() + 3600e3).toISOString() }]) };
}

function spentAnswer(p, t, year, month = null) {
  const now = new Date(Date.now());
  // A month by name (this year, or last year's if it has not come yet), last month (-1), or this month.
  let at = new Date(now.getFullYear(), now.getMonth(), 1);
  if (month === -1) at = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  else if (month !== null && month >= 0) at = new Date(month > now.getMonth() ? now.getFullYear() - 1 : now.getFullYear(), month, 1);
  const key = `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}`;
  let home = 0, out = 0, km = 0, open = 0;
  for (const v of p._cars) {
    for (const [k, m] of Object.entries(v.months || {})) {
      if (year ? k.startsWith(String(now.getFullYear())) : k === key) { home += Number(m.cost) || 0; out += Number(m.out_cost) || 0; }
    }
    for (const [k, value] of Object.entries(v.km_months || {})) if (year ? k.startsWith(String(now.getFullYear())) : k === key) km += Number(value) || 0;
    open += (v.outside_open || []).length;
  }
  const total = home + out;
  const lines = [fill(t.spent_split, { home: p._money(home), out: p._money(out) })];
  if (km > 0) lines.push(fill(t.spent_km, { km: p._num(km, 0), perkm: p._money(total / km) }));
  if (open) lines.push(fill(t.spent_open, { n: open }));
  const named = month !== null && month !== undefined && (month === -1 || month >= 0) && !year
    ? new Intl.DateTimeFormat(p._locale, { month: "long", year: "numeric" }).format(at).replace(/^./, (c) => c.toUpperCase())
    : null;
  return { head: fill(t.spent, { period: named || (year ? t.year_word : t.month_word), total: p._money(total) }), lines, open: { label: p._t("tab_past"), run: () => { p._closeQuick?.(); p._setTab("past"); return { closed: true }; } } };
}

function lastAnswer(p, v, t) {
  const e = (v.history || [])[0];
  const name = v.name.split(" ")[0];
  if (!e) return { head: fill(t.no_last, { car: name }), lines: [] };
  const when = `${p._date ? p._date(e.start) : ""} ${p._time(e.start)}`;
  return { head: e.elsewhere ? fill(t.last_out, { when, kwh: p._kwh(e.energy), place: e.place ? ` · ${e.place}` : "" }) : fill(t.last, { when, kwh: p._kwh(e.energy), cost: p._money(e.cost) }), lines: [] };
}

function rangeAnswer(p, v, t) {
  const use = Number(v.consumption) || Number(v.learned?.consumption) || 18;
  const kwh = (Number(v.soc) || 0) / 100 * (Number(v.capacity) || 0);
  return { head: fill(t.range, { pct: p._pct(v.soc), car: v.name.split(" ")[0], km: p._num((kwh / use) * 100, 0) }), lines: [fill(t.range_how, { use: p._num(use, 1) })] };
}

function chargerAnswer(p, t) {
  const lines = (p._chargers || []).map((c) => {
    const at = p._cars.find((v) => v.charger?.id === c.id && v.connected === true);
    return fill(t.charger_is, { charger: c.name, who: at ? fill(t.charger_car, { car: at.name.split(" ")[0] }) : t.charger_free });
  });
  return { head: lines[0] || "–", lines: lines.slice(1) };
}

function insightAnswer(p, t) {
  const s = p._state.settings || {};
  return { head: s.insight_use ? t.insight_on : s.insight ? t.insight_learn : t.insight_off, lines: [], open: { label: t.insight_open, run: () => { p._closeQuick?.(); p._xInsightOpen?.(); return { closed: true }; } } };
}
