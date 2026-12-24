# Dungeon Master: The Moon Relic

A dark fantasy RPG about a stolen relic and a moon that is coming apart. Explore a painted valley, read what your enemies are about to do, and decide what happens to the relic when you find it.

It runs on Windows, on Android and in any modern browser, with mouse, keyboard, touch or a controller.

## Play

| Where | How |
|---|---|
| Windows | Run `release/MoonRelic-Setup-2.0.0.exe`, or `release/MoonRelic-Portable-2.0.0.exe` to play without installing |
| Android | Install `release/MoonRelic-2.0.0-debug.apk` |
| Browser | `npm install`, then `npm run dev`, then open http://localhost:5317 |

Neither Windows file is signed, so Windows may warn you the first time. Builds are not stored in Git; see [Build](#build).

## What is in it

- 24 places across six regions, 17 kinds of enemy and three bosses
- Three callings, each with its own skills and a form to take under a full moon
- 43 items, a merchant, a smith, seven people to talk to and four quests
- Four endings
- Autosave, three save slots, and import of saves from the original Python game

## Controls

| Action | Keys | Controller |
|---|---|---|
| Travel | Arrows or WASD | D-pad or left stick |
| Talk, take | E | A |
| Search / rest | F / R | Y |
| Map, bag, hero, journal | M, B, C, J | Select for the map, X for the bag |
| Combat actions | 1 to 9, 0 | D-pad and A; B guards |
| Become your moon form | Q | Y |
| Change target | Tab | LB, RB |
| Hurry animations | Space | A |
| Close, pause | Esc | B, Start |

On a touch screen, tap to act and hold a skill to read what it does.

Settings has text size, reduced motion, high contrast, screen shake, combat speed and separate volumes.

## Tips

- The label above an enemy is what it will really do next, with the damage it will deal. Guard, stun or vanish before a heavy blow.
- Using an item does not end your turn.
- The moon charges as blows land. Save it for a boss.
- The last guardian is hard. Finish some side quests first.

## Develop

Needs Node 22 or newer.

```bash
npm run dev         # game with live reload
npm test            # rules, saves and whole playthroughs
npm run typecheck
```

| Folder | Holds |
|---|---|
| `content/` | Places, monsters, items, quests and dialogue as JSON |
| `src/engine/` | The rules. No drawing, seeded randomness, every change reported as an event |
| `src/fx/` | PixiJS scene, characters, particles and shaders |
| `src/ui/` | Everything drawn with HTML and CSS |
| `public/` | Finished art and sound |
| `electron/`, `android/` | The Windows and Android shells |
| `tools/` | Art, sound and interface checks |

With `npm run dev` running, these play the real interface:

```bash
node tools/qa/replay.mjs 0                    # a whole tale; 0 to 3 pick the ending
node tools/qa/features.mjs <folder> saves     # or comfort, pad, shop
```

## Build

```bash
npm run dist:win    # installer and portable game, in release/
npm run android     # then, inside android/: gradlew assembleDebug
```

Android needs SDK 36 and JDK 21 or newer. It was last built with the JDK 25 bundled with Android Studio. A store release also needs your own signing key.

## Art and sound

The pictures were generated for this game; [tools/art/PROVENANCE.md](tools/art/PROVENANCE.md) records how. Music and effects are synthesised by `tools/audio/synth.py`. The typefaces are Grenze Gotisch, Alegreya and Alegreya Sans, under the SIL Open Font License.
