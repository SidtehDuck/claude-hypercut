#!/usr/bin/env python3
"""Measure how a reference video (or a whole folder of them) is cut, graded, moved and mixed.

  breakdown.py OUT_DIR video [video...]      -> OUT_DIR/<name>.json + OUT_DIR/<name>_shots.jpg (one labelled cell per shot)
  breakdown.py OUT_DIR --summary             -> table over every json in OUT_DIR + OUT_DIR/fingerprint.json (median look)

Works from 5 s reels to 60 min films: one streaming decode, constant memory. Needs ffmpeg and numpy.
Cuts: hypercut's cutdetect.py. Motion: pan % and zoom % over the whole shot (travel) plus frame-to-frame shake -> locked / drift / pan/slide / push / handheld / fast."""
import json, pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0, str(pathlib.Path.home() / '.claude/skills/hypercut/scripts'))
from cutdetect import detect
LUMA = np.array([.2126, .7152, .0722], np.float32)

def probe(f):
    j = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=width,height,avg_frame_rate:format=duration', '-of', 'json', f], capture_output=True, text=True).stdout)
    s = j['streams'][0]; a, b = map(int, s['avg_frame_rate'].split('/'))
    return s['width'], s['height'], a / b, float(j['format']['duration'])

def frames(f, w, h, pix, extra=''):
    ch = 3 if pix == 'rgb24' else 1
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', f, '-vf', f'{extra}scale={w}:{h}:flags=area', '-an', '-f', 'rawvideo', '-pix_fmt', pix, '-'], stdout=subprocess.PIPE)
    n = w * h * ch
    while len(b := p.stdout.read(n)) == n: yield np.frombuffer(b, np.uint8).reshape((h, w, 3) if ch == 3 else (h, w))
    p.wait()

def tone_colour(P):
    """Fingerprint of an (n,3) pixel sample. Same definitions as the MB study's grade.json so results compare."""
    y = P @ LUMA; mx, mn = P.max(1), P.min(1); d = mx - mn + 1e-6; s = (mx - mn) / (mx + 1e-4); r, g, b = P.T
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    hx = lambda m: '#%02x%02x%02x' % tuple(int(round(float(c) * 255)) for c in P[m].mean(0)) if m.sum() > 50 else None
    sm = (s > .15) & (y > .05); tot = max(int(sm.sum()), 1)
    share = [round(float((sm & (h >= k) & (h < k + 30)).sum() / tot), 3) for k in range(0, 360, 30)]
    pc = np.percentile(y, [.5, 10, 50, 90, 98])
    return dict(black=round(float(pc[0]), 3), p10=round(float(pc[1]), 3), mid=round(float(pc[2]), 3), p90=round(float(pc[3]), 3), white=round(float(pc[4]), 3),
        sat=round(float(s[y > .05].mean()), 3), shadows=hx(y < .2), mids=hx((y > .3) & (y < .6)), highs=hx(y > .7), hue_share=share,
        warm=round(share[0] + share[1] + share[11], 2), yellow_green=round(share[2] + share[3], 2), green_teal=round(share[4] + share[5], 2),
        cyan_blue=round(share[6] + share[7], 2), purple_mag=round(sum(share[8:11]), 2))

def shifts(G):
    """Global shift (px) between consecutive frames via phase correlation, plus peak sharpness."""
    win = np.outer(np.hanning(G.shape[1]), np.hanning(G.shape[2])); F = np.fft.rfft2((G - G.mean((1, 2), keepdims=True)) * win)
    R = F[1:] * np.conj(F[:-1]); R /= np.abs(R) + 1e-6; c = np.fft.irfft2(R, s=G.shape[1:]); i = c.reshape(len(c), -1).argmax(1)
    y, x = np.unravel_index(i, G.shape[1:]); H, W = G.shape[1:]
    return np.where(x > W / 2, x - W, x), np.where(y > H / 2, y - H, y)

def camera(G, W):
    if len(G) < 4: return 'burst'
    x, y = shifts(G); d = np.abs(np.diff(G, axis=0)).mean() / (G.mean() + 5)
    sx, sy = np.abs(x).mean() / W * 100, np.abs(y).mean() / W * 100; net = np.hypot(x.sum(), y.sum()) / (np.abs(x).sum() + np.abs(y).sum() + 1e-6)
    if d < .02 and sx + sy < .1: return 'locked'
    if sx + sy < .25: return 'drift' if d < .08 else 'subject/push'
    return 'pan/slide' if net > .6 else ('fast' if sx + sy > 1.2 else 'handheld')

