---
name: hypercut
description: Make short (5-15 s) music-driven hypercut edits for Reels/Shorts from a pile of raw footage. Skim hours of footage fast (keyframe-only decode, contact sheets, motion ranking), find the drop in a track, structure the cut as hold -> burst -> hold, fake detail B-roll by cropping high-res frames, preview light leaks, flashes, glitch bars and grain frame-accurately with ffmpeg + numpy, then hand off to DaVinci Resolve with native, editable effects, and engineer the audio around the drop. Also covers breaking down a reference edit frame by frame (cut rhythm, transitions, audio sync). Use when the user asks for a hypercut, fast edit, beat-synced montage, "edit like <creator>", a reel from ride/travel/GoPro footage, or wants a reference video analysed for how it's cut.
---

# Hypercut

A hypercut feels fast without being jarring because **speed is rationed**. Everything here was tested on real edits. The first attempt (cutting every subdivision the whole way through) was rejected as "jarring". The hold-burst-hold version was accepted.

## The rules (read before cutting)
1. **Hold → burst → hold.** Bursts happen **only on the drop**, last **2.5–3.5 s**, and use 5–10 frame shots. Before and after, shots hold for 1–6 s ("slow for the narrative when the beat settles"). Smaller bursts can mark later phrase changes.
2. **Inside a burst:** keep **one colour palette**. Alternate **two images whose shapes match** (eye ↔ taillight, dash glow ↔ headlights), or recall shots the viewer has already seen. Never chain 10 unrelated shots.
3. **Structural cuts land on kicks or downbeats within ±1 frame.** Burst flicker doesn't need to hit individual transients; it's texture over the drop.
4. **Keep the subject in the same place in frame** across cuts. A match cut changes the time or background, not where the eye looks.
5. **Detail and mechanical shots carry the edit**, not POV: clutch, foot shift, throttle, tach needle, exhaust, visor, head/taillights, an eye. POV-only footage is the real limitation. Crop details out of high-res frames until proper B-roll exists ([references/shot-list.md](references/shot-list.md)).
6. **Transitions do the punctuation:** 1–3 frame light leaks and white flashes at section changes, RGB glitch bars, tinted flash frames, a 3–5 frame B&W negative on a hit, the diagonal slash reveal (4 bars, 2 frames each, flash on the cut), rounded panels on a plain colour (hcfx.py: `neg`, `slash`, `panel`). **No camera shake, no whip pans.** Motion comes from light moving across the subject.
7. **One location or trip per edit.** Don't splice different places together just because the colours match.
8. **Audio is engineered around the drop** ([references/audio.md](references/audio.md)):
   - natural/ambient bed plus a filtered intro;
   - a riser peaking on the cut;
   - sub and low end opening +12–24 dB on the drop frame;
   - a breakdown after the burst;
   - a muffled tail;
   - −14 LUFS / −1 dBTP.

Full breakdown of the reference style: [references/style.md](references/style.md).

## Workflow
1. **Set up.** Make a project folder. Copy sources, never move them. External drives are read-only. Put new data in the project folder.
2. **Skim** (hours of footage in minutes; see [references/skim.md](references/skim.md)):
   - `scripts/skim.py OUT_DIR clip1 clip2 ...` decodes only keyframes (about 1/s) at 240 px into `.npz`. Run one process per physical drive.
   - `scripts/overview.py KF_DIR OUT 'glob'`: one row per clip, 10 frames. Scan everything in a few images.
   - `scripts/sheet.py KF_DIR OUT`: a 48-cell sheet per clip with a motion bar, plus `summary.json` (per-keyframe motion and luma). Use it to rank candidates, e.g. the brightest and most active night moments.
3. **Pick the track and the window.**
   - `scripts/drops.py *.mp3` finds the biggest energy jumps.
   - Get the beat grid with resolve-pilot `detect_beats` (or any onset detector). List the strong beats around the drop.
   - Window: about 3 s before the drop to about 6 s after it.
   - Check what the song is called before pairing it with the footage ("Miami Nights" over daytime footage got laughed at).
