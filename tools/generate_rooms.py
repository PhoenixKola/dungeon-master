"""Procedural scene art generator — paints a 1024x512 banner for every room.

Layered dark-fantasy matte-painting style built from code: gradient skies,
a glowing moon, jagged silhouette ridges, pine layers, fog banks, per-room
props (houses, forges, gates, crypts...), then vignette + film grain so the
layers read as one painted image. Run:  python tools/generate_rooms.py
"""

import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "images" / "rooms"
W, H = 1024, 512

# --------------------------------------------------------------------------- #
#  Biome palettes: sky_top, sky_bottom, far, mid, near, accent(glow)
# --------------------------------------------------------------------------- #
PALETTES = {
    "village": ((24, 30, 58), (58, 52, 74), (34, 36, 60), (24, 26, 46), (14, 15, 30), (255, 196, 110)),
    "forest": ((10, 20, 34), (26, 44, 52), (18, 34, 44), (12, 24, 33), (6, 13, 19), (150, 220, 190)),
    "cave": ((8, 8, 16), (18, 14, 30), (26, 20, 42), (16, 12, 28), (8, 6, 16), (140, 120, 255)),
    "mystic": ((16, 12, 40), (44, 28, 72), (34, 24, 60), (24, 16, 44), (12, 8, 24), (196, 170, 255)),
    "frost": ((14, 24, 44), (60, 90, 120), (52, 76, 104), (36, 54, 78), (20, 30, 46), (170, 230, 255)),
    "marsh": ((14, 22, 20), (36, 52, 38), (28, 42, 32), (18, 30, 22), (9, 16, 12), (150, 235, 130)),
    "crypt": ((10, 12, 12), (26, 32, 30), (30, 38, 36), (20, 26, 24), (10, 13, 13), (120, 235, 170)),
    "ember": ((20, 12, 12), (52, 30, 24), (40, 24, 20), (28, 16, 14), (14, 8, 8), (255, 150, 70)),
}


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def base_canvas(pal):
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        c = lerp(pal[0], pal[1], (y / H) ** 1.2)
        for x in range(W):
            px[x, y] = c
    return img


def add_stars(img, rng, count=140, max_y=0.55):
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(count):
        x, y = rng.randint(0, W), rng.randint(0, int(H * max_y))
        b = rng.randint(90, 220)
        r = rng.choice([1, 1, 1, 2])
        d.ellipse([x, y, x + r, y + r], fill=(b, b, min(255, b + 20), rng.randint(120, 230)))


