"""The README's drawings: how EV Planner plans, in a few boxes each, in English and Danish.

Writes docs/images/diagrams/<lang>/<name>.svg. Run it with:  python3 docs/diagrams/make_diagrams.py
Each drawing is a white card, so it reads the same on GitHub's light and dark pages.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[1] / "images" / "diagrams"

GREEN = "#00B894"
GREEN_SOFT = "#D7F5EC"
VIOLET = "#7C6CF2"
VIOLET_SOFT = "#E8E5FD"
AMBER = "#E0A030"
AMBER_SOFT = "#FBEFD6"
CORAL = "#E06A5A"
CORAL_SOFT = "#FBE3DF"
INK = "#1F2A30"
SOFT = "#5C6B73"
LINE = "#D5DDE1"
FONT = "font-family='-apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif'"


def svg(width: int, height: int, body: str, title: str) -> str:
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='{width}' height='{height}' "
        f"role='img' aria-label='{escape(title)}' {FONT}>"
        f"<title>{escape(title)}</title>"
        f"<rect x='0.5' y='0.5' width='{width - 1}' height='{height - 1}' rx='18' fill='#FFFFFF' stroke='{LINE}'/>"
        f"{body}</svg>\n"
    )


def text(
    x: float, y: float, value: str, size: int = 14, weight: int = 400, fill: str = INK, anchor: str = "start"
) -> str:
    return (
        f"<text x='{x}' y='{y}' font-size='{size}' font-weight='{weight}' fill='{fill}' "
        f"text-anchor='{anchor}'>{escape(value)}</text>"
    )


def lines(
    x: float, y: float, values: list[str], size: int = 13, fill: str = SOFT, gap: int = 18, anchor: str = "start"
) -> str:
    return "".join(text(x, y + i * gap, v, size, 400, fill, anchor) for i, v in enumerate(values))


def box(x: float, y: float, w: float, h: float, fill: str, stroke: str, r: int = 14) -> str:
    return (
        f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='{r}' fill='{fill}' stroke='{stroke}' stroke-width='1.5'/>"
    )


def arrow(x1: float, y1: float, x2: float, y2: float, color: str = SOFT) -> str:
    return f"<line x1='{x1}' y1='{y1}' x2='{x2}' y2='{y2}' stroke='{color}' stroke-width='2' marker-end='url(#a)'/>"


MARKER = (
    f"<defs><marker id='a' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto'>"
    f"<path d='M0,0 L10,5 L0,10 z' fill='{SOFT}'/></marker></defs>"
)

T: dict[str, dict[str, object]] = {
    "en": {
        "how_title": "How EV Planner plans a charge",
        "how": [
            ("Reads", ["electricity prices", "charge level and limit", "plugged in, at home", "ready-by time, trips"]),
            ("Rules", ["minimum level", "price ceiling, low price", "Fast days, trips", "prefer early, one go"]),
            ("Plans", ["the cheapest quarters", "before the ready-by time", "one plan everywhere"]),
            ("Acts", ["starts and pauses", "the car or the charger", "or reminds you"]),
            ("Checks", ["charging started?", "tries again, tells you", "learns the speed"]),
        ],
        "modes_title": "Three modes \u2013 the same plans",
        "modes": [
            (
                "Classic",
                "simple and manual",
                ["Cars as the front page", "targets and ready-by times", "you set", "Insight hidden until on"],
                GREEN,
                GREEN_SOFT,
            ),
            (
                "Modern",
                "every feature",
                ["the pages as the", "earlier Classic had them", "all rules and", "settings"],
                AMBER,
                AMBER_SOFT,
            ),
            (
                "Futuristic",
                "the newest look",
                ["the street, the clock", "and the 3D cars", "Learning tab", "week plan"],
                VIOLET,
                VIOLET_SOFT,
            ),
        ],
        "modes_note": "Chosen per person under Look. Nothing is deleted when you switch.",
        "one_title": "With Insight: one plan for the whole week",
        "one": [
            ("Insight learns", ["each car's days and trips", "when it is home", "the price forecast"]),
            ("Week plan", ["168 hours, every car", "one night is one car's", "the cable is not moved"]),
            ("The car follows", ["its plan is the week plan", "on every screen", "and in every message"]),
        ],
        "one_note": "When the week plan steers, it is the only plan. Without Insight nothing changes.",
        "order_title": "What the week plan fills first",
        "order": [
            ("1", "Minimum at each departure", "always, also over the price ceiling", CORAL, CORAL_SOFT),
            ("2", "Fast days, trips, calendar", "a trip without a target asks the day's target", AMBER, AMBER_SOFT),
            ("3", "The week's driving", "what the cars usually use, day by day", VIOLET, VIOLET_SOFT),
            ("4", "Cheap extra hours", "low price steps, the cheapest nights", GREEN, GREEN_SOFT),
        ],
        "low_title": "Charge at a low price \u2013 in steps",
        "low_rows": [("1.00", "50 %"), ("0.75", "80 %"), ("0.50", "100 %")],
        "low_head": ("Price at most", "To"),
        "low_note": ["Each hour charges to the highest step", "its price reaches. 0 % is the car's target."],
        "low_axis": "price per kWh, tonight",
        "ready_title": "“Ready” only when it charges",
        "ready_a": ("Charges before it leaves", "ready by 07:00 · 80 %"),
        "ready_b": ("No charge before it leaves", "enough for 07:00 · 64 %"),
        "ready_axis": ["18", "21", "00", "03", "06", "07"],
        "night_title": "A night is named by its morning",
        "night_a": "Wednesday 22:00",
        "night_b": "Thursday 04:00",
        "night_say": "charges the night before Thu",
        "night_days": ("Wednesday", "Thursday"),
        "supply_title": "Several cars behind one fuse",
        "supply": [
            "The cars share the fuse's room,",
            "in line or by need. The guard",
            "turns them down within the minute",
            "when the house needs more.",
        ],
        "supply_fuse": "fuse",
        "supply_house": "house",
        "supply_cars": "cars",
    },
    "da": {
        "how_title": "Sådan planlægger EV Planner en ladning",
        "how": [
            ("Læser", ["elpriserne", "batteriniveau og grænse", "sat i, hjemme", "klar-tid, ture"]),
            ("Regler", ["minimum", "prisloft, lav pris", "faste dage, ture", "lad tidligt, i ét stræk"]),
            ("Planlægger", ["de billigste kvarterer", "før klar-tiden", "samme plan overalt"]),
            ("Styrer", ["starter og pauser", "bilen eller laderen", "eller minder dig om det"]),
            ("Tjekker", ["startede den?", "prøver igen, siger til", "lærer hastigheden"]),
        ],
        "modes_title": "Tre modes \u2013 de samme planer",
        "modes": [
            (
                "Classic",
                "enkel og manuel",
                ["Biler som forside", "mål og klar-tider", "du selv sætter", "Insight skjult til slået til"],
                GREEN,
                GREEN_SOFT,
            ),
            (
                "Modern",
                "alle funktioner",
                ["siderne som den", "tidligere Classic", "alle regler og", "indstillinger"],
                AMBER,
                AMBER_SOFT,
            ),
            (
                "Futuristic",
                "det nyeste look",
                ["gaden, uret", "og 3D-bilerne", "Læring-fanen", "ugeplanen"],
                VIOLET,
                VIOLET_SOFT,
            ),
        ],
        "modes_note": "Vælges for hver person under Look. Intet slettes, når du skifter.",
        "one_title": "Med Insight: én plan for hele ugen",
        "one": [
            ("Insight lærer", ["bilernes dage og ture", "hvornår de er hjemme", "prisprognosen"]),
            ("Ugeplanen", ["168 timer, alle biler", "en nat er én bils", "kablet flyttes ikke"]),
            ("Bilen følger", ["dens plan er ugeplanen", "på alle skærme", "og i alle beskeder"]),
        ],
        "one_note": "Når ugeplanen styrer, er den den eneste plan. Uden Insight ændres intet.",
        "order_title": "Det ugeplanen fylder først",
        "order": [
            ("1", "Minimum ved hver afgang", "altid, også over prisloftet", CORAL, CORAL_SOFT),
            ("2", "Faste dage, ture, kalender", "en tur uden mål kræver dagens mål", AMBER, AMBER_SOFT),
            ("3", "Ugens kørsel", "det bilerne plejer at bruge, dag for dag", VIOLET, VIOLET_SOFT),
            ("4", "Billige ekstra timer", "lav pris i trin, de billigste nætter", GREEN, GREEN_SOFT),
        ],
        "low_title": "Lad ved lav pris \u2013 i trin",
        "low_rows": [("1,00", "50 %"), ("0,75", "80 %"), ("0,50", "100 %")],
        "low_head": ("Pris højst", "Til"),
        "low_note": ["Hver time lader til det højeste trin,", "dens pris når. 0 % er bilens mål."],
        "low_axis": "pris pr. kWh, i nat",
        "ready_title": "“Klar” kun når den lader",
        "ready_a": ("Lader før afgangen", "klar kl. 07.00 · 80 %"),
        "ready_b": ("Ingen ladning før afgangen", "nok til kl. 07.00 · 64 %"),
        "ready_axis": ["18", "21", "00", "03", "06", "07"],
        "night_title": "En nat hedder efter sin morgen",
        "night_a": "onsdag kl. 22",
        "night_b": "torsdag kl. 04",
        "night_say": "lader natten til tor",
        "night_days": ("onsdag", "torsdag"),
        "supply_title": "Flere biler bag én sikring",
        "supply": [
            "Bilerne deler sikringens plads,",
            "i kø eller efter behov. Vagten",
            "skruer ned inden for minuttet,",
            "når huset skal bruge mere.",
        ],
        "supply_fuse": "sikring",
        "supply_house": "hus",
        "supply_cars": "biler",
    },
}


def how(t: dict) -> str:
    steps = t["how"]
    w, h = 920, 230
    body = MARKER + text(28, 44, t["how_title"], 20, 700)
    colors = [(VIOLET, VIOLET_SOFT), (AMBER, AMBER_SOFT), (GREEN, GREEN_SOFT), (GREEN, GREEN_SOFT), (CORAL, CORAL_SOFT)]
    bw, gap = 160, 18
    for i, (name, items) in enumerate(steps):
        x = 28 + i * (bw + gap)
        stroke, fill = colors[i]
        body += box(x, 70, bw, 130, fill, stroke)
        body += f"<circle cx='{x + 22}' cy='{95}' r='11' fill='{stroke}'/>" + text(
            x + 22, 100, str(i + 1), 12, 700, "#FFFFFF", "middle"
        )
        body += text(x + 40, 100, name, 15, 700)
        body += lines(x + 14, 126, items, 12.5)
        if i < len(steps) - 1:
            body += arrow(x + bw + 2, 135, x + bw + gap - 2, 135)
    return svg(w, h, body, t["how_title"])


def modes(t: dict) -> str:
    w, h = 920, 290
    body = text(28, 44, t["modes_title"], 20, 700)
    bw, gap = 280, 22
    for i, (name, sub, items, stroke, fill) in enumerate(t["modes"]):
        x = 28 + i * (bw + gap)
        body += box(x, 66, bw, 176, fill, stroke)
        body += f"<rect x='{x + 16}' y='82' width='44' height='8' rx='4' fill='{stroke}'/>"
        body += text(x + 16, 118, name, 20, 700) + text(x + 16, 140, sub, 13, 600, stroke)
        body += lines(x + 16, 168, [f"• {item}" for item in items], 13)
    body += text(28, 268, t["modes_note"], 13, 400, SOFT)
    return svg(w, h, body, t["modes_title"])


def one_plan(t: dict) -> str:
    w, h = 920, 250
    body = MARKER + text(28, 44, t["one_title"], 20, 700)
    bw, gap = 260, 42
    colors = [(VIOLET, VIOLET_SOFT), (GREEN, GREEN_SOFT), (AMBER, AMBER_SOFT)]
    for i, (name, items) in enumerate(t["one"]):
        x = 28 + i * (bw + gap)
        stroke, fill = colors[i]
        body += box(x, 66, bw, 130, fill, stroke)
        body += text(x + 18, 98, name, 17, 700)
        body += lines(x + 18, 126, items, 13)
        if i < 2:
            body += arrow(x + bw + 4, 131, x + bw + gap - 4, 131)
    body += text(28, 226, t["one_note"], 13, 600, SOFT)
    return svg(w, h, body, t["one_title"])


def order(t: dict) -> str:
    w, h = 920, 300
    body = text(28, 44, t["order_title"], 20, 700)
    for i, (n, name, sub, stroke, fill) in enumerate(t["order"]):
        y = 66 + i * 56
        width = 864 - i * 120
        body += box(28, y, width, 46, fill, stroke, 12)
        body += f"<circle cx='54' cy='{y + 23}' r='13' fill='{stroke}'/>" + text(
            54, y + 28, n, 13, 700, "#FFFFFF", "middle"
        )
        body += text(78, y + 28, name, 15, 700) + text(78 + 7.6 * len(name) + 24, y + 28, sub, 13, 400, SOFT)
    return svg(w, h, body, t["order_title"])


def low(t: dict) -> str:
    w, h = 920, 300
    body = text(28, 44, t["low_title"], 20, 700)
    head_price, head_to = t["low_head"]
    body += text(40, 84, head_price, 12, 600, SOFT) + text(190, 84, head_to, 12, 600, SOFT)
    shades = [(AMBER, AMBER_SOFT), (VIOLET, VIOLET_SOFT), (GREEN, GREEN_SOFT)]
    for i, (price, level) in enumerate(t["low_rows"]):
        y = 96 + i * 46
        stroke, fill = shades[i]
        body += box(28, y, 130, 36, fill, stroke, 10) + text(93, y + 23, f"≤ {price}", 14, 700, INK, "middle")
        body += text(170, y + 23, "→", 16, 700, SOFT)
        body += box(190, y, 90, 36, "#FFFFFF", stroke, 10) + text(235, y + 23, level, 14, 700, INK, "middle")
    body += lines(28, 256, t["low_note"], 12.5)
    # Tonight's prices, each hour coloured by the step it reaches.
    prices = [1.9, 1.6, 1.2, 0.95, 0.8, 0.7, 0.55, 0.45, 0.42, 0.48, 0.62, 0.9, 1.3, 1.8]
    x0, base, scale = 340, 250, 90
    for i, p in enumerate(prices):
        hgt = p * scale
        if p <= 0.5:
            c = GREEN
        elif p <= 0.75:
            c = VIOLET
        elif p <= 1.0:
            c = AMBER
        else:
            c = LINE
        body += f"<rect x='{x0 + i * 38}' y='{base - hgt}' width='28' height='{hgt}' rx='5' fill='{c}'/>"
    for limit, c in ((1.0, AMBER), (0.75, VIOLET), (0.5, GREEN)):
        y = base - limit * scale
        body += f"<line x1='{x0 - 8}' y1='{y}' x2='{x0 + 14 * 38}' y2='{y}' stroke='{c}' stroke-dasharray='5 5' stroke-width='1.5'/>"
    body += text(x0, 276, t["low_axis"], 12, 400, SOFT)
    return svg(w, h, body, t["low_title"])


def ready(t: dict) -> str:
    w, h = 920, 270
    body = text(28, 44, t["ready_title"], 20, 700)
    hours = t["ready_axis"]
    x0, x1 = 300, 880
    for row, ((label, said), charge) in enumerate(((t["ready_a"], True), (t["ready_b"], False))):
        y = 92 + row * 80
        body += text(28, y + 6, label, 14, 700) + text(28, y + 28, said, 13, 600, GREEN if charge else VIOLET)
        body += f"<rect x='{x0}' y='{y - 8}' width='{x1 - x0}' height='26' rx='13' fill='#F3F6F7'/>"
        if charge:
            body += f"<rect x='{x0 + 0.48 * (x1 - x0)}' y='{y - 8}' width='{0.3 * (x1 - x0)}' height='26' rx='13' fill='{GREEN}'/>"
        dep = x0 + 0.95 * (x1 - x0)
        body += f"<line x1='{dep}' y1='{y - 16}' x2='{dep}' y2='{y + 26}' stroke='{CORAL}' stroke-width='2.5'/>"
    for hour, at in zip(hours, (0.0, 0.2, 0.4, 0.6, 0.8, 0.95), strict=True):
        body += text(x0 + (x1 - x0) * at, 240, hour, 12, 400, SOFT, "middle")
    return svg(w, h, body, t["ready_title"])


def night(t: dict) -> str:
    w, h = 920, 240
    body = text(28, 44, t["night_title"], 20, 700)
    x0, x1, y = 60, 860, 150
    mid = (x0 + x1) / 2
    day_a, day_b = t["night_days"]
    body += f"<rect x='{x0}' y='{y - 14}' width='{mid - x0}' height='28' rx='14' fill='{AMBER_SOFT}'/>"
    body += f"<rect x='{mid}' y='{y - 14}' width='{x1 - mid}' height='28' rx='14' fill='{VIOLET_SOFT}'/>"
    body += text(x0 + 14, y + 5, day_a, 13, 600, AMBER) + text(x1 - 14, y + 5, day_b, 13, 600, VIOLET, "end")
    night_a, night_b = x0 + (mid - x0) * 0.75, mid + (x1 - mid) * 0.17
    body += f"<rect x='{night_a}' y='{y - 22}' width='{night_b - night_a}' height='44' rx='12' fill='none' stroke='{GREEN}' stroke-width='2.5'/>"
    body += text(night_a, y + 50, t["night_a"], 12, 400, SOFT, "middle") + text(
        night_b, y + 50, t["night_b"], 12, 400, SOFT, "middle"
    )
    body += box((night_a + night_b) / 2 - 150, y - 76, 300, 34, GREEN_SOFT, GREEN, 17)
    body += text((night_a + night_b) / 2, y - 54, t["night_say"], 14, 700, INK, "middle")
    return svg(w, h, body, t["night_title"])


def supply(t: dict) -> str:
    w, h = 920, 260
    body = text(28, 44, t["supply_title"], 20, 700)
    body += lines(28, 84, t["supply"], 13.5)
    x0, base = 380, 220
    fuse_y = 80
    house = [40, 42, 45, 44, 90, 95, 60, 45, 42, 40, 41, 43]
    for i, hv in enumerate(house):
        room = 140 - hv
        body += f"<rect x='{x0 + i * 40}' y='{base - hv}' width='30' height='{hv}' rx='4' fill='{AMBER}'/>"
        body += f"<rect x='{x0 + i * 40}' y='{base - hv - room}' width='30' height='{room}' rx='4' fill='{GREEN}' opacity='0.85'/>"
    body += f"<line x1='{x0 - 10}' y1='{fuse_y}' x2='{x0 + 12 * 40}' y2='{fuse_y}' stroke='{CORAL}' stroke-width='2.5' stroke-dasharray='6 5'/>"
    body += text(x0 + 12 * 40, fuse_y - 8, t["supply_fuse"], 12, 600, CORAL, "end")
    body += f"<rect x='{x0}' y='{base + 14}' width='12' height='12' rx='3' fill='{AMBER}'/>" + text(
        x0 + 18, base + 24, t["supply_house"], 12, 400, SOFT
    )
    body += f"<rect x='{x0 + 90}' y='{base + 14}' width='12' height='12' rx='3' fill='{GREEN}'/>" + text(
        x0 + 108, base + 24, t["supply_cars"], 12, 400, SOFT
    )
    return svg(w, h, body, t["supply_title"])


DRAWINGS = {
    "how": how,
    "modes": modes,
    "one-plan": one_plan,
    "order": order,
    "low-price": low,
    "ready": ready,
    "night": night,
    "supply": supply,
}


def main() -> None:
    for lang, texts in T.items():
        folder = OUT / lang
        folder.mkdir(parents=True, exist_ok=True)
        for name, draw in DRAWINGS.items():
            (folder / f"{name}.svg").write_text(draw(texts), encoding="utf-8")


if __name__ == "__main__":
    main()
