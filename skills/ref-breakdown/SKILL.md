---
name: ref-breakdown
description: Study a video creator or a reference edit by measurement - cut rhythm, camera movement, colour fingerprint, loudness, narration, plus what they say in their own tutorials - and turn it into numbers and rules our edits can use. Use when the user names a creator to study ("analyse X's work", "how does X do it"), gives a reference video or a folder of them, or asks how our own film compares with a reference.
---

# Reference breakdown

Works on one reel or a whole channel. Proven on MB (7 reels), Casey / cinemoto999 (63 shorts + 9 videos) and Jay Jankulovski (58 shorts + 22 videos).

## Workflow
1. **Find the work.** Instagram needs a login, so don't scrape it with the user's account. Most creators mirror their reels to YouTube Shorts: `yt-dlp --flat-playlist --print "%(id)s | %(duration)s | %(title)s" "https://www.youtube.com/@HANDLE/shorts"` (and `/videos`). `ytsearch12:NAME` finds the handle.
2. **Download** with `--write-auto-subs --write-info-json --sleep-interval 2`, max 1080p. Caption requests get rate limited (429) quickly: let the main download fetch them, don't run a second loop.
3. **Read what they say first.** `scripts/vtt2txt.py file.vtt`. Creators explain their own settings, LUT strength and shot order in tutorials. That beats inferring it from pixels. Missing captions: transcribe with faster-whisper.
4. **Measure.** `scripts/breakdown.py OUT video...`, then `scripts/breakdown.py OUT --summary`. Per file: shots, lengths, bursts, camera movement per shot, tone and colour fingerprint, LUFS, and a labelled one-frame-per-shot sheet.
5. **Look at the sheets.** Stack the best 8-10 and read them. Numbers don't show structure, subject or jokes. Pull a few full-res stills for texture.
   **Read the grade while you look,** one line each: what is the picture about; what is warm, what is cold; the one loud colour; how much goes near-black; which colours were turned down; how bright the brightest part gets.
6. **Fingerprint the cinematic pieces only.** A channel mixes vlogs, ads and edits; the median over everything describes nobody. Pick ~12 real edits by eye and take their median.
7. **Compare with our own work** (run the same tool on our film) and write down the difference, not just the style.
8. **Hand over, don't grade here.** Write the rules down as one short page per creator, photo and film apart. Then delete the downloaded videos and keep json, sheets and notes.

## Reading the numbers
- `mid` = median luma: how dark they dare to go. MB 0.17, Casey/Jay 0.33-0.35, our LIFE 0.44.
- `shadows` / `highs` hex = the split tone. All three creators share the same shadow colour (about #151b1b).
- `hue_share`: which colours survive the grade. `burst_share`: share of shots under 1/3 s.
- Camera, fixed 2026-12-26: each shot has `pan` (% of width) and `zoom` (%) over its whole length. `locked` = both under 1.5, `push` = zoom leads (in or out), `drift` = pan up to 6, `pan/slide` = more. Results from before that date call slow glides "locked": rerun them. Moving stars or clouds, and a bike that fills the frame, can still read as movement.
- Strict 2-frame A-B-A flicker is missed by the cut detector; look at every-frame pages for bursts (see `hypercut`).