def add_moon(img, pal, rng, cx=None, cy=None, radius=46):
    cx = cx if cx is not None else rng.randint(int(W * 0.62), int(W * 0.86))
    cy = cy if cy is not None else rng.randint(70, 130)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for r, a in ((radius * 3.2, 26), (radius * 2.2, 40), (radius * 1.5, 60)):
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*pal[5], a))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    img.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(235, 238, 228))
    # craters
    for _ in range(4):
        ox, oy = rng.randint(-radius // 2, radius // 2), rng.randint(-radius // 2, radius // 2)
        cr = rng.randint(4, 9)
        d.ellipse([cx + ox - cr, cy + oy - cr, cx + ox + cr, cy + oy + cr], fill=(210, 214, 205, 160))
    return cx, cy


def ridge(img, y_base, amp, color, rng, blur=0, rough=7):
    """Jagged mountain/hill silhouette across the full width."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = [(0, H)]
    y = y_base + rng.randint(-amp // 3, amp // 3)
    x = 0
    while x < W:
        pts.append((x, y))
        x += rng.randint(30, 90)
        y = max(60, min(H - 40, y + rng.randint(-amp, amp) // rough * rough))
    pts += [(W, y), (W, H)]
    d.polygon(pts, fill=(*color, 255))
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.paste(layer, (0, 0), layer)


def pines(img, y_base, color, rng, n=26, hmin=40, hmax=120, dead=False):
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(n):
        x = rng.randint(-10, W + 10)
        h = rng.randint(hmin, hmax)
        w = h // rng.choice([3, 4])
        if dead:  # bare trunks with a few crooked branches
            d.line([x, y_base, x, y_base - h], fill=(*color, 255), width=max(2, h // 22))
            for i in range(3):
                by = y_base - h * (0.45 + 0.18 * i)
                bl = h // rng.randint(3, 5)
                d.line([x, by, x + rng.choice([-bl, bl]), by - bl // 2], fill=(*color, 255), width=2)
        else:  # layered triangle pine
            for i in range(3):
                t = i / 3
                yw = int(w * (1 - t * 0.5))
                ty = y_base - int(h * t * 0.55)
                d.polygon([(x - yw, ty), (x + yw, ty), (x, ty - int(h * 0.55))], fill=(*color, 255))
            d.rectangle([x - 2, y_base - 6, x + 2, y_base], fill=(*color, 255))


def fog_band(img, y, thickness, alpha, tint=(210, 220, 235)):
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(band)
    d.rectangle([-20, y, W + 20, y + thickness], fill=(*tint, alpha))
    band = band.filter(ImageFilter.GaussianBlur(22))
    img.paste(band, (0, 0), band)


def water(img, y, pal, rng, moon_x=None):
    d = ImageDraw.Draw(img, "RGBA")
    for yy in range(y, H):
        t = (yy - y) / max(1, H - y)
        c = lerp(lerp(pal[0], pal[1], 0.7), (8, 10, 18), t * 0.6)
        d.line([(0, yy), (W, yy)], fill=c)
    for _ in range(90):  # streak highlights
        x = rng.randint(0, W)
        yy = rng.randint(y + 4, H - 4)
        ln = rng.randint(8, 60)
        a = max(10, 70 - (yy - y) // 3)
        d.line([x, yy, x + ln, yy], fill=(*pal[5], a))
    if moon_x:
        for yy in range(y + 2, H, 3):
            wdt = rng.randint(10, 46)
            a = max(0, 90 - (yy - y))
            if a:
                d.line([moon_x - wdt // 2, yy, moon_x + wdt // 2, yy], fill=(235, 238, 228, a))


def ground(img, base, pal):
    """Ground plane with a soft gradient so it isn't a black void."""
    d = ImageDraw.Draw(img)
    top = lerp(pal[3], pal[4], 0.35)
    for y in range(base, H):
        t = (y - base) / max(1, H - base)
        d.line([(0, y), (W, y)], fill=lerp(top, pal[4], t))


def glow_dot(img, x, y, r, color, alpha=170):
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    gd.ellipse([x - r * 2.4, y - r * 2.4, x + r * 2.4, y + r * 2.4], fill=(*color, alpha // 4))
    gd.ellipse([x - r, y - r, x + r, y + r], fill=(*color, alpha))
    g = g.filter(ImageFilter.GaussianBlur(3))
    img.paste(g, (0, 0), g)


def snowfall(img, rng, n=160):
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(n):
        x, y = rng.randint(0, W), rng.randint(0, H)
        r = rng.choice([1, 1, 2])
        d.ellipse([x, y, x + r, y + r], fill=(240, 246, 255, rng.randint(90, 200)))


def fireflies(img, rng, color, n=26, y_min=0.55):
    for _ in range(n):
        glow_dot(img, rng.randint(0, W), rng.randint(int(H * y_min), H - 30),
                 rng.choice([1, 2, 2, 3]), color, alpha=rng.randint(120, 220))


def vignette_grain(img, rng, edge_dark=0.35, grain=6):
    # gentle corner-only vignette: full brightness in the frame, fading at edges
    mask = Image.new("L", (W, H), int(255 * (1 - edge_dark)))
    md = ImageDraw.Draw(mask)
    md.ellipse([-W * 0.18, -H * 0.30, W * 1.18, H * 1.30], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(140))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    img = Image.composite(img, black, mask)
    # grain
    arr = np.asarray(img).astype(np.int16)
    noise = np.random.default_rng(rng.randint(0, 9999)).integers(-grain, grain + 1, arr.shape[:2])
    arr = np.clip(arr + noise[..., None], 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


# --------------------------------------------------------------------------- #
#  Props
# --------------------------------------------------------------------------- #
def house(d, img, x, y, w, h, color, accent, rng, lit=True):
    d.rectangle([x, y - h, x + w, y], fill=color)
    d.polygon([(x - w * 0.12, y - h), (x + w * 1.12, y - h), (x + w * 0.5, y - h - w * 0.5)], fill=color)
    if lit:
        wx = x + rng.randint(w // 5, w // 2)
        glow_dot(img, wx + 7, y - h // 2, 7, accent, 210)
        d.rectangle([wx, y - h // 2 - 7, wx + 14, y - h // 2 + 7], fill=accent)


def tower(d, x, y, w, h, color, broken=True):
    d.rectangle([x, y - h, x + w, y], fill=color)
    if broken:
        d.polygon([(x, y - h), (x + w * 0.3, y - h - 18), (x + w * 0.55, y - h + 6),
                   (x + w * 0.8, y - h - 12), (x + w, y - h)], fill=color)
    else:
        for i in range(4):
            d.rectangle([x + i * w // 4, y - h - 10, x + i * w // 4 + w // 8, y - h], fill=color)


def gate(d, img, cx, y, accent):
    d.rectangle([cx - 130, y - 240, cx - 90, y], fill=(16, 14, 30))
    d.rectangle([cx + 90, y - 240, cx + 130, y], fill=(16, 14, 30))
    d.pieslice([cx - 130, y - 330, cx + 130, y - 130], 180, 360, fill=(16, 14, 30))
    d.pieslice([cx - 96, y - 300, cx + 96, y - 156], 180, 360, fill=(8, 7, 16))
    d.rectangle([cx - 96, y - 228, cx + 96, y], fill=(8, 7, 16))
    glow_dot(img, cx, y - 130, 10, accent, 230)  # keyhole pulse


def shrine(d, img, cx, y, color, accent):
    for ox in (-90, 90):
        d.rectangle([cx + ox - 14, y - 150, cx + ox + 14, y], fill=color)
        d.ellipse([cx + ox - 18, y - 168, cx + ox + 18, y - 136], fill=color)
    d.rectangle([cx - 118, y - 172, cx + 118, y - 148], fill=color)
    d.rectangle([cx - 40, y - 60, cx + 40, y], fill=color)
    glow_dot(img, cx, y - 90, 16, accent, 200)


def pedestal(d, img, cx, y, color, accent):
    d.polygon([(cx - 46, y), (cx + 46, y), (cx + 30, y - 60), (cx - 30, y - 60)], fill=color)
    beam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    bd.polygon([(cx - 26, y - 60), (cx + 26, y - 60), (cx + 60, 0), (cx - 60, 0)], fill=(*accent, 40))
    beam = beam.filter(ImageFilter.GaussianBlur(6))
    img.paste(beam, (0, 0), beam)
    glow_dot(img, cx, y - 92, 14, accent, 240)


def web(d, cx, cy, r, rng):
    for i in range(8):
        a = i * math.pi / 4
        d.line([cx, cy, cx + r * math.cos(a), cy + r * math.sin(a)], fill=(200, 205, 215, 90), width=1)
    for rr in range(r // 4, r, r // 4):
        pts = [(cx + rr * math.cos(i * math.pi / 4), cy + rr * math.sin(i * math.pi / 4)) for i in range(9)]
        d.line(pts, fill=(200, 205, 215, 70), width=1)


def crystals(d, img, y, accent, rng, n=7):
    for _ in range(n):
        x = rng.randint(40, W - 40)
        h = rng.randint(24, 80)
        w2 = h // 4
        d.polygon([(x - w2, y), (x + w2, y), (x, y - h)], fill=(*accent, 200))
        glow_dot(img, x, y - h // 2, w2, accent, 90)


def gravestones(d, y, color, rng, n=8):
    for _ in range(n):
        x = rng.randint(30, W - 60)
        w2, h = rng.randint(12, 20), rng.randint(26, 44)
        tilt = rng.randint(-6, 6)
        d.polygon([(x, y), (x + w2 * 2, y), (x + w2 * 2 + tilt, y - h), (x + w2 + tilt, y - h - w2),
                   (x + tilt, y - h)], fill=color)


def reeds(d, y, color, rng, n=90):
    for _ in range(n):
        x = rng.randint(0, W)
        h = rng.randint(14, 46)
        d.line([x, y, x + rng.randint(-4, 4), y - h], fill=(*color, 230), width=1)


def campfire(d, img, x, y, accent):
    for ox in (-10, 0, 10):
        d.line([x + ox - 8, y, x + ox + 8, y - 6], fill=(30, 22, 18), width=4)
    glow_dot(img, x, y - 14, 9, accent, 240)
    glow_dot(img, x, y - 24, 5, (255, 230, 150), 200)


# --------------------------------------------------------------------------- #
#  Scene recipes
# --------------------------------------------------------------------------- #
def scene_outdoor(pal, rng, *, ridges=2, tree_rows=2, moon=True, water_y=None,
                  dead_trees=False, snow=False, flies=None, props=None):
    img = base_canvas(pal)
    add_stars(img, rng)
    moon_x = None
    if moon:
        moon_x, _ = add_moon(img, pal, rng)
    base = int(H * 0.66)
    if ridges >= 1:
        ridge(img, base - 120, 60, pal[2], rng, blur=3)
    if ridges >= 2:
        ridge(img, base - 60, 46, pal[3], rng, blur=1)
    fog_band(img, base - 60, 46, 60)
    if tree_rows >= 1:
        pines(img, base + 6, pal[3], rng, n=20, hmin=50, hmax=110, dead=dead_trees)
    ground(img, base, pal)
    d = ImageDraw.Draw(img, "RGBA")
    if water_y:
        water(img, water_y, pal, rng, moon_x)
    if props:
        props(d, img, rng, base)
    if tree_rows >= 2:
        pines(img, H - 8, pal[4], rng, n=14, hmin=90, hmax=200, dead=dead_trees)
    fog_band(img, base + 30, 40, 34)
    if snow:
        snowfall(img, rng)
    if flies:
        fireflies(img, rng, flies)
    return img


def scene_interior(pal, rng, *, light_x=None, light_color=None, arch=True, props=None):
    img = base_canvas(pal)
    d = ImageDraw.Draw(img, "RGBA")
    base = int(H * 0.74)
    # back wall texture: faint stone blocks
    for _ in range(40):
        x, y = rng.randint(0, W), rng.randint(0, base)
        bw, bh = rng.randint(40, 90), rng.randint(20, 36)
        d.rectangle([x, y, x + bw, y + bh], outline=(*lerp(pal[1], (255, 255, 255), 0.05), 36))
    if arch:
        d.pieslice([W * 0.2, -H * 0.55, W * 0.8, H * 0.7], 180, 360, fill=(0, 0, 0, 60))
    ground(img, base, pal)
    lc = light_color or pal[5]
    lx = light_x or W // 2
    glow_dot(img, lx, base - 120, 26, lc, 150)
    if props:
        props(d, img, rng, base)
    fog_band(img, base - 20, 40, 26)
    return img


def scene_cave(pal, rng, *, crystal=False, props=None, accent=None):
    img = base_canvas(pal)
    d = ImageDraw.Draw(img, "RGBA")
    base = int(H * 0.72)
    ridge(img, base - 90, 60, pal[2], rng, blur=2)
    # stalactites
    for _ in range(16):
        x = rng.randint(0, W)
        h = rng.randint(30, 120)
        w2 = rng.randint(10, 26)
        d.polygon([(x - w2, 0), (x + w2, 0), (x, h)], fill=pal[3])
    ground(img, base, pal)
    for _ in range(10):  # stalagmites
        x = rng.randint(0, W)
        h = rng.randint(20, 70)
        w2 = rng.randint(8, 20)
        d.polygon([(x - w2, base + 10), (x + w2, base + 10), (x, base + 10 - h)], fill=pal[3])
    if crystal:
        crystals(d, img, base + 8, accent or pal[5], rng)
    if props:
        props(d, img, rng, base)
    fog_band(img, base - 30, 50, 30)
    return img


# Per-room recipes -----------------------------------------------------------
def make_room(room_id, rng):
    P = PALETTES

    if room_id == "village_square":
        def props(d, img, r, base):
            house(d, img, 80, base + 30, 130, 100, P["village"][3], P["village"][5], r)
            house(d, img, 700, base + 24, 150, 110, P["village"][3], P["village"][5], r)
            house(d, img, 880, base + 30, 120, 90, P["village"][4], P["village"][5], r)
            # well
            d.rectangle([460, base - 10, 560, base + 26], fill=P["village"][4])
            d.polygon([(450, base - 10), (570, base - 10), (510, base - 60)], fill=P["village"][4])
            campfire(d, img, 300, base + 40, P["village"][5])
        return scene_outdoor(P["village"], rng, tree_rows=1, props=props)

    if room_id == "merchant_shop":
        def props(d, img, r, base):
            d.rectangle([120, base - 140, 420, base + 20], fill=(30, 24, 20))  # shelves
            for row in range(3):
                y = base - 120 + row * 44
                d.rectangle([130, y, 410, y + 6], fill=(52, 40, 30))
                for i in range(r.randint(4, 6)):
                    x = 140 + i * 46
                    d.rectangle([x, y - 22, x + 22, y], fill=lerp((70, 55, 40), P["village"][5], r.random() * 0.4))
            d.rectangle([600, base - 40, 900, base + 30], fill=(40, 30, 22))  # counter
            glow_dot(img, 750, base - 130, 18, (255, 200, 120), 170)  # lantern
        return scene_interior(P["village"], rng, light_color=(255, 200, 120), props=props)

    if room_id == "smithy":
        def props(d, img, r, base):
            d.rectangle([620, base - 90, 860, base + 20], fill=(24, 16, 14))  # forge
            d.rectangle([660, base - 60, 820, base + 10], fill=(60, 28, 18))
            glow_dot(img, 740, base - 24, 34, (255, 120, 40), 240)
            glow_dot(img, 740, base - 24, 14, (255, 210, 120), 255)
            d.polygon([(200, base + 6), (280, base + 6), (270, base - 34), (210, base - 34)], fill=(30, 30, 36))
            d.rectangle([230, base - 60, 250, base - 30], fill=(48, 48, 56))  # anvil horn
        return scene_interior(P["ember"], rng, light_x=740, light_color=(255, 140, 60), props=props)

    if room_id == "forest_path":
        return scene_outdoor(P["forest"], rng, tree_rows=2, flies=(190, 235, 170))

    if room_id == "misty_grove":
        img = scene_outdoor(P["forest"], rng, tree_rows=2)
        fog_band(img, int(H * 0.55), 90, 70)
        fog_band(img, int(H * 0.75), 80, 60)
        return img

    if room_id == "spider_hollow":
        def props(d, img, r, base):
            web(d, 200, 120, 130, r)
            web(d, 840, 170, 100, r)
            web(d, 540, 80, 80, r)
        img = scene_outdoor(P["forest"], rng, tree_rows=2, dead_trees=True, moon=False)
        d = ImageDraw.Draw(img, "RGBA")
        props(d, img, rng, int(H * 0.66))
        return img

    if room_id == "old_bridge":
        def props(d, img, r, base):
            d.rectangle([0, base - 46, W, base - 28], fill=(20, 18, 30))  # deck
            for x in range(30, W, 90):
                d.line([x, base - 46, x, base - 6], fill=(20, 18, 30), width=8)
            d.line([0, base - 66, W, base - 66], fill=(24, 22, 36), width=6)  # rail
        return scene_outdoor(P["mystic"], rng, ridges=2, tree_rows=0,
                             water_y=int(H * 0.72), props=props)

    if room_id == "abandoned_shrine":
        def props(d, img, r, base):
            shrine(d, img, W // 2, base + 30, P["mystic"][4], P["mystic"][5])
            gravestones(d, base + 40, P["mystic"][4], r, n=5)
        return scene_outdoor(P["mystic"], rng, tree_rows=1, props=props)

    if room_id == "watchtower_ruins":
        def props(d, img, r, base):
            tower(d, 620, base + 30, 130, 240, (16, 16, 30))
            d.rectangle([540, base - 10, 620, base + 30], fill=(16, 16, 30))
            gravestones(d, base + 44, P["village"][4], r, n=4)
        return scene_outdoor(P["village"], rng, tree_rows=1, props=props)

    if room_id == "moonwell":
        def props(d, img, r, base):
            d.ellipse([W // 2 - 150, base - 20, W // 2 + 150, base + 60], fill=(30, 30, 70))
            d.ellipse([W // 2 - 120, base - 8, W // 2 + 120, base + 48], fill=(90, 120, 220))
            glow_dot(img, W // 2, base + 20, 60, (170, 200, 255), 110)
            for ox in (-200, 200):
                d.rectangle([W // 2 + ox - 12, base - 130, W // 2 + ox + 12, base + 10], fill=P["mystic"][4])
        return scene_outdoor(P["mystic"], rng, tree_rows=1, props=props)

    if room_id == "cave_entrance":
        def props(d, img, r, base):
            mouth = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            md = ImageDraw.Draw(mouth)
            md.pieslice([W * 0.3, base - 250, W * 0.7, base + 120], 180, 360, fill=(4, 3, 10, 255))
            img.paste(mouth, (0, 0), mouth)
            campfire(d, img, 250, base + 40, (255, 170, 90))
        return scene_outdoor(P["cave"], rng, ridges=2, tree_rows=1, props=props)

    if room_id == "dark_tunnel":
        return scene_cave(P["cave"], rng)

    if room_id == "goblin_nest":
        def props(d, img, r, base):
            campfire(d, img, 300, base + 30, (255, 140, 60))
            campfire(d, img, 700, base + 44, (255, 140, 60))
            d.polygon([(500, base - 10), (580, base - 10), (570, base - 70), (510, base - 70)],
                      fill=(26, 20, 34))  # stone seat
            for x, c in ((260, (150, 40, 40)), (760, (60, 90, 50))):  # crude banners
                d.line([x, base - 130, x, base + 10], fill=(30, 24, 30), width=5)
                d.polygon([(x, base - 130), (x + 44, base - 118), (x, base - 96)], fill=c)
        return scene_cave(P["ember"], rng, props=props)

    if room_id == "ancient_gate":
        def props(d, img, r, base):
            gate(d, img, W // 2, base + 40, (190, 200, 255))
        return scene_cave(P["mystic"], rng, crystal=True, accent=(120, 110, 220), props=props)

    if room_id == "ancient_chamber":
        def props(d, img, r, base):
            pedestal(d, img, W // 2, base + 30, (24, 22, 46), (200, 210, 255))
        img = scene_cave(P["mystic"], rng, crystal=True, accent=(150, 140, 255), props=props)
        # moonlight shaft through the cracked ceiling
        shaft = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shaft)
        sd.polygon([(W // 2 - 40, 0), (W // 2 + 90, 0), (W // 2 + 50, int(H * 0.78)),
                    (W // 2 - 90, int(H * 0.78))], fill=(210, 220, 255, 36))
        shaft = shaft.filter(ImageFilter.GaussianBlur(10))
        img.paste(shaft, (0, 0), shaft)
        return img

    if room_id == "troll_den":
        def props(d, img, r, base):
            # gnawed bones scattered on the floor
            for _ in range(8):
                x, y = r.randint(60, W - 60), base + r.randint(6, 40)
                d.line([x, y, x + r.randint(18, 34), y - r.randint(-6, 8)], fill=(190, 182, 160), width=4)
                d.ellipse([x - 5, y - 5, x + 4, y + 4], fill=(190, 182, 160))
            campfire(d, img, W // 2, base + 34, (255, 140, 60))
        return scene_cave(P["ember"], rng, props=props)

    if room_id == "watchtower_cellar":
        def props(d, img, r, base):
            for x in (170, 260, 760):  # barrels and crates
                d.ellipse([x, base - 44, x + 56, base + 12], fill=(30, 26, 24))
                d.rectangle([x + 4, base - 40, x + 52, base + 8], fill=(36, 30, 26))
            d.rectangle([560, base - 60, 660, base + 10], fill=(28, 24, 22))
            glow_dot(img, 620, base - 120, 12, (255, 190, 110), 190)  # hanging lantern
            d.line([620, 0, 620, base - 130], fill=(20, 18, 16), width=3)
        return scene_interior(P["village"], rng, light_x=620,
                              light_color=(255, 190, 110), props=props)

    if room_id == "frostfall_cave":
        return scene_cave(P["frost"], rng, crystal=True, accent=(160, 220, 255))

    if room_id == "frostfall_depths":
        def props(d, img, r, base):
            # frozen throne
            d.polygon([(W // 2 - 70, base + 20), (W // 2 + 70, base + 20), (W // 2 + 44, base - 110),
                       (W // 2 + 20, base - 60), (W // 2 - 20, base - 60), (W // 2 - 44, base - 110)],
                      fill=(60, 100, 140))
            glow_dot(img, W // 2, base - 40, 26, (170, 230, 255), 120)
        img = scene_cave(P["frost"], rng, crystal=True, accent=(170, 230, 255), props=props)
        snowfall(img, rng, n=80)
        return img

    if room_id == "hermit_hut":
        def props(d, img, r, base):
            house(d, img, W // 2 - 110, base + 30, 220, 120, (22, 26, 24), (190, 235, 150), r)
            glow_dot(img, W // 2 + 40, base - 60, 8, (190, 235, 150), 200)
        return scene_outdoor(P["forest"], rng, tree_rows=2, props=props, flies=(170, 225, 150))

    # ---- The Mire (Phase 2 biome) ----
    if room_id == "blighted_marsh":
        def props(d, img, r, base):
            reeds(d, base + 30, P["marsh"][3], r)
        return scene_outdoor(P["marsh"], rng, tree_rows=2, dead_trees=True,
                             water_y=int(H * 0.78), flies=(150, 235, 130), props=props)

    if room_id == "drowned_causeway":
        def props(d, img, r, base):
            for i in range(7):  # sunken pillars marching into the water
                x = 90 + i * 140
                h = r.randint(50, 130)
                d.rectangle([x, base + 40 - h, x + 34, base + 60], fill=P["marsh"][4])
                d.polygon([(x - 4, base + 40 - h), (x + 38, base + 40 - h), (x + 17, base + 24 - h)],
                          fill=P["marsh"][4])
            reeds(d, base + 46, P["marsh"][3], r, n=50)
        return scene_outdoor(P["marsh"], rng, tree_rows=1, dead_trees=True,
                             water_y=int(H * 0.70), flies=(150, 235, 130), props=props)

    if room_id == "witch_hut":
        def props(d, img, r, base):
            # hut on crooked stilts
            d.rectangle([W // 2 - 90, base - 150, W // 2 + 90, base - 40], fill=(18, 22, 18))
            d.polygon([(W // 2 - 110, base - 150), (W // 2 + 110, base - 150), (W // 2, base - 230)],
                      fill=(14, 18, 14))
            for ox in (-70, 0, 70):
                d.line([W // 2 + ox, base - 40, W // 2 + ox + r.randint(-16, 16), base + 40],
                       fill=(18, 22, 18), width=7)
            glow_dot(img, W // 2 + 40, base - 100, 10, (150, 235, 130), 230)
            d.rectangle([W // 2 + 30, base - 110, W // 2 + 52, base - 88], fill=(150, 235, 130))
            reeds(d, base + 40, P["marsh"][3], r, n=60)
        return scene_outdoor(P["marsh"], rng, tree_rows=1, dead_trees=True,
                             water_y=int(H * 0.8), flies=(150, 235, 130), props=props)

    if room_id == "sunken_crypt":
        def props(d, img, r, base):
            gravestones(d, base + 30, P["crypt"][3], r, n=10)
            for ox in (-240, 240):
                d.rectangle([W // 2 + ox - 16, base - 140, W // 2 + ox + 16, base + 20], fill=P["crypt"][4])
        return scene_interior(P["crypt"], rng, light_color=(120, 235, 170), props=props)

    if room_id == "crypt_depths":
        def props(d, img, r, base):
            # drowned throne + coffins
            d.polygon([(W // 2 - 80, base + 24), (W // 2 + 80, base + 24), (W // 2 + 50, base - 130),
                       (W // 2 + 24, base - 70), (W // 2 - 24, base - 70), (W // 2 - 50, base - 130)],
                      fill=(26, 34, 32))
            glow_dot(img, W // 2, base - 44, 24, (120, 235, 170), 150)
            for x in (180, 800):
                d.polygon([(x, base + 16), (x + 90, base + 16), (x + 78, base - 30), (x + 12, base - 30)],
                          fill=(20, 26, 24))
        img = scene_interior(P["crypt"], rng, light_color=(120, 235, 170), props=props)
        fireflies(img, rng, (120, 235, 170), n=16)
        return img

    # Fallback: moody generic exterior in the mystic palette
    return scene_outdoor(P["mystic"], rng, tree_rows=1)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT))
    import json
    rooms = json.load(open(ROOT / "content" / "rooms.json", encoding="utf-8"))
    # include Phase-2 rooms even before they land in rooms.json
    planned = ["blighted_marsh", "drowned_causeway", "witch_hut", "sunken_crypt", "crypt_depths"]
    ids = list(rooms.keys()) + [r for r in planned if r not in rooms]
    for rid in ids:
        rng = random.Random(hash(rid) & 0xFFFFFFFF)  # deterministic per room
        img = make_room(rid, rng)
        img = vignette_grain(img, rng)
        img.save(OUT / f"{rid}.png", optimize=True)
        print(f"  {rid}.png")
    print(f"Done: {len(ids)} scenes -> {OUT}")


if __name__ == "__main__":
    main()
