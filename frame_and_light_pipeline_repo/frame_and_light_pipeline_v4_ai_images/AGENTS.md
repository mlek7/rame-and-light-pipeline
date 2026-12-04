# AGENTS.md — Autonomous Photography Explainer Pipeline

This repository implements a 100% Python 3.11+ autonomous short-form video pipeline for **Frame & Light**, producing dark-minimalist, metaphor-driven photography explainers (`1080x1920`, `30fps`, `15–45s`) for YouTube Shorts, Instagram Reels, and TikTok.

## Operating Principles

1. **Strict Zero-Cost Default:** `config/system.daily_spend_cap_usd` defaults to `0.0`. Every guardrail check allows `$0.00` operations (e.g., `edge-tts` neural voiceover, Gemini free-tier calls, Gmail SMTP alerts, procedural ambient drone audio, GCP free-tier quotas) and automatically blocks or falls back before any billable API call when spend would exceed the cap.
2. **Idempotent State Machine:** Every `video_id` progresses through explicit transactional states (`QUEUED -> SCRIPTING -> PRODUCING -> QA_PENDING -> READY_TO_PUBLISH -> PUBLISHING -> PUBLISHED`). Per-platform publish locks prevent duplicate uploads across retries or Cloud Run restarts.
3. **Hard QA Gate:** No video may enter `READY_TO_PUBLISH` or `PUBLISHING` unless the latest `QAReport.passed == True`. On failure, the orchestrator logs exact reasons and retries up to `3` attempts before transitioning to `SKIPPED_ALERTED` and sending an alert.
4. **Compliance & Safety:**
   - Platform AI/synthetic media disclosure flags default to `True` (`config/system.ai_disclosure_enabled`).
   - Zero engagement automation (no auto-commenting, mass-following, or artificial view boosting).
   - Never hard-code secrets; all credentials come from Google Cloud Secret Manager (or local `.env` for dev).
   - Never execute live uploads in `--dry-run` mode.

---

## Agent Roster & Handoff Contracts

### 1. Research Agent (`src/pipeline/agents/research.py`)
- **Skill:** `skills/research/SKILL.md`
- **Schedule:** Weekly (Monday 06:00 `Europe/Athens`).
- **Inputs:** `config/ranking_weights`, existing `topics` backlog (for deduplication).
- **Outputs:** Ranked `Topic` documents with dated `source_urls[]`, `metaphor_angle`, `suggested_templates[]`, and canonical deduplication keys persisted to the state store.
- **Rules:** Reject any candidate whose canonical slug already exists or whose token Jaccard similarity with an existing topic exceeds `0.65`.

### 2. Script Agent (`src/pipeline/agents/script.py`)
- **Skill:** `skills/scripting/SKILL.md`
- **Schedule:** Triggered per production run (4x/week: Mon/Wed/Fri/Sun 19:00 `Europe/Athens`).
- **Inputs:** Highest-ranked `NEW` `Topic`, brand config, optional previous `QAReport` failure reasons on retry.
- **Outputs:** `ScriptDocument` JSON containing:
  - `<1.5s` opening hook, narrative body, and seamless loop payoff (closing line grammatically feeds back into opening hook).
  - i18n-ready `caption_segments[]` (`en` populated, `el` slot structured for future Greek translation).
  - Validated parameterized `scenes[]` referencing the 8 templates in `src/pipeline/render/templates.py`.
  - Distinct platform metadata (`youtube_title < 100 chars`, `reels_caption`, `tiktok_caption`, platform-tailored hashtags).

