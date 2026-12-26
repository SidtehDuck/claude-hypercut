# Audio for hypercuts

## What the references do (measured with scripts/ref_audio.py)

| move | evidence |
|---|---|
| Structural cuts on kicks | within ±25 ms (ref1 10.62/12.07/14.97 s: +5/+5/−8 ms; ref3 0.03/11.08/13.61/17.28 s) |
| Burst flicker is free | frame-level picture-change vs audio-transient match is at chance level inside bursts |
| Drop opens the low end | sub/low jump +12…+24 dB within one frame of the drop cut (ref3 4.40 s: sub +21.6, low +24.4) |
| Riser into the drop | centroid + stereo-width spike peaking just before the drop cut |
| Quiet ambient intro | sparse broadband ticks before the music (ref1 0–2.5 s) |
| Breakdown after the burst | low-mids stutter/gate under a static hold (ref1 6.9–8.5 s), then kicks return |
| Dropout → re-hit | sub drops out for about one beat, then hits (ref2 10.75 s) |
| Muffled ending | last cut low-passed (high −18.7 dB) over a decaying 808 tail |
| Mono focus | stereo width dips to near-mono for a moment (ref3 14.1 s) |
| Loudness | −14.1 LUFS integrated on all three; true peak −4.1 / −3.6 dBFS (one clipped at 0, don't copy that) |

These moves may already be in the (often pre-edited) songs. Either way, the picture is cut to them.

## Recipe (implemented in `scripts/audio_template.py`, numpy STFT gain masks; checked with a spectrogram against the picture. Judge by ear too)
1. **Intro bed:** the clip's own natural sound (engine, wind, keys), plus music high-passed to start: `highpass=f=400` ramping down to 20 Hz. Drive the ramp with `asendcmd` or render 3–4 stepped sections and crossfade.
2. **Riser:** pink noise through a rising band-pass, or a reversed cymbal. Swell over 1–2 beats and **end exactly on the drop frame**.
3. **Drop:** the filter opens on the drop frame, plus a sub impact (a 40–50 Hz sine with a pitch drop and a 300–600 ms decay) and the white flash on the same frame.
4. **Burst end / breakdown:** 1–2 beats of `lowpass=f=800` or a stutter (repeat a 1/16-note slice), under the first held shot.
5. **Outro:** `lowpass` sweep down to about 300 Hz over the last beat, letting the sub tail ring. Fade only the last 0.3–0.5 s.
6. **Master:** two-pass `loudnorm=I=-14:TP=-1:LRA=7`, then mux the WAV straight into the final video. Don't trust an NLE's audio render levels.

Lessons: a GoPro wind bed at full level turns the intro into broadband roar. Keep it around −15 dB under the music and low-pass it at about 3 kHz, so it reads as ambience, not noise. Check with `ref_audio.py` on your own render: the riser diagonal should end on the drop line, sub should jump on that frame, and the top end should go dark in the breakdown.

More lessons (user feedback on v3.1):
- **Raw GoPro wind ruins it even when quiet.** The wind sits below 150 Hz together with the engine, so no EQ separates them. Leave the bed out (`BED = 0`) unless you have a clean exhaust source (a separate mic, or a wind→clean model).
- **Short decaying noise bursts read as hi-hats** (cartoonish next to the visuals). For glitch hits use a crushed, sample-held square blip (1.8–3.1 kHz, stepping up mid-way), or rely on the stutter of the music itself.
- **loudnorm on short (<10 s) clips can land 2+ LU hot.** Re-measure with ebur128 and trim (the template does this).
