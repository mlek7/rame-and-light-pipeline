"""Publishing Agent: idempotent multi-platform uploader with hard QA gate and strict --dry-run safety."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from pipeline.config import PipelineSettings
from pipeline.ops.alerts import AlertManager
from pipeline.ops.guardrails import Guardrails
from pipeline.publishers.base import PlatformPublisher, PublishRequest
from pipeline.publishers.instagram import InstagramPublisher
from pipeline.publishers.tiktok import build_tiktok_publisher
from pipeline.publishers.youtube import YouTubePublisher
from pipeline.state.models import (
    PlatformPublishState,
    PlatformStatus,
    VideoJob,
    VideoState,
    utc_now,
)
from pipeline.state.store import StateStore

logger = logging.getLogger(__name__)


class PublishingAgent:
    def __init__(
        self,
        settings: PipelineSettings,
        store: StateStore,
        guardrails: Guardrails,
        alerts: AlertManager,
    ) -> None:
        self.settings = settings
        self.store = store
        self.guardrails = guardrails
        self.alerts = alerts

    def _build_publishers(self) -> list[PlatformPublisher]:
        publishers: list[PlatformPublisher] = []
        if self.settings.resolve_secret("youtube_refresh_token"):
            publishers.append(YouTubePublisher(self.settings))
        if self.settings.resolve_secret("ig_long_lived_token") and self.settings.resolve_secret("ig_user_id"):
            publishers.append(InstagramPublisher(self.settings))
        if (
            self.settings.resolve_secret("tiktok_refresh_token")
            or self.settings.resolve_secret("tiktok_audited_scheduler_key")
        ):
            publishers.append(build_tiktok_publisher(self.settings))
        return publishers

    def publish_job(self, video_id: str, public_video_url: str | None = None) -> VideoJob:
        self.guardrails.assert_system_enabled()
        job = self.store.get_video_job(video_id)
        if job is None:
            raise KeyError(f"VideoJob not found: {video_id}")
        if not job.qa_history or not job.qa_history[-1].passed:
            raise RuntimeError(f"Hard QA gate blocked publish for {video_id}: latest QA not passed.")
        if job.script is None:
            raise RuntimeError(f"VideoJob {video_id} missing ScriptDocument.")

        cfg = self.store.get_system_config()

        # STRICT SAFETY RULE: Never execute live uploads during --dry-run!
        if self.settings.dry_run:
            return self._write_dry_run_plan(job, cfg.ai_disclosure_enabled)

        job = self.store.transition_video_state(
            video_id,
            expected_states={VideoState.READY_TO_PUBLISH, VideoState.PARTIAL_PUBLISHED},
            new_state=VideoState.PUBLISHING,
        )

        req = PublishRequest(
            video_id=video_id,
            video_path=Path(job.artifacts["mp4"]),
            cover_path=Path(job.artifacts["cover"]),
            public_video_url=public_video_url,
            metadata=job.script.metadata,
            ai_disclosure_enabled=cfg.ai_disclosure_enabled,
        )

        any_failed = False
        any_succeeded = False

        for publisher in self._build_publishers():
            pname = publisher.platform_name
            current = job.platforms.get(pname, PlatformPublishState())
            # Strict idempotency: never double-post an already published platform
            if current.status in {PlatformStatus.PUBLISHED, PlatformStatus.DRAFT_UPLOADED}:
                logger.info("Skipping %s for %s (already %s).", pname, video_id, current.status)
                any_succeeded = True
                continue

            try:
                self.guardrails.assert_platform_daily_quota(pname)
                self.store.update_platform_state(
                    video_id,
                    pname,
                    PlatformPublishState(status=PlatformStatus.IN_PROGRESS, retries=current.retries),
                )
                if isinstance(publisher, YouTubePublisher):
                    reconciled_id = publisher.reconcile_recent_upload(req.metadata.youtube_title)
                    if reconciled_id:
                        from pipeline.publishers.base import PublishResult
                        result = PublishResult(
                            platform="youtube",
                            status=PlatformStatus.PUBLISHED,
                            external_id=reconciled_id,
                            mode="reconciled_existing",
                            ai_disclosure_applied=req.ai_disclosure_enabled,
                            details=f"https://youtube.com/shorts/{reconciled_id}",
                        )
                    else:
                        result = publisher.publish(req, publish_at=self.settings.shortform_publish_at)
                        if result.external_id:
                            ver = publisher.verify_publication(result.external_id)
                            job.remote_verified = bool(ver.get("verified", False))
                else:
                    result = publisher.publish(req)
                self.store.update_platform_state(
                    video_id,
                    pname,
                    PlatformPublishState(
                        status=result.status,
                        external_id=result.external_id,
                        published_at=utc_now(),
                        ai_disclosure_applied=result.ai_disclosure_applied,
                        mode=result.mode,
                        retries=current.retries,
                    ),
                )
                any_succeeded = True
            except Exception as exc:
                any_failed = True
                err_msg = str(exc)
                logger.exception("Publish failed for %s on %s", video_id, pname)
                self.store.update_platform_state(
                    video_id,
                    pname,
                    PlatformPublishState(
                        status=PlatformStatus.FAILED,
                        last_error=err_msg,
                        retries=current.retries + 1,
                    ),
                )
                self.alerts.send(
                    severity="CRITICAL",
                    category="PUBLISH_FAILURE",
                    message=f"Platform {pname} publish failed: {err_msg}",
                    video_id=video_id,
                )

        if not any_failed:
            next_state = VideoState.PUBLISHED
        elif any_succeeded:
            next_state = VideoState.PARTIAL_PUBLISHED
        else:
            next_state = VideoState.FAILED_ALERTED

        return self.store.transition_video_state(
            video_id,
            expected_states={VideoState.PUBLISHING},
            new_state=next_state,
        )

    def _write_dry_run_plan(self, job: VideoJob, ai_disclosure: bool) -> VideoJob:
        assert job.script is not None
        out_dir = Path(job.artifacts["mp4"]).parent
        plan_path = out_dir / "publish_dry_run_plan.json"
        plan = {
            "dry_run": True,
            "live_uploads_executed": False,
            "video_id": job.video_id,
            "ai_disclosure_enabled": ai_disclosure,
            "targets": {
                "youtube": {
                    "endpoint": "POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                    "title": job.script.metadata.youtube_title,
                    "containsSyntheticMedia": ai_disclosure,
                    "privacyStatus": "private" if self.settings.shortform_publish_at else "public",
                    "publishAt": self.settings.shortform_publish_at,
                },
                "instagram": {
                    "endpoint": "POST https://graph.facebook.com/v23.0/{ig_user_id}/media -> media_publish",
                    "media_type": "REELS",
                    "caption": job.script.metadata.instagram_caption,
                    "hashtags": job.script.metadata.instagram_hashtags,
                    "is_ai_generated": ai_disclosure,
                },
                "tiktok": {
                    "endpoint": (
                        "POST https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
                        if self.settings.tiktok_mode == "inbox_draft"
                        else "POST {TIKTOK_AUDITED_SCHEDULER_URL}"
                    ),
                    "mode": self.settings.tiktok_mode,
                    "caption": job.script.metadata.tiktok_caption,
                    "hashtags": job.script.metadata.tiktok_hashtags,
                },
            },
        }
        plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        for pname in ("youtube", "instagram", "tiktok"):
            self.store.update_platform_state(
                job.video_id,
                pname,
                PlatformPublishState(
                    status=PlatformStatus.DRY_RUN_PLANNED,
                    mode="dry_run",
                    ai_disclosure_applied=ai_disclosure,
                ),
            )
        job = self.store.get_video_job(job.video_id)
        assert job is not None
        job.artifacts["publish_dry_run_plan"] = str(plan_path)
        self.store.save_video_job(job)
        logger.info("Dry-run publish plan saved to %s (zero live uploads performed).", plan_path)
        return job
