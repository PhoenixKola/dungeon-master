"""Central asset resolver shared by both UIs.

The game ships with *no* binary assets. The user drops image/audio files into
the ``assets/`` tree (see ``assets/README.md`` for the exact filenames), and
this module maps a logical key -- a room id, a monster id, an sfx name -- to a
concrete file path, or ``None`` when nothing is present. Every caller must
treat ``None`` as "use the coded fallback", so the game looks intentional
whether or not a single asset exists yet.

Nothing here imports Pillow, pygame or Kivy; it only resolves paths. The UIs
own the actual loading/decoding so each can use its native toolkit.
"""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"

# Search order per logical kind: (subdirectory, accepted extensions).
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
_AUDIO_EXTS = (".ogg", ".wav", ".mp3")

_KINDS = {
    "room": ("images/rooms", _IMAGE_EXTS),
    "enemy": ("images/enemies", _IMAGE_EXTS),
    "portrait": ("portraits", _IMAGE_EXTS),
    "ui": ("ui", _IMAGE_EXTS),
    "sfx": ("audio/sfx", _AUDIO_EXTS),
    "music": ("audio/music", _AUDIO_EXTS),
    "font": ("fonts", (".ttf", ".otf")),
}

# Simple in-process cache: (kind, key) -> resolved path str or None.
_cache = {}


def resolve(kind, key):
    """Return an absolute path (str) to the asset for ``key`` of ``kind``,
    or ``None`` if the caller should fall back to a coded default.

    ``key`` may be a bare name ("goblin") or already include an extension.
    """
    cache_key = (kind, key)
    if cache_key in _cache:
        return _cache[cache_key]

    result = None
    spec = _KINDS.get(kind)
    if spec and key:
        subdir, exts = spec
        base = ASSETS_DIR / subdir
        # Exact filename (with extension) first.
        candidate = base / key
        if candidate.suffix and candidate.is_file():
            result = str(candidate)
        else:
            for ext in exts:
                candidate = base / f"{key}{ext}"
                if candidate.is_file():
                    result = str(candidate)
                    break

    _cache[cache_key] = result
    return result


def exists(kind, key):
    return resolve(kind, key) is not None


def clear_cache():
    """Forget resolved paths -- call if assets are added while running."""
    _cache.clear()


def font_path(name="body"):
    """Convenience for the two bundled font roles used by the UIs."""
    return resolve("font", name)