def travel(F, N=96):
    """Total pan (% of width) and zoom (%) across one shot, chained over up to 9 frames spread along it. None = can't tell (dark, flat, blurred)."""
    if len(F) < 2 or F.mean() < 4: return None
    H, W = F.shape[1:]; win = np.outer(np.hanning(N), np.hanning(N)); X = np.zeros(2); Z = 1.; ok = 0
    ys = np.linspace(H * .12, H * .88 - N, 4).astype(int); xs = np.linspace(4, W - N - 4, 7).astype(int)
    for A, B in zip(F, F[1:]):
        P, D = [], []
        for y in ys:
            for x in xs:
                a, b = (q[y:y + N, x:x + N].astype(np.float32) for q in (A, B))
                if a.std() < 6: continue
                R = np.fft.fft2((b - b.mean()) * win) * np.conj(np.fft.fft2((a - a.mean()) * win)); c = np.fft.ifft2(R / (np.abs(R) + 1e-6)).real
                i = np.unravel_index(c.argmax(), c.shape); k = c[i]
                if k < .08: continue
                d = []
                for ax in (1, 0):                                                          # sub-pixel peak: slow glides are under 1 px a frame
                    lo, hi = list(i), list(i); lo[ax] = (lo[ax] - 1) % N; hi[ax] = (hi[ax] + 1) % N; l, h = max(c[tuple(lo)], 0), max(c[tuple(hi)], 0)
                    v = i[ax] + (h - l) / (h + l + k); d.append(v - N if v > N / 2 else v)
                P.append((x + N / 2 - W / 2, y + N / 2 - H / 2)); D.append(d)
        if len(P) < 6: continue
        P, D = np.array(P), np.array(D); keep = np.ones(len(P), bool)
        for _ in range(4):                                                                 # shift = zoom * position + pan; drop tiles that follow the subject
            M = np.zeros((2 * keep.sum(), 3)); M[::2, 0], M[1::2, 0] = P[keep].T; M[::2, 1] = M[1::2, 2] = 1
            z, tx, ty = np.linalg.lstsq(M, D[keep].reshape(-1), rcond=None)[0]; e = np.hypot(*(D - z * P - [tx, ty]).T); keep = e <= max(.4, np.median(e) * 1.5)
        X += [tx, ty]; Z *= 1 + z; ok += 1
    return (round(float(np.hypot(*X)) / W * 100, 1), round(float(Z - 1) * 100, 1)) if ok >= min(5, len(F) - 1) else None

def tag(shake, tr):
    """Shake decides handheld / fast; whole-shot travel decides the rest."""
    if tr is None or shake in ('burst', 'fast', 'handheld'): return shake
    pan, zoom = tr
    if pan < 1.5 and abs(zoom) < 1.5: return 'locked'
    if abs(zoom) > pan: return 'push'
    return 'pan/slide' if pan > 6 else 'drift'

