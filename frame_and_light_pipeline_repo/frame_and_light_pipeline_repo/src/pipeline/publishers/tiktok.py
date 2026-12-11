"""TikTok Content Posting API (Inbox Draft endpoint) + pluggable AuditedSchedulerAdapter."""

from __future__ import annotations

import logging
import time

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from pipeline.config import PipelineSettings
from pipeline.publishers.base import PlatformPublisher, PublishRequest, PublishResult
from pipeline.state.models import PlatformStatus

logger = logging.getLogger(__name__)


class TikTokInboxPublisher(PlatformPublisher):
    """Official TikTok Content Posting API v2 Upload-to-Draft (Inbox) endpoint.

    Unaudited clients cannot publish publicly via Direct Post (forced to SELF_ONLY);
    the official inbox endpoint safely delivers clean MP4 drafts to the creator's TikTok inbox
    (rate limit: max 5 pending shares per 24h, 6 init req/min).
    """

    platform_name = "tiktok"
    TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
    INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
    STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"

    def __init__(self, settings: PipelineSettings) -> None:
        self.settings = settings

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=20))
    def _refresh_access_token(self) -> tuple[str, str | None]:
        client_key = self.settings.resolve_secret("tiktok_client_key")
        client_secret = self.settings.resolve_secret("tiktok_client_secret")
        refresh_token = self.settings.resolve_secret("tiktok_refresh_token")
        if not (client_key and client_secret and refresh_token):
            raise RuntimeError("Missing TikTok OAuth credentials.")

        resp = httpx.post(
            self.TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "client_key": client_key,
                "client_secret": client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["access_token"]), data.get("refresh_token")

    def _poll_status(self, access_token: str, publish_id: str, timeout_sec: int = 180) -> str:
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            resp = httpx.post(
                self.STATUS_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                json={"publish_id": publish_id},
                timeout=20.0,
            )
            resp.raise_for_status()
            status = resp.json().get("data", {}).get("status", "UNKNOWN")
            if status in {"SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"}:
                return status
            if status == "FAILED":
                raise RuntimeError(f"TikTok publish failed: {resp.json()}")
            time.sleep(5)
        raise TimeoutError(f"TikTok status poll timed out for publish_id={publish_id}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=3, max=30))
    def publish(self, request: PublishRequest) -> PublishResult:
        access_token, _new_refresh = self._refresh_access_token()
        video_bytes = request.video_path.read_bytes()
        size = len(video_bytes)

        # Single-chunk FILE_UPLOAD for short-form clips (< 64MB)
        init_resp = httpx.post(
            self.INBOX_INIT_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": size,
                    "total_chunk_count": 1,
                }
            },
            timeout=30.0,
        )
        init_resp.raise_for_status()
        data = init_resp.json().get("data", {})
        publish_id = str(data["publish_id"])
        upload_url = str(data["upload_url"])

        put_resp = httpx.put(
            upload_url,
            headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(size),
                "Content-Range": f"bytes 0-{size - 1}/{size}",
            },
            content=video_bytes,
            timeout=180.0,
        )
        put_resp.raise_for_status()
        final_status = self._poll_status(access_token, publish_id)
        logger.info("TikTok inbox draft uploaded: publish_id=%s status=%s", publish_id, final_status)
        return PublishResult(
            platform=self.platform_name,
            status=PlatformStatus.DRAFT_UPLOADED,
            external_id=publish_id,
            mode="tiktok_inbox_draft",
            ai_disclosure_applied=False,  # Toggled in TikTok app inbox when finalizing draft
            details=f"TikTok inbox status={final_status}",
        )


class AuditedSchedulerAdapter(PlatformPublisher):
    """Modular adapter for an audited third-party TikTok scheduler webhook/API."""

    platform_name = "tiktok"

    def __init__(self, settings: PipelineSettings) -> None:
        self.settings = settings

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=3, max=30))
    def publish(self, request: PublishRequest) -> PublishResult:
        url = self.settings.resolve_secret("tiktok_audited_scheduler_url")
        api_key = self.settings.resolve_secret("tiktok_audited_scheduler_key")
        if not (url and api_key):
            raise RuntimeError("Missing TIKTOK_AUDITED_SCHEDULER_URL or KEY.")

        hashtags = " ".join(f"#{h.lstrip('#')}" for h in request.metadata.tiktok_hashtags)
        payload = {
            "platform": "tiktok",
            "video_id": request.video_id,
            "video_url": request.public_video_url,
            "caption": f"{request.metadata.tiktok_caption} {hashtags}".strip(),
            "is_aigc": bool(request.ai_disclosure_enabled),
        }
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=45.0,
        )
        resp.raise_for_status()
        ext_id = str(resp.json().get("id", request.video_id))
        return PublishResult(
            platform=self.platform_name,
            status=PlatformStatus.PUBLISHED,
            external_id=ext_id,
            mode="audited_scheduler_adapter",
            ai_disclosure_applied=bool(request.ai_disclosure_enabled),
            details=f"Scheduled via audited adapter ({url})",
        )


def build_tiktok_publisher(settings: PipelineSettings) -> PlatformPublisher:
    if settings.tiktok_mode == "audited_scheduler":
        return AuditedSchedulerAdapter(settings)
    return TikTokInboxPublisher(settings)
