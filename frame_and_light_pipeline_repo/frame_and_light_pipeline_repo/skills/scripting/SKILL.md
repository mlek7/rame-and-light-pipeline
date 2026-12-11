---
name: scripting
description: Generates structured JSON scripts with <1.5s hooks, metaphor-driven narratives, loop-friendly endings, i18n-ready captions, parameterized visual scene cues, and platform-specific metadata.
---

# Scripting Skill

## Objective
Transform a researched photography `Topic` into a validated `ScriptDocument` JSON ready for neural voiceover synthesis and parameterized motion graphics rendering.

## Requirements
- **Duration target:** 22–38 seconds spoken (~60–95 words at natural editorial cadence, guaranteed within `15–45s`).
- **Hook (< 1.5s):** First 3–6 words immediately interrupt scroll with an evocative metaphor or myth-busting claim.
- **Narrative Body:** Emotional, non-tutorial storytelling — camera settings as living characters, light as mood, geometry as tension.
- **Seamless Loop Payoff:** Closing sentence naturally bridges back into the opening hook word/clause so looped playback feels intentional.
- **i18n Captions:** Emit structured `caption_segments[]` with `segment_id`, `en`, and an explicit `el: null` translation slot so Greek subtitles can be added without refactoring.
- **Parameterized Scene Cues:** Reference only registered templates (`intro_sting`, `aperture_iris`, `shutter_curtain`, `light_prism`, `thirds_grid`, `focal_depth`, `exposure_meter`, `loop_outro`) with schema-validated parameters.
- **Platform Metadata:**
  - YouTube Shorts title `< 100` chars (ideally 40–65 chars, no spam).
  - Instagram Reels editorial caption + targeted hashtags.
  - TikTok conversational caption + niche hashtags.
  - Explicit `contains_synthetic_media` / AI disclosure flag.
