"""Frame-by-frame cut analysis: per-frame diff + hist diff -> cuts, shot lengths; sheet with first/last frame of each shot."""
import numpy as np, subprocess, sys, json, os
from cutdetect import detect
f = sys.argv[1]
probe = lambda k: subprocess.run(['ffprobe','-v','error','-select_streams','v','-show_entries',f'stream={k}','-of','csv=p=0',f],capture_output=True,text=True).stdout.strip()
fps = eval(probe('r_frame_rate')); sw, sh = map(int, probe('width,height').split(','))
W, H = (192, round(192 * sh / sw / 2) * 2) if sw >= sh else (round(192 * sw / sh / 2) * 2, 192)  # long side 192, any aspect
raw = subprocess.run(['ffmpeg','-v','error','-i',f,'-vf',f'scale={W}:{H}','-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3); n = len(fr)
g = fr.astype(np.float32).mean(3)
d = np.r_[0, np.abs(np.diff(g, axis=0)).mean((1, 2))]
hist = np.array([np.histogram(x, 32, (0, 255))[0] for x in g]) / (W * H)
hd = np.r_[0, np.abs(np.diff(hist, axis=0)).sum(1)]
cuts = [0] + detect(g, fps)
shots = [(a, b) for a, b in zip(cuts, cuts[1:] + [n])]
L = [b - a for a, b in shots]
print(f'{os.path.basename(f)}: {n} frames @ {fps:.3f} fps, {len(shots)} shots, mean {np.mean(L):.1f} f, median {np.median(L):.0f} f, min {min(L)}, max {max(L)}')
print('shot lengths (frames):', L)
luma = g.mean((1, 2))
json.dump(dict(fps=fps, n=n, cuts=cuts, lengths=L, diff=d.round(1).tolist(), hd=hd.round(3).tolist(), luma=luma.round(1).tolist()), open(f[:-4] + '_cuts.json', 'w'))
# sheet: one cell per shot = first | last frame, label idx/len
cells = []
for k, (a, b) in enumerate(shots):
    c = np.concatenate([fr[a], np.full((H, 2, 3), 255, np.uint8), fr[b-1]], 1); cells.append(c)
cols = 8; rows = (len(cells) + cols - 1) // cols; cw = cells[0].shape[1]
sheet = np.zeros((rows * (H + 3), cols * (cw + 6), 3), np.uint8)
for k, c in enumerate(cells):
    r, q = divmod(k, cols); sheet[r*(H+3):r*(H+3)+H, q*(cw+6):q*(cw+6)+cw] = c
vf = ','.join(f"drawtext=text='{k}-{L[k]}f':x={(k%cols)*(cw+6)+2}:y={(k//cols)*(H+3)+2}:fontsize=13:fontcolor=yellow:box=1:boxcolor=black@0.7" for k in range(len(cells)))
subprocess.run(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{sheet.shape[1]}x{sheet.shape[0]}','-i','-','-vf',vf,'-frames:v','1',f[:-4] + '_shots.jpg'], input=sheet.tobytes())
