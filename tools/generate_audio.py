"""Synthesized audio — sound effects and generative ambient music loops.

Everything is rendered with numpy and written as 16-bit WAV (22.05 kHz mono),
which both pygame.mixer and Kivy's SoundLoader play natively. No samples, no
downloads: hits are shaped noise, plucks are decaying harmonic stacks, pads
are detuned sine choirs. Run:  python tools/generate_audio.py
"""

import wave
import random
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SFX_DIR = ROOT / "assets" / "audio" / "sfx"
MUSIC_DIR = ROOT / "assets" / "audio" / "music"
SR = 22050

rng = np.random.default_rng(7)


# --------------------------------------------------------------------------- #
#  Building blocks
# --------------------------------------------------------------------------- #
def t_axis(dur):
    return np.linspace(0, dur, int(SR * dur), endpoint=False)


def env(sig, attack=0.005, release=0.05):
    n = len(sig)
    a = max(1, int(SR * attack))
    r = max(1, int(SR * release))
    e = np.ones(n)
    e[:a] = np.linspace(0, 1, a)
    e[-r:] *= np.linspace(1, 0, r)
    return sig * e


def sine(freq, dur, vol=1.0, detune=0.0):
    t = t_axis(dur)
    s = np.sin(2 * np.pi * freq * t)
    if detune:
        s = s + np.sin(2 * np.pi * freq * (1 + detune) * t)
        s *= 0.5
    return s * vol


def noise(dur, vol=1.0):
    return rng.uniform(-1, 1, int(SR * dur)) * vol


def lowpass(sig, strength=8):
    """Cheap moving-average lowpass; higher strength = darker."""
    k = np.ones(strength) / strength
    return np.convolve(sig, k, mode="same")


def exp_decay(dur, rate=6.0):
    return np.exp(-rate * t_axis(dur))


def pluck(freq, dur=1.2, vol=1.0, brightness=6):
    """Kalimba/harp-ish pluck: decaying harmonic stack + tick of noise."""
    t = t_axis(dur)
    s = np.zeros_like(t)
    for k in range(1, brightness + 1):
        s += np.sin(2 * np.pi * freq * k * (1 + 0.0003 * k * k) * t) * np.exp(-(3.5 + k * 1.6) * t) / k
    tick = lowpass(noise(min(0.02, dur)), 3) * 0.6
    s[: len(tick)] += tick
    return env(s * vol, attack=0.002, release=0.05)


def pad_chord(freqs, dur, vol=0.5, lfo=0.15):
    t = t_axis(dur)
    s = np.zeros_like(t)
    for f in freqs:
        for det in (-0.004, 0.0, 0.004):
            s += np.sin(2 * np.pi * f * (1 + det) * t + rng.uniform(0, 6)) / (3 * len(freqs))
    s *= 1 + 0.12 * np.sin(2 * np.pi * lfo * t)  # slow shimmer
    a = int(SR * min(1.2, dur * 0.3))
    e = np.ones_like(t)
    e[:a] = np.linspace(0, 1, a)
    e[-a:] *= np.linspace(1, 0, a)
    return s * e * vol


def kick(dur=0.28, vol=1.0):
    t = t_axis(dur)
    f = 130 * np.exp(-9 * t) + 38
    return env(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-7 * t) * vol, 0.001, 0.03)


def snare(dur=0.16, vol=0.7):
    body = sine(190, dur, 0.4) * exp_decay(dur, 22)
    hiss = (noise(dur) - lowpass(noise(dur), 12)) * exp_decay(dur, 18)
    return env((body + hiss) * vol, 0.001, 0.02)


