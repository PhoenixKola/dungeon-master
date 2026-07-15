# Dungeon Master Agent

A dark fantasy RPG built with Python — a Tkinter desktop client and a Kivy mobile client sharing one engine. Explore a moonlit valley with generated scene art and an original synthesized soundtrack, fight telegraphed tactical battles, transform when the meter fills, and decide the fate of the Moon Relic.

## Features

### The world
- **24 rooms** across five regions: the village, the forest, the goblin caves, Frostfall, and the sunken **Mire**
- **17 enemy types** with per-enemy portraits, including three bosses — the **Moon Guardian** (the finale), the **Frost Warden**, and **Vorlag, the Drowned King**
- **43 items**: weapons, armor, accessories, throwables, consumables — with crit/dodge affixes so gear defines your build
- **7 characters**: Elder Rowan, Mira, Bram the Smith, Priest Halden, the Hermit, Captain Vex, and **Grissel the Bog Witch**
- **4 endings** (Hero, Greed, Power, Cleanse) plus branching side quests — the Drowned King's crown can go to two different masters
- **19 achievements** that persist across runs, a quest journal, a world map, run summaries, and save slots shared between desktop and mobile

### Combat that plays fair and hits hard
- Accuracy vs. **dodge** (attacks can miss), **crits** as first-class stats, defense that actually mitigates
- **Telegraphed enemy attacks**: heavy hitters wind up for a turn — defend, dodge, or burst them down
- Enemy skill **cooldowns**, distinct AI styles, and **boss enrage** at low health
- **Class abilities on cooldown** — Shield Wall, Backstab and Arcane Focus are decisions you time, not buttons you hold
- **Transformation**: an ultimate charged only by landing and taking blows. Warrior → **Bulwark Titan**, Rogue → **Nightblade**, Mage → **Archmage Ascendant**

### Progression
- Three classes with real identities and a **7-level unlock track each** — Mage learns 7 spells; Warrior and Rogue earn permanent perks (Ironhide → Juggernaut, Deadly Precision → Assassin)
- **Spell mastery**: spells rank up by being cast. Rank II at 6 casts (+2 power), Rank III at 16 (+4 power, −1 mana)
- **Camp supplies**: resting in the wild costs one of three charges and risks an ambush; village hearths are free and restock you
- **An economy that closes**: buy, **sell**, and reforge. The Frost Warden's essence buys the **Moon Blade** from the hermit at the moonwell

### Presentation
- **Generated scene art for every room** and **rim-lit portraits for every monster** — regenerable via `tools/`
- **Original soundtrack**: five generative ambient/combat tracks plus 14 synthesized sound effects
- Desktop: animated title starfield, typewriter log, screen shake, floating damage numbers, world map, full character sheet, transformation ceremony
- Mobile: touch-first layout, persistent bottom nav, world map, character sheet, vector icons, toasts, the same ceremonies
- Everything degrades gracefully: delete `assets/` and the game still runs with coded fallbacks

## Requirements

- Python 3.10+ (Tkinter ships with Windows/macOS Python)
- No internet connection required to play

```bash
pip install -r requirements.txt          # desktop (pygame + Pillow, both optional)
pip install -r requirements-mobile.txt   # mobile (Kivy)
pip install -r requirements-dev.txt      # tests + asset tooling
```

The engine and desktop UI run on the standard library alone — the dependencies only add art and audio.

## How to Run

```bash
python main.py             # desktop (Tkinter)
python main.py --mobile    # mobile / touch (Kivy)
```

`main.py` auto-selects the Kivy build on Android and the Tkinter build everywhere else. Both share the same engine, content, and save files.

## How to Play

1. **New Game** → name → class → difficulty (Story / Normal / Hard)
2. Talk to **Elder Rowan** to start the main quest; gear up at Mira's shop and Bram's smithy
3. Head north for the caves — or west past the shrine into the Mire, where Grissel has work for you

### Controls

