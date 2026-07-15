[app]

# --- identity
title = Dungeon Master
package.name = dungeonmaster
package.domain = org.dungeonmaster

# --- source
source.dir = .
# Only what the APK actually needs. Everything else (tests, tools, the desktop
# client's scratch) stays out of the bundle.
source.include_exts = py,png,jpg,ttf,otf,wav,ogg,json,md
source.include_patterns = content/*.json,assets/*,assets/**/*
source.exclude_dirs = tests,tools,saves,__pycache__,.git,.pytest_cache
source.exclude_patterns = ui.py,desktop_fx.py,requirements-dev.txt,*.spec

version = 1.0.0

# --- dependencies
# Pillow is listed because the mobile client loads generated scene art and
# portraits; pygame is desktop-only and deliberately absent.
requirements = python3,kivy==2.3.1,pillow

orientation = portrait
fullscreen = 0

# --- android
android.api = 34
android.minapi = 24
android.archs = arm64-v8a,armeabi-v7a
android.allow_backup = True
# The game writes saves to app-private storage; it needs no permissions at all.
android.permissions =

# presplash/icon are optional -- the build works without them, and the repo
# ships generated art rather than committed binaries.
# icon.filename = %(source.dir)s/assets/ui/icon.png
# presplash.filename = %(source.dir)s/assets/ui/presplash.png

[buildozer]
log_level = 2
warn_on_root = 1
