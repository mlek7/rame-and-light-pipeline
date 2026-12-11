# Frame & Light V8 — Architecture, Migration, Recovery & Deployment Guide

## 1. Backward-Compatible Database Migration
Run `photo-pipeline migrate` (also executed automatically on orchestrator boot).
1. Backs up `data/*.json` into `data/.backups/pre_v8_<timestamp>/`.
2. Preserves all existing user settings in `config_system.json`, adding only missing V8 defaults (`schema_version=2`).
3. Tags legacy records in `topics.json`, `videos.json`, `longform_videos.json`, and `daily_analytics.json` with `pipeline_type`.
4. Initializes `asset_registry.json`, `evidence_registry.json`, and `daily_ops_reports.json`.

## 2. Automated Public & Scheduled Publishing
- Zero manual approval gates. Videos passing QA publish automatically as `PUBLIC` (or scheduled via `LONGFORM_PUBLISH_AT` / `SHORTFORM_PUBLISH_AT`).
- `YouTubePublisher.reconcile_recent_upload(title)` checks recent uploads before retrying to prevent duplicate uploads after crashes.
- `YouTubePublisher.verify_publication(video_id)` verifies remote status via `videos.list`.

## 3. Recovery & Emergency Controls
- Global kill switch: `SYSTEM_ENABLED=false` (or `./deploy/kill_switch.sh`).
- Per-engine independent pause: `LONGFORM_ENABLED=false` or `SHORTFORM_ENABLED=false`.
- Interrupted Shorts jobs recover automatically to `QUEUED` on next run.

## 4. Safe Host / CI Verification Steps
```bash
pip install -e ".[dev,cloud]"
playwright install chromium
pytest -q
photo-pipeline migrate
photo-pipeline longform --dry-run
photo-pipeline produce --dry-run   # run 3x for 3 independent Shorts previews
photo-pipeline daily-report --dry-run
```
