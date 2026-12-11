# Engine A — Long-Form Cinematic Documentary System (`LONG_FORM`)

## Scope & Editorial Direction
- **Focus:** Photography history, iconic photographers, stories behind landmark frames, camera & optical innovations, visual culture, and evidence-backed photographic mysteries.
- **Structure:** Flexible 4–6 chapter narrative with 5 visual beats per chapter (~6–9s cadence, auto-subdivided into `detail_zoom` if > 9.0s).
- **Modules:** `src/pipeline/longform/{models.py, research.py, script.py, plate.html, render.py, pipeline.py}`.

## Visual & Thumbnail Pipeline
- Authentic public-domain archival photography (Wikimedia Commons) is prioritized FIRST for historical accuracy; AI reconstructions are used only as labeled illustrative reconstructions and disclosed in descriptions.
- `plate.html` renders full-frame documentary beats (`full_bleed_cinematic`, `detail_zoom`) without persistent HUD clutter, and renders 3 distinct thumbnail concepts (`full_bleed_hero`, `dramatic_split`, `editorial_focus`).
- `render.py` automatically scores all 3 thumbnail candidates via Pillow contrast/clarity/readability (`select_best_thumbnail`), then encodes per-beat sub-pixel `zoompan` clips stitched with `0.26s` transitions and burned `.ass` subtitles.
