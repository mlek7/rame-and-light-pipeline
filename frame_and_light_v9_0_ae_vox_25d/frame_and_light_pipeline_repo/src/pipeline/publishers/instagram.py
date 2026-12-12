"""Instagram Reels publisher via Meta Graph API (2-step container + status polling + rate check)."""

from __future__ import annotations

import logging
import time

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from pipeline.config import PipelineSettings
from pipeline.publishers.base import PlatformPublisher, PublishRequest, PublishResult
from pipeline.state.models import PlatformStatus

logger = logging.getLogger(__name__)


class InstagramPublisher(PlatformPublisher):
    platform_name = "instagram"
    GRAPH_BASE = "https://graph.facebook.com/v23.0"

    def __init__(self, settings: PipelineSettings) -> None:
        self.settings = settings

    def _graph_base(self, token: str) -> str:
        return "https://graph.instagram.com/v23.0" if token.startswith("IGA") else self.GRAPH_BASE

    def _credentials(self) -> tuple[str, str]:
        ig_user_id = self.settings.resolve_secret("ig_user_id")
        token = self.settings.resolve_secret("ig_long_lived_token")
        if not (ig_user_id and token):
            raise RuntimeError("Missing IG_USER_ID or IG_LONG_LIVED_TOKEN.")
        return ig_user_id.strip(), token.strip()

    def _resolve_ig_user_id(self, ig_user_id: str, token: str) -> str:
        """If IG_USER_ID is a Facebook Page/User ID instead of an IG Business ID (178414...), resolve it automatically."""
        if token.startswith("IGA") or ig_user_id.startswith("1784"):
            return ig_user_id
        base = self._graph_base(token)
        # 1. Try treating IG_USER_ID as a Facebook Page ID -> page.instagram_business_account.id
        try:
            r = httpx.get(
                f"{base}/{ig_user_id}",
                params={"fields": "instagram_business_account", "access_token": token},
                timeout=15.0,
            )
            if r.is_success:
                ig_acc = (r.json().get("instagram_business_account") or {}).get("id")
                if ig_acc:
                    logger.info("Auto-resolved IG Business Account ID from Facebook Page ID.")
                    return str(ig_acc)
        except Exception:
            pass
        # 2. Fallback: look up me/accounts for the linked instagram_business_account
        try:
            r2 = httpx.get(
                f"{base}/me/accounts",
                params={"fields": "name,instagram_business_account", "access_token": token},
                timeout=15.0,
            )
            if r2.is_success:
                for page in r2.json().get("data", []):
                    ig_acc = (page.get("instagram_business_account") or {}).get("id")
                    if ig_acc:
                        logger.info("Auto-resolved IG Business Account ID via /me/accounts (%s).", page.get("name", ""))
                        return str(ig_acc)
        except Exception:
            pass
        return ig_user_id

    def check_publishing_limit(self, ig_user_id: str, token: str) -> int:
        """Query Meta's rolling 24h publish usage (official cap: 100/24h)."""
        base = self._graph_base(token)
        resp = httpx.get(
            f"{base}/{ig_user_id}/content_publishing_limit",
            params={"fields": "quota_usage,config", "access_token": token},
            timeout=20.0,
        )
        if resp.is_error:
            logger.error("Instagram publishing_limit failed (%d): %s", resp.status_code, resp.text)
        resp.raise_for_status()
        data = resp.json().get("data", [{}])[0]
        usage = int(data.get("quota_usage", 0))
        if usage >= 95:
            raise RuntimeError(f"Instagram rolling 24h publish limit nearly reached ({usage}/100).")
        return usage

    def _create_container(
        self,
        *,
        ig_user_id: str,
        token: str,
        video_url: str,
        caption: str,
        ai_disclosure: bool,
    ) -> tuple[str, bool]:
        base = self._graph_base(token)
        payload = {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": token,
        }
        ai_applied = False
        if ai_disclosure:
            payload["is_ai_generated"] = "true"

        resp = httpx.post(f"{base}/{ig_user_id}/media", data=payload, timeout=30.0)
        if resp.status_code == 400 and ai_disclosure:
            logger.warning("Graph API rejected is_ai_generated on REELS container; retrying without param.")
            payload.pop("is_ai_generated", None)
            resp = httpx.post(f"{base}/{ig_user_id}/media", data=payload, timeout=30.0)
        else:
            ai_applied = ai_disclosure

        if resp.is_error:
            logger.error("Instagram create_container failed (%d): %s", resp.status_code, resp.text)
        resp.raise_for_status()
        return str(resp.json()["id"]), ai_applied

    def _poll_container(self, container_id: str, token: str, timeout_sec: int = 180) -> None:
        base = self._graph_base(token)
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            resp = httpx.get(
                f"{base}/{container_id}",
                params={"fields": "status_code,status", "access_token": token},
                timeout=20.0,
            )
            resp.raise_for_status()
            status_code = resp.json().get("status_code")
            if status_code == "FINISHED":
                return
            if status_code in {"ERROR", "EXPIRED"}:
                raise RuntimeError(f"Instagram container {container_id} failed: {resp.json()}")
            time.sleep(5)
        raise TimeoutError(f"Instagram container {container_id} timed out after {timeout_sec}s.")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=3, max=30))
    def publish(self, request: PublishRequest) -> PublishResult:
        if not request.public_video_url:
            raise RuntimeError(
                "Instagram Graph API requires a publicly reachable HTTPS video_url (e.g. GCS signed URL)."
            )
        ig_user_id, token = self._credentials()
        ig_user_id = self._resolve_ig_user_id(ig_user_id, token)
        base = self._graph_base(token)
        self.check_publishing_limit(ig_user_id, token)

        hashtags = " ".join(f"#{h.lstrip('#')}" for h in request.metadata.instagram_hashtags)
        caption = f"{request.metadata.instagram_caption}\n\n{hashtags}".strip()

        container_id, ai_applied = self._create_container(
            ig_user_id=ig_user_id,
            token=token,
            video_url=request.public_video_url,
            caption=caption,
            ai_disclosure=request.ai_disclosure_enabled,
        )
        self._poll_container(container_id, token)

        pub_resp = httpx.post(
            f"{base}/{ig_user_id}/media_publish",
            data={"creation_id": container_id, "access_token": token},
            timeout=30.0,
        )
        if pub_resp.is_error:
            logger.error("Instagram media_publish failed (%d): %s", pub_resp.status_code, pub_resp.text)
        pub_resp.raise_for_status()
        media_id = str(pub_resp.json()["id"])
        logger.info("Instagram Reel published: id=%s", media_id)
        return PublishResult(
            platform=self.platform_name,
            status=PlatformStatus.PUBLISHED,
            external_id=media_id,
            mode="instagram_graph_api",
            ai_disclosure_applied=ai_applied,
            details=f"container={container_id}",
        )
