"""Turns art-source PNGs into the compressed files in public/art. Needs pillow, numpy, scipy, onnxruntime and a Depth Anything V2 small model."""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from scipy import ndimage

SRC, OUT = 'art-source', 'public/art'
MODEL = sys.argv[1] if len(sys.argv) > 1 else None
os.makedirs(OUT, exist_ok=True)
manifest = json.loads(subprocess.check_output(['node', '--input-type=module', '-e', "import {ART} from './tools/art/manifest.mjs';console.log(JSON.stringify(ART))"], encoding='utf8'))
session = None
lock = Lock()

def fresh(src, dst):
    return os.path.exists(dst) and os.path.getmtime(dst) > os.path.getmtime(src)

def depth(im):
    global session
    if session is None:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 6
        session = ort.InferenceSession(MODEL, o, providers=['CPUExecutionProvider'])
    w, h = 924, 518
    x = np.asarray(im.convert('RGB').resize((w, h), Image.LANCZOS), np.float32) / 255
    x = ((x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).astype(np.float32).transpose(2, 0, 1)[None]
    d = session.run(None, {session.get_inputs()[0].name: x})[0].squeeze()
    lo, hi = np.percentile(d, [1, 99]); d = np.clip((d - lo) / (hi - lo), 0, 1)
    # Grow near shapes slightly so parallax stretches the background, not the silhouettes.
    d = ndimage.gaussian_filter(ndimage.grey_dilation(d, size=(5, 5)), 1.6)
    return Image.fromarray((d * 255).astype(np.uint8)).resize((960, 540), Image.BICUBIC)

def save_depth(im, dst, **k):
    with lock: d = depth(im)
    d.save(dst, **k)

def clean(im):
    a = np.asarray(im.convert('RGBA')).astype(np.float32)
    al = np.clip((a[..., 3] - 10) / 236, 0, 1)
    lab, n = ndimage.label(al > 0.06)
    if n > 1:
        size = ndimage.sum_labels(np.ones_like(lab), lab, range(1, n + 1)); keep = np.concatenate([[False], size > max(30, size.max() * 0.0004)])
        al = al * keep[lab]
    a[..., 3] = al * 255
    return Image.fromarray(a.astype(np.uint8))

def trim(im, pad=6):
    b = Image.fromarray((np.asarray(im)[..., 3] > 12).astype(np.uint8) * 255).getbbox()
    c = Image.new('RGBA', (b[2] - b[0] + pad * 2, b[3] - b[1] + pad * 2)); c.paste(im.crop(b), (pad, pad)); return c

meta_path = f'{OUT}/meta.json'
meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
def job(a):
    src = f"{SRC}/{a['id']}.png"
    if not os.path.exists(src): print('missing', a['id']); return
    name = a['id'].split('/')[1]
    if a['kind'] == 'room':
        dst = f'{OUT}/{name}.webp'
        if fresh(src, dst): return
        im = Image.open(src).convert('RGB').resize((1920, 1080), Image.LANCZOS)
        im.save(dst, quality=86, method=6)
        if name != 'map': save_depth(im, f'{OUT}/{name}_d.webp', quality=88, method=6)
    elif a['kind'] == 'cutout':
        dst = f'{OUT}/{name}.webp'
        if fresh(src, dst): return
        im = trim(clean(Image.open(src))); im.thumbnail((1024, 1024), Image.LANCZOS)
        im.save(dst, quality=88, alpha_quality=95, method=6)
        meta[name] = [im.width, im.height]
    else:
        im = clean(Image.open(src)); W, H = im.size; al = np.asarray(im)[..., 3] > 30
        lab, n = ndimage.label(ndimage.binary_dilation(al, iterations=7))
        cells = {}
        for i, (cy, cx) in enumerate(ndimage.center_of_mass(al, lab, range(1, n + 1)) if n else []):
            cells.setdefault((int(cy / H * a['rows']), int(cx / W * a['cols'])), []).append(i + 1)
        for i, icon in enumerate(a['names']):
            r, c = divmod(i, a['cols']); parts = cells.get((r, c))
            if not parts: print('EMPTY CELL', a['id'], icon); continue
            px = np.asarray(im).copy(); px[..., 3] = np.where(np.isin(lab, parts), px[..., 3], 0)
            t = trim(Image.fromarray(px), 0); s = max(t.size); q = Image.new('RGBA', (s, s)); q.paste(t, ((s - t.width) // 2, (s - t.height) // 2))
            prefix = 'sk_' if name == 'skills' else 'i_'
            q.resize((192, 192), Image.LANCZOS).save(f'{OUT}/{prefix}{icon}.webp', quality=88, alpha_quality=95, method=6)
    print('done', a['id'])
with ThreadPoolExecutor(5) as pool: list(pool.map(job, manifest))
json.dump(meta, open(meta_path, 'w'), indent=0)
print(sum(os.path.getsize(f'{OUT}/{f}') for f in os.listdir(OUT)) // 1024, 'KB')
