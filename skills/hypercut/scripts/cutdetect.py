"""Hard-cut detector shared by ref_cuts.py and the mb-study analyzer.

detect(g, fps) takes grey frames (n, h, w), float 0-255, about 192 px on the long side, and returns cut frame
indices (all > 0). Each frame is scored by mean pixel difference plus histogram difference, and a frame counts as a
cut when it stands out from a robust local baseline. Ideas taken from rea-video's shots.py (Apache-2.0,
github.com/JuneYaooo/rea-video):
- leave-one-out local median over +-0.5 s as the baseline, so 5-frame burst cuts don't hide each other the way they
  did under the old 9-frame moving mean;
- most of the lit picture must change, measured over lit pixels only so letterboxed footage still qualifies;
- a frame that looks like the picture 2-3 frames earlier is the end of a flash or glitch, not a cut;
- shots of 1 frame (under 0.07 s) are flicker: keep the strongest change of each run (rea uses 0.12 s, which
  would merge the 3-frame alternations of hypercut bursts).
50/60p containers padded with repeated frames are de-duplicated first, otherwise the baseline collapses to zero.
On the 7 mb-study references it agrees with rea-video's cut lists at P 0.89 / R 0.93 (old detector: R 0.84). On the
14 s burst edit it finds 0.88 of the cuts (old: 0.31). Limit: strict 2-frame A-B-A alternations read as flashes and are
dropped; 3-frame alternations are kept. Still check bursts on the numbered every-frame pages."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as swv


def detect(g, fps, pct=50):
    dd = np.abs(np.diff(g, axis=0)); d = np.r_[0, dd.mean((1, 2))]
    keep = np.r_[0, np.nonzero(d[1:] > 0.5)[0] + 1] if fps > 30 else np.arange(len(g))
    g = g[keep]; dd = np.abs(np.diff(g, axis=0))
    lit = (g[1:] > 12) | (g[:-1] > 12)  # ignore letterbox and black areas
    nlit = np.maximum(lit.sum((1, 2)), 1)
    chg = np.r_[0, ((dd > 20) & lit).sum((1, 2)) / nlit]
    dfull = np.r_[0, dd.mean((1, 2))]; d = np.r_[0, (dd * lit).sum((1, 2)) / nlit]
    hist = np.array([np.histogram(x, 32, (0, 255))[0] for x in g]) / g[0].size
    hd = np.r_[0, np.abs(np.diff(hist, axis=0)).sum(1)]
    score = d / (np.median(d) + 1e-6) + 4 * hd
    r = max(4, round(.5 * fps * len(keep) / (keep[-1] + 1)))
    w = swv(np.pad(score, r, mode='edge'), 2 * r + 1)
    base = np.percentile(np.delete(w, r, axis=1), pct, axis=1)
    out = []
    for i in range(1, len(g)):
        if score[i] > 3.5 * max(base[i], 1) and (d[i] > 12 or hd[i] > 0.25) and chg[i] > 0.25:
            if i >= 3 and min(np.abs(g[i] - g[i - k]).mean() for k in (2, 3)) < 0.35 * dfull[i]:
                continue  # a flash ends and the picture is back
            out.append((int(keep[i]), float(score[i])))
    gap, runs = max(2, round(0.07 * fps)), []  # 2 frames at 24-30p: keeps 3-frame alternations
    for c in out:
        if runs and c[0] - runs[-1][-1][0] < gap:
            runs[-1].append(c)
        else:
            runs.append([c])
    return [max(run, key=lambda c: c[1])[0] for run in runs]