def analyse(f, out):
    f = str(f); name = pathlib.Path(f).stem; sw, sh, fps, dur = probe(f)
    L = 192 if dur < 240 else 96; k = L / max(sw, sh); w, h = (max(2, round(v * k / 2) * 2) for v in (sw, sh))
    g = np.stack(list(frames(f, w, h, 'gray'))); n = len(g)
    # detector is float and windowed: run it in overlapping chunks so an hour-long film stays in memory
    C, ov, cuts = 6000, 60, set()
    for a in range(0, n, C):
        s = max(0, a - ov); cuts |= {c + s for c in detect(g[s:a + C + ov].astype(np.float32), fps) if a <= c + s < a + C}
    cuts = [0] + sorted(c for c in cuts if c > 0); shots = list(zip(cuts, cuts[1:] + [n]))
    step = max(1, round(dur / 400 * 2) / 2) if dur > 200 else .5                     # colour sample every 0.5 s (coarser on long films)
    cw, chh = (max(2, round(v * 240 / max(sw, sh) / 2) * 2) for v in (sw, sh))
    bg = ThreadPoolExecutor(2); colour = bg.submit(lambda: list(frames(f, cw, chh, 'rgb24', f'fps=1/{step},')))
    loud = bg.submit(lambda: subprocess.run(['ffmpeg', '-nostats', '-i', f, '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr)
    want = {}                                                                             # up to 9 frames per shot, kept from one extra decode
    for i, (a, b) in enumerate(shots):
        for k in np.unique(np.linspace(a + min(2, (b - a) // 4), b - 1 - min(2, (b - a) // 4), min(9, b - a)).astype(int)): want[int(k)] = i
    tw = 640 if sw >= sh else 360; th = round(tw * sh / sw / 2) * 2; T = [[] for _ in shots]
    for k, fr in enumerate(frames(f, tw, th, 'gray')):
        if k in want: T[want[k]].append(fr)
    with ThreadPoolExecutor(4) as ex: tr = list(ex.map(lambda F: travel(np.stack(F)) if F else None, T))
    S = np.stack(colour.result()).astype(np.float32) / 255; Y = S @ LUMA
    rows = Y.max((0, 2)) > .06; colz = Y.max((0, 1)) > .06
    t, bt = int(rows.argmax()), int(rows[::-1].argmax()); l, rt = int(colz.argmax()), int(colz[::-1].argmax())
    S = S[:, t:chh - bt or None, l:cw - rt or None]; keep = S.mean((1, 2, 3)) > .03
    P = S[keep] if keep.any() else S; whole = tone_colour(P[:, ::2, ::2].reshape(-1, 3))
    rec = []
    for i, (a, b) in enumerate(shots):
        m = b - a; sub = g[a + min(2, m // 4):b - min(2, m // 4)][:90].astype(np.float32)
        rec.append(dict(i=i, t=round(a / fps, 2), len=round(m / fps, 2), luma=round(float(g[a:b:max(1, m // 5)].mean() / 255), 3), cam=tag(camera(sub, w), tr[i]), pan=tr[i] and tr[i][0], zoom=tr[i] and tr[i][1]))
    Ls = np.array([r['len'] for r in rec]); e = loud.result()
    q = lambda k: (lambda m: float(m[-1]) if m else None)(re.findall(k + r':\s+(-?[\d.]+)', e))
    j = dict(name=name, src=[sw, sh], fps=round(fps, 3), dur=round(dur, 1), bars=[round(t / chh, 3), round(bt / chh, 3)], shots=len(shots),
             cuts_per_min=round((len(shots) - 1) / dur * 60, 1), shot_median=round(float(np.median(Ls)), 2), shot_p10=round(float(np.percentile(Ls, 10)), 2), shot_max=round(float(Ls.max()), 1),
             burst_share=round(float((Ls < .34).sum() / len(Ls)), 2), loud=dict(I=q('I'), LRA=q('LRA'), TP=q('Peak')), look=whole, shot_list=rec)
    (out / f'{name}.json').write_text(json.dumps(j)); sheet(f, j, out / f'{name}_shots.jpg')
    print(f"{name}: {dur:.0f}s {sw}x{sh}@{fps:.0f} {len(shots)} shots med {j['shot_median']}s | mid {whole['mid']} sat {whole['sat']} sh {whole['shadows']} hi {whole['highs']} | {j['loud']['I']} LUFS", flush=True)

def sheet(f, j, out, cap=120):
    """One mid-frame per shot (evenly thinned above `cap`), numbered and timed."""
    sl = j['shot_list']; sl = [sl[i] for i in np.unique(np.linspace(0, len(sl) - 1, min(cap, len(sl))).round().astype(int))]
    W, H = j['src']; cw, ch = (150, round(150 * H / W / 2) * 2) if H > W else (288, round(288 * H / W / 2) * 2); cols = (12 if H > W else 6)
    def cell(s):
        r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f"{s['t'] + s['len'] * .5:.3f}", '-i', f, '-frames:v', '1', '-vf',
            f"scale={cw}:{ch}:flags=area,drawtext=text='{s['i']} {s['t']:.1f}s {s['len']:.1f}s':x=2:y=2:fontsize=11:fontcolor=yellow:box=1:boxcolor=black@0.7", '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
        return np.frombuffer(r, np.uint8).reshape(ch, cw, 3) if len(r) == cw * ch * 3 else np.zeros((ch, cw, 3), np.uint8)
    with ThreadPoolExecutor(4) as ex: cells = list(ex.map(cell, sl))
    while len(cells) % cols: cells.append(np.zeros((ch, cw, 3), np.uint8))
    im = np.concatenate([np.concatenate(cells[i:i + cols], 1) for i in range(0, len(cells), cols)], 0)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{im.shape[1]}x{im.shape[0]}', '-i', '-', '-q:v', '3', str(out)], input=im.tobytes())

def summary(out):
    J = [json.loads(p.read_text()) for p in sorted(out.glob('*.json')) if p.name != 'fingerprint.json']
    med = lambda g: round(float(np.median([v for v in map(g, J) if v is not None])), 3)
    hexv = lambda k: '#%02x%02x%02x' % tuple(int(np.median([int(j['look'][k][i:i + 2], 16) for j in J if j['look'][k]])) for i in (1, 3, 5))
    fp = {k: med(lambda j: j['look'][k]) for k in ('black', 'p10', 'mid', 'p90', 'white', 'sat', 'warm', 'yellow_green', 'green_teal', 'cyan_blue', 'purple_mag')} | {k: hexv(k) for k in ('shadows', 'mids', 'highs')}
    cams = {}
    for j in J:
        for s in j['shot_list']: cams[s['cam']] = cams.get(s['cam'], 0) + s['len']
    tot = sum(cams.values()); fp |= dict(n=len(J), cuts_per_min=med(lambda j: j['cuts_per_min']), shot_median=med(lambda j: j['shot_median']), LUFS=med(lambda j: j['loud']['I']),
        camera_time={k: round(v / tot, 2) for k, v in sorted(cams.items(), key=lambda x: -x[1])})
    (out / 'fingerprint.json').write_text(json.dumps(fp, indent=1)); print(json.dumps(fp, indent=1))

if __name__ == '__main__':
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    if sys.argv[2] == '--summary': summary(out)
    else:
        for f in sys.argv[2:]:
            if (out / f'{pathlib.Path(f).stem}.json').exists(): continue
            try: analyse(f, out)
            except Exception as e: print('FAILED', f, repr(e), flush=True)
