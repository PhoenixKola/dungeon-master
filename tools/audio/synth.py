"""Synthesises every sound in the game. Usage: python tools/audio/synth.py [name ...]  (needs numpy, scipy, ffmpeg)"""
import os, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.signal import butter, fftconvolve, lfilter, sosfilt

SR = 44100
OUT = 'public/audio'
NOTE = {n: i for i, n in enumerate(['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'])}
def hz(n): return 440 * 2 ** ((NOTE[n[:-1]] + 12 * (int(n[-1]) + 1) - 69) / 12) if isinstance(n, str) else n
def T(d): return np.arange(int(d * SR)) / SR
def filt(x, lo=None, hi=None, order=2):
    if lo: x = sosfilt(butter(order, lo, 'high', fs=SR, output='sos'), x)
    if hi: x = sosfilt(butter(order, min(hi, SR * .45), 'low', fs=SR, output='sos'), x)
    return x
def env(n, a, r):
    e = np.ones(n); a, r = min(int(a * SR), n // 2), min(int(r * SR), n // 2)
    if a: e[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    if r: e[-r:] *= np.cos(np.linspace(0, np.pi / 2, r)) ** 2
    return e
def pan(x, p=0.): a = (p + 1) * np.pi / 4; return np.stack([x * np.cos(a), x * np.sin(a)])
def saw(f, t, ph=0): p = f * t + ph; return 2 * (p % 1) - 1

# ---- instruments, all returning mono
def pluck(f, d=2.5, bright=.5, r=None):
    f = hz(f); n = int(SR / f); r = r or np.random; x = np.zeros(int(d * SR)); b = filt(r.uniform(-1, 1, n), hi=900 + bright * 7000); x[:n] = b
    # Karplus-Strong as a comb filter with a gentle two-point average in the loop.
    a = np.zeros(n + 2); a[0] = 1; g = .9965 - .0012 * (f / 400); a[n] = -g * .55; a[n + 1] = -g * .45
    y = lfilter([1], a, x); body = filt(y, 90, 5200); return body / (np.abs(body).max() + 1e-9) * env(len(y), .001, .25)
def pad(f, d, bright=1100, a=1.6, r=2.2):
    f = hz(f); t = T(d); y = sum(saw(f * 2 ** (c / 1200), t + .004 * np.sin(2 * np.pi * (.11 + i * .03) * t) / 10, i * .37) for i, c in enumerate((-9, -4, 0, 5, 10)))
    return filt(y / 5, 60, bright, 2) * env(len(t), a, r) * (1 + .12 * np.sin(2 * np.pi * .17 * t))
def choir(f, d, a=1.2, r=1.8, vowel=(620, 1050, 2600)):
    f = hz(f); t = T(d); vib = .0045 * np.sin(2 * np.pi * 4.9 * t) * np.minimum(1, t / 1.5)
    y = sum(saw(f * 2 ** (c / 1200), t + np.cumsum(vib) / SR, i * .21) for i, c in enumerate((-13, -5, 3, 11))) / 4
    out = 0
    for q, g in zip(vowel, (1, .55, .18)): out = out + g * sosfilt(butter(2, [q * .88, q * 1.12], 'band', fs=SR, output='sos'), y)
    return (out * 2.4 + filt(y, hi=350) * .3) * env(len(t), a, r)
def strings(f, d, bright=2200, a=.02, r=.12):
    f = hz(f); t = T(d); y = sum(saw(f * 2 ** (c / 1200), t, i * .29) for i, c in enumerate((-7, 0, 6))) / 3
    return filt(y, 80, bright) * env(len(t), a, r) * (.55 + .45 * np.exp(-t * 7))
def brass(f, d):
    f = hz(f); t = T(d); y = (saw(f, t) + saw(f * 1.004, t, .4)) / 2; lo, hi = filt(y, 50, 420), filt(y, 50, 1700)
    s = np.sin(np.pi * np.minimum(1, t / d)) ** 1.3; return (lo * (1 - s) + hi * s) * env(len(t), .08, .35)
def bell(f, d=4., inh=1.):
    f = hz(f); t = T(d); return sum(g * np.sin(2 * np.pi * f * m * t) * np.exp(-t * k) for m, g, k in ((1, 1, 1.1), (2.0 + .01 * inh, .5, 1.8), (2.76 * inh + 1e-9, .35, 2.6), (5.4, .16, 5), (8.9, .07, 8))) / 2 * env(len(t), .002, .3)
def flute(f, d):
    f = hz(f); t = T(d); v = 1 + .004 * np.sin(2 * np.pi * 5.1 * t) * np.minimum(1, t * 2)
    p = 2 * np.pi * np.cumsum(f * v) / SR; y = np.sin(p) + .28 * np.sin(2 * p) + .1 * np.sin(3 * p); return (y / 1.4 + filt(np.random.randn(len(t)), f * .8, f * 3) * .06) * env(len(t), .09, .22)
def drum(f=58, d=1.1, punch=1.):
    t = T(d); p = 2 * np.pi * np.cumsum(f * (1 + 2.2 * punch * np.exp(-t * 32))) / SR
    return (np.sin(p) * np.exp(-t * 4.6) + filt(np.random.randn(len(t)), 100, 1500) * np.exp(-t * 34) * .5)
def tick(d=.12, lo=4000): t = T(d); return filt(np.random.randn(len(t)), lo) * np.exp(-t * 55)
def noise(d, lo=None, hi=None): return filt(np.random.randn(int(d * SR)), lo, hi)

def verb(x, secs=2.8, wet=.35, damp=3800, seed=1):
    r = np.random.RandomState(seed); n = int(secs * SR); t = np.arange(n) / SR; out = []
    for c in range(2):
        ir = filt(r.randn(n), 140, damp) * np.exp(-t * 6.2 / secs); ir[:int(.012 * SR)] *= np.linspace(0, 1, int(.012 * SR)); ir /= np.sqrt((ir ** 2).sum())
        out.append(fftconvolve(x[c], ir))
    w = np.stack(out) * wet; w[:, :x.shape[1]] += x; return w

class Track:
    def __init__(s, bars, bpm, beats=4, seed=1):
        np.random.seed(seed); s.b = 60 / bpm; s.len = bars * beats * s.b; s.beats = beats; s.n = int(round(s.len * SR)); s.x = np.zeros((2, s.n + SR * 14))
    def add(s, y, bar, beat=0., g=.2, p=0.):
        i = int((bar * s.beats + beat) * s.b * SR); y = pan(y, p) * g; e = min(s.x.shape[1], i + y.shape[1]); s.x[:, i:e] += y[:, :e - i]
    def loop(s, **k):
        # The tail is folded back onto the start, so the loop has no seam.
        w = verb(s.x, **k); out = np.zeros((2, s.n))
        for i in range(0, w.shape[1], s.n): c = w[:, i:i + s.n]; out[:, :c.shape[1]] += c
        return out

def master(x, peak=.82, drive=1.):
    x = x - x.mean(axis=1, keepdims=True); r = np.sqrt((x ** 2).mean()) + 1e-9; x = np.tanh(x / r * .16 * drive * 1.6) / 1.6; return x / max(np.abs(x).max(), 1e-9) * min(peak, np.abs(x).max() * 1.35)

# ---- music. The moon theme (A D F E | C D Bb A) runs through all of it.
THEME = [('A4', 0, 2), ('D5', 2, 1), ('F5', 3, 1.5), ('E5', 4.5, 2.5), ('C5', 8, 2), ('D5', 10, 1), ('Bb4', 11, 1.5), ('A4', 12.5, 3)]
CH = {'Dm': ['D3', 'A3', 'D4', 'F4'], 'Bb': ['Bb2', 'F3', 'Bb3', 'D4'], 'F': ['F2', 'C3', 'A3', 'C4'], 'C': ['C3', 'G3', 'C4', 'E4'], 'Gm': ['G2', 'D3', 'Bb3', 'D4'], 'A': ['A2', 'E3', 'A3', 'Db4'], 'Am': ['A2', 'E3', 'A3', 'C4'], 'G': ['G2', 'D3', 'G3', 'B3'], 'D': ['D3', 'A3', 'D4', 'Gb4'], 'Eb': ['Eb3', 'Bb3', 'Eb4', 'G4']}
def low(n): return n[:-1] + str(int(n[-1]) - 1)
def up(n): return n[:-1] + str(int(n[-1]) + 1)

def title():
    t = Track(16, 66, seed=3)
    for i, c in enumerate(['Dm', 'Bb', 'F', 'C', 'Dm', 'Gm', 'Bb', 'A'] * 2):
        n = CH[c]
        for j, k in enumerate(n): t.add(pad(k, 4.6 * t.b + 1.5, 900), i, 0, .13, (j - 1.5) * .3)
        t.add(pad(low(n[0]), 4.4 * t.b + 1, 260), i, 0, .26)
        for j, k in enumerate([n[0], n[1], n[2], n[3], up(n[2]), n[3], n[2], n[1]]): t.add(pluck(k, 3, .35), i, j * .5, .15, .35 * np.sin(j))
        if i >= 8: t.add(choir(n[2], 4.4 * t.b), i, 0, .16, -.3); t.add(choir(n[3], 4.4 * t.b), i, 0, .14, .3)
    for r in (4, 8, 12):
        for n, b, d in THEME: t.add(bell(up(n), 5), r, b, .07, .25); t.add(flute(n, d * t.b + .2), r, b, .11 if r > 4 else .07, -.15)
    return t.loop(secs=4.2, wet=.6)
def village():
    t = Track(16, 84, 3, seed=4)
    for i, c in enumerate(['Dm', 'C', 'F', 'Gm', 'Dm', 'Bb', 'C', 'Dm'] * 2):
        n = CH[c]
        for j, k in enumerate([n[0], n[2], n[3], n[2], up(n[1]), n[3]]): t.add(pluck(k, 2.4, .55), i, j * .5, .2 if j == 0 else .13, -.25)
        for k in n[1:]: t.add(pad(k, 3 * t.b + 1.4, 700), i, 0, .06)
        t.add(pluck(low(n[0]), 2.6, .2), i, 0, .22)
    mel = [('D5', 0, 1.5), ('E5', 1.5, .5), ('F5', 2, 1), ('E5', 3, 2), ('C5', 5, 1), ('A4', 6, 2), ('C5', 8, 1), ('D5', 9, 3), ('F5', 12, 1.5), ('G5', 13.5, .5), ('A5', 14, 1), ('F5', 15, 2), ('D5', 17, 1), ('E5', 18, 1), ('C5', 19, 1), ('E5', 20, 1), ('D5', 21, 3)]
    for n, b, d in mel: t.add(flute(n, d * t.b), 8, b, .13, .2); t.add(pluck(n, 2, .7), 8, b, .06, .4)
    return t.loop(secs=2.4, wet=.4)
def forest():
    t = Track(14, 60, seed=5)
    for i, c in enumerate(['Dm', 'Dm', 'Bb', 'Gm', 'Dm', 'C', 'Am'] * 2):
        n = CH[c]
        for k in n[:3]: t.add(pad(k, 4 * t.b + 2.4, 520), i, 0, .12)
        t.add(pad(low(n[0]), 4 * t.b + 2, 180), i, 0, .26)
        for b in ((0, 1.5, 3) if i % 2 else (.5, 2)): t.add(pluck(np.random.choice(n[1:] + [up(n[2])]), 3.4, .3), i, b, .14, np.random.uniform(-.6, .6))
    for n, b, d in THEME: t.add(flute(low(n), d * t.b + .3), 4, b, .12, -.3); t.add(flute(n, d * t.b + .3), 10, b, .07, .4)
    return t.loop(secs=3.8, wet=.65)
def caves():
    t = Track(12, 54, seed=6)
    for i, c in enumerate(['Dm', 'Dm', 'Eb', 'Dm', 'Gm', 'A'] * 2):
        n = CH[c]; t.add(pad(low(low(n[0])) if n[0][-1] == '3' else low(n[0]), 4 * t.b + 2.5, 240), i, 0, .42); t.add(pad(n[1], 4 * t.b + 2, 380), i, 0, .13, -.3); t.add(choir(low(n[2]), 4 * t.b + .5, 2, 2, (420, 800, 2200)), i, 0, .12, .3)
        t.add(drum(46, 1.8, .6), i, 0, .34); t.add(drum(52, 1.4, .5), i, 2.75, .16)
        for _ in range(2): t.add(bell(np.random.choice(['D5', 'A5', 'Eb5']), 3, 1.09), i, np.random.uniform(0, 4), .025, np.random.uniform(-.8, .8))
    return t.loop(secs=4.6, wet=.7, damp=2400)
def frost():
    t = Track(12, 58, seed=7)
    for i, c in enumerate(['Dm', 'Am', 'Bb', 'F', 'Gm', 'Dm'] * 2):
        n = CH[c]
        for j, k in enumerate(n): t.add(pad(up(k), 4 * t.b + 2.6, 2400), i, 0, .05, (j - 1.5) * .4)
        t.add(pad(n[0], 4 * t.b + 2, 300), i, 0, .2)
        for j in range(6): t.add(bell(up(up(np.random.choice(n[1:]))) if j % 3 else up(n[3]), 4), i, j * .66, .05, np.random.uniform(-.7, .7))
    for n, b, d in THEME: t.add(choir(n, d * t.b + .8), 6, b, .15)
    return t.loop(secs=5.2, wet=.7, damp=7000)
def mire():
    t = Track(12, 56, seed=8)
    for i, c in enumerate(['Dm', 'Eb', 'Dm', 'Gm', 'Eb', 'A'] * 2):
        n = CH[c]; t.add(pad(low(n[0]), 4 * t.b + 2.4, 260), i, 0, .34)
        for k in n[1:3]: y = pad(k, 4 * t.b + 2, 600); t.add(y * (1 + .3 * np.sin(2 * np.pi * 3.1 * T(len(y) / SR)[:len(y)])), i, 0, .11, .3)
        for b, k in ((0, n[2]), (.75, n[3]), (2.5, n[1])): t.add(pluck(k, 2.6, .15), i, b, .16, -.4)
        t.add(drum(62, .7, .3), i, 1.5, .12)
    for n, b, d in THEME: f = hz(low(n)); t.add(strings(f, d * t.b, 900, .3, .5), 6, b, .16, .2)
    return t.loop(secs=3.4, wet=.55, damp=2600)
def battle(boss=False):
    bpm = 138 if boss else 122; t = Track(16, bpm, seed=9 + boss)
    prog = (['Dm', 'Dm', 'Bb', 'C', 'Dm', 'Gm', 'Eb', 'A'] if boss else ['Dm', 'Dm', 'Bb', 'C', 'Dm', 'F', 'Gm', 'A']) * 2
    pat = [0, 0, 1, 0, 2, 0, 1, 0, 0, 0, 1, 0, 3, 2, 1, 0]
    for i, c in enumerate(prog):
        n = CH[c]
        for j, k in enumerate(pat): t.add(strings(low(n[k]), t.b * .24, 1700 + 900 * (j % 4 == 0)), i, j * .25, .3 if j % 4 == 0 else .19, -.25 + .5 * (j % 2))
        t.add(strings(low(low(n[0])) if n[0][-1] == '3' else low(n[0]), t.b * 3.9, 500, .05, .4), i, 0, .4)
        for b, g in ((0, .62), (1.5, .3), (2, .5), (3, .28), (3.5, .34)) + (((.75, .22), (2.75, .3)) if boss else ()): t.add(drum(50 if g > .4 else 72, .9), i, b, g, .1 if g > .4 else -.3)
        for j in range(8): t.add(tick(), i, j * .5 + .25, .05, .5)
        if i % 8 >= 4 or boss:
            for k in n[1:]: t.add(brass(k, t.b * 3.6), i, 0, .13)
        if boss: t.add(choir(n[3], t.b * 4, .15, .3), i, 0, .3, -.3); t.add(choir(up(n[1]), t.b * 4, .15, .3), i, 0, .24, .3)
        if i % 8 == 7:
            for j in range(6): t.add(drum(80 + j * 6, .5), i, 2.5 + j * .25, .22 + .05 * j)
    for n, b, d in THEME:
        for r in ((4, 12) if not boss else (0, 8, 12)): t.add(brass(n, d * t.b), r, b, .26); t.add(strings(up(n), d * t.b, 3000, .05, .3), r, b, .1, .3)
    return t.loop(secs=1.9, wet=.32)
def boss(): return battle(True)
def ending():
    t = Track(16, 60, seed=12)
    for i, c in enumerate(['Bb', 'C', 'Dm', 'F', 'Gm', 'C', 'F', 'F', 'Bb', 'C', 'Am', 'Dm', 'Gm', 'C', 'D', 'D']):
        n = CH[c]
        for j, k in enumerate(n): t.add(pad(k, 4 * t.b + 2.2, 1300), i, 0, .11, (j - 1.5) * .3); t.add(choir(k, 4 * t.b + .6), i, 0, .06 + .06 * (i >= 8), (1.5 - j) * .3)
        t.add(pad(low(n[0]), 4 * t.b + 1, 280), i, 0, .24)
        for j, k in enumerate([n[0], n[2], n[3], up(n[1]), up(n[2]), up(n[1]), n[3], n[2]]): t.add(pluck(k, 3.2, .4), i, j * .5, .12, .4 * np.sin(j * .9))
    for r in (2, 8): 
        for n, b, d in [('A4', 0, 2), ('D5', 2, 1), ('F5', 3, 1.5), ('G5', 4.5, 2.5), ('A5', 8, 2), ('G5', 10, 1), ('F5', 11, 1.5), ('E5', 12.5, 3)]: t.add(flute(n, d * t.b + .3), r, b, .13); t.add(bell(up(n), 4), r, b, .04, .4)
    return t.loop(secs=4.5, wet=.6)

# ---- ambience
def seam(x, f=2.):
    n = int(f * SR); a = np.linspace(0, 1, n); y = x[:, n:].copy(); y[:, -n:] = y[:, -n:] * np.sqrt(1 - a) + x[:, :n] * np.sqrt(a); return y
def slow(n, k, seed): r = np.random.RandomState(seed); p = r.uniform(0, 1, k + 1); p[-1] = p[0]; return np.interp(np.linspace(0, k, n), np.arange(k + 1), p)
def wind(d=24, lo=200, hi=900, seed=1):
    np.random.seed(seed); n = int(d * SR); out = []
    for c in range(2): a = slow(n, 9, seed + c); out.append(filt(np.random.randn(n), lo, hi) * (.25 + a) + filt(np.random.randn(n), hi * 1.4, hi * 1.7, 2) * a ** 3 * .5)
    return np.stack(out)
def drops(x, count, f=(900, 2600), g=.3, seed=2):
    r = np.random.RandomState(seed); y = np.zeros_like(x)
    for _ in range(count):
        t = T(.25); q = r.uniform(*f); s = np.sin(2 * np.pi * np.cumsum(q * (1 + .5 * np.exp(-t * 60))) / SR) * np.exp(-t * 26); i = r.randint(0, x.shape[1] - len(t)); y[:, i:i + len(t)] += pan(s, r.uniform(-.8, .8)) * g * r.uniform(.3, 1)
    return x + verb(y, 2.5, .7)[:, :x.shape[1]]
def amb_night():
    x = wind(24, 150, 600, 3) * .5; r = np.random.RandomState(4); y = np.zeros_like(x)
    for v in range(5):
        f = r.uniform(3300, 4700); p = r.uniform(-.8, .8); i = r.randint(0, SR)
        while i < x.shape[1] - SR:
            t = T(.045 * 6); s = np.sin(2 * np.pi * f * t) * np.maximum(0, np.sin(2 * np.pi * t / .09)) ** 2; y[:, i:i + len(t)] += pan(s, p) * .035; i += int(SR * r.uniform(.5, 1.9))
    return seam(x + y)
def amb_cave(): return seam(drops(wind(24, 60, 260, 5) * .6, 26))
def amb_ice(): return seam(drops(wind(24, 500, 1900, 6) * .35, 12, (2200, 5200), .16))
def amb_marsh():
    x = drops(wind(24, 120, 420, 7) * .5, 30, (240, 700), .3); r = np.random.RandomState(8); y = np.zeros_like(x)
    for _ in range(26): t = T(.32); f = r.uniform(120, 210); s = saw(f, t) * np.maximum(0, np.sin(2 * np.pi * 27 * t)) * env(len(t), .04, .1); i = r.randint(0, x.shape[1] - SR); y[:, i:i + len(t)] += pan(filt(s, 200, 1300), r.uniform(-.9, .9)) * r.uniform(.04, .16)
    return seam(x + verb(y, 1.5, .4)[:, :x.shape[1]])
def amb_fire():
    np.random.seed(9); n = 24 * SR; x = np.stack([filt(np.random.randn(n), 60, 420) * (.4 + .4 * slow(n, 60, c)) for c in range(2)]) * .7; r = np.random.RandomState(10)
    for _ in range(330): t = T(r.uniform(.006, .05)); s = np.random.randn(len(t)) * np.exp(-t * 140); i = r.randint(0, n - 4000); x[:, i:i + len(t)] += pan(filt(s, 900), r.uniform(-.5, .5)) * r.uniform(.1, 1.1)
    return seam(x)
def amb_moon():
    x = wind(24, 300, 800, 11) * .22; t = T(24)
    for i, k in enumerate(['D5', 'A5', 'E6', 'F5']): x += pan(np.sin(2 * np.pi * hz(k) * t) * (.5 + .5 * np.sin(2 * np.pi * (.05 + i * .021) * t)) ** 2, (i - 1.5) * .5) * .028
    return seam(x)

# ---- effects
def fx(y, wet=.18, secs=1.1, p=0., damp=5000): return verb(pan(y, p), secs, wet, damp)
def mix(*parts):
    n = max(int(o * SR) + len(y) for y, o, g in parts); x = np.zeros(n)
    for y, o, g in parts: i = int(o * SR); x[i:i + len(y)] += y * g
    return x
def sweep(d, f0, f1, q=.35, curve=1.): 
    n = int(d * SR); x = np.random.randn(n); out = np.zeros(n); k = 24; w = n // k + 1
    for i in range(-1, k + 1):
        c = np.clip((i + .5) / k, 0, 1) ** curve; f = f0 * (f1 / f0) ** c; h = np.zeros(n); a, b = max(0, i * w), min(n, (i + 2) * w)
        if a >= b: continue
        h[a:b] = np.sin(np.linspace(0, np.pi, 2 * w))[a - i * w:b - i * w]; out += sosfilt(butter(1, [f * (1 - q), min(f * (1 + q), 20000)], 'band', fs=SR, output='sos'), x) * h
    return out * env(n, d * .3, d * .5)
def ex(d, k): return np.exp(-T(d) * k)
def tone(f, d, k=6, h=(1, .3, .1)): t = T(d); return sum(g * np.sin(2 * np.pi * hz(f) * (i + 1) * t) for i, g in enumerate(h)) * np.exp(-t * k) * env(len(t), .004, .05)
def gliss(f0, f1, d): t = T(d); return np.sin(2 * np.pi * np.cumsum(f0 * (f1 / f0) ** (t / d)) / SR) * env(len(t), d * .1, d * .5)
def metal(seed, d=.8, base=700, k=6): 
    r = np.random.RandomState(seed); t = T(d); return sum(r.uniform(.3, 1) * np.sin(2 * np.pi * base * m * r.uniform(.97, 1.03) * t) * np.exp(-t * k * (1 + i * .35)) for i, m in enumerate((1, 1.51, 2.27, 3.13, 4.4, 5.9))) / 3
def crackle(d, n, seed): 
    r = np.random.RandomState(seed); x = np.zeros(int(d * SR))
    for _ in range(n): i = r.randint(0, len(x) - 800); x[i:i + 700] += r.randn(700) * np.exp(-np.arange(700) / 90) * r.uniform(.2, 1)
    return filt(x, 1200)
SFX = {
    'hover': lambda: fx(tone('A6', .06, 60) * .3, .05), 'click': lambda: fx(mix((tone('D5', .12, 34), 0, .6), (tick(.05, 2500), 0, .25)), .1),
    'open': lambda: fx(mix((sweep(.28, 500, 2400), 0, .5), (tone('A5', .4, 9), .05, .16)), .25), 'close': lambda: fx(sweep(.22, 2200, 500) * .5, .2),
    'page': lambda: fx(mix((sweep(.18, 2500, 5000), 0, .6), (sweep(.14, 5000, 2200), .12, .5)), .1), 'deny': lambda: fx(mix((tone('D3', .16, 16), 0, .7), (tone('Db3', .2, 14), .09, .7)), .1),
    'coin': lambda: fx(mix(*[(metal(i, .5, 2600 + i * 260, 11), i * .055, .5) for i in range(4)]), .15), 'item': lambda: fx(mix((bell('D6', 1.2), 0, .5), (bell('A6', 1.2), .08, .4)), .3),
    'equip': lambda: fx(mix((metal(5, .5, 900, 12), .03, .5), (noise(.12, 400, 3000) * ex(.12, 30), 0, .6)), .15), 'potion': lambda: fx(mix(*[(gliss(260 + i * 50, 520 + i * 70, .1), i * .1, .5) for i in range(4)], (bell('A5', .9), .4, .3)), .2),
    'step': lambda: fx(mix(*[(noise(.12, 90, 900) * ex(.12, 32), i * .2, .7 - i * .12) for i in range(4)]), .25), 'unlock': lambda: fx(mix((metal(8, .4, 500, 14), 0, .7), (drum(60, .8), .16, .8), (bell('D5', 2.5), .22, .4), (bell('A5', 2.5), .34, .3)), .45, 2.4),
    'search': lambda: fx(mix((noise(.5, 200, 1500) * env(SR // 2, .1, .3), 0, .4), (noise(.2, 100, 700) * ex(.2, 18), .3, .8), (drum(48, .6), .42, .5)), .3), 'rest': lambda: fx(mix(*[(pluck(n, 2.4, .3), i * .16, .4) for i, n in enumerate(['D4', 'F4', 'A4', 'D5'])]), .5, 2.6),
    'slash1': lambda: fx(mix((sweep(.2, 1400, 6500), 0, 1), (metal(11, .3, 2300, 18), .06, .14)), .12), 'slash2': lambda: fx(mix((sweep(.18, 6000, 1500), 0, 1), (metal(12, .3, 1900, 18), .05, .14)), .12), 'slash3': lambda: fx(sweep(.24, 900, 5200) * 1., .14),
    'hit1': lambda: fx(mix((drum(95, .35, 1.4), 0, .9), (noise(.12, 500, 5000) * ex(.12, 40), 0, .6)), .1), 'hit2': lambda: fx(mix((drum(82, .4, 1.6), 0, .9), (noise(.14, 300, 3500) * ex(.14, 34), 0, .7)), .1), 'hit3': lambda: fx(mix((drum(108, .3, 1.2), 0, .8), (crackle(.18, 9, 3), 0, .5)), .1),
    'crit': lambda: fx(mix((drum(62, .8, 2.2), 0, 1), (noise(.3, 300, 7000) * ex(.3, 16), 0, .7), (metal(21, .9, 1300, 6), .01, .35)), .3, 1.6), 'heavy': lambda: fx(mix((drum(44, 1.2, 2.4), 0, 1.2), (noise(.6, 60, 1400) * ex(.6, 9), 0, .9), (crackle(.6, 26, 5), .04, .5)), .35, 1.8),
    'block': lambda: fx(mix((metal(31, .8, 620, 8), 0, .8), (drum(90, .3), 0, .6)), .25), 'miss': lambda: fx(sweep(.26, 900, 3000) * .6, .1), 'guard': lambda: fx(mix((metal(33, .7, 480, 9), .02, .5), (sweep(.2, 400, 1400), 0, .4)), .2),
    'fire': lambda: fx(mix((sweep(.5, 300, 1900), 0, .9), (noise(.8, 80, 900) * ex(.8, 5), .22, .9), (crackle(.8, 40, 7), .2, .5), (drum(55, .7), .24, .7)), .25), 'frost': lambda: fx(mix((sweep(.3, 3000, 8000), 0, .5), *[(bell(3000 + 700 * i, .9, 1.13), .16 + i * .03, .3) for i in range(5)], (crackle(.3, 16, 8), .2, .8)), .35, 1.8),
    'lightning': lambda: fx(mix((crackle(.35, 90, 9), 0, 1), (noise(.9, 50, 2600) * ex(.9, 6), .05, 1), (drum(50, .9, 3), .05, .8)), .35, 2.2), 'shadow': lambda: fx(mix((sweep(.5, 2500, 200), 0, .8), (gliss(220, 70, .7), .1, .7), (choir('D3', .8, .1, .5), 0, .4)), .4, 2),
    'holy': lambda: fx(mix(*[(bell(n, 2), i * .07, .35) for i, n in enumerate(['D5', 'Gb5', 'A5', 'D6'])], (choir('D5', 1.2, .2, .7), 0, .35)), .5, 2.6), 'arcane': lambda: fx(mix((gliss(300, 1500, .4), 0, .3), *[(bell(n, 1.5, 1.06), .1 + i * .06, .3) for i, n in enumerate(['F5', 'Ab5', 'D6'])], (sweep(.5, 700, 3800), 0, .5)), .4, 2),
    'poison': lambda: fx(mix(*[(gliss(180 + 60 * i, 420 + 50 * i, .09), i * .06, .5) for i in range(6)], (sweep(.4, 1500, 500), 0, .5)), .2), 'heal': lambda: fx(mix(*[(bell(n, 1.8), i * .09, .35) for i, n in enumerate(['F5', 'A5', 'C6', 'F6'])], (sweep(.7, 1200, 5000), 0, .15)), .5, 2.2),
    'windup': lambda: fx(mix((gliss(70, 150, .9), 0, .9), (choir('D3', 1., .3, .4), 0, .7), (choir('Eb3', 1., .3, .4), 0, .7), (drum(46, .8), 0, .7)), .4, 2), 'interrupt': lambda: fx(mix((metal(41, .7, 1100, 7), 0, .7), (crackle(.4, 30, 11), 0, .8), (gliss(700, 160, .35), 0, .4)), .3),
    'enrage': lambda: fx(mix((filt(saw(74, T(1.3)) + saw(78, T(1.3)), 60, 900) * env(int(1.3 * SR), .15, .7), 0, .8), (drum(42, 1.4, 2), 0, 1), (noise(1., 100, 1100) * env(SR, .1, .7), 0, .4)), .45, 2.4), 'death': lambda: fx(mix((sweep(.9, 1800, 160), 0, .7), (drum(50, .9), .03, .7), (gliss(240, 50, .8), 0, .35)), .4, 2),
    'charged': lambda: fx(mix(*[(bell(n, 2.6), i * .1, .4) for i, n in enumerate(['A4', 'D5', 'A5'])], (choir('D4', 1.6, .5, .8), 0, .5)), .55, 2.8), 'transform': lambda: fx(mix((sweep(1., 200, 5000), 0, .8), (drum(40, 1.8, 3), .9, 1.3), *[(choir(n, 2.2, .1, 1.2), .9, .6) for n in ('D3', 'A3', 'D4', 'F4')], (metal(51, 2, 520, 2.5), .9, .4)), .5, 3),
    'levelup': lambda: fx(mix(*[(brass(n, .9 if i < 3 else 1.8), o, .5) for i, (n, o) in enumerate([('D4', 0), ('F4', .16), ('A4', .32), ('D5', .5)])], *[(bell(n, 2.4), .5 + i * .06, .25) for i, n in enumerate(['D6', 'A6', 'F6'])], (drum(55, 1.2), .5, .8)), .45, 2.4),
    'victory': lambda: fx(mix(*[(brass(n, d), o, .45) for n, o, d in [('D4', 0, .4), ('A4', .25, .4), ('D5', .5, 2.4), ('Gb4', .5, 2.4), ('A3', .5, 2.4)]], (choir('D4', 2.6, .3, 1.4), .5, .5), (drum(50, 1.4), 0, .7), (drum(46, 1.6), .5, 1)), .45, 2.6),
    'defeat': lambda: fx(mix(*[(choir(n, 3.6, .3, 2.2), o, .6) for n, o in [('D3', 0), ('F3', 0), ('A3', 0), ('Db3', 1.6)]], (drum(38, 2.4, 1), 0, 1.1), (bell('D4', 5), .1, .6), (bell('Db4', 5), 1.7, .5)), .6, 4), 'achievement': lambda: fx(mix(*[(bell(n, 2), i * .08, .4) for i, n in enumerate(['A5', 'D6', 'Gb6', 'A6'])]), .45, 2.2),
    'encounter': lambda: fx(mix((drum(44, 1.6, 2.4), 0, 1.2), (brass('D3', 1.1), .02, .7), (brass('Ab3', 1.1), .02, .55), (sweep(.5, 300, 3000), 0, .5)), .4, 2.2), 'flee': lambda: fx(mix(*[(noise(.1, 100, 900) * ex(.1, 36), i * .11, .7) for i in range(5)], (sweep(.5, 800, 2600), 0, .4)), .2), 'text': lambda: fx(tone('D5', .03, 120) * .25, .02),
}
MUSIC = {f'm_{f.__name__}': f for f in (title, village, forest, ending, caves, frost, mire, battle, boss)}
AMB = dict(amb_night=amb_night, amb_cave=amb_cave, amb_ice=amb_ice, amb_marsh=amb_marsh, amb_fire=amb_fire, amb_moon=amb_moon)

def render(name):
    np.random.seed(abs(hash(name)) % 9999 if name in SFX else 1)
    if name in SFX:
        x = SFX[name](); x = x / np.abs(x).max() * .85; e = np.where(np.abs(x).max(axis=0) > .002)[0][-1]; x = x[:, :e]; x[:, -400:] *= np.linspace(1, 0, 400); q = '4'
    elif name in AMB: x = AMB[name](); x = np.tanh(x / np.sqrt((x ** 2).mean()) * .1 / .5) * .5; q = '2'
    else: x = master(MUSIC[name](), .85); q = '4'
    p = f'{OUT}/{name}.ogg'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'libvorbis', '-q:a', q, p], input=x.T.astype(np.float32).tobytes(), check=True)
    return f'{name} {x.shape[1] / SR:.1f}s peak {np.abs(x).max():.2f} rms {np.sqrt((x ** 2).mean()):.3f}'

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True); names = sys.argv[1:] or [*MUSIC, *AMB, *SFX]
    with ProcessPoolExecutor(5) as ex_: 
        for r in ex_.map(render, names): print(r)
