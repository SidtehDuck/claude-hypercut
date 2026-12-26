# Gotchas (each one cost real time)

- **Concat demuxer drops frames** on very short (5-frame) segments: 192 expected, 182 delivered, so cuts drift off the beat. Join with the concat **filter** (`[0:v][1:v]...concat=n=N:v=1:a=0,fps=24`) and check `nb_read_frames`.
- **Frame-exact segments:** compute boundaries as `round((music_t - M0) * fps)` once for all shots, and render each segment with `-frames:v n` after `fps=` in the filtergraph. Never use per-shot durations, because rounding errors add up.
- **Encoder stops before decoder:** in a decode → numpy → encode pipe, `-t dur` on the encoder makes the decoder print "Broken pipe" at the end. That's harmless if the frame count checks out.
- **drawtext:** a `:` inside `text=` ends the option (use `-`). Also, a `[wght]` font filename breaks filtergraph parsing.
- **Dead shots from keyframe in-points:** keyframe sheets are about 1 s apart, and an in-point read off them can land just before the subject appears (a streetlamp crop came out black). Always check the burst frame by frame.
- **`pgrep -f` self-match** in wait loops: see skim.md.
- **Gradient maps lift noise:** denoise (`hqdn3d=4:3:6:6`) before the LUT, and keep the shadow-stretch gamma around 0.6–0.75.
- **Rotated references:** check whether frames are rotated 90° on purpose before analysing composition.
- **Interpreting the user:** "fast but not jarring" means rationed speed (see the rules in SKILL.md), not shorter shots everywhere. Shake and whip-pan effects read as cheap next to flashes and leaks.
- **System Python** may lack PIL/matplotlib. These scripts use only numpy and ffmpeg pipes.
- **Preview cuts drifted up to 9 frames late** (v3 previews): a seek left one segment starting at a non-zero timestamp, and `concat`+`fps` padded the gap with duplicate frames; the total length stayed right, so the frame count check didn't catch it. Fix: `setpts=PTS-STARTPTS` on every segment before concat. Check: compare detected cut frames with the planned `rec_frame`s from `cut.json`.
- **Decode → numpy → encode loop:** stop at exactly `total` frames; the decoder can offer one more, and writing it raises BrokenPipe after the encoder's `-t`.
