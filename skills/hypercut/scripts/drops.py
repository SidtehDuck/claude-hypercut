"""Find drop points: big jump in RMS energy, with high sustained energy after. Prints top candidates."""
import numpy as np, subprocess, sys
for f in sys.argv[1:]:
    a = np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-ac','1','-ar','8000','-f','f32le','-'],capture_output=True).stdout, np.float32)
    hop = 800; rms = np.sqrt(np.convolve(a**2, np.ones(hop)/hop, 'same')[::hop] + 1e-9); db = 20*np.log10(rms)  # 0.1 s
    cands = []
    for i in range(20, len(db) - 60):
        pre, post = db[i-15:i].mean(), db[i:i+60].mean()
        cands.append((post - pre + 0.5 * (post - db.max()), i / 10, post - pre, post - db.max()))
    cands.sort(reverse=True); out = []
    for s, t, jump, lvl in cands:
        if all(abs(t - o) > 8 for o in out): out.append(t); print(f'{f.split("/")[-1][:28]:28s} drop@{t:6.1f}s  jump {jump:4.1f}dB  level {lvl:5.1f}dB')
        if len(out) == 3: break
