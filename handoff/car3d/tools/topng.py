"""Turn the raw pictures sprites.mjs wrote (.rgba + .json) into PNGs at their final size."""

import glob
import json
import os
import sys

from PIL import Image

folder = sys.argv[1]
for raw in glob.glob(os.path.join(folder, "*.rgba")):
    base = raw[:-5]
    with open(base + ".json") as file:
        meta = json.load(file)
    with open(raw, "rb") as file:
        im = Image.frombytes("RGBA", (meta["w"], meta["h"]), file.read())
    # resized in premultiplied space, so the edges do not darken
    im = im.convert("RGBa").resize(tuple(meta["to"]), Image.LANCZOS).convert("RGBA")
    im.save(base + ".png")
    os.remove(raw)
    os.remove(base + ".json")
