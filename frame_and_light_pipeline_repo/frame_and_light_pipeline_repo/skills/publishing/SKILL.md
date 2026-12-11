---
name: publishing
description: Idempotently publishes QA-approved clean MP4s to YouTube Shorts, Instagram Reels, and TikTok Inbox Drafts (or audited scheduler) with retries, status polling, rate guards, and AI disclosure labels.
---

# Publishing Skill

## Preconditions
- `config/system.enabled == True`
- `QAReport.passed == True`
- Never executes live HTTP uploads in `--dry-run` mode (writes `publish_dry_run_plan.json` instead).

## Platform Adapters
1. **YouTube Shorts (`YouTubePublisher`):**
   - YouTube Data API v3 `videos.insert` (resumable upload), title `< 100` chars, `#Shorts` tag optional, `status.containsSyntheticMedia = ai_disclosure_enabled`.
   - Daily quota guard (`100 videos.insert/day` bucket).
2. **Instagram Reels (`InstagramPublisher`):**
   - Checks `GET /{ig_user_id}/content_publishing_limit` (100 posts / rolling 24h).
   - Creates `REELS` container via `POST /{ig_user_id}/media` (GCS signed URL or resumable upload), polls container `status_code` until `FINISHED`, then calls `POST /{ig_user_id}/media_publish`.
   - Passes `is_ai_generated` when supported with graceful fallback if rejected by Graph API version.
3. **TikTok (`TikTokPublisher` + `AuditedSchedulerAdapter`):**
   - Defaults to official Content Posting API **Upload-to-Draft Inbox** (`/v2/post/publish/inbox/video/init/`, `video.upload` scope, max 5 pending shares/24h) so unaudited clients never fail or lock to `SELF_ONLY`.
   - Supports pluggable `AuditedSchedulerAdapter` for direct audited publishing.
   - Polls `/v2/post/publish/status/fetch/` with exponential backoff.
