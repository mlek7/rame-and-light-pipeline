# Automated Publishing Skill (V8)
Publish automatically after all QA gates pass — zero routine human approval.
- Default YouTube visibility is `public` (or scheduled `private` + `publishAt`).
- Always run `reconcile_recent_upload(title)` before uploading and `verify_publication(video_id)` after uploading.
- Respect global and per-engine kill switches (`SYSTEM_ENABLED`, `LONGFORM_ENABLED`, `SHORTFORM_ENABLED`).
