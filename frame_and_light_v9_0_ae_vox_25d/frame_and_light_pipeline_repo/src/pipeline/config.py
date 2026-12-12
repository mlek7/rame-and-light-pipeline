"""Centralized settings, brand constants, safe-zone contract, and Secret Manager loader."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class BrandPalette:
    background: str = "#141414"
    surface: str = "#1E1E1D"
    text_primary: str = "#F5F5F0"
    text_muted: str = "#9A9A92"
    accent: str = "#D95D39"
    accent_soft: str = "#E88B6E"
    hairline: str = "#2F2F2C"


@dataclass(frozen=True)
class VideoSpec:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    min_duration_sec: float = 15.0
    max_duration_sec: float = 45.0
    target_lufs: float = -14.0
    lufs_min: float = -16.0
    lufs_max: float = -12.0
    max_true_peak_dbtp: float = -0.5
    audio_sample_rate: int = 48000
    # 9:16 Safe Zones
    safe_top_px: int = 250
    safe_bottom_px: int = 400
    safe_left_px: int = 80
    safe_right_px: int = 80

    @property
    def safe_max_y(self) -> int:
        return self.height - self.safe_bottom_px  # 1520

    @property
    def safe_max_x(self) -> int:
        return self.width - self.safe_right_px  # 1000


BRAND = BrandPalette()
VIDEO_SPEC = VideoSpec()


class PipelineSettings(BaseSettings):
    """Runtime settings populated from environment variables or Google Secret Manager."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    pipeline_env: Literal["local", "cloud"] = "local"
    dry_run: bool = True
    state_backend: Literal["local", "firestore"] = "local"
    local_data_dir: Path = Field(default=Path("./data"))
    output_dir: Path = Field(default=Path("./output"))
    assets_dir: Path = Field(default=Path("./assets"))

    # Strict $0.00 default cap per user requirement
    daily_spend_cap_usd: float = 0.0
    system_enabled: bool = True
    ai_disclosure_enabled: bool = True
    max_qa_attempts: int = 3
    max_daily_publishes_per_platform: int = 2
    max_weekly_longform_publishes: int = 4
    longform_enabled: bool = True
    shortform_enabled: bool = True
    config_version: str = "v9.0"
    strict_visual_matching: bool = True
    longform_publish_at: str | None = None
    shortform_publish_at: str | None = None

    # Brand & Schedule
    brand_name: str = "Frame & Light"
    brand_handle: str = "@frameandlight"
    timezone: str = "Europe/Athens"
    publish_schedule_cron: str = "0 19 * * 1,3,5,0"

    # LLM & AI Image Generation ($0.00 free tiers)
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    cloudflare_account_id: str | None = None
    cloudflare_api_token: str | None = None
    hf_token: str | None = None

    # TTS
    tts_provider: Literal["auto", "elevenlabs", "edge_tts"] = "auto"
    edge_tts_voice: str = "en-US-AndrewNeural"
    elevenlabs_api_key: str | None = None
    elevenlabs_voice_id: str = "pNInz6obpgDQGcFmaJgB"
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    elevenlabs_stability: float = 0.45
    elevenlabs_similarity_boost: float = 0.78
    elevenlabs_style: float = 0.35

    # Social Publishing (never invoked in --dry-run)
    youtube_client_id: str | None = None
    youtube_client_secret: str | None = None
    youtube_refresh_token: str | None = None

    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    ig_user_id: str | None = None
    ig_long_lived_token: str | None = None

    tiktok_mode: Literal["inbox_draft", "audited_scheduler"] = "inbox_draft"
    tiktok_client_key: str | None = None
    tiktok_client_secret: str | None = None
    tiktok_refresh_token: str | None = None
    tiktok_audited_scheduler_url: str | None = None
    tiktok_audited_scheduler_key: str | None = None

    # GCP (Optional Cloud Run mode)
    gcp_project_id: str | None = None
    gcs_bucket_name: str | None = None

    # Supabase Storage (Zero-cost, no-card temporary HTTPS staging for Instagram Reels on GitHub Actions)
    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    supabase_bucket: str = "reels-staging"

    # Optional packed JSON secret bundle (keeps GCP Secret Manager at 1 version = $0.00 Always Free)
    pipeline_secrets_json: str | None = None
    secret_bundle_name: str = "PIPELINE_SECRETS_JSON"

    # Alerting
    alert_backend: Literal["gmail_smtp", "sendgrid", "log_only"] = "gmail_smtp"
    alert_email_to: str | None = None
    gmail_smtp_user: str | None = None
    gmail_app_password: str | None = None
    sendgrid_api_key: str | None = None

    def _load_secret_bundle(self) -> dict[str, str]:
        import json

        cached = getattr(self, "_cached_bundle", None)
        if cached is not None:
            return cached

        bundle: dict[str, str] = {}
        raw = self.pipeline_secrets_json or os.getenv("PIPELINE_SECRETS_JSON")
        if not raw and self.pipeline_env == "cloud" and self.gcp_project_id:
            try:
                from google.cloud import secretmanager  # type: ignore

                client = secretmanager.SecretManagerServiceClient()
                name = (
                    f"projects/{self.gcp_project_id}/secrets/"
                    f"{self.secret_bundle_name}/versions/latest"
                )
                response = client.access_secret_version(request={"name": name})
                raw = response.payload.data.decode("utf-8").strip()
            except Exception:
                raw = None

        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    bundle = {str(k).upper(): str(v) for k, v in parsed.items() if v}
            except Exception:
                pass

        object.__setattr__(self, "_cached_bundle", bundle)
        return bundle

    def resolve_secret(self, env_attr: str, secret_name: str | None = None) -> str | None:
        """Resolve secret from direct env/field -> packed PIPELINE_SECRETS_JSON -> individual Secret Manager."""
        val = getattr(self, env_attr, None)
        if val:
            return str(val)

        target = (secret_name or env_attr).upper()
        bundle = self._load_secret_bundle()
        if target in bundle:
            return bundle[target]

        if self.pipeline_env != "cloud" or not self.gcp_project_id:
            return os.getenv(target)

        try:
            from google.cloud import secretmanager  # type: ignore

            client = secretmanager.SecretManagerServiceClient()
            name = f"projects/{self.gcp_project_id}/secrets/{target}/versions/latest"
            response = client.access_secret_version(request={"name": name})
            return response.payload.data.decode("utf-8").strip()
        except Exception:
            return os.getenv(target)


def load_settings(**overrides: object) -> PipelineSettings:
    """Instantiate PipelineSettings with optional CLI overrides."""
    return PipelineSettings(**overrides)  # type: ignore[arg-type]
