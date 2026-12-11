---
name: qa-verification
description: Programmatically verifies technical video specs, LUFS loudness, 9:16 caption safe-zone bounding boxes, spelling, factual accuracy, and platform compliance before publishing.
---

# QA Verification Skill

## Checks Performed
1. **Video & Container Spec (`ffprobe`):** `1080x1920`, `30.0 fps` (±0.05), duration `15.0s–45.0s`, H.264 `yuv420p`, AAC `48kHz`, `moov` atom at front (`faststart`).
2. **Audio Loudness (`ffmpeg loudnorm` measurement):** Integrated loudness within `[-16.0, -12.0] LUFS` (target `-14.0`) and true peak `<= -0.5 dBTP`.
3. **Safe-Zone Caption Bounding Boxes:** Audits every rendered frame in `caption_bboxes.json` against `x >= 80`, `right <= 1000`, `y >= 250`, `bottom <= 1520`. Zero violations allowed.
4. **Spelling:** Verifies spoken script & caption words via `pyspellchecker` augmented with a curated photography glossary.
5. **Factual Alignment:** Verifies cited `source_urls[]` exist and validates photography optical/exposure invariants (e.g., smaller f-number = wider aperture; faster shutter = freezes motion).
6. **Platform Compliance:** Shorts title `< 100` chars, distinct platform captions, zero spam/engagement-bait strings, AI disclosure metadata enabled, zero watermarks.

## Failure Policy
Log exact check failures into `QAReport`. Trigger regeneration up to `3` total attempts. On 3rd failure, mark `SKIPPED_ALERTED` and dispatch alert.