4. **Pitch 2–3 directions** as a table (footage / track / hook) with a recommendation, then let the user pick. Cheap ffmpeg previews beat descriptions.
5. **Plan crops.** Grab full-res stills with a grid (`drawgrid`), then define crops as `(cx, cy, zoom)` frame fractions. 8:7 or 4K sources give a full-res 9:16 crop plus 2–3x detail crops.
6. **Looks: only what the creative brief asks for.** No look is part of the method. The reference style uses plain, consistent per-section grades.
   - If the user asks for a stylised look (e.g. a gradient map on night footage), test it on a few stills first. `scripts/gmap.py` bakes ramps into `.cube` files plus a comparison sheet, **for preview only**.
   - In Resolve, build the look natively so it stays tweakable: desaturate → Fusion `ColorCurves` with one curve per channel (that's a gradient map with editable points), or Color-page curves. Never hand over a baked LUT as the only control.
   - Denoise dark footage before any heavy look (`hqdn3d` in previews).
7. **Build.** Copy `scripts/build_template.py`, edit CONFIG, SHOTS and EVENTS.
   - Segments are cut with ffmpeg (exact frame counts from beat times).
   - Segments are joined with the **concat filter** (not the concat demuxer, which drops frames on 5-frame segments).
   - Then a per-frame numpy FX pass: leak, flash, glitch, grain, fade, piped into the encoder along with the music.
8. **Verify the preview before showing:**
   - frame count = round(duration × fps);
   - a frame-numbered sheet of the burst (`select=between(n,a,b)`, `tile`) to catch dead or black shots (a light that only enters frame a second later, for example);
   - an every-8th-frame overview.
9. **Hand off to Resolve.** The preview is only for agreeing on the cut. The deliverable is a Resolve timeline the human fully controls. See [references/resolve-handoff.md](references/resolve-handoff.md).
   - `scripts/export_resolve.py PROJECT_DIR`: the shots (cropped 9:16, 2 s handles, ungraded), music and SFX stems plus the master as a reference, `edl.json`/`plan_clips.json` in resolve-film-pipeline's formats, `HANDOFF.md`, and a recipe.
   - `scripts/import_resolve.py`: builds the timeline over resolve-pilot (tested live: frame-exact, markers, stems).
   - Every preview effect arrives as a purple `fx:` marker with its parameters in the note. **Effects and looks are creative choices: build them natively in Fusion when the user asks**, using the tool map and lessons in resolve-handoff.md (`scripts/fusion_fx.lua` is a worked example). Don't hardwire them. `--baked-fx` adds the preview's overlays as a quick reference only.
   - The **resolve-film-pipeline** skill continues from there: grade, audio, deliver (mux the mastered WAV in ffmpeg).

## Setup → payoff reel (Casey / Jay, their most repeatable format)
1. **0–4 s: ugly phone clip** of the camera being mounted or you looking silly, vertical, ungraded, real sound, one Snapchat-style caption bar ("bro is gonna drop it").
2. **Hard cut on the first beat** (white flash or black frame) into the graded shot that setup made. Landscape, rotated 90° so it fills the phone.
3. 3–8 more payoff shots, 0.5–1.5 s each, engine sound under the music, one B&W negative or slash cut.
4. End on the first setup or the widest shot. 10–20 s total.
It needs only one clip of BTS per mount, so record the phone clip every time you fix a camera to the bike.

## Frame rate
30/60p phone clips on a 24 fps timeline stutter if ffmpeg's `fps=` or Resolve drops frames. `hcfx.cadence()` (used by build and export) keeps every frame evenly spaced and plays them at 80 %.

## Analysing a reference edit
For a whole creator use the **ref-breakdown** skill; the steps below are for one edit, frame by frame.
- `scripts/ref_cuts.py ref.mp4`: per-frame difference plus histogram cut detection. It writes `ref_cuts.json` and a first/last-frame-per-shot sheet.
  - The detector (`scripts/cutdetect.py`, any aspect, robust to letterbox and 60p padding) now catches most 3–6 frame burst cuts, but drops strict 2-frame A-B-A alternations. Still render **every frame** as numbered pages: `ffmpeg -i ref.mp4 -vf "scale=90:160,drawtext=text='%{frame_num}':...,tile=12x10" ref_f%d.jpg`. Read them all. That's where the burst grammar shows up.
- `scripts/ref_audio.py ref` (no extension, after ref_cuts):
  - log spectrogram with cut lines, plus strips for sub/low/mid/high, stereo width, centroid and picture change → `ref_audio.png`;
  - a table of each cut against the nearest onset (ms) and the band jumps at that cut.
- Also run `ebur128` for loudness. Correlate audio energy per 0.5 s with cut density to see where bursts sit relative to the drop.
- Check the orientation: some creators post landscape footage rotated 90° inside 9:16 on purpose ("turn your phone"), with no rotation flag.

## Gotchas
See [references/gotchas.md](references/gotchas.md). The expensive ones:
- the concat demuxer drops frames;
- a `pgrep -f` wait loop can match its own command line and wait forever;
- `:` inside drawtext text breaks the filtergraph;
- in-points read off keyframe sheets are approximate to about ±1 s, so check the burst sheet.
