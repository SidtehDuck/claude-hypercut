"""Export a hypercut (cut.json from build_template.py) as a Resolve handoff the resolve-film-pipeline skill picks up.

usage: export_resolve.py PROJECT_DIR [--timeline NAME] [--baked-fx]
  PROJECT_DIR holds cut.json, the preview, audio_master.wav and stems/ (from audio_template.py).
Writes PROJECT_DIR/resolve/:
  media/sNN_<clip>.mov   DNxHR HQX 1080x1920 @ timeline fps, crop baked, denoise baked, NOT graded, 2 s handles
  FX events from the preview -> timeline markers (type, frames, params) so effects can be built natively on request
  --baked-fx: also fx/fx_screen.mov (V2 Screen), fx/glitch_NN.mov (V3), fx/grain.mov (V4 Linear Light) as a quick reference
  audio/music.wav, audio/sfx.wav (stems), audio/master.wav (mastered reference, track disabled)
  luts/<look>.cube       only if the cut used a LUT look in preview (reference; rebuild natively in Resolve)
  edl.json, plan_clips.json   resolve-film-pipeline formats
  resolve_import.json    ordered resolve-pilot calls (run with import_resolve.py)
  HANDOFF.md             what's where, what's baked vs live, manual steps
"""
import json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import hcfx

proj = os.path.abspath(sys.argv[1]); BAKED = '--baked-fx' in sys.argv; tl_name = sys.argv[sys.argv.index('--timeline') + 1] if '--timeline' in sys.argv else f'{os.path.basename(proj)}_hypercut'
cut = json.load(open(f'{proj}/cut.json')); FPS, W, H = cut['fps'], cut['width'], cut['height']; HANDLE = 2.0
out = f'{proj}/resolve'
for d in ('media', 'fx', 'audio', 'luts'): os.makedirs(f'{out}/{d}', exist_ok=True)
total = round(cut['duration'] * FPS)
dur = lambda f: float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f], capture_output=True, text=True).stdout)
DNX = ['-c:v', 'dnxhd', '-profile:v', 'dnxhr_hqx', '-pix_fmt', 'yuv422p10le', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709']
PRORES = ['-c:v', 'prores_ks', '-profile:v', '3', '-pix_fmt', 'yuv422p10le']

# ---- 1. shot media: crop + (night) denoise baked, grade left live ----
def denoise_only(look): m = re.search(r'hqdn3d=[^,]*', look); return [m.group(0)] if m else []
def shot_job(i_s):
    i, s = i_s; name = f"s{i + 1:02d}_{os.path.splitext(os.path.basename(s['src']))[0]}"; dst = f'{out}/media/{name}.mov'
    cad, sp = hcfx.cadence(s['src'], FPS)                       # sp = playback speed after the even-cadence conform
    start = max(0.0, s['in_s'] - HANDLE * sp); end = min(dur(s['src']), s['in_s'] + (s['n'] / FPS + HANDLE) * sp)
    if not os.path.exists(dst):
        vf = [*cad, s['crop_expr'], f'scale={W}:{H}:flags=lanczos', *denoise_only(cut['looks'][s['look']]), 'setsar=1']
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{start:.3f}', '-to', f'{end:.3f}', '-i', s['src'], '-vf', ','.join(vf), '-r', str(FPS), '-an', *DNX, dst], check=True)
    return dict(name=name, path=dst, in_seconds=round((s['in_s'] - start) / sp, 4), duration_seconds=round(s['n'] / FPS, 4), record_frame=s['rec_frame'], **s)
with ThreadPoolExecutor(3) as pool: shots = list(pool.map(shot_job, enumerate(cut['shots'])))
print(f'media: {len(shots)} shots')

# ---- 2. overlays ----
def write(path, frames_iter, codec):
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', *codec, path], stdin=subprocess.PIPE)
    for fr in frames_iter: enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait()
ev = cut['events']; glitches = []
if BAKED:
    ev = cut['events']; black = np.zeros((H, W, 3), np.float32)
    write(f'{out}/fx/fx_screen.mov', (hcfx.screen_layer(ev, i, W, H) if hcfx.screen_layer(ev, i, W, H) is not None else black for i in range(total)), PRORES)
    write(f'{out}/fx/grain.mov', (128 + hcfx.grain(i, W, H, cut['grain']) / 2 + black for i in range(total)), PRORES)
    glitches = []
    for k, e in enumerate(x for x in ev if x['type'] == 'glitch'):
        p = f'{out}/fx/glitch_{k + 1:02d}.mov'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', cut['preview'], '-vf', f"select='between(n\\,{e['start']}\\,{e['start'] + e['n'] - 1})',setpts=N/{FPS}/TB",
                        '-frames:v', str(e['n']), '-r', str(FPS), '-an', *PRORES, p], check=True)
        glitches.append(dict(path=p, record_frame=e['start'], n=e['n']))
    print(f'fx: screen + grain + {len(glitches)} glitch clips')