### 3. Production Agent (`src/pipeline/agents/production.py`)
- **Skills:** `skills/voiceover/SKILL.md`, `skills/motion-render/SKILL.md`
- **Inputs:** `ScriptDocument`, brand tokens (`#141414`, `#F5F5F0`, `#D95D39`), `assets/music/`.
- **Outputs:** `video.mp4` (`1080x1920`, 30fps, H.264 `yuv420p`, `-movflags +faststart`, AAC 48kHz `-14 LUFS`), `cover.png`, `audio_48k.wav`, `timestamps.json`, `caption_bboxes.json`, `metadata.json`.
- **Voiceover Policy:**
  - Never use `gTTS`, `pyttsx3`, or robotic TTS.
  - Uses **ElevenLabs `/v1/text-to-speech/{voice_id}/with-timestamps`** (`stability=0.45`, `similarity_boost=0.78`, `style=0.35`) when `ELEVENLABS_API_KEY` is configured and spend cap permits.
  - Uses **`edge-tts`** (`en-US-AndrewNeural` / `en-GB-SoniaNeural` with `WordBoundary` events) as the zero-cost neural engine for `--dry-run` and `$0` mode.
- **Render Policy:** Deterministic frame-by-frame Playwright headless Chromium capture piped directly into FFmpeg, with strict 9:16 safe-zone caption bounds (`top: 250px`, `bottom: 400px`, `left/right: 80px`), subtle film grain, camera scale drift (`1.00 -> 1.04`), 1.5s intro sting, loop outro, and vocal-ducked ambient audio (synthesized warm drone if `assets/music/` is empty).

### 4. QA Agent (`src/pipeline/agents/qa.py`)
- **Skill:** `skills/qa-verification/SKILL.md`
- **Inputs:** Produced artifacts + `ScriptDocument` + `Topic` source citations.
- **Outputs:** `QAReport` with pass/fail booleans and exact diagnostic findings for:
  1. Technical media spec (`1080x1920`, `30fps`, `15–45s`, H.264 `yuv420p`, AAC `48kHz`, `faststart`).
  2. Loudness compliance (`-16.0` to `-12.0 LUFS` integrated, `<= -0.5 dBTP`).
  3. Frame-by-frame safe-zone caption bounding-box audit (`caption_bboxes.json`).
  4. Spelling verification (with photography glossary).
  5. Factual accuracy & physics invariant verification against cited sources.
  6. Platform policy compliance (title length, disclosure flags, anti-spam check).

### 5. Publishing Agent (`src/pipeline/agents/publishing.py`)
- **Skill:** `skills/publishing/SKILL.md`
- **Inputs:** `VideoJob` in `READY_TO_PUBLISH` or `PARTIAL_PUBLISHED` state with verified `QAReport.passed == True`.
- **Outputs:** Per-platform publish results (`youtube`, `instagram`, `tiktok`) persisted atomically with external video/publish IDs.
- **Adapters:**
  - **YouTube Shorts:** YouTube Data API v3 (`videos.insert`, `status.containsSyntheticMedia`).
  - **Instagram Reels:** Meta Graph API 2-step container creation, status polling until `FINISHED`, and `media_publish` (checked against `/content_publishing_limit`).
  - **TikTok:** Official Content Posting API Inbox Draft endpoint (`/v2/post/publish/inbox/video/init/`) by default + pluggable `AuditedSchedulerAdapter` interface.

### 6. Analytics Agent (`src/pipeline/agents/analytics.py`)
- **Skill:** `skills/analytics/SKILL.md`
- **Schedule:** Daily at 05:00 `Europe/Athens` (generates weekly Markdown report on Sundays).
- **Inputs:** Published `VideoJob` records from last 30 days.
- **Outputs:** `DailyAnalytics` snapshots, weekly Markdown report, and updated `config/ranking_weights` (closing the loop on winning templates and hook styles).

---

## Escalation & Guardrails

- **Kill Switch:** If `config/system.enabled` is `False`, all scheduled jobs exit gracefully with status `0` before executing work.
- **Spend Cap:** Every API call checks `Guardrails.check_and_record_spend(category, estimated_usd)` before execution. Exceeding `daily_spend_cap_usd` aborts paid operations and sends an alert.
- **Token Health:** Daily Analytics checks OAuth token expiration metadata and fires an alert 10 days before expiry.
