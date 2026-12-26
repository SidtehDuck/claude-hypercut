"""Overview: one row per clip (10 evenly spaced keyframes, 120px), clip label + top-motion marker. Paged PNGs."""
import numpy as np, sys, os, glob, subprocess
kf, out, pat = sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else '*'
zs = sorted(glob.glob(f'{kf}/{pat}.npz')); N = 10; W = 160; PER = 16
for page in range(0, len(zs), PER):
    rows = []; labels = []
    for r, z in enumerate(zs[page:page+PER]):
        d = np.load(z); fr = d['frames']; pts = d['pts']
        h = fr.shape[1] * W // fr.shape[2]
        idx = np.linspace(0, len(fr) - 1, N).astype(int)
        cells = [fr[i][::fr.shape[2] // W][:h, :W] for i in idx]
        cells = [np.pad(c, ((0, h - c.shape[0]), (0, W - c.shape[1]), (0, 0))) for c in cells]
        row = np.concatenate([np.pad(c, ((0, 2), (0, 2), (0, 0))) for c in cells], 1)
        rows.append(row)
        nm = os.path.basename(z)[:-4].replace('GoPro-Exports__', 'GPX_').replace('night_ride_anini__', 'NRA_').replace('Day_Anini_w-Audio__', 'DAY_').replace('Tawang_Vids__', 'TAW_')[:30]
        labels.append((nm, int(pts[-1])))
    H = max(r.shape[0] for r in rows); Wd = max(r.shape[1] for r in rows)
    sheet = np.concatenate([np.pad(r, ((0, H - r.shape[0]), (0, Wd - r.shape[1]), (0, 0))) for r in rows], 0)
    vf = ','.join(f"drawtext=text='{n} {d//60}m{d%60:02d}':x=3:y={i*H+3}:fontsize=13:fontcolor=yellow:box=1:boxcolor=black@0.7" for i, (n, d) in enumerate(labels))
    subprocess.run(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{Wd}x{sheet.shape[0]}','-i','-','-vf',vf,'-frames:v','1',f'{out}/overview_{pat.strip("*") or "all"}_{page//PER}.jpg'], input=sheet.tobytes())
print('ok')
