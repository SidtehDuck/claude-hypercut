"""Keyframe skim: decode only keyframes at 240px, store as npz (frames, pts) per clip."""
import subprocess, sys, re, numpy as np, os, json
W = 240
out = sys.argv[1]
for f in sys.argv[2:]:
    name = os.path.basename(os.path.dirname(f)).replace(' ', '_') + '__' + os.path.splitext(os.path.basename(f))[0]
    dst = os.path.join(out, name + '.npz')
    if os.path.exists(dst): continue
    pr = json.loads(subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,r_frame_rate:stream_side_data=rotation','-of','json',f],capture_output=True,text=True).stdout)['streams'][0]
    p = subprocess.run(['ffmpeg','-v','info','-hide_banner','-skip_frame','nokey','-i',f,'-vf',f'scale={W}:-2,showinfo','-fps_mode','passthrough','-an','-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True)
    pts = [float(x) for x in re.findall(rb'pts_time:([0-9.]+)', p.stderr)]
    n = len(pts)
    if n == 0: print('FAIL', f); continue
    h = len(p.stdout) // (n * W * 3)
    fr = np.frombuffer(p.stdout[:n*W*h*3], np.uint8).reshape(n, h, W, 3)
    np.savez_compressed(dst, frames=fr, pts=np.array(pts), src=f, fps=pr['r_frame_rate'])
    print(n, h, name, flush=True)