| Action | Command | Shortcut |
|--------|---------|----------|
| Move | `north` / `n`, `go west`... | **WASD / arrow keys**, direction buttons |
| Look / Search | `look`, `search` | buttons |
| Take / Use / Equip | `take [item]`, `use [item]`, `equip [item]` | Take buttons, double-click inventory |
| Talk / Choose | `talk`, `choose [option]` | `1`–`4` keys, double-click |
| Trade | `shop`, `buy [item]`, `sell [item]` | Shop tab (Buy / Sell) |
| Combat | `attack [n]`, `defend`, `ability`, `transform`, `cast [spell] [n]`, `run` | buttons, click an enemy card to target |
| Rest | `rest` | Rest / Camp button (shows supplies left) |
| Journal / Hint / Character | `journal`, `hint`, `stats` | buttons (open as modals) |
| Save / Load | `save [slot]`, `load [slot]` | Ctrl+S / Ctrl+L |
| Help | `help` | F1 |

### Tips
- Watch for **⚠ wind-up warnings** — defending during a telegraphed heavy attack will save your life
- **Transform when it's ready, not when it's full.** The meter only charges in combat, and it's the difference in the finale
- Cast the same spell often — it ranks up, hits harder, and eventually costs less
- The Goblin Chief drops the Moon Key for the Ancient Gate
- **The Moon Guardian is the hardest fight in the game.** Do the side content first: the Frost Warden's essence becomes the Moon Blade at the moonwell
- The relic has four fates: return it (Hero), sell it (Greed), claim it (Power), or lay it to rest at the moonwell (Cleanse)

## Testing

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

**161 tests**, split into:
- `tests/test_game.py` — engine, combat math, AI, events, quests, economy, progression, plus **content-integrity checks** (every item obtainable, every room reachable, every exit/loot/shop id real, every level unlock within the XP budget)
- `tests/test_ui_smoke.py` — builds **both real UIs** and drives them through every screen, every class, and every ceremony. UI tests skip (never silently pass) where no display is available.

## Packaging

### Android (APK)

```bash
pip install buildozer          # Linux or WSL
buildozer -v android debug     # uses buildozer.spec at the repo root
```

`buildozer.spec` bundles `content/` and `assets/`, excludes the desktop client and tests, and requests no Android permissions — saves live in app-private storage.

### Windows executable

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name "DungeonMasterAgent" ^
  --add-data "content;content" --add-data "assets;assets" main.py
```

### Install as a package

```bash
pip install -e ".[desktop]"    # then: dungeon-master
```

## Project Structure

```
main.py                 # Single entry point (desktop, or --mobile / Android)
ui.py                   # Tkinter client (scene art, map, character sheet, modals)
desktop_fx.py           # Desktop ceremonies (victory, level-up, transform, ending)
engine/
  game.py               # Core logic: quests, economy, mastery, transformation
  combat.py             # resolve_attack, telegraph AI, boss enrage, difficulty
  models.py             # Player / MonsterState
  events.py             # Engine -> UI event bus (damage, crit, loot, transform...)
  assets.py             # Asset resolver with graceful fallbacks
  audio.py              # Desktop audio (pygame) + room->track mapping
  commands.py, saves.py # Parser; save/load + achievements
mobile/
  app.py, mobile_controller.py, audio.py, theme.py, widgets.py, fx.py
  screens/              # start, class_select, game, combat, inventory, spells,
                        # dialogue, shop, journal, map, character, save_load,
                        # settings
content/                # rooms, items, monsters, npcs, quests, dialogues, classes,
                        # spells (JSON — the game is data-driven)
assets/                 # generated art + audio (see assets/README.md + manifest)
tools/                  # asset generators (rooms, portraits, audio)
tests/                  # engine suite + UI smoke suite (161 tests)
```

### Regenerating the assets

All art and audio is procedurally generated — no downloaded files:

```bash
python tools/generate_rooms.py      # 24 scene banners (Pillow)
python tools/generate_portraits.py  # monster portraits (Pillow)
python tools/generate_audio.py      # 14 SFX + 5 music tracks (numpy -> WAV)
```

Want hand-made art instead? Drop files into `assets/` using the filenames in `assets/manifest.json` — both UIs pick them up automatically.

## License

Personal project. All rights reserved.
