# The 5 themes (approved by the user 2026-11-22): build them into the app

Design: https://claude.ai/artifact/3W4tQg5WTeYw7t3YrjLjna (source: `design-template.dc.html`, the object `T`
in its script holds every colour: page, card, well, line, line2, ink, ink2, acc, accInk, onAcc, b (second car),
title, sky[3], glow, radius, for day and for night).

## The rule the user set
**No function may be removed.** The themes change colours, the sky, the tint of the street scene and the tops.
Every page, sheet and control stays as it is in the app (2.5.0b61): the quick menu's three panels (Charge now with
its switch, slider and presets; Climate with the car, the temperature, Start climate and For departure; Ready by
with today/tomorrow, From, the times, Auto/Fixed, the climate and the save button), the profile's six tiles, More
(Guest, History, The house's day), the week editor (Ready by, Target, Applies, Climate with its temperature, the
result line), Drejeskiven, Husets hjul, Husets ur. The design's sheets are simplified pictures: the app's own are kept.

## What to build
1. Five themes, each with a day and a night palette: Nordlys (default), Sand, Grafit, Fjord, Skumring. By day the
   cards are light and the ink dark; by night dark. The page follows the sun ("Følg solen"), or always day / night.
   They replace the themes Auto/Lys/Mørk/Himmel of the look "evp" (`X_THEMES`, the `--x-*` tokens).
2. The sky of the tops is the theme's (`sky[3]` + `glow`), never the saturated light blue.
3. The street scene (vjSky, vjStreet, the clay house) is tinted to the theme. `scene-tint.json` has the hue/saturation
   map per theme and light, and `render-scenes.mjs` shows the mapping (non-warm colours take the theme's hue; lamps,
   windows and tail lights keep theirs; the green wires take the accent's hue). In the app this should be done where
   the colours are chosen (pass a palette to vjSky/vjStreet/CLAY), not by walking the DOM.
4. One top for every sub page (Biler, a car, Læring, Gæst, Historik, a charger): the same height and places for
   brand, title and line; the camera gone in to the cars in the drive, the road and its traffic continuing behind
   the first (glass) card. A car's page goes in to that car. Forside and Huset keep the big top.
5. Huset: the camera frames the house and its labels together; every label keeps 16 px to the edge (the user's
   picture showed labels cut off at the left). "Move things" is a small round button.
