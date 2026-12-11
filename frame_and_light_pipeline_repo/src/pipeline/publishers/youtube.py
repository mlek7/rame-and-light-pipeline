"""YouTube Shorts publisher via YouTube Data API v3 (resumable upload + containsSyntheticMedia)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from pipeline.config import PipelineSettings
from pipeline.publishers.base import PlatformPublisher, PublishRequest, PublishResult
from pipeline.state.models import PlatformStatus

logger = logging.getLogger(__name__)


class YouTubePublisher(PlatformPublisher):
    platform_name = "youtube"
    TOKEN_URL = "https://oauth2.googleapis.com/token"
    UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"

    def __init__(self, settings: PipelineSettings) -> None:
        self.settings = settings

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=20))
    def _get_access_token(self) -> str:
        client_id = self.settings.resolve_secret("youtube_client_id")
        client_secret = self.settings.resolve_secret("youtube_client_secret")
        refresh_token = self.settings.resolve_secret("youtube_refresh_token")
        if not (client_id and client_secret and refresh_token):
            raise RuntimeError("Missing YouTube OAuth credentials in Secret Manager / env.")

        resp = httpx.post(
            self.TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=20.0,
        )
        if resp.is_error:
            logger.error("YouTube OAuth token refresh failed (%d): %s", resp.status_code, resp.text)
        resp.raise_for_status()
        return str(resp.json()["access_token"])

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=3, max=30))
    def publish(self, request: PublishRequest, *, publish_at: str | None = None) -> PublishResult:
        access_token = self._get_access_token()
        title = request.metadata.youtube_title[:99].strip()
        video_bytes = request.video_path.read_bytes()

        body = {
            "snippet": {
                "title": title,
                "description": request.metadata.youtube_description,
                "tags": request.metadata.youtube_tags[:15],
                "categoryId": "22",  # People & Blogs / Creative Arts
                "defaultLanguage": "en",
            },
            "status": {
                "privacyStatus": "private" if publish_at else "public",
                **({"publishAt": publish_at} if publish_at else {}),
                "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": bool(request.ai_disclosure_enabled),
            },
        }

        # Step 1: Initiate resumable upload session
        init_resp = httpx.post(
            self.UPLOAD_URL,
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(len(video_bytes)),
                "X-Upload-Content-Type": "video/mp4",
            },
            content=json.dumps(body).encode("utf-8"),
            timeout=30.0,
        )
        init_resp.raise_for_status()
        upload_uri = init_resp.headers["Location"]

        # Step 2: Upload MP4 payload
        put_resp = httpx.put(
            upload_uri,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(len(video_bytes)),
            },
            content=video_bytes,
            timeout=180.0,
        )
        put_resp.raise_for_status()
        yt_id = str(put_resp.json()["id"])
        logger.info("YouTube Shorts published: id=%s", yt_id)
        return PublishResult(
            platform=self.platform_name,
            status=PlatformStatus.PUBLISHED,
            external_id=yt_id,
            mode="youtube_data_api_v3",
            ai_disclosure_applied=bool(request.ai_disclosure_enabled),
            details=f"https://youtube.com/shorts/{yt_id}",
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=3, max=30))
    def publish_longform(
        self,
        *,
        video_path: Path,
        title: str,
        description: str,
        tags: list[str],
        ai_disclosure_enabled: bool = True,
        thumbnail_path: Path | None = None,
        publish_at: str | None = None,
    ) -> dict[str, str | bool]:
        """Upload a 16:9 long-form documentary via resumable upload and optionally set custom thumbnail."""
        access_token = self._get_access_token()
        clean_title = title[:99].strip()
        video_bytes = video_path.read_bytes()

        body = {
            "snippet": {
                "title": clean_title,
                "description": description[:4950],
                "tags": tags[:15],
                "categoryId": "27",  # Education / Documentary
                "defaultLanguage": "en",
            },
            "status": {
                "privacyStatus": "private" if publish_at else "public",
                **({"publishAt": publish_at} if publish_at else {}),
                "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": bool(ai_disclosure_enabled),
            },
        }

        init_resp = httpx.post(
            self.UPLOAD_URL,
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(len(video_bytes)),
                "X-Upload-Content-Type": "video/mp4",
            },
            content=json.dumps(body).encode("utf-8"),
            timeout=30.0,
        )
        if init_resp.is_error:
            logger.error("YouTube long-form init failed (%d): %s", init_resp.status_code, init_resp.text)
        init_resp.raise_for_status()
        upload_uri = init_resp.headers["Location"]

        put_resp = httpx.put(
            upload_uri,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(len(video_bytes)),
            },
            content=video_bytes,
            timeout=360.0,
        )
        if put_resp.is_error:
            logger.error("YouTube long-form upload failed (%d): %s", put_resp.status_code, put_resp.text)
        put_resp.raise_for_status()
        yt_id = str(put_resp.json()["id"])
        url = f"https://www.youtube.com/watch?v={yt_id}"
        logger.info("YouTube long-form documentary published: %s", url)

        thumbnail_applied = False
        if thumbnail_path is not None and thumbnail_path.exists():
            try:
                self.set_thumbnail(yt_id, thumbnail_path, access_token=access_token)
                thumbnail_applied = True
            except Exception as exc:
                logger.warning(
                    "Custom thumbnail upload skipped for %s (verify channel phone in YouTube Studio to unlock): %s",
                    yt_id,
                    exc,
                )

        verified = self.verify_publication(yt_id, access_token=access_token)
        return {
            "video_id": yt_id,
            "url": url,
            "thumbnail_applied": thumbnail_applied,
            "ai_disclosure_applied": bool(ai_disclosure_enabled),
            "scheduled_publish_at": publish_at or "",
            "remote_verified": verified["verified"],
            "remote_privacy": verified.get("privacy_status", "public"),
        }

    def set_thumbnail(self, video_id: str, thumbnail_path: Path, access_token: str | None = None) -> None:
        """Upload a <=2MB JPEG/PNG thumbnail via YouTube Data API v3 thumbnails.set."""
        token = access_token or self._get_access_token()
        img_bytes = thumbnail_path.read_bytes()
        mime = "image/png" if thumbnail_path.suffix.lower() == ".png" else "image/jpeg"
        resp = httpx.post(
            "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
            params={"videoId": video_id, "uploadType": "media"},
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": mime,
                "Content-Length": str(len(img_bytes)),
            },
            content=img_bytes,
            timeout=45.0,
        )
        if resp.is_error:
            logger.warning("YouTube thumbnails.set error (%d): %s", resp.status_code, resp.text)
        resp.raise_for_status()
        logger.info("YouTube custom thumbnail set for video_id=%s", video_id)

    def verify_publication(self, video_id: str, access_token: str | None = None) -> dict[str, str | bool]:
        """Verify remote YouTube video publication status via videos.list (1 quota unit)."""
        try:
            token = access_token or self._get_access_token()
            resp = httpx.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "status,snippet", "id": video_id},
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
            )
            resp.raise_for_status()
            items = resp.json().get("items") or []
            if not items:
                return {"verified": False, "privacy_status": "missing", "upload_status": "not_found"}
            st = items[0].get("status", {})
            return {
                "verified": True,
                "privacy_status": str(st.get("privacyStatus", "")),
                "upload_status": str(st.get("uploadStatus", "")),
                "publish_at": str(st.get("publishAt", "")),
            }
        except Exception as exc:
            logger.warning("Remote YouTube publication verification failed for %s: %s", video_id, exc)
            return {"verified": False, "privacy_status": "unknown", "upload_status": "error"}

    def reconcile_recent_upload(self, title: str, access_token: str | None = None) -> str | None:
        """Check authenticated channel's recent uploads before retrying to prevent duplicate uploads."""
        clean_target = title[:99].strip().lower()
        if not clean_target:
            return None
        try:
            token = access_token or self._get_access_token()
            ch_resp = httpx.get(
                "https://www.googleapis.com/youtube/v3/channels",
                params={"part": "contentDetails", "mine": "true"},
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
            )
            ch_resp.raise_for_status()
            items = ch_resp.json().get("items") or []
            if not items:
                return None
            uploads_pl = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            pl_resp = httpx.get(
                "https://www.googleapis.com/youtube/v3/playlistItems",
                params={"part": "snippet", "playlistId": uploads_pl, "maxResults": "15"},
                headers={"Authorization": f"Bearer {token}"},
                timeout=20.0,
            )
            pl_resp.raise_for_status()
            for item in pl_resp.json().get("items") or []:
                sn = item.get("snippet", {})
                if str(sn.get("title", "")).strip().lower() == clean_target:
                    vid = str(sn.get("resourceId", {}).get("videoId", ""))
                    if vid:
                        logger.info("Reconciled existing YouTube upload for %r -> video_id=%s", title, vid)
                        return vid
            return None
        except Exception as exc:
            logger.warning("YouTube upload reconciliation skipped (%s)", exc)
            return None