# ---- 3. audio + LUT ----
audio = {}
for name, src in (('music', f'{proj}/stems/music.wav'), ('sfx', f'{proj}/stems/sfx.wav'), ('master', f'{proj}/audio_master.wav')):
    if os.path.exists(src): shutil.copy2(src, f'{out}/audio/{name}.wav'); audio[name] = f'{out}/audio/{name}.wav'
lut = f"{out}/luts/{os.path.basename(cut['gmap'])}"; shutil.copy2(cut['gmap'], lut)

# ---- 4. resolve-film-pipeline formats ----
json.dump([[s['name'], s['in_s'], s['record_frame'], s['record_frame'] + s['n'], f"{s['look']} crop={s['crop']} {s['extra']}".strip()] for s in shots],
          open(f'{out}/edl.json', 'w'), indent=1)
json.dump([dict(source_path=s['path'], name=s['name'], in_seconds=s['in_seconds'], duration_seconds=s['duration_seconds'], rationale=s['look']) for s in shots],
          open(f'{out}/plan_clips.json', 'w'), indent=1)

# ---- 5. resolve-pilot recipe ----
day = [i for i, s in enumerate(shots) if s['look'] == 'day']; night = [i for i, s in enumerate(shots) if s['look'] != 'day']
m = cut['markers']; sec = lambda f: round(f / FPS, 4)
clips = [dict(source=s['path'], in_seconds=s['in_seconds'], duration_seconds=s['duration_seconds'], track=1, media='video', record_seconds=sec(s['record_frame'])) for s in shots]
clips += [] if not BAKED else [dict(source=f'{out}/fx/fx_screen.mov', in_seconds=0, duration_seconds=sec(total), track=2, media='video', record_seconds=0)]
clips += [dict(source=g['path'], in_seconds=0, duration_seconds=sec(g['n']), track=3, media='video', record_seconds=sec(g['record_frame'])) for g in glitches]
clips += [] if not BAKED else [dict(source=f'{out}/fx/grain.mov', in_seconds=0, duration_seconds=sec(total), track=4, media='video', record_seconds=0)]
clips += [dict(source=p, in_seconds=0, duration_seconds=sec(total), track=k + 1, media='audio', record_seconds=0) for k, p in enumerate(audio.values())]
steps = [
    dict(tool='run_lua', why='9:16 timeline settings before creating the timeline', args=dict(code=(
        f'local p = rp.project(); p:SetSetting("timelineFrameRate", "{FPS}"); p:SetSetting("timelineResolutionWidth", "{W}"); '
        f'p:SetSetting("timelineResolutionHeight", "{H}"); return {{w = p:GetSetting("timelineResolutionWidth"), h = p:GetSetting("timelineResolutionHeight")}}'))),
    dict(tool='append_clips', why='V1 shots, V2 leaks/flashes, V3 glitches, V4 grain, A1 music, A2 sfx, A3 master', args=dict(new_timeline=tl_name, new_timeline_fps=FPS, clips=clips)),
    *([] if not BAKED else [dict(tool='set_clip_properties', why='leaks + flashes add light', args=dict(track_type='video', track=2, properties=dict(CompositeMode='screen'))),
    dict(tool='set_clip_properties', why='grain is mid-grey based: Linear Light = additive (fall back to overlay at lower opacity if refused)',
         args=dict(track_type='video', track=4, properties=dict(CompositeMode='linear_light')))]),
    dict(tool='grade_clips', why='day look (preview: eq contrast 1.06, saturation 1.1, gamma 0.98)', args=dict(track=1, indices=day, slope=1.06, offset=-0.03, power=1.02, saturation=1.1)),
    dict(tool='set_tracks', why='master is a reference; mix from the stems', args=dict(changes=[dict(track_type='audio', index=len(audio), name='master (ref)', enabled=False)] if 'master' in audio else [])),
    dict(tool='add_markers', why='drop, burst end, beat grid', args=dict(markers=[dict(frame=m['drop'], color='Red', name='DROP'), dict(frame=m['burst_end'], color='Blue', name='burst end')]
                                                                       + [dict(frame=f, color='Sand', name='beat') for f in m['beats'] if f not in (m['drop'], m['burst_end']) and f < total]
                                                                       + [dict(frame=e['start'] + (1 if e['start'] in (m['drop'], m['burst_end']) else 0), color='Purple', name=f"fx: {e['type']}", duration=e['n'],
                                                                               note=json.dumps({k: v for k, v in e.items() if k not in ('start',)})) for e in ev])),
]
json.dump(dict(timeline=tl_name, fps=FPS, width=W, height=H, day_indices=day, night_indices=night, steps=steps), open(f'{out}/resolve_import.json', 'w'), indent=1)

