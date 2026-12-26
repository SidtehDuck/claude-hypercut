"""Hypercut build template (proven on "Anini v3"). Copy into the project (with hcfx.py), edit CONFIG + SHOTS + EVENTS.
Writes the preview and cut.json (input for export_resolve.py).
Structure: slow day narrative -> 2.75 s burst on the Miami Nights drop (detail crops from 8:7 4K,
dash <-> headlight alternation) -> slow night holds. FX (light leaks, flashes, glitch bars, grain) applied per frame in numpy."""
import subprocess, os, sys, json, collections, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import hcfx
# ---- CONFIG ----
DAY = '/path/to/day/GX010{}.MP4'          # source patterns (8:7 or 4K sources give room for detail crops)
NIGHT = '/path/to/night/GX010{}.MP4'
MUSIC = '/path/to/track.mp3'
GMAP = '/path/to/gmap_synthwave.cube'      # from gmap.py
OUT = f'{HERE}/hypercut_v1.mp4'
FPS, SW, SH, W, H = 24, 3840, 3360, 1080, 1920   # timeline fps, source size, output size
BEAT = 0.459; E = BEAT / 2; DROP = 29.653        # from detect_beats / drops.py: beat period, eighth, drop time in the song
M0 = DROP - 7 * BEAT                  # 7 beats of day intro
BURST_END = DROP + 6 * BEAT           # 2.75 s burst
M1 = BURST_END + 8 * BEAT             # 8 beats of slow night

# crop = (cx, cy, zoom) as frame fractions; zoom 1 = full-height 9:16
FULL = (0.5, 0.5, 1)
SHOTS = [  # (src, in_s, music_time, crop, look, extra)
    # --- day intro: slow, narrative ---
    (DAY.format(457),   8.0, M0,             FULL,              'day', ''),         # wide valley
    (DAY.format(456),  10.0, M0 + 3 * BEAT,  (0.47, 0.70, 2.6), 'day', ''),         # keys + gloves on the bars
    (DAY.format(455),   5.0, M0 + 5 * BEAT,  (0.80, 0.86, 2.4), 'day', ''),         # glove on throttle
    (DAY.format(455),  62.0, M0 + 6 * BEAT,  (0.38, 0.30, 1.6), 'day', ''),         # sun flare -> leak into drop
    # --- burst: 1 eighth each, dash <-> headlights alternation ---
    (NIGHT.format(434), 44.0, DROP,          (0.60, 0.60, 1.8), 'night', ''),       # car through windscreen (2 eighths)
    (NIGHT.format(434), 44.6, DROP + 2 * E,  (0.62, 0.86, 3.0), 'night', ''),       # dash glow
    (NIGHT.format(439),  6.0, DROP + 3 * E,  (0.47, 0.50, 3.0), 'night', ''),       # truck headlights
    (NIGHT.format(437), 25.0, DROP + 4 * E,  (0.63, 0.77, 3.2), 'night', ''),       # dash "24"
    (NIGHT.format(439),  6.6, DROP + 5 * E,  (0.47, 0.50, 2.6), 'night', ''),       # headlights again
    (NIGHT.format(441), 40.0, DROP + 6 * E,  (0.50, 0.74, 3.2), 'night', ''),       # dash "37"
    (NIGHT.format(437), 25.2, DROP + 7 * E,  (0.70, 0.24, 2.4), 'night', ''),       # streetlamp
    (NIGHT.format(441), 40.5, DROP + 8 * E,  FULL,              'night', ''),
    (NIGHT.format(439),  7.2, DROP + 9 * E,  (0.47, 0.50, 3.4), 'night', ''),       # headlights
    (NIGHT.format(434), 46.0, DROP + 10 * E, (0.62, 0.86, 3.0), 'night', ''),       # dash
    (NIGHT.format(434), 21.0, DROP + 11 * E, FULL,              'night', ''),       # curve
    # --- slow night narrative ---
    (NIGHT.format(439),  4.5, BURST_END,     FULL,              'night', ''),       # taillights ahead
    (NIGHT.format(434), 43.6, BURST_END + 3 * BEAT, FULL,       'night', 'push'),   # car ahead, slow push-in
    (NIGHT.format(434), 48.0, BURST_END + 6 * BEAT, FULL,       'night', ''),       # pass the car, out
]
LOOK = {'day': 'eq=contrast=1.06:saturation=1.1:gamma=0.98',
        'night': f'hqdn3d=4:3:6:6,lut3d={GMAP}'}

def crop_expr(cx, cy, z):
    h = SH / z; w = h * 9 / 16
    x = min(max(cx * SW - w / 2, 0), SW - w); y = min(max(cy * SH - h / 2, 0), SH - h)
    return f'crop={int(w)//2*2}:{int(h)//2*2}:{int(x)}:{int(y)}'