def write_wav(path, sig, peak=0.85):
    m = np.max(np.abs(sig)) or 1.0
    pcm = (np.clip(sig / m * peak, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(pcm.tobytes())
    print(f"  {path.name}  ({len(sig)/SR:.1f}s, {path.stat().st_size//1024} KB)"
          if path.exists() else path.name)


def mix_into(buf, start_s, sig):
    i = int(start_s * SR)
    j = min(len(buf), i + len(sig))
    if i < len(buf):
        buf[i:j] += sig[: j - i]


# --------------------------------------------------------------------------- #
#  Sound effects
# --------------------------------------------------------------------------- #
def make_sfx():
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    out = {}

    thump = lowpass(noise(0.12), 14) * exp_decay(0.12, 26) * 1.2
    out["hit"] = env(thump + sine(90, 0.12, 0.7) * exp_decay(0.12, 24))

    crit = np.zeros(int(SR * 0.34))
    mix_into(crit, 0, thump * 1.3)
    mix_into(crit, 0.03, sine(1180, 0.30, 0.5) * exp_decay(0.30, 12))
    mix_into(crit, 0.03, sine(1770, 0.22, 0.3) * exp_decay(0.22, 14))
    out["crit"] = crit

    swish = (noise(0.22) - lowpass(noise(0.22), 10))
    fade = np.linspace(0.1, 1, len(swish)) * exp_decay(0.22, 9)
    out["miss"] = env(swish * fade * 0.8, 0.01, 0.06)

    t = t_axis(0.25)
    fall = np.sin(2 * np.pi * np.cumsum(300 * np.exp(-6 * t) + 90) / SR)
    out["player_hurt"] = env(fall * exp_decay(0.25, 10) + lowpass(noise(0.25), 20) * exp_decay(0.25, 16) * 0.5)

    heal = np.zeros(int(SR * 0.7))
    for i, f in enumerate((523, 659, 784)):  # C5 E5 G5
        mix_into(heal, i * 0.09, pluck(f, 0.5, 0.6, brightness=4))
    out["heal"] = heal

    t = t_axis(0.45)
    sweep = np.sin(2 * np.pi * np.cumsum(np.linspace(300, 1200, len(t))) / SR)
    shimmer = sine(1600, 0.45, 0.2) * np.sin(2 * np.pi * 9 * t) ** 2
    out["cast"] = env((sweep * 0.5 + shimmer) * exp_decay(0.45, 4), 0.01, 0.12)

    df = np.zeros(int(SR * 0.6))
    for i, f in enumerate((392, 311, 233)):  # descending
        mix_into(df, i * 0.11, pluck(f, 0.4, 0.55, brightness=3))
    out["enemy_defeated"] = df

    lv = np.zeros(int(SR * 1.3))
    for i, f in enumerate((523, 659, 784, 1046, 1318)):
        mix_into(lv, i * 0.11, pluck(f, 0.7, 0.6, brightness=5))
    mix_into(lv, 0.55, pad_chord((523, 659, 784), 0.7, 0.35))
    out["level_up"] = lv

    gold = np.zeros(int(SR * 0.35))
    mix_into(gold, 0.0, sine(2100, 0.10, 0.5) * exp_decay(0.10, 30))
    mix_into(gold, 0.09, sine(2600, 0.16, 0.45) * exp_decay(0.16, 26))
    out["gold"] = env(gold, 0.001, 0.04)

    loot = np.zeros(int(SR * 0.5))
    mix_into(loot, 0.0, lowpass(noise(0.05), 6) * 0.5)
    mix_into(loot, 0.06, pluck(880, 0.4, 0.6, brightness=4))
    out["loot"] = loot

    t = t_axis(0.8)
    puls = np.sin(2 * np.pi * 55 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 7 * t)) * exp_decay(0.8, 3.2)
    out["telegraph"] = env(puls + sine(110, 0.8, 0.25) * exp_decay(0.8, 4), 0.02, 0.2)

    out["ui_click"] = env(sine(900, 0.045, 0.5) * exp_decay(0.045, 40), 0.001, 0.02)

    t = t_axis(1.6)
    drone = np.sin(2 * np.pi * np.cumsum(160 * np.exp(-1.2 * t) + 45) / SR)
    out["defeat"] = env(drone * exp_decay(1.6, 2.2), 0.01, 0.5)

    vic = np.zeros(int(SR * 1.6))
    for i, f in enumerate((392, 523, 659, 784)):
        mix_into(vic, i * 0.13, pluck(f, 0.9, 0.55, brightness=5))
    mix_into(vic, 0.5, pad_chord((392, 494, 587, 784), 1.0, 0.3))
    out["victory"] = vic

    for name, sig in out.items():
        write_wav(SFX_DIR / f"{name}.wav", sig)


# --------------------------------------------------------------------------- #
#  Music
# --------------------------------------------------------------------------- #
A2, C3, D3, E3, F3, G3, A3 = 110.0, 130.81, 146.83, 164.81, 174.61, 196.0, 220.0
AM_PENT = [220.0, 261.63, 293.66, 329.63, 392.0, 440.0, 523.25]  # A minor pentatonic-ish


def track_town():
    """Warm, safe: slow pad chords + gentle plucked melody."""
    r = random.Random(11)
    beat = 60 / 66
    bars = [(A3, [220, 261.63, 329.63]), (F3, [174.61, 220, 261.63]),
            (C3, [130.81, 164.81, 196.0]), (G3, [196.0, 246.94, 293.66])] * 4
    dur = len(bars) * 4 * beat + 2
    buf = np.zeros(int(SR * dur))
    for i, (root, chord) in enumerate(bars):
        t0 = i * 4 * beat
        mix_into(buf, t0, pad_chord(chord, 4 * beat + 0.8, 0.5))
        mix_into(buf, t0, pluck(root / 2, 2.2, 0.35, brightness=3))  # soft bass
        for b in range(4):
            if r.random() < 0.55:
                mix_into(buf, t0 + b * beat + r.choice([0, beat / 2]),
                         pluck(r.choice(AM_PENT), 1.4, 0.30, brightness=5))
    return buf


def track_explore():
    """Mysterious: low drone, sparse lonely plucks, slow swells."""
    r = random.Random(23)
    dur = 56
    buf = np.zeros(int(SR * dur))
    for t0 in range(0, dur - 8, 8):
        mix_into(buf, t0, pad_chord((A2, E3), 9.0, 0.42, lfo=0.08))
    for t0 in range(4, dur - 10, 8):
        mix_into(buf, t0, pad_chord((D3, A3 / 2), 9.0, 0.22, lfo=0.06))
    t = 2.0
    while t < dur - 3:
        if r.random() < 0.8:
            mix_into(buf, t, pluck(r.choice(AM_PENT) / r.choice([1, 2]), 2.2, 0.26, brightness=4))
        t += r.choice([1.5, 2.0, 2.5, 3.0])
    return buf


def _combat_core(bpm, roots, tension, seed, dur=52, toms=False):
    r = random.Random(seed)
    beat = 60 / bpm
    buf = np.zeros(int(SR * dur))
    bar = 0
    t0 = 0.0
    while t0 < dur - 4 * beat:
        root = roots[bar % len(roots)]
        for b in range(4):
            bt = t0 + b * beat
            mix_into(buf, bt, kick(vol=1.0))
            if b in (1, 3):
                mix_into(buf, bt, snare(vol=0.5))
            for e in (0, 0.5):  # driving eighth-note bass
                mix_into(buf, bt + e * beat, pluck(root, beat * 0.5, 0.5, brightness=3))
            if toms and b == 3 and bar % 2 == 1:
                mix_into(buf, bt + 0.5 * beat, kick(0.2, 0.7))
                mix_into(buf, bt + 0.75 * beat, kick(0.18, 0.8))
        if bar % 2 == 1 and r.random() < 0.9:  # riff stab
            stab = r.choice(tension)
            mix_into(buf, t0 + r.choice([0, beat]), pluck(stab, 1.0, 0.42, brightness=6))
        mix_into(buf, t0, pad_chord((root * 2, root * 3), 4 * beat, 0.16, lfo=0.3))
        bar += 1
        t0 += 4 * beat
    return buf


def track_combat():
    return _combat_core(126, [A2, A2, C3, G3 / 2], tension=[440, 392, 329.63], seed=5)


def track_boss():
    # tritone-flavored, faster, with tom fills
    return _combat_core(140, [A2, A2 * 2 ** (6 / 12), A2, G3 / 2],
                        tension=[466.16, 415.3, 622.25], seed=9, toms=True)


def track_victory():
    buf = np.zeros(int(SR * 14))
    prog = [(261.63, 329.63, 392.0), (349.23, 440.0, 523.25),
            (392.0, 493.88, 587.33), (523.25, 659.26, 784.0)]
    for i, chord in enumerate(prog):
        mix_into(buf, i * 3.0, pad_chord(chord, 3.6, 0.5))
        for j, f in enumerate(chord):
            mix_into(buf, i * 3.0 + j * 0.14, pluck(f, 1.6, 0.35, brightness=5))
    return buf


def make_music():
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    for name, fn in (("town", track_town), ("explore", track_explore),
                     ("combat", track_combat), ("boss", track_boss),
                     ("victory", track_victory)):
        write_wav(MUSIC_DIR / f"{name}.wav", fn(), peak=0.7)


if __name__ == "__main__":
    print("SFX:")
    make_sfx()
    print("Music:")
    make_music()
