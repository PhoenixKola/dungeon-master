"""Mobile audio (Kivy SoundLoader) with the same graceful degradation as the
desktop engine: missing files and load failures are silent no-ops."""

from kivy.core.audio import SoundLoader

from engine import assets
from engine.audio import pick_track  # shared room->track mapping

__all__ = ["MobileAudio", "pick_track"]


class MobileAudio:
    def __init__(self):
        self.sfx_on = True
        self.music_on = True
        self.sfx_volume = 0.8
        self.music_volume = 0.5
        self._sfx_cache = {}
        self._music = None
        self._current_track = None

    def play_sfx(self, name):
        if not self.sfx_on:
            return
        sound = self._sfx_cache.get(name)
        if sound is None:
            path = assets.resolve("sfx", name)
            sound = SoundLoader.load(path) if path else False
            self._sfx_cache[name] = sound or False
        if sound:
            sound.volume = self.sfx_volume
            try:
                sound.play()
            except Exception:
                pass

    def ensure_music(self, track):
        if not self.music_on or track == self._current_track:
            return
        path = assets.resolve("music", track)
        if not path:
            return
        self.stop_music()
        sound = SoundLoader.load(path)
        if sound:
            sound.loop = True
            sound.volume = self.music_volume
            try:
                sound.play()
                self._music = sound
                self._current_track = track
            except Exception:
                pass

    def stop_music(self):
        if self._music:
            try:
                self._music.stop()
            except Exception:
                pass
        self._music = None
        self._current_track = None

    def toggle_sfx(self):
        self.sfx_on = not self.sfx_on
        return self.sfx_on

    def toggle_music(self):
        self.music_on = not self.music_on
        if not self.music_on:
            self.stop_music()
        return self.music_on
