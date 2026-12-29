# Forslag (svaghed 1): ugeplanen regner med den del af forsyningens grænse, bilen kan få

Kun et forslag til brugerens godkendelse. `PLANREGLER.md` er ikke ændret. Brugeren valgte 29/12 "Andel" (variant A),
udgivet i samme beta som svaghed 2. Grenen `fix12-fuse` (oven på `fix12-combined`) retter de fejl, en uafhængig
gennemgang fandt i andelen (S1-S4, M1, M5).

## Hvad er galt i dag

Med Insight laves ugeplanen for hver lader for sig (`insight.groups()`), og hver bil regnes ved sin fulde effekt
(`household.vehicle_power`), uden grænsen på forsyningen og uden den anden lader. To biler bag 16 A vælger begge den
samme billigste nat ved 11 kW. Den fælles plan under grænsen kan kun give hver omkring halvdelen; resten går i de timer,
ugeplanen ikke gav bilen (en blød `avoid`), og de er tit dyre (aftenen før afgang). Ugen gennem integrationen
(16 A, uden måler): 1,00 kr./kWh med Insight mod 0,79 uden.

## Forslag til ny regel

### Regel 41 – Ugeplanen regner med den del af forsyningens grænse, bilen kan få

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

Uden Insight og uden en grænse på forsyningen er intet ændret; facit er uændret.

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

## Henvisninger i de regler, der berøres (kun tilføjelser)

- **Regel 0, afsnittet om forsyningsgrænsen**, efter "Med Insight holder grænsen altid, huset først (2.5.0b92).":
  "Ugeplanen regner hver bil ved den del af grænsen, den kan få (regel 41)."
- **Regel 1**, efter "Holdes laderen nede for huset (forsyningsgrænsen), lægges opholdet ud igen ved den strøm, der
  er.": "Bag en grænse på forsyningen er hver time af opholdet lagt ud ved bilens del af grænsen i den time; holdt nede
  til ikke under den følges perioderne (regel 41)."
- **Regel 11**, efter "Ugeplanen regner med bilens egen lærte ladehastighed, bånd for bånd, ...": "aldrig over den del
  af forsyningens grænse, bilen kan få i timen, regnet i batteriet med samme hastighed (regel 41)."

Når reglen er godkendt: et resumé i `RULES` i `scripts/build_site.py` (`tests/test_site.py`), og testene skrives ud for
reglen som ovenfor (`tests/test_planregler.py`).