frames = [round((s[2] - M0) * FPS) for s in SHOTS] + [round((M1 - M0) * FPS)]
segs = []
os.makedirs(f'{HERE}/seg', exist_ok=True)
for i, (src, t, _, crop, look, extra) in enumerate(SHOTS):
    n = frames[i + 1] - frames[i]; out = f'{HERE}/seg/{i:02d}.mp4'; segs.append(out)
    cad, _ = hcfx.cadence(src, FPS)
    vf = [*cad, crop_expr(*crop), f'scale={W}:{H}:flags=lanczos', LOOK[look]]
    if extra == 'push':
        vf += [f"scale=w='{W}*(1+0.10*t/{n / FPS})':h=-2:eval=frame", f'crop={W}:{H}']
    vf += ['setsar=1']
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', src, '-frames:v', str(n), '-vf', ','.join(vf), '-r', str(FPS), '-an',
                    '-c:v', 'libx264', '-crf', '14', '-preset', 'fast', '-pix_fmt', 'yuv420p', out], check=True)
    print(i, os.path.basename(src), t, n, 'f', flush=True)

# ---- per-frame FX (data; rendered by hcfx.py, also exported to Resolve) ----
f_ = lambda m: round((m - M0) * FPS)
drop, bend, total = f_(DROP), f_(BURST_END), frames[-1]
EVENTS = [
    dict(type='leak', start=drop - 10, n=14, col=[255, 140, 40], path=[0.2, 0.2, 0.8, 0.6]),    # flare -> leak into drop
    dict(type='flash', start=drop, n=3, a=[1.0, 0.6, 0.25]),                                     # white hit on drop
    *[dict(type='flash', start=f_(DROP + e * E), n=1, a=[0.45]) for e in (3, 5, 9)],            # small flashes on alternation cuts
    dict(type='glitch', start=f_(DROP + 7 * E), n=3),
    dict(type='glitch', start=f_(DROP + 11 * E) - 1, n=3),
    dict(type='leak', start=bend - 4, n=10, col=[255, 60, 170], path=[0.9, 0.1, 0.3, 0.7]),     # magenta leak out of burst
    dict(type='flash', start=bend, n=2, a=[0.85, 0.35]),
    dict(type='fade', start=total - 10, n=10),
]
GRAIN = 4.5
# manifest for export_resolve.py (and for humans)
json.dump(dict(fps=FPS, width=W, height=H, source_size=[SW, SH], music=MUSIC, music_in=M0, duration=(M1 - M0), gmap=GMAP,
               looks=LOOK, grain=GRAIN, preview=OUT, events=EVENTS,
               markers=dict(drop=drop, burst_end=bend, beats=[f_(M0 + k * BEAT) for k in range(int((M1 - M0) / BEAT) + 1)]),
               shots=[dict(src=src, in_s=t, rec_frame=frames[i], n=frames[i + 1] - frames[i], crop=list(crop), crop_expr=crop_expr(*crop),
                           look=look, extra=extra) for i, (src, t, _, crop, look, extra) in enumerate(SHOTS)]),
          open(f'{HERE}/cut.json', 'w'), indent=1)

ins = sum((['-i', s] for s in segs), [])
# reset each segment's timestamps: a seek can leave a segment starting late, and concat+fps then pads the gap with
# duplicate frames, pushing every later cut off the beat (seen: +9 frames by the end)
fc = ';'.join(f'[{i}:v]setpts=PTS-STARTPTS[p{i}]' for i in range(len(segs))) + ';' + ''.join(f'[p{i}]' for i in range(len(segs))) + f'concat=n={len(segs)}:v=1:a=0,fps={FPS}[v]'
dec = subprocess.Popen(['ffmpeg', '-v', 'error', *ins, '-filter_complex', fc, '-map', '[v]', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
dur = (M1 - M0)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                        '-ss', str(M0), '-t', str(dur), '-i', MUSIC, '-map', '0:v', '-map', '1:a',
                        '-af', f'afade=in:d=0.2,afade=out:st={dur - 0.45}:d=0.45',
                        '-c:v', 'libx264', '-crf', '15', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '256k',
                        '-t', str(dur), OUT], stdin=subprocess.PIPE)
fs = W * H * 3; i = 0; look = max([e['n'] for e in EVENTS if e['type'] == 'slash'], default=0); q = collections.deque()
def read():
    buf = dec.stdout.read(fs)
    return np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32) if len(buf) == fs else None
while i < total:                                   # exactly the timeline length (the decoder may offer one frame more)
    while len(q) <= look and (f := read()) is not None: q.append(f)       # look-ahead only as deep as the longest slash
    if not q: break
    sl = hcfx.active(EVENTS, i, ('slash',)); ahead = q[sl[0][0]['n']] if sl and len(q) > sl[0][0]['n'] else None
    img = hcfx.apply(q.popleft(), i, EVENTS, GRAIN, ahead)
    enc.stdin.write(np.clip(img, 0, 255).astype(np.uint8).tobytes()); i += 1
enc.stdin.close(); enc.wait(); dec.kill(); dec.wait()
print(OUT, i, 'frames')
