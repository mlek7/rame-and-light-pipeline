"""Base publisher interfaces and payloads."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel

from pipeline.state.models import PlatformMetadata, PlatformStatus


class PublishRequest(BaseModel):
    video_id: str
    video_path: Path
    cover_path: Path
    public_video_url: str | None = None
    metadata: PlatformMetadata
    ai_disclosure_enabled: bool = True


class PublishResult(BaseModel):
    platform: str
    status: PlatformStatus
    external_id: str | None = None
    mode: str = "live"
    ai_disclosure_applied: bool = False
    details: str = ""


class PlatformPublisher(ABC):
    platform_name: str

    @abstractmethod
    def publish(self, request: PublishRequest) -> PublishResult: ...
