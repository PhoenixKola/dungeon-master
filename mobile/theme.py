"""Shared colors, type scale and spacing for the mobile (Kivy) UI.

Colors are RGBA tuples in 0..1, mirroring the desktop dark-fantasy palette.
"""

COLORS = {
    "bg": (0.051, 0.059, 0.090, 1),       # deep night
    "bg_2": (0.024, 0.027, 0.051, 1),     # darker (title)
    "panel": (0.086, 0.102, 0.149, 1),
    "panel_2": (0.122, 0.141, 0.200, 1),
    "panel_3": (0.165, 0.192, 0.271, 1),
    "border": (0.196, 0.227, 0.322, 1),
    "border_soft": (0.149, 0.173, 0.243, 1),
    "text": (0.910, 0.918, 0.949, 1),
    "muted": (0.545, 0.576, 0.655, 1),
    "accent": (0.541, 0.706, 1.0, 1),     # moonlight blue
    "accent_2": (0.431, 0.906, 0.718, 1), # mint
    "danger": (1.0, 0.42, 0.42, 1),
    "hp": (1.0, 0.361, 0.478, 1),
    "mana": (0.416, 0.651, 1.0, 1),
    "xp": (0.718, 0.580, 1.0, 1),
    "purple": (0.718, 0.580, 1.0, 1),
    "warning": (1.0, 0.820, 0.4, 1),
    "gold": (0.957, 0.788, 0.365, 1),
    "good": (0.482, 0.847, 0.561, 1),
    "hint_bg": (0.102, 0.125, 0.188, 1),
}

# Rarity tint for items (matches desktop)
RARITY_COLORS = {
    "common": (0.682, 0.714, 0.784, 1),
    "uncommon": (0.431, 0.906, 0.718, 1),
    "rare": (0.541, 0.706, 1.0, 1),
    "relic": (0.941, 0.659, 1.0, 1),
    "legendary": (0.957, 0.788, 0.365, 1),
}

FONT_SIZES = {
    "title": 30,
    "subtitle": 18,
    "header": 17,
    "body": 14,
    "small": 12,
    "tiny": 10,
    "button": 15,
}

PADDING = {
    "screen": 16,
    "section": 12,
    "item": 8,
    "button": 10,
}

# Canonical spacing scale. Rules: screen edge padding = lg, gap between any
# two tappable controls >= sm, gaps between cards/sections = md.
SPACING = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}

RADIUS = 14
BUTTON_HEIGHT = 52
NAV_BUTTON_SIZE = 60

# Scrim used to fade scene art into the UI below it.
SCRIM = (0.024, 0.027, 0.051, 0.85)


def shade(color, amount):
    """Lighten (amount>0) or darken (amount<0) an rgba color toward white/black."""
    target = 1.0 if amount > 0 else 0.0
    t = abs(amount)
    r, g, b = color[0], color[1], color[2]
    a = color[3] if len(color) > 3 else 1
    return (r + (target - r) * t, g + (target - g) * t, b + (target - b) * t, a)


def with_alpha(color, alpha):
    return (color[0], color[1], color[2], alpha)
