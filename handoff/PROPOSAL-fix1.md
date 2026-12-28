# Forslag (svaghed 1): ugeplanen regner med den del af forsyningens grænse, bilen kan få

Kun et forslag til brugerens godkendelse. `PLANREGLER.md` er ikke ændret. Grenene: `fix1-share` (variant A, lille) og
`fix1-joint` (variant B, én ugeplan for alle ladere på grænsen; bygget oven på A og bruger A's udlægning).

## Hvad er galt i dag

Med Insight laves ugeplanen for hver lader for sig (`insight.groups()`), og hver bil regnes ved sin fulde effekt
(`household.vehicle_power`), uden grænsen på forsyningen og uden den anden lader. To biler bag 16 A vælger begge den
samme billigste nat ved 11 kW. Den fælles plan under grænsen kan kun give hver omkring halvdelen; resten går i de timer,
ugeplanen ikke gav bilen (en blød `avoid`), og de er tit dyre (aftenen før afgang). Ugen gennem integrationen
(16 A, uden måler): 1,00 kr./kWh med Insight mod 0,79 uden; med meget kørsel 17 kWh for lidt i hver bil lørdag.

## Forslag til ny regel (variant A eller B; teksten er den samme)

### Regel 41 – Ugeplanen regner med den del af forsyningens grænse, bilen kan få

Brugeren dd/mm (2.5.2bNN): Når Insight styrer, og husstanden har en grænse på forsyningen, regner ugeplanen hver bil
ved den del af grænsen, den kan få i den time: grænsen, minus det, den fælles plan holder fri (vagtens margen, mindst
2 A med vagten), minus huset (målerens prognose, ellers reserven) og en gæst, der lader, delt med de biler ved
husstandens andre ladere bag samme grænse, der lader i samme time. En bil, der er ude eller ikke skal lade, tager
ingen del. Er der plads til én bil ad gangen, skiftes de (over timen samme energi). Aldrig mere end bilen og laderen
kan. Det gælder også en bil alene bag en stram grænse: en bil på én fase ved 16 A bag 16 A, med huset på samme fase,
får ikke sine 16 A. Bilens perioder lægges ud ved dens del, så den fælles plan har de timer, den fik; holdes bilen
nede til ikke under sin del, følges perioderne, som de blev lagt. Grænsen og vagten går altid først. (28/12: to biler
bag 16 A valgte begge lørdag nat ved 11 kW; den ene ladede i aftentimerne til 2,14 kr./kWh, og med meget kørsel kom
hver bil 17 kWh for kort hjem.)

Uden Insight og uden en grænse på forsyningen er intet ændret; facit er uændret.

- Test: `tests/test_shared_fuse.py::test_two_cars_behind_16_a_with_insight_cost_no_more_per_kwh_and_are_not_short`
- Variant A: `tests/test_shared_fuse.py::test_the_room_is_shared_evenly_and_a_car_that_takes_less_leaves_the_rest`
- Variant A: `tests/test_shared_fuse.py::test_a_cars_share_of_the_supply_caps_what_each_hour_gives_it`
- Variant A: `tests/test_shared_fuse.py::test_each_cars_share_counts_the_cars_at_home_or_charging_the_house_the_margin_and_a_guest`
- Variant A: `tests/test_shared_fuse.py::test_a_car_alone_on_one_phase_behind_16_a_is_planned_at_the_room_it_has`
- Variant A: `tests/test_shared_fuse.py::test_with_the_guard_the_share_leaves_the_joint_plans_margin`
- Variant B: `tests/test_shared_fuse.py::test_one_week_plan_for_two_chargers_shares_the_room_and_each_car_has_its_need`
- Variant B: `tests/test_shared_fuse.py::test_a_cars_share_of_the_supply_caps_what_each_hour_gives_it`
- Variant B: `tests/test_shared_fuse.py::test_the_room_counts_the_house_the_margin_and_a_guest`
- Variant B: `tests/test_shared_fuse.py::test_a_car_alone_on_one_phase_behind_16_a_is_planned_at_the_room_it_has`
- Variant B: `tests/test_shared_fuse.py::test_with_the_guard_the_room_leaves_the_joint_plans_margin`

Variant B siger i stedet for "delt med de andre biler, der lader i samme time": "Ugeplanen lægger da bilerne ved alle
ladere bag grænsen i én plan: hver bils krav i tidsorden, så ønskerne, og ingen time får mere end grænsen giver."

## Henvisninger i de regler, der berøres (kun tilføjelser)

- **Regel 0, afsnittet om forsyningsgrænsen**, efter "Med Insight holder grænsen altid, huset først (2.5.0b92).":
  "Ugeplanen regner hver bil ved den del af grænsen, den kan få (regel 41)."
- **Regel 1**, efter "Holdes laderen nede for huset (forsyningsgrænsen), lægges opholdet ud igen ved den strøm, der
  er.": "Bag en grænse på forsyningen er opholdet lagt ud ved bilens del af grænsen; holdt nede til ikke under den
  følges perioderne (regel 41)."
- **Regel 11**, efter "Ugeplanen regner med bilens egen lærte ladehastighed, bånd for bånd, ...": "aldrig over den del
  af forsyningens grænse, bilen kan få i timen (regel 41)."

Når reglen er godkendt: et resumé i `RULES` i `scripts/build_site.py` (`tests/test_site.py`), og testene skrives ud for
reglen som ovenfor (`tests/test_planregler.py`).
