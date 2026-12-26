"""Gradient maps baked as .cube: luma (Rec709) -> shadow stretch (gamma) -> colour ramp. Plus comparison sheet."""
import numpy as np, subprocess, os, sys
# usage: gmap.py OUT_DIR   (put test stills named f*.png in OUT_DIR first; writes gmap_*.cube + sheet_gmap.jpg)
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.getcwd()
STRETCH = 0.6  # gamma on luma before mapping; <1 lifts the dark night footage into the ramp
RAMPS = {
    'synthwave': ['#05010f', '#2a0845', '#c2185b', '#ff6f3c', '#ffe9a8'],
    'cyber':     ['#000308', '#0b2a4a', '#00a6c8', '#ff2bd6', '#ffffff'],
    'thermal':   ['#000000', '#3b0a6b', '#c4155a', '#ff8c00', '#fff36b'],
    'acid':      ['#020a02', '#0f3d1f', '#39ff14', '#e8ff8a', '#ffffff'],
    'redline':   ['#000000', '#3a0000', '#ff1e1e', '#ffd0d0', '#ffffff'],
}
def ramp(stops, x):
    c = np.array([[int(h[i:i+2], 16) / 255 for i in (1, 3, 5)] for h in stops]); p = np.linspace(0, 1, len(stops))
    return np.stack([np.interp(x, p, c[:, k]) for k in range(3)], -1)
N = 33; g = np.linspace(0, 1, N)
b, gg, r = np.meshgrid(g, g, g, indexing='ij')            # .cube order: red fastest
luma = (0.2126 * r + 0.7152 * gg + 0.0722 * b) ** STRETCH
for name, stops in RAMPS.items():
    rgb = ramp(stops, luma).reshape(-1, 3)
    with open(f'{OUT}/gmap_{name}.cube', 'w') as f:
        f.write(f'TITLE "gmap_{name}"\nLUT_3D_SIZE {N}\n' + '\n'.join(f'{a:.6f} {c:.6f} {d:.6f}' for a, c, d in rgb) + '\n')
# sheet: rows = frames, cols = original + each ramp (applied with ffmpeg lut3d, i.e. the real .cube)
frames = sorted(x for x in os.listdir(OUT) if x.startswith('f') and x.endswith('.png'))
ins = sum((['-i', f'{OUT}/{f}'] for f in frames), []); fc = []; rows = []
names = ['original'] + list(RAMPS)
for i, _ in enumerate(frames):
    sp = ''.join(f'[s{i}_{k}]' for k in range(len(names)))
    fc.append(f'[{i}:v]split={len(names)}{sp}')
    cells = []
    for k, n in enumerate(names):
        lbl = f"drawtext=text='{n}':x=6:y=6:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.6" if i == 0 else 'null'
        lut = 'null' if n == 'original' else f"lut3d='{OUT}/gmap_{n}.cube'"
        fc.append(f'[s{i}_{k}]{lut},{lbl},pad=iw+4:ih+4[c{i}_{k}]'); cells.append(f'[c{i}_{k}]')
    fc.append(f"{''.join(cells)}hstack={len(names)}[r{i}]"); rows.append(f'[r{i}]')
fc.append(f"{''.join(rows)}vstack={len(frames)}[out]")
subprocess.run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', ';'.join(fc), '-map', '[out]', '-frames:v', '1', f'{OUT}/sheet_gmap.jpg'], check=True)
print(f'{OUT}/sheet_gmap.jpg')
