# Assets

The game runs **without any files here** — every missing asset falls back to a
coded default (gradient scene, colored silhouette portrait, silent SFX). Drop
files in to upgrade the look and sound; add them a few at a time, in any order.

## Where things go

| Folder | What | Recommended size / format |
|---|---|---|
| `images/rooms/<room_id>.png` | Scene banner shown above the log | 1024×512 (2:1), PNG/JPG/WebP |
| `portraits/<monster_id>.png` | Enemy portrait in combat | 256×256 square |
| `images/enemies/` | (optional) larger enemy art | any |
| `ui/` | (optional) icons | small PNGs |
| `audio/sfx/<name>.ogg` | Short one-shot sound effects | `.ogg`/`.wav`/`.mp3`, <1s |
| `audio/music/<name>.ogg` | Looping background music | seamless loop, 1–3 min |
| `fonts/heading.ttf`, `fonts/body.ttf` | Custom fonts | `.ttf`/`.otf` (optional) |

**`manifest.json` is the exact shopping list** — it names every `room_id` and
`monster_id` the game will look for, plus the SFX/music/font names. Match those
filenames and the game picks them up automatically (first matching extension in
`.png .jpg .webp` for images, `.ogg .wav .mp3` for audio).

## Free CC0 / open-license sources

- **Kenney.nl** — SFX, UI, fonts (CC0).
- **OpenGameArt.org** — art + music (check each asset's license).
- **Freesound.org** — sound effects (check license).
- **Google Fonts** — Cinzel, EB Garamond, Alegreya (Open Font License).
- **itch.io → Game assets → Free** — many CC0 fantasy art/music packs.

## How it resolves

`engine/assets.py::resolve(kind, key)` maps a logical key to a path or `None`.
The desktop UI (Pillow + pygame) and the mobile UI (Kivy `Image` +
`SoundLoader`) both use it, so a file you add shows up in **both** builds.
