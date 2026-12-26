"""Hypercut per-frame FX, shared by build_template.py (preview) and export_resolve.py (Resolve overlays).
Events are plain data so they can live in cut.json:
  {"type": "leak",   "start": f, "n": n, "col": [r,g,b], "path": [x0,y0,x1,y1]}   screen-blended soft blob
  {"type": "flash",  "start": f, "n": n, "a": [a0, a1, ...]}                    screen-blended white, per-frame strength
  {"type": "glitch", "start": f, "n": n}                                          band shifts, RGB split, cyan bar, scanlines
  {"type": "fade",   "start": f, "n": n}                                          fade to black
  {"type": "neg",    "start": f, "n": n}                                          black-and-white negative (3-5 f, on a cut)
  {"type": "slash",  "start": f, "n": n, "bars": 4}                               next shot arrives through diagonal bars, one by one; start = cut - n
  {"type": "panel",  "start": f, "n": n, "box": [cx,cy,w,h], "r": .06, "bg": [r,g,b]}   picture shrinks into a rounded frame on a plain colour
"slash" needs the frame n later: pass ahead=frames[i+n] (build_template.py keeps a small look-ahead buffer).
Order per frame: screen layer (leaks + flashes) -> glitch -> fade -> grain. Every frame uses its own seed, so overlays
exported for Resolve reproduce the preview exactly."""
import subprocess
import numpy as np

_grid = {}
def _xy(W, H):
    if (W, H) not in _grid: _grid[(W, H)] = np.mgrid[0:H, 0:W].astype(np.float32)
    return _grid[(W, H)]

def active(events, i, kinds):
    return [(e, i - e['start']) for e in events if e['type'] in kinds and e['start'] <= i < e['start'] + e['n']]

def screen_layer(events, i, W, H):
    """Combined leak + flash layer for frame i (0..255 float), or None. Composite with Screen."""
    acc = None
    for e, k in active(events, i, ('leak', 'flash')):
        if e['type'] == 'leak':
            yy, xx = _xy(W, H); p = k / max(e['n'] - 1, 1); env = np.sin(np.pi * p) ** 1.5; x0, y0, x1, y1 = e['path']
            cx, cy = W * (x0 + (x1 - x0) * p), H * (y0 + (y1 - y0) * p)
            L = np.exp(-(((xx - cx) / (W * 0.55)) ** 2 + ((yy - cy) / (H * 0.45)) ** 2))[..., None] * env * np.array(e['col'], np.float32)
        else:
            L = np.full((H, W, 3), 255 * e['a'][k], np.float32)
        acc = L if acc is None else 255 - (255 - acc) * (255 - L) / 255
    return acc

def screen(img, layer): return img if layer is None else 255 - (255 - img) * (255 - layer) / 255

def glitch(img, i):
    rng = np.random.default_rng(100_000 + i); H, W = img.shape[:2]; out = img.copy()
    for _ in range(rng.integers(4, 9)):
        y0 = rng.integers(0, H - 40); hgt = rng.integers(12, 140); dx = rng.integers(-160, 160)
        out[y0:y0 + hgt] = np.roll(out[y0:y0 + hgt], dx, axis=1)
    out[..., 0] = np.roll(out[..., 0], 14, axis=1); out[..., 2] = np.roll(out[..., 2], -14, axis=1)          # RGB split
    y0 = rng.integers(0, H - 30); out[y0:y0 + 26] = out[y0:y0 + 26] * 0.4 + np.array([40, 255, 230]) * 0.6   # cyan bar
    out[::3] *= 0.85                                                                                          # scanlines
    return out

def grain(i, W, H, sigma=4.5):
    return np.random.default_rng(i).normal(0, sigma, (H // 2, W // 2, 1)).repeat(2, 0).repeat(2, 1).astype(np.float32)

def cadence(src, fps):
    """ffmpeg filters + speed so 30/60p clips never lose frames unevenly on the timeline (fps= alone drops every 5th: judder).
    30p or 60p on a 24 fps timeline plays at 80 %, every kept frame evenly spaced. 24p stays 1:1."""
    a, b = map(int, subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=avg_frame_rate', '-of', 'csv=p=0', src],
                                   capture_output=True, text=True, check=True).stdout.strip().strip(',').split('/'))
    step = max(1, int(a / b / fps + .02))
    return [f"select='not(mod(n,{step}))'", f'setpts=N/({fps}*TB)'], step * fps / (a / b)

def slash_mask(W, H, k, bars=4, slant=.35):
    """Bars 0..k of `bars`, leaning like '/', full height. True = show the incoming shot."""
    yy, xx = _xy(W, H); u = (xx / W + slant * (yy / H - .5) * H / W * .5 + .25) / 1.5 * bars
    return (np.floor(u) <= k) & (u % 1 < (.62 if k < bars - 1 else 1.01))

def rounded(W, H, box, r):
    yy, xx = _xy(W, H); cx, cy, w, h = box; R = r * min(W, H)
    qx, qy = np.abs(xx - cx * W) - w * W / 2 + R, np.abs(yy - cy * H) - h * H / 2 + R
    return np.clip(.5 - (np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - R), 0, 1)[..., None]

def panel(img, box, r, bg):
    """Whole picture scaled to cover the box (nearest sampling is fine at preview size), rounded corners, plain background."""
    H, W = img.shape[:2]; cx, cy, w, h = box; z = max(w, h); yy, xx = _xy(W, H)
    sx = ((xx / W - cx) / z + .5) * W; sy = ((yy / H - cy) / z + .5) * H
    pic = img[np.clip(sy, 0, H - 1).astype(int), np.clip(sx, 0, W - 1).astype(int)]; m = rounded(W, H, box, r)
    return pic * m + np.array(bg, np.float32) * (1 - m)

def apply(img, i, events, grain_sigma=4.5, ahead=None):
    H, W = img.shape[:2]
    for e, k in active(events, i, ('slash',)):
        if ahead is not None:
            b = e.get('bars', 4); img = np.where(slash_mask(W, H, min(b - 1, k * b // e['n']), b)[..., None], ahead, img)
    for e, _ in active(events, i, ('panel',)): img = panel(img, e['box'], e.get('r', .06), e.get('bg', [255, 255, 255]))
    if active(events, i, ('neg',)): img = np.repeat(255 - (img @ np.array([.2126, .7152, .0722], np.float32))[..., None], 3, -1)
    img = screen(img, screen_layer(events, i, W, H))
    if active(events, i, ('glitch',)): img = glitch(img, i)
    for e, k in active(events, i, ('fade',)): img = img * (1 - (k + 1) / e['n'])
    return img + grain(i, W, H, grain_sigma)
