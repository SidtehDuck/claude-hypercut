"""Reference audio vs picture: log spectrogram with cut lines + band/width/centroid strips, onset<->cut sync table.
Writes ref*_audio.png and prints per-cut nearest onset + event classification hints."""
import numpy as np, subprocess, json, sys
SR, HOP, N = 22050, 256, 2048
for r in sys.argv[1:]:
    d = json.load(open(f'{r}_cuts.json')); fps = d['fps']; vd = np.array(d['diff']); nf = d['n']
    a = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f'{r}.mp4', '-vn', '-ar', str(SR), '-ac', '2', '-f', 'f32le', '-'],
                                     capture_output=True).stdout, np.float32).reshape(-1, 2)
    mid, side = a.mean(1), (a[:, 0] - a[:, 1]) / 2
    fr = np.lib.stride_tricks.sliding_window_view(np.pad(mid, (N // 2, N // 2)), N)[::HOP] * np.hanning(N)
    S = np.abs(np.fft.rfft(fr, axis=1)); f = np.fft.rfftfreq(N, 1 / SR); t = np.arange(len(S)) * HOP / SR
    db = 20 * np.log10(S + 1e-7)
    # log-frequency image 30 Hz .. 11 kHz, 300 rows
    edges = np.geomspace(30, 11000, 301); rows = np.stack([db[:, (f >= lo) & (f < hi)].max(1) if ((f >= lo) & (f < hi)).any() else db[:, np.argmin(abs(f - lo))] for lo, hi in zip(edges, edges[1:])], 1)
    img = np.clip((rows - (rows.max() - 70)) / 70, 0, 1)[:, ::-1].T                               # rows: high freq at top
    PX = 4                                                                                           # px per video frame
    W = nf * PX; cols = np.clip((np.arange(W) / PX / fps / (HOP / SR)).astype(int), 0, len(img[0]) - 1)
    spec = img[:, cols]
    rgb = np.stack([spec ** 0.8, spec ** 1.6, spec ** 3 * 0.6 + spec * 0.4], -1) * 255
    # strips: band energies (sub<60, low 60-250, mid 250-2k, high 2k-11k), stereo width, spectral centroid, visual diff
    def band(lo, hi): e = 10 * np.log10((S[:, (f >= lo) & (f < hi)] ** 2).sum(1) + 1e-9); return e
    bands = [band(20, 60), band(60, 250), band(250, 2000), band(2000, 11000)]
    sfr = np.lib.stride_tricks.sliding_window_view(np.pad(side, (N // 2, N // 2)), N)[::HOP]
    mfr = np.lib.stride_tricks.sliding_window_view(np.pad(mid, (N // 2, N // 2)), N)[::HOP]
    width = 10 * np.log10((sfr ** 2).mean(1) + 1e-10) - 10 * np.log10((mfr ** 2).mean(1) + 1e-10)
    cent = (S * f).sum(1) / (S.sum(1) + 1e-9)
    strips = []
    for k, (curve, lo, hi, col) in enumerate([(bands[0], None, None, (255, 80, 80)), (bands[1], None, None, (255, 170, 60)), (bands[2], None, None, (120, 220, 120)),
                                              (bands[3], None, None, (90, 160, 255)), (width, -30, 0, (220, 120, 255)), (cent, 0, 6000, (255, 255, 120))]):
        c = curve[cols]; lo = c.max() - 40 if lo is None else lo; hi = c.max() if hi is None else hi
        v = np.clip((c - lo) / (hi - lo + 1e-9), 0, 1); s = np.zeros((40, W, 3))
        for x in range(W): s[40 - int(v[x] * 38) - 1:, x] = np.array(col) * 0.7
        strips.append(s)
    vis = np.zeros((40, W, 3)); vv = np.clip(vd / 40, 0, 1)
    for x in range(W): vis[40 - int(vv[x // PX] * 38) - 1:, x] = (230, 230, 230)
    full = np.concatenate([rgb, *strips, vis], 0)
    for c in d['cuts'][1:]: full[:, c * PX] = (255, 40, 40)                                         # cut lines
    for s in range(0, int(nf / fps) + 1): full[:6, int(s * fps * PX)] = 255                         # 1 s ticks
    full = full.astype(np.uint8); H = full.shape[0]
    lbl = ','.join(f"drawtext=text='{n}':x=4:y={300 + 40 * k + 2}:fontsize=12:fontcolor=white" for k, n in enumerate(['sub<60', 'low 60-250', 'mid .25-2k', 'high 2-11k', 'stereo width', 'centroid', 'picture change']))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-i', '-', '-vf', lbl, '-frames:v', '1', f'{r}_audio.png'], input=full.tobytes())
    # onsets: positive spectral flux peaks
    flux = np.r_[0, np.maximum(np.diff(db, axis=0), 0).mean(1)]; thr = np.convolve(flux, np.ones(31) / 31, 'same') * 1.6 + 0.5
    on = [i for i in range(1, len(flux) - 1) if flux[i] > thr[i] and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]
    ont = np.array(on) * HOP / SR
    print(f'\n== {r}: {nf} frames @ {fps:.3f}, {len(on)} onsets')
    print(' cut(frame)  t(s)   nearest onset (ms)   sub/low/mid/high dB change at cut (+-3 frames)')
    for c in d['cuts'][1:]:
        tc = c / fps; dt = (ont - tc)[np.argmin(abs(ont - tc))] * 1000 if len(ont) else 0
        i0, i1 = int((tc - 3 / fps) * SR / HOP), int((tc + 3 / fps) * SR / HOP)
        ch = ' '.join(f'{b[i1] - b[i0]:+5.1f}' for b in bands)
        print(f' {c:5d}     {tc:6.2f}   {dt:+7.0f}             {ch}')
