"""Procedural monster portraits — 256x256 rim-lit silhouettes on tinted vignettes.

Each monster gets a characterful geometric silhouette: the shape is drawn once
in its accent color slightly offset (rim light), then again in near-black on
top, with glowing eyes composited over. Run:  python tools/generate_portraits.py
"""

import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "portraits"
S = 256
CX, CY = S // 2, S // 2 + 14

BODY = (12, 11, 18)  # silhouette fill


def canvas(accent):
    img = Image.new("RGB", (S, S), (8, 8, 12))
    d = ImageDraw.Draw(img, "RGBA")
    for r, a in ((150, 26), (110, 36), (75, 46)):
        d.ellipse([CX - r, CY - 20 - r, CX + r, CY - 20 + r], fill=(*accent, a))
    return img.filter(ImageFilter.GaussianBlur(6))


def glow(img, x, y, r, color, alpha=230):
    g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    gd.ellipse([x - r * 2.6, y - r * 2.6, x + r * 2.6, y + r * 2.6], fill=(*color, alpha // 4))
    gd.ellipse([x - r, y - r, x + r, y + r], fill=(*color, alpha))
    g = g.filter(ImageFilter.GaussianBlur(2))
    img.paste(g, (0, 0), g)


def rim_draw(img, accent, draw_fn):
    """Draw silhouette twice: accent offset up-left (rim light), body on top."""
    for offset, color in ((-4, accent), (0, BODY)):
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        draw_fn(d, offset)
        if offset:
            layer = layer.filter(ImageFilter.GaussianBlur(2))
        img.paste(layer, (0, 0), layer)


def eyes(img, color, lx, ly, rx, ry, r=7, slant=0):
    for (x, y) in ((lx, ly), (rx, ry)):
        glow(img, x, y, r, color)
    if slant:
        d = ImageDraw.Draw(img, "RGBA")
        for (x, y) in ((lx, ly), (rx, ry)):
            sign = -1 if x < CX else 1
            d.polygon([(x - r - 2, y - r - 2 + (0 if sign < 0 else -4)),
                       (x + r + 2, y - r - 2 + (-4 if sign < 0 else 0)),
                       (x, y - r + 4)], fill=BODY)


def finish(img, rng):
    arr = np.asarray(img).astype(np.int16)
    noise = np.random.default_rng(rng.randint(0, 9999)).integers(-5, 6, arr.shape[:2])
    arr = np.clip(arr + noise[..., None], 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


# ---- per-monster silhouettes ---------------------------------------------- #
def goblin(d, o, chief=False):
    d.ellipse([CX - 52 + o, CY - 60 + o, CX + 52 + o, CY + 44 + o], fill=BODY)  # head
    d.polygon([(CX - 48 + o, CY - 26 + o), (CX - 118 + o, CY - 56 + o), (CX - 44 + o, CY + 4 + o)], fill=BODY)
    d.polygon([(CX + 48 + o, CY - 26 + o), (CX + 118 + o, CY - 56 + o), (CX + 44 + o, CY + 4 + o)], fill=BODY)
    d.polygon([(CX - 26 + o, CY + 36 + o), (CX + 26 + o, CY + 36 + o), (CX + o, CY + 66 + o)], fill=BODY)  # chin
    if chief:
        d.polygon([(CX - 40 + o, CY - 52 + o), (CX - 26 + o, CY - 96 + o), (CX - 12 + o, CY - 54 + o)], fill=BODY)
        d.polygon([(CX - 8 + o, CY - 58 + o), (CX + 6 + o, CY - 104 + o), (CX + 20 + o, CY - 58 + o)], fill=BODY)
        d.polygon([(CX + 24 + o, CY - 52 + o), (CX + 38 + o, CY - 92 + o), (CX + 50 + o, CY - 50 + o)], fill=BODY)


def wolf(d, o):
    d.polygon([(CX - 90 + o, CY + 10 + o), (CX - 20 + o, CY - 50 + o), (CX + 40 + o, CY - 44 + o),
               (CX + 96 + o, CY + 4 + o), (CX + 60 + o, CY + 22 + o), (CX - 30 + o, CY + 34 + o)], fill=BODY)  # muzzle right
    d.polygon([(CX - 20 + o, CY - 46 + o), (CX - 34 + o, CY - 100 + o), (CX + 6 + o, CY - 52 + o)], fill=BODY)
    d.polygon([(CX + 8 + o, CY - 48 + o), (CX + 6 + o, CY - 92 + o), (CX + 38 + o, CY - 46 + o)], fill=BODY)
    d.polygon([(CX + 60 + o, CY + 6 + o), (CX + 96 + o, CY + 4 + o), (CX + 70 + o, CY + 16 + o)], fill=(30, 28, 38))  # jaw


def cave_bat(d, o):
    d.ellipse([CX - 26 + o, CY - 40 + o, CX + 26 + o, CY + 30 + o], fill=BODY)
    d.polygon([(CX - 18 + o, CY - 36 + o), (CX - 30 + o, CY - 66 + o), (CX - 2 + o, CY - 40 + o)], fill=BODY)
    d.polygon([(CX + 18 + o, CY - 36 + o), (CX + 30 + o, CY - 66 + o), (CX + 2 + o, CY - 40 + o)], fill=BODY)
    for sign in (-1, 1):  # webbed wings
        pts = [(CX + sign * 20 + o, CY - 20 + o)]
        for i in range(4):
            pts.append((CX + sign * (48 + i * 22) + o, CY - 46 + i * 8 + o))
            pts.append((CX + sign * (40 + i * 22) + o, CY + 4 + i * 10 + o))
        d.polygon(pts, fill=BODY)


def skeleton(d, o):
    bone = (208, 204, 190) if o == 0 else (240, 240, 235)
    d.ellipse([CX - 46 + o, CY - 66 + o, CX + 46 + o, CY + 22 + o], fill=bone)
    d.rectangle([CX - 30 + o, CY + 8 + o, CX + 30 + o, CY + 44 + o], fill=bone)
    for i in range(4):
        x = CX - 24 + i * 16
        d.rectangle([x + o, CY + 12 + o, x + 8 + o, CY + 40 + o], fill=(90, 88, 80))
    d.ellipse([CX - 30 + o, CY - 34 + o, CX - 4 + o, CY - 6 + o], fill=(15, 14, 20))
    d.ellipse([CX + 4 + o, CY - 34 + o, CX + 30 + o, CY - 6 + o], fill=(15, 14, 20))
    d.polygon([(CX - 7 + o, CY - 2 + o), (CX + 7 + o, CY - 2 + o), (CX + o, CY + 10 + o)], fill=(15, 14, 20))


def spider(d, o):
    d.ellipse([CX - 34 + o, CY - 20 + o, CX + 34 + o, CY + 52 + o], fill=BODY)  # abdomen
    d.ellipse([CX - 22 + o, CY - 48 + o, CX + 22 + o, CY - 4 + o], fill=BODY)  # head
    for sign in (-1, 1):
        for i in range(4):
            x0 = CX + sign * 22
            y0 = CY - 10 + i * 12
            d.line([x0 + o, y0 + o, x0 + sign * 52 + o, y0 - 34 + i * 6 + o,
                    x0 + sign * 84 + o, y0 + 14 + i * 8 + o], fill=BODY, width=7)


def troll(d, o):
    d.ellipse([CX - 78 + o, CY - 30 + o, CX + 78 + o, CY + 74 + o], fill=BODY)  # hunched mass
    d.ellipse([CX - 46 + o, CY - 72 + o, CX + 46 + o, CY + 20 + o], fill=BODY)  # head
    d.polygon([(CX - 34 + o, CY + 6 + o), (CX + 34 + o, CY + 6 + o),
               (CX + 40 + o, CY + 30 + o), (CX - 40 + o, CY + 30 + o)], fill=(28, 26, 36))  # jaw
    for x in (-22, 22):  # tusks
        d.polygon([(CX + x - 6 + o, CY + 26 + o), (CX + x + 6 + o, CY + 26 + o), (CX + x + o, CY + 6 + o)],
                  fill=(220, 214, 190))


def guardian(d, o):
    d.polygon([(CX - 60 + o, CY + 70 + o), (CX - 40 + o, CY - 60 + o), (CX + o, CY - 92 + o),
               (CX + 40 + o, CY - 60 + o), (CX + 60 + o, CY + 70 + o)], fill=BODY)  # robed sentinel
    d.ellipse([CX - 30 + o, CY - 64 + o, CX + 30 + o, CY - 4 + o], fill=(6, 6, 12))  # hood void


def moon_warden(d, o):
    """The Guardian's lesser kin: a slighter sentinel holding a lunar lance."""
    d.polygon([(CX - 44 + o, CY + 70 + o), (CX - 30 + o, CY - 40 + o),
               (CX + o, CY - 70 + o), (CX + 30 + o, CY - 40 + o),
               (CX + 44 + o, CY + 70 + o)], fill=BODY)          # robed body
    d.ellipse([CX - 22 + o, CY - 46 + o, CX + 22 + o, CY - 2 + o],
              fill=(6, 6, 12))                                   # hood void
    d.line([CX + 52 + o, CY - 86 + o, CX + 30 + o, CY + 74 + o],
           fill=(150, 160, 220), width=5)                        # lance haft
    d.polygon([(CX + 52 + o, CY - 96 + o), (CX + 60 + o, CY - 74 + o),
               (CX + 44 + o, CY - 74 + o)], fill=(210, 225, 255))  # lance head


def rat(d, o):
    d.polygon([(CX - 96 + o, CY + 16 + o), (CX - 30 + o, CY - 34 + o), (CX + 40 + o, CY - 38 + o),
               (CX + 80 + o, CY - 10 + o), (CX + 96 + o, CY + 10 + o), (CX - 20 + o, CY + 36 + o)], fill=BODY)
    d.polygon([(CX + 10 + o, CY - 34 + o), (CX + 22 + o, CY - 70 + o), (CX + 46 + o, CY - 34 + o)], fill=BODY)
    d.arc([CX - 150 + o, CY - 10 + o, CX - 40 + o, CY + 90 + o], 300, 90, fill=BODY, width=8)  # tail
    for i in range(3):  # whiskers
        d.line([CX + 80 + o, CY - 4 + i * 6 + o, CX + 130 + o, CY - 14 + i * 10 + o], fill=(120, 118, 128), width=2)


def bandit(d, o):
    d.polygon([(CX - 54 + o, CY + 70 + o), (CX - 44 + o, CY - 44 + o), (CX + o, CY - 78 + o),
               (CX + 44 + o, CY - 44 + o), (CX + 54 + o, CY + 70 + o)], fill=BODY)  # hood
    d.ellipse([CX - 30 + o, CY - 46 + o, CX + 30 + o, CY + 18 + o], fill=(24, 20, 26))  # face shadow
    d.rectangle([CX - 30 + o, CY - 6 + o, CX + 30 + o, CY + 18 + o], fill=(50, 34, 30))  # mask


def wraith(d, o):
    d.polygon([(CX - 44 + o, CY - 20 + o), (CX + o, CY - 88 + o), (CX + 44 + o, CY - 20 + o),
               (CX + 30 + o, CY + 30 + o), (CX + 46 + o, CY + 78 + o), (CX + 12 + o, CY + 48 + o),
               (CX - 12 + o, CY + 84 + o), (CX - 30 + o, CY + 34 + o), (CX - 46 + o, CY + 70 + o)],
              fill=BODY)  # tattered wisp
    d.ellipse([CX - 26 + o, CY - 56 + o, CX + 26 + o, CY + 2 + o], fill=(5, 6, 12))


def frost_warden(d, o):
    d.polygon([(CX - 56 + o, CY + 74 + o), (CX - 44 + o, CY - 40 + o), (CX + o, CY - 66 + o),
               (CX + 44 + o, CY - 40 + o), (CX + 56 + o, CY + 74 + o)], fill=BODY)  # armored bulk
    for x, h in ((-38, 40), (-14, 58), (14, 58), (38, 40)):  # icicle crown
        d.polygon([(CX + x - 8 + o, CY - 50 + o), (CX + x + 8 + o, CY - 50 + o), (CX + x + o, CY - 50 - h + o)],
                  fill=(150, 200, 230))
    d.rectangle([CX - 30 + o, CY - 40 + o, CX + 30 + o, CY + 4 + o], fill=(6, 8, 16))  # visor slit area


def bog_lurker(d, o):
    d.ellipse([CX - 70 + o, CY - 26 + o, CX + 70 + o, CY + 80 + o], fill=BODY)  # humped mass
    for i in range(9):  # dripping weeds
        x = CX - 60 + i * 15
        d.line([x + o, CY + 30 + o, x + random.randint(-4, 4) + o, CY + 78 + random.randint(0, 18) + o],
               fill=(26, 40, 28), width=4)
    d.ellipse([CX - 40 + o, CY - 44 + o, CX + 40 + o, CY + 10 + o], fill=BODY)


def marsh_wisp(d, o):
    if o == 0:
        d.ellipse([CX - 20, CY - 36, CX + 20, CY + 4], fill=(210, 245, 190))
    for i in range(5):
        a = -math.pi / 2 + (i - 2) * 0.5
        x2 = CX + int(90 * math.cos(a + math.pi))
        y2 = CY + int(70 * math.sin(a + math.pi)) + 30
        d.line([CX + o, CY - 12 + o, x2 + o, y2 + o], fill=(120, 200, 120), width=3)


def crypt_shade(d, o):
    d.polygon([(CX - 34 + o, CY + 84 + o), (CX - 30 + o, CY - 50 + o), (CX + o, CY - 96 + o),
               (CX + 30 + o, CY - 50 + o), (CX + 34 + o, CY + 84 + o)], fill=BODY)  # tall thin shadow
    for x in (-22, -8, 8, 22):  # tattered crown spikes
        d.polygon([(CX + x - 5 + o, CY - 74 + o), (CX + x + 5 + o, CY - 74 + o), (CX + x + o, CY - 100 + o)],
                  fill=BODY)


def drowned_king(d, o):
    bone = (150, 160, 145) if o == 0 else (190, 205, 190)
    d.polygon([(CX - 60 + o, CY + 84 + o), (CX - 48 + o, CY - 30 + o), (CX + o, CY - 56 + o),
               (CX + 48 + o, CY - 30 + o), (CX + 60 + o, CY + 84 + o)], fill=BODY)  # robes
    d.ellipse([CX - 34 + o, CY - 78 + o, CX + 34 + o, CY - 8 + o], fill=bone)  # skull
    d.ellipse([CX - 22 + o, CY - 54 + o, CX - 4 + o, CY - 34 + o], fill=(10, 14, 12))
    d.ellipse([CX + 4 + o, CY - 54 + o, CX + 22 + o, CY - 34 + o], fill=(10, 14, 12))
    for x in (-26, -9, 9, 26):  # golden crown
        d.polygon([(CX + x - 7 + o, CY - 72 + o), (CX + x + 7 + o, CY - 72 + o), (CX + x + o, CY - 96 + o)],
                  fill=(160, 130, 60))
    d.rectangle([CX - 30 + o, CY - 76 + o, CX + 30 + o, CY - 66 + o], fill=(160, 130, 60))


# ---- registry -------------------------------------------------------------- #
def spec(accent, draw_fn, eye_color=None, eye_pos=None, eye_r=7, slant=0):
    return {"accent": accent, "draw": draw_fn, "eye_color": eye_color or accent,
            "eyes": eye_pos, "eye_r": eye_r, "slant": slant}


PORTRAITS = {
    "goblin": spec((120, 200, 90), lambda d, o: goblin(d, o), (240, 250, 140),
                   (CX - 22, CY - 12, CX + 22, CY - 12), 8, slant=1),
    "goblin_chief": spec((220, 90, 60), lambda d, o: goblin(d, o, chief=True), (255, 180, 90),
                         (CX - 22, CY - 12, CX + 22, CY - 12), 8, slant=1),
    "wolf": spec((150, 170, 210), wolf, (250, 210, 100), (CX - 2, CY - 26, CX + 26, CY - 24), 6),
    "cave_bat": spec((140, 120, 255), cave_bat, (255, 120, 120), (CX - 10, CY - 16, CX + 10, CY - 16), 5),
    "skeleton": spec((180, 200, 220), skeleton, (140, 220, 255), (CX - 17, CY - 20, CX + 17, CY - 20), 6),
    "shadow_spider": spec((190, 120, 255), spider, (235, 120, 255), (CX - 10, CY - 30, CX + 10, CY - 30), 5),
    "cave_troll": spec((160, 140, 110), troll, (250, 190, 90), (CX - 18, CY - 32, CX + 18, CY - 32), 7),
    "moon_guardian": spec((190, 200, 255), guardian, (210, 225, 255), (CX - 13, CY - 34, CX + 13, CY - 34), 7),
    "moon_warden": spec((170, 185, 250), moon_warden, (200, 215, 255), (CX - 10, CY - 26, CX + 10, CY - 26), 5),
    "giant_rat": spec((170, 150, 140), rat, (255, 140, 100), (CX + 6, CY - 18, CX + 30, CY - 16), 5),
    "bandit_thug": spec((200, 90, 90), bandit, (255, 210, 130), (CX - 14, CY - 20, CX + 14, CY - 20), 6),
    "frost_wraith": spec((150, 220, 255), wraith, (170, 235, 255), (CX - 12, CY - 30, CX + 12, CY - 30), 6),
    "frost_warden": spec((170, 230, 255), frost_warden, (190, 240, 255), (CX - 15, CY - 18, CX + 15, CY - 18), 7),
    "bog_lurker": spec((140, 210, 120), bog_lurker, (200, 255, 140), (CX - 18, CY - 18, CX + 18, CY - 18), 7),
    "marsh_wisp": spec((170, 240, 150), marsh_wisp, (230, 255, 200), (CX - 8, CY - 18, CX + 8, CY - 18), 4),
    "crypt_shade": spec((120, 235, 170), crypt_shade, (140, 255, 190), (CX - 12, CY - 60, CX + 12, CY - 60), 6),
    "drowned_king": spec((130, 220, 170), drowned_king, (140, 255, 190), (CX - 13, CY - 44, CX + 13, CY - 44), 7),
}


def make(monster_id):
    p = PORTRAITS.get(monster_id)
    rng = random.Random(hash(monster_id) & 0xFFFFFFFF)
    if p is None:  # fallback: hooded unknown
        p = spec((160, 160, 190), bandit, (240, 240, 255), (CX - 14, CY - 20, CX + 14, CY - 20), 6)
    img = canvas(p["accent"])
    rim_draw(img, p["accent"], p["draw"])
    if p["eyes"]:
        lx, ly, rx, ry = p["eyes"]
        eyes(img, p["eye_color"], lx, ly, rx, ry, p["eye_r"], p["slant"])
    return finish(img, rng)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for mid in PORTRAITS:
        make(mid).save(OUT / f"{mid}.png", optimize=True)
        print(f"  {mid}.png")
    # contact sheet for quick review
    ids = list(PORTRAITS)
    cols = 4
    rows = (len(ids) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * S, rows * S), (5, 5, 8))
    for i, mid in enumerate(ids):
        sheet.paste(Image.open(OUT / f"{mid}.png"), ((i % cols) * S, (i // cols) * S))
    sheet.save(ROOT / "tools" / "_portrait_sheet.png")
    print(f"Done: {len(ids)} portraits -> {OUT}")


if __name__ == "__main__":
    main()
