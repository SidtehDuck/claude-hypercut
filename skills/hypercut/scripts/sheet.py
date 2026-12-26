"""Per-clip contact sheet (every Nth keyframe, ~48 cells) + motion energy row; writes PNG via ffmpeg."""
import numpy as np, sys, os, glob, subprocess, json
kf = sys.argv[1]; out = sys.argv[2]; os.makedirs(out, exist_ok=True)
FONT = None
summary = {}
for z in sorted(glob.glob(kf + '/*.npz')):
    d = np.load(z); fr = d['frames']; pts = d['pts']; name = os.path.basename(z)[:-4]
    g = fr.astype(np.float32).mean(3)
    small = g[:, ::4, ::4]
    diff = np.r_[0, np.abs(np.diff(small, axis=0)).mean((1, 2))]       # cut-to-cut motion proxy
    luma = g.mean((1, 2))
    summary[name] = dict(src=str(d['src']), dur=float(pts[-1]), n=len(pts), motion=diff.round(1).tolist(), luma=luma.round(0).tolist(), pts=pts.round(2).tolist())
    step = max(1, len(fr) // 48)
    idx = list(range(0, len(fr), step))[:48]
    cols = 8; rows = (len(idx) + cols - 1) // cols
    h, w = fr.shape[1:3]
    sheet = np.zeros((rows * (h + 4), cols * (w + 4), 3), np.uint8)
    for k, i in enumerate(idx):
        r, c = divmod(k, cols)
        cell = fr[i].copy()
        m = min(1, diff[i] / 40)                                      # motion bar at bottom of cell
        cell[-6:, :int(w * m)] = (255, 60, 60)
        sheet[r*(h+4):r*(h+4)+h, c*(w+4):c*(w+4)+w] = cell
    labels = ''.join(f"drawtext=text='{int(pts[i]//60)}m{int(pts[i]%60):02d}':x={(k%cols)*(w+4)+4}:y={(k//cols)*(h+4)+4}:fontsize=14:fontcolor=yellow:box=1:boxcolor=black@0.6," for k, i in enumerate(idx))
    labels += f"drawtext=text='{name}':x=4:y=h-22:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.7"
    subprocess.run(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{sheet.shape[1]}x{sheet.shape[0]}','-i','-','-vf',labels,'-frames:v','1',f'{out}/{name}.jpg'], input=sheet.tobytes())
json.dump(summary, open(out + '/summary.json', 'w'))
print(len(summary))
