# Frame & Light Pipeline v6 — Drop-In Retention & Visual Overhaul

Extract this archive directly into the parent folder containing `frame_and_light_pipeline_repo/` (overwriting existing files), then verify with:

```bash
pytest -q
```

## Included Drop-In Upgrades (24 Files)

### 1. Zero-Lag Long-Form Rendering & Pacing (`src/pipeline/longform/`)
- **`render.py`**: Replaces integer-pixel `crop` judder with per-beat chunked FFmpeg sub-pixel `zoompan` (`scale=2880:1620`), snaps beat cuts to spoken sentence punctuation in `words`, auto-subdivides any beat > 9.0s into a `detail_zoom` companion plate, and stitches with crisp `0.26s` mixed transitions (`fade`, `smoothleft`, `dissolve`, `wipeleft`, `fadeblack`).
- **`plate.html`**: Upgraded darkroom documentary aesthetic, new `detail_zoom` layout, and full-bleed high-CTR 1280x720 YouTube thumbnail.
- **`models.py`**: Adds `"detail_zoom"` to `BeatStyle`.
- **`script.py`**: Scales from 3 beats/chapter (15 cuts) to 5 beats/chapter (25 cuts, ~6–9s average), removes cliché kickers, and enforces nested open loops across Chapters 1–4.
- **`pipeline.py`**: Feeds beat-cut timestamps into the SFX audio mixer and adds a `visual_pacing` QA check.

### 2. High-Impact Short-Form Visuals & Fast Hooks (`src/pipeline/render/` & `src/pipeline/agents/`)
- **`stage.css` & `stage.html`**: Full-bleed darkroom ambient hero photo backdrop behind every scene, smooth 30fps motion (removes choppy 12fps card quantization), and high-contrast 2–3 word kinetic captions strictly inside 9:16 safe zones (`top >= 250px`, `bottom <= 1520px`, `left >= 80px`, `right <= 1000px`).
- **`templates/common.js`, `intro_sting.js`, `before_after.js`, `story_frame.js`, `stat_punch.js`, `loop_outro.js` + 6 optical templates**: Replaces `xMidYMid meet` with `xMidYMid slice` (zero black letterbox bars), removes hardcoded Paris coordinates, adds 0.00s focus-lock hook card and full-width animated Before/After split-screen wipe.
- **`audio_mix.py`**: Adds zero-cost procedural `synthesize_sfx_track()` (mechanical shutter clicks + soft editorial air whooshes synced to scene cuts) mastered to `-14.0 LUFS`.
- **`production.py`, `engine.py`, `script.py`, `qa.py`**: Tightens Shorts intro hook to `1.15s`, sets `max_words_per_phrase=3`, captures `cover.png` at peak hook (`0.65s`), encodes sharper `-preset fast -crf 20`, bans repetitive `"99% MISS THIS"` kickers, and adds `hook_quality` + `visual_pacing` QA gates.
