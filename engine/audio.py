"""Desktop audio engine (pygame.mixer) with graceful degradation.

Loads SFX and music through engine.assets — if pygame is missing or an audio
file doesn't exist, every call is a silent no-op, so the game runs identically
with or without sound. The Kivy build uses SoundLoader instead (mobile/audio).
"""

import os

from engine import assets

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

try:
    import pygame
    _HAS_PYGAME = True
except ImportError:
    _HAS_PYGAME = False


class AudioEngine:
    def __init__(self):
        self.enabled = False
        self.sfx_volume = 0.8
        self.music_volume = 0.5
        self.sfx_on = True
        self.music_on = True
        self._sfx_cache = {}
        self._current_track = None
        if not _HAS_PYGAME:
            return
        try:
            pygame.mixer.init(22050, -16, 1, 512)
            self.enabled = True
        except Exception:
            self.enabled = False

    # ---- SFX --------------------------------------------------------------
    def play_sfx(self, name):
        if not (self.enabled and self.sfx_on):
            return
        sound = self._sfx_cache.get(name)
        if sound is None:
            path = assets.resolve("sfx", name)
            if not path:
                self._sfx_cache[name] = False  # remember the miss
                return
            try:
                sound = pygame.mixer.Sound(path)
            except Exception:
                self._sfx_cache[name] = False
                return
            self._sfx_cache[name] = sound
        if sound:
            sound.set_volume(self.sfx_volume)
            try:
                sound.play()
            except Exception:
                pass

    # ---- Music ------------------------------------------------------------
    def ensure_music(self, track):
        """Start `track` looping if it isn't already the one playing."""
        if not (self.enabled and self.music_on) or track == self._current_track:
            return
        path = assets.resolve("music", track)
        if not path:
            return
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self.music_volume)
            pygame.mixer.music.play(-1, fade_ms=600)
            self._current_track = track
        except Exception:
            pass

    def stop_music(self):
        self._current_track = None
        if self.enabled:
            try:
                pygame.mixer.music.fadeout(500)
            except Exception:
                pass

    # ---- Settings ----------------------------------------------------------
    def toggle_sfx(self):
        self.sfx_on = not self.sfx_on
        return self.sfx_on

    def toggle_music(self):
        self.music_on = not self.music_on
        if not self.music_on:
            self.stop_music()
        return self.music_on

    def set_music_volume(self, v):
        self.music_volume = max(0.0, min(1.0, v))
        if self.enabled:
            try:
                pygame.mixer.music.set_volume(self.music_volume)
            except Exception:
                pass

    def set_sfx_volume(self, v):
        self.sfx_volume = max(0.0, min(1.0, v))


# Room -> music track mapping helpers (shared by both UIs)
TOWN_ROOMS = {"village_square", "merchant_shop", "smithy", "witch_hut", "moonwell"}


def pick_track(room_id, in_combat, boss, finished, victory):
    if finished and victory:
        return "victory"
    if in_combat:
        return "boss" if boss else "combat"
    if room_id in TOWN_ROOMS:
        return "town"
    return "explore"
