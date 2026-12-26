# Resolve handoff: native, editable effects

Principle: the preview (ffmpeg/numpy) is for agreeing on the cut. Effects and looks are creative choices made on request, not a fixed pipeline: the handoff carries them as `fx:` markers, and this file is the know-how to build them natively. The **deliverable is a Resolve timeline where the human can change everything**: cuts on V1, grades on the Color page, and every effect as a live Fusion/ResolveFX tool. Never hand over baked looks or baked FX as the only control.

## Status (2026-12-16): what's proven end to end
| step | state |
|---|---|
| preview build (`build_template.py`) | works; drift fixed and **verified**: all measurable cuts land on their planned frame (0 error; previously up to +9) |
| `export_resolve.py` | works: media, stems, edl/plan, recipe, HANDOFF.md |
| `import_resolve.py` over the bridge | **tested live**: 1080x1920 timeline, 25 clips frame-exact (more accurate than the old preview), stems A1/A2 + master muted A3, markers, day CDL, composite modes Screen / Linear Light accepted |
| native FX (on request; `fusion_fx.lua` = worked example) | leak + flash proven on the drop (incl. a leak spanning a cut); `HC.flash` + `HC.refresh` **run from the file** (frame 94 luma 16 → 45, neighbour untouched). `HC.leak` is the same code as the proven ad-hoc leak but not yet run from the file. Glitch/grain etc. get built the same way when asked for (tool map below). |
| resolve-film-pipeline pickup | documented (its step 0); not yet exercised by a fresh session |
| rejected | `apply_lut` for looks: Resolve only reads root-owned `/opt/resolve/LUT`, and a LUT isn't tweakable. Looks are built natively and only on request |

## Bridge/Fusion lessons (cost time)
- `run_lua` `args` only exist for library snippets: prepend a Lua params table to the code instead.
- A clip's Fusion comp renders frames `0..dur-1` = the clip's timeline frames. `COMPN_GlobalStart` is negative because of the handles; ignore it.
- **Stale frames after Fusion edits:** in a *separate* call, nudge an input on the tools and toggle `SetClipEnabled(false/true)` (`HC.refresh`). A toggle alone wasn't enough. Verify with a pixel measure (the drop frame went from luma 21 to white only after the nudge).
- Resolve can close or crash under you. The import script saves the project at the end; after a relaunch check `resolve_pilot_status` (bridge `running: false`) and ask the user to restart the bridge.
- Native leak strength reads softer than the numpy preview at equal blend; start with `gain ≈ 1.4`.
- Hide stopgap overlay tracks with `set_tracks enabled=false` (don't delete) while comparing.

## Native tool map (all present in Resolve Free's Fusion; checked via `fusion:GetRegList`)

| effect | Fusion tools | controls to expose |
|---|---|---|
| light leak | `FastNoise` (large detail, soft, coloured via gradient, animated Seethe) → `Merge` (Apply mode Screen), blend keyframed over the event | colour, size, speed, blend |
| flash | `Background` white → `Merge` (Screen), blend keyed 1.0 → 0.6 → 0.25 per frame | strength per hit, decay |
| glitch | per-channel `Transform` offsets → `ChannelBoolean` (RGB split); `Displace` driven by a stepped `FastNoise` for band shifts; on the event frames only | offset size, band count |
| grain | `FilmGrain` (or `Grain`) | size, strength, softness |
| gradient map (**only on request**) | desaturate (`ColorCorrector` saturation 0) → `ColorCurves`: R, G and B curves map luma to the ramp colours | the curve points |
| glow / halation | `SoftGlow`, `Glow`, ResolveFX Glow | threshold, gain |

Placement: per-clip Fusion comps (`TimelineItem:AddFusionComp()` / `ImportFusionComp`) for effects within a shot. An event that spans a cut (e.g. a leak across the drop) needs a comp on both sides, with the animation offset by the cut frame. Event frames come from `cut.json`.

## Continue with resolve-film-pipeline
After import: Color-page grading (per-clip balance, looks), audio cleanup and mastering, then delivery. Render the picture from Resolve and **mux `audio/master.wav` in ffmpeg** (Resolve's audio render came out −3 dB before).
