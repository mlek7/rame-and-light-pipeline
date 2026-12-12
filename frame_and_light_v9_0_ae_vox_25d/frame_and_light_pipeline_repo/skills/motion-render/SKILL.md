---
name: motion-render
description: Renders 1080x1920 30fps parameterized HTML5/CSS/SVG/Canvas motion graphics via deterministic Playwright frame-stepping piped directly into FFmpeg with vocal-ducked ambient audio.
---

# Motion Render Skill

## Objective
Produce broadcast-clean, dark-minimalist editorial videos (`1080x1920`, `30fps`, `15–45s`) using reusable parameterized motion templates — never fragile ad-hoc per-script SVGs.

## Visual Contract
- **Brand Palette:** `#141414` background, `#F5F5F0` off-white text/strokes, `#D95D39` warm amber/terracotta accent, `#8C8C84` technical ticks.
- **Safe Zones:** Captions strictly constrained to `top >= 250px`, `bottom <= 1520px` (400px bottom margin), `left >= 80px`, `right <= 1000px`.
- **Template Library:** `intro_sting`, `aperture_iris`, `shutter_curtain`, `light_prism`, `thirds_grid`, `focal_depth`, `exposure_meter`, `loop_outro`.
- **Cinematography:** Subtle continuous camera drift (`scale: 1.00 -> 1.04`), organic procedural film grain (`opacity: 0.045`), `ease-out-expo` kinetic caption reveals synced word-for-word to `timestamps.json`.

## Render Pipeline
1. Compute deterministic frame count `N = round(total_duration_sec * 30)`.
2. Load `stage.html` in headless Chromium via Playwright (`1080x1920` viewport, `device_scale_factor=1`).
3. Step `window.renderFrame(frameIdx)` for `0 .. N-1`, recording live caption bounding boxes to `caption_bboxes.json` and piping frames directly into FFmpeg (`libx264`, `yuv420p`, `-movflags +faststart`).
4. Mix narration with music from `assets/music/` (or synthesize a warm editorial D-minor ambient drone if `assets/music/` is empty) using FFmpeg `sidechaincompress` vocal ducking and two-pass `loudnorm` (`-14.0 LUFS`, `-1.0 dBTP`, `48kHz` AAC).
5. Export clean `video.mp4` and high-contrast `cover.png`.
