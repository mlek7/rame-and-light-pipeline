---
name: voiceover
description: Synthesizes natural neural voiceovers at 48kHz with exact word-level timestamps using ElevenLabs /with-timestamps or zero-cost edge-tts WordBoundary fallback.
---

# Voiceover Skill

## Objective
Generate natural, editorial-grade narration audio (`48kHz` WAV) paired with exact word-level `timestamps.json` for kinetic typography and visual scene cue synchronization.

## Strict Policy
- **NEVER** use `gTTS`, `pyttsx3`, `espeak`, or robotic legacy synthesizers.
- **Primary (Paid / Configured):** ElevenLabs `POST /v1/text-to-speech/{voice_id}/with-timestamps` using `eleven_multilingual_v2` or `eleven_turbo_v2_5` with:
  - `stability: 0.45`
  - `similarity_boost: 0.78`
  - `style: 0.35`
  - `use_speaker_boost: true`
  - Aggregates character-level `alignment` arrays into word-level `{word, start_sec, end_sec}` entries and resamples audio cleanly to `48kHz` WAV via FFmpeg.
- **Zero-Cost / Dry-Run Engine:** `edge-tts` (`en-US-AndrewNeural` or `en-GB-SoniaNeural`) capturing `WordBoundary` events (`offset`, `duration`, `text`), resampled to `48kHz` WAV via FFmpeg.
- **Zero-Cost Guardrail:** When `DAILY_SPEND_CAP_USD == 0.0` or `ELEVENLABS_API_KEY` is unset, automatically routes to `edge-tts` so TTS cost remains `$0.00`.
