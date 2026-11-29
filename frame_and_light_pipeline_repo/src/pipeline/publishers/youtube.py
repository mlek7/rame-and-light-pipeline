"""YouTube Shorts publisher via YouTube Data API v3 (resumable upload + containsSyntheticMedia)."""

from __future__ import annotations

import json
import logging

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
        resp.raise_for_status()
        return str(resp.json()["access_token"])

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=3, max=30))
    def publish(self, request: PublishRequest) -> PublishResult:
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
                "privacyStatus": "public",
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
