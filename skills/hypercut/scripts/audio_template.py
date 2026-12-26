"""Hypercut audio template (proven on "Anini v3.1"; -14 LUFS / -1 dBTP). Also writes *_sfx_only.mp4 (SFX stem, no music). Copy next to build_template.py output, edit CONFIG.
 engineer the music around the v3 picture (same timeline constants as build.py).
Layers: natural GoPro bed -> high-passed music intro -> riser -> drop (filter opens + sub impact + click) -> glitch stutters
-> whoosh + low-pass breakdown out of the burst -> night bed -> low-pass outro. numpy only (STFT gain masks)."""
import numpy as np, subprocess, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
SR, FPS = 48000, 24
# ---- CONFIG (must match the picture build) ----
DAY = '/path/to/day/GX010{}.MP4'
NIGHT = '/path/to/night/GX010{}.MP4'
MUSIC = '/path/to/track.mp3'
VIDEO = f'{HERE}/hypercut_v1.mp4'; OUT = f'{HERE}/hypercut_v1_audio.mp4'
GLITCH_SFX = 'blip'   # 'blip' (crushed square, data error) or 'hat' (noise burst, hi-hat-like). Taste call: offer both
BED = 0.0   # natural GoPro bed gain: keep 0 if it's raw wind; use a clean exhaust source instead
BEAT = 0.459; E = BEAT / 2; DROP = 29.653; M0 = DROP - 7 * BEAT
TD = DROP - M0; TB = TD + 6 * BEAT; DUR = TB + 8 * BEAT            # drop, burst end, total (timeline s)
fr = lambda t: round(t * FPS) / FPS                                  # snap to the frame the picture event lands on
n = int(DUR * SR); t = np.arange(n) / SR; rng = np.random.default_rng(3)

def load(src, ss, dur, ch=2):
    a = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(ss), '-t', str(dur), '-i', src, '-vn', '-ac', str(ch), '-ar', str(SR),
                                      '-f', 'f32le', '-'], capture_output=True).stdout, np.float32).reshape(-1, ch).T.copy()
    return np.pad(a, ((0, 0), (0, max(0, int(dur * SR) - a.shape[1]))))[:, :int(dur * SR)]

# ---- STFT gain-mask filter (time-varying EQ) ----
N, HOP = 4096, 1024; win = np.hanning(N)
def stft_filter(x, gain_fn):
    pad = np.pad(x, (N, N)); frames = np.lib.stride_tricks.sliding_window_view(pad, N)[::HOP] * win
    X = np.fft.rfft(frames, axis=1); f = np.fft.rfftfreq(N, 1 / SR); tt = (np.arange(len(X)) * HOP - N + N / 2) / SR
    X *= gain_fn(tt[:, None], f[None, :])
    y = np.zeros(len(pad)); wsum = np.zeros(len(pad)); fr_ = np.fft.irfft(X, axis=1) * win
    for i, s in enumerate(range(0, len(X) * HOP, HOP)): y[s:s + N] += fr_[i]; wsum[s:s + N] += win ** 2
    return (y / np.maximum(wsum, 1e-3))[N:N + len(x)]
def hp(f, fc): return 1 / (1 + (fc / np.maximum(f, 1)) ** 4)
def lp(f, fc): return 1 / (1 + (np.maximum(f, 1) / fc) ** 4)
def logsweep(tt, t0, t1, a, b): p = np.clip((tt - t0) / (t1 - t0), 0, 1); return a * (b / a) ** p

def music_gain(tt, f):
    g = np.ones(np.broadcast(tt, f).shape)
    intro = tt < fr(TD)
    g = np.where(intro, hp(f, logsweep(tt, 0, fr(TD) - 0.05, 1100, 180)) * 10 ** (logsweep(tt, 0, fr(TD), 0.3, 0.6) - 1), g)   # thin, quieter build
    bd = (tt >= fr(TB)) & (tt < fr(TB) + 2 * BEAT)                                                                                # breakdown out of burst
    g = np.where(bd, lp(f, np.where(tt < fr(TB) + BEAT, 650, logsweep(tt, fr(TB) + BEAT, fr(TB) + 2 * BEAT, 650, 18000))), g)
    out = tt >= DUR - 1.6                                                                                                          # muffled ending
    g = np.where(out, g * lp(f, logsweep(tt, DUR - 1.6, DUR - 0.2, 16000, 280)), g)
    return g