# ---- 6. HANDOFF.md ----
baked_rows = ('| V2 | `fx/fx_screen.mov`: light leaks + flashes on black | Screen | baked reference |\n'
              f'| V3 | `fx/glitch_*.mov`: {len(glitches)} glitch hits | normal | baked from the preview |\n'
              '| V4 | `fx/grain.mov`: grain on mid-grey | Linear Light | baked reference |\n') if BAKED else ''
push = [s['name'] for s in shots if s['extra'] == 'push']; fade = [e for e in ev if e['type'] == 'fade']
open(f'{out}/HANDOFF.md', 'w').write(f"""# Hypercut → Resolve handoff: {tl_name}

Preview to match: `{cut['preview']}` ({total} frames @ {FPS} fps, {W}x{H}).
Import: `python3 import_resolve.py {out}` (needs the resolve-pilot bridge), or follow `resolve_import.json` step by step.
Then continue with the **resolve-film-pipeline** skill (grade → audio → deliver). Edit the live timeline; don't re-import.

## Tracks
| track | content | composite | baked / live |
|---|---|---|---|
| V1 | {len(shots)} shots (`media/`), DNxHR, 2 s handles | normal | crop + denoise baked, **grade live** (day: CDL; any stylised look e.g. a gradient map is rebuilt natively on request, preview LUT in `luts/` for reference) |
{baked_rows}| A1 | `audio/music.wav`: processed music stem (filters, stutters) | | baked processing |
| A2 | `audio/sfx.wav`: risers, impacts, whoosh, glitch SFX | | |
| A3 | `audio/master.wav`: mastered mix, **disabled** (reference) | | -14 LUFS / -1 dBTP |

Markers: DROP (red) @ frame {m['drop']}, burst end (blue) @ {m['burst_end']}, beats (sand), and one **purple `fx:` marker per effect from the preview** (type, length, params in the note). Effects aren't on the timeline: build the ones the user wants natively in Fusion on request (hypercut `references/resolve-handoff.md` tool map; `scripts/fusion_fx.lua` is a worked example for leaks/flashes).

## Manual steps (the API can't do these)
- Push-in on {', '.join(push) or 'none'}: Inspector zoom keyframes 1.00 → 1.10 across the clip.
- Fade to black over the last {fade[0]['n'] if fade else 0} frames: drag the fade handle on the last V1 clip (and the V2/V4 overlays).
- Day grade is an approximate CDL of the preview's ffmpeg `eq`: check it against the preview.
- Delivery: render picture from Resolve, then **mux `audio/master.wav` in ffmpeg** (Resolve's audio render came out -3 dB before; see resolve-film-pipeline delivery.md).
""")
print(f'{out}/HANDOFF.md')
