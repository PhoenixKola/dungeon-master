"""Measures peak, loudness and loop seams of every sound. Needs ffmpeg and numpy."""
import pathlib, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np

def read(f):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-f', 'f32le', '-ac', '2', '-ar', '44100', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)

def look(f):
    a = read(f); m = a.mean(1); peak = float(np.abs(a).max()); rms = 20 * np.log10(np.sqrt((m ** 2).mean()) + 1e-9); bad = []
    if peak > 0.999: bad.append('clips')
    if peak < 0.05: bad.append('near silent')
    if abs(float(m.mean())) > 0.01: bad.append('dc offset')
    seam = ''
    if f.stem.startswith(('m_', 'amb_')):
        jump = float(np.abs(a[0] - a[-1]).max()); usual = float(np.percentile(np.abs(np.diff(m)), 99.9)); e = [np.sqrt((x ** 2).mean()) for x in (m[-22050:], m[:22050])]
        seam = f'jump {jump:.3f} (usual {usual:.3f})  end/start {20 * np.log10((e[0] + 1e-6) / (e[1] + 1e-6)):+.1f} dB'
        if jump > max(0.05, usual * 2): bad.append('seam click')
        if abs(20 * np.log10((e[0] + 1e-6) / (e[1] + 1e-6))) > 8: bad.append('seam level')
    return f'{f.stem:14} {len(m) / 44100:6.1f}s peak {peak:.2f} rms {rms:6.1f} {seam} {" ".join(bad).upper()}', bool(bad)

files = sorted(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'public/audio').glob('*.ogg'))
with ThreadPoolExecutor(4) as ex: rows = list(ex.map(look, files))
print('\n'.join(r for r, _ in rows)); print(sum(b for _, b in rows), 'flagged of', len(rows))