music = load(MUSIC, M0, DUR)
music = np.stack([stft_filter(c, music_gain) for c in music])

# ---- glitch stutters on the glitch frames (3 frames each) + small ticks on the alternation flashes ----
fidx = lambda m: round((m - M0) * FPS)
ticks = np.zeros((2, n))
for g0 in (fidx(DROP + 7 * E), fidx(DROP + 11 * E) - 1):
    s, e = int(g0 / FPS * SR), int((g0 + 3) / FPS * SR); grain = music[:, s:s + int(0.028 * SR)]
    rep = np.tile(grain, (1, (e - s) // grain.shape[1] + 1))[:, :e - s]
    music[:, s:e] = np.round(rep * 24) / 24 * 1.1                                                        # stutter + bitcrush
    L = e - s; tt_ = np.arange(L) / SR
    if GLITCH_SFX == 'hat':                                                                               # noise burst: hi-hat-like, punchy
        ticks[:, s:e] += rng.normal(0, 0.05, (2, L)) * np.exp(-np.arange(L) / (0.02 * SR))
    else:                                                                                                 # 'blip': crushed square, reads as data error
        f0 = rng.choice([1800, 2400, 3100]); sq = np.sign(np.sin(2 * np.pi * f0 * tt_ * (1 + 0.5 * (tt_ > 0.04))))
        sq = np.repeat(sq[::12], 12)[:L]                                                                   # sample-and-hold crush (4 kHz)
        ticks[:, s:e] += sq * 0.035 * (tt_ < 0.09) * np.array([[1.0], [0.6]])
for k in (3, 5, 9):
    s = int(fidx(DROP + k * E) / FPS * SR); L = int(0.006 * SR); ticks[:, s:s + L] += rng.normal(0, 0.12, (2, L)) * np.linspace(1, 0, L)

# ---- riser: noise band rising 400 -> 7000 Hz over 2 beats, hard stop on the drop frame ----
def band_noise(t0, t1, f0, f1, env_fn, width_oct=0.6):
    L = int((t1 - t0) * SR); x = rng.normal(0, 1, (2, L))
    def g(tt, f):
        fc = logsweep(tt, 0, t1 - t0, f0, f1); return np.exp(-0.5 * (np.log2(np.maximum(f, 1) / fc) / width_oct) ** 2) * env_fn(np.clip(tt / (t1 - t0), 0, 1))
    y = np.stack([stft_filter(c, g) for c in x]); y /= np.abs(y).max() + 1e-9
    out = np.zeros((2, n)); s = int(t0 * SR); out[:, s:s + L] = y[:, :n - s]; return out
riser = band_noise(fr(TD) - 2 * BEAT, fr(TD), 400, 7000, lambda p: p ** 2.2) * 0.30
riser[:, int(fr(TD) * SR) - int(0.004 * SR):int(fr(TD) * SR)] *= np.linspace(1, 0, int(0.004 * SR))

# ---- drop impact: pitch-dropping sub + click, on the flash frame ----
s = int(fr(TD) * SR); L = int(0.9 * SR); tt = np.arange(L) / SR
freq = 34 + 30 * np.exp(-tt / 0.07); sub = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-tt / 0.42) * 0.55
click = rng.normal(0, 1, L) * np.exp(-tt / 0.012) * 0.25
impact = np.zeros((2, n)); impact[:, s:s + L] = (sub + click)[:n - s]

# ---- whoosh out of the burst (follows the magenta leak, right -> left) ----
w0 = fidx(TB + M0) - 4; whoosh = band_noise(w0 / FPS, (w0 + 10) / FPS, 6000, 500, lambda p: np.sin(np.pi * p) ** 1.5, 0.8) * 0.22
pan = np.clip((t - w0 / FPS) / (10 / FPS), 0, 1); whoosh[0] *= 0.4 + 0.6 * pan; whoosh[1] *= 1 - 0.6 * pan

# ---- natural beds: day wind/engine under the intro, night bed per shot under the slow section ----
def tame(x): return np.stack([stft_filter(c, lambda tt, f: hp(f, 70) * lp(f, 3200)) for c in x])
bed = np.zeros((2, n))
day = tame(load(DAY.format(457), 8.0, fr(TD) + 0.2)); day /= np.abs(day).max() + 1e-9
env = np.clip(np.minimum(t[:day.shape[1]] / 0.25, (fr(TD) + 0.05 - t[:day.shape[1]]) / 0.12), 0, 1)       # swell in, choke on drop
bed[:, :day.shape[1]] += day * env * 0.18 * BED
for src, ss, a, b in [(NIGHT.format(439), 4.5, TB, TB + 3 * BEAT), (NIGHT.format(434), 43.6, TB + 3 * BEAT, TB + 6 * BEAT),
                      (NIGHT.format(434), 48.0, TB + 6 * BEAT, DUR)]:
    seg = tame(load(src, ss, b - a)); seg /= np.abs(seg).max() + 1e-9; L = seg.shape[1]; s = int(fr(a) * SR)
    ramp = np.minimum(1, np.minimum(np.arange(L), L - np.arange(L)) / (0.02 * SR)); L2 = min(L, n - s)
    bed[:, s:s + L2] += (seg * ramp)[:, :L2] * 0.12 * BED

sfx = riser + impact + whoosh + ticks + bed
mix = music + sfx
for x in (mix, sfx): x[:, -int(0.4 * SR):] *= np.linspace(1, 0, int(0.4 * SR))
# SFX-only stem (no music), peak-normalised to -1 dBFS so it's audible on its own; relative SFX levels unchanged
stem = sfx / (np.abs(sfx).max() / 10 ** (-1 / 20))
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-i', VIDEO, '-map', '1:v', '-map', '0:a',
                '-c:v', 'copy', '-c:a', 'aac', '-b:a', '320k', '-shortest', OUT.replace('.mp4', '_sfx_only.mp4')], input=stem.T.astype(np.float32).tobytes(), check=True)
scale = 0.7 / np.abs(mix).max(); mix *= scale
raw = f'{HERE}/audio_premaster.wav'
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_s24le', raw], input=mix.T.astype(np.float32).tobytes(), check=True)

# ---- master: two-pass loudnorm to -14 LUFS / -1 dBTP ----
p1 = subprocess.run(['ffmpeg', '-hide_banner', '-i', raw, '-af', 'loudnorm=I=-14:TP=-1:LRA=9:print_format=json', '-f', 'null', '-'], capture_output=True, text=True).stderr
m = json.loads(p1[p1.rindex('{'):p1.rindex('}') + 1])
ln = f"loudnorm=I=-14:TP=-1:LRA=9:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
master = f'{HERE}/audio_master.wav'
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-af', ln + f',aresample={SR}', '-c:a', 'pcm_s24le', master], check=True)
# loudnorm misjudges short clips (came out -11.7 on a 9.6 s cut): measure with ebur128 and trim the remainder
eb = subprocess.run(['ffmpeg', '-nostats', '-i', master, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
meas = float([l for l in eb.splitlines() if l.strip().startswith('I:')][-1].split()[1])
if abs(meas + 14) > 0.3:
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', master, '-af', f'volume={-14 - meas:.2f}dB', '-c:a', 'pcm_s24le', master + '.tmp.wav'], check=True)
    os.replace(master + '.tmp.wav', master)
# stems for Resolve at the master's gain, so music + sfx in the NLE sum to about the master (before the limiter)
lufs = lambda f: float([l for l in subprocess.run(['ffmpeg', '-nostats', '-i', f, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr.splitlines() if l.strip().startswith('I:')][-1].split()[1])
g = scale * 10 ** ((lufs(master) - lufs(raw)) / 20); os.makedirs(f'{HERE}/stems', exist_ok=True)
for name, x in (('music', music), ('sfx', sfx)):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_s24le', f'{HERE}/stems/{name}.wav'],
                   input=(x * g).T.astype(np.float32).tobytes(), check=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', VIDEO, '-i', master, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '320k', '-shortest', OUT], check=True)
print(OUT)
