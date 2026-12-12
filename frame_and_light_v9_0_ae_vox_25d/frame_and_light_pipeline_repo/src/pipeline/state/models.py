"""Typed Pydantic schemas for the entire autonomous pipeline state machine."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


PipelineType = Literal["LONG_FORM", "SHORT_FORM"]


class VideoState(str, Enum):
    QUEUED = "QUEUED"
    SCRIPTING = "SCRIPTING"
    PRODUCING = "PRODUCING"
    QA_PENDING = "QA_PENDING"
    QA_FAILED = "QA_FAILED"
    READY_TO_PUBLISH = "READY_TO_PUBLISH"
    PUBLISHING = "PUBLISHING"
    PARTIAL_PUBLISHED = "PARTIAL_PUBLISHED"
    PUBLISHED = "PUBLISHED"
    SKIPPED_ALERTED = "SKIPPED_ALERTED"
    FAILED_ALERTED = "FAILED_ALERTED"
    TOPIC_SELECTED = "TOPIC_SELECTED"
    RESEARCHED = "RESEARCHED"
    SCRIPTED = "SCRIPTED"
    ASSETS_READY = "ASSETS_READY"
    AUDIO_READY = "AUDIO_READY"
    RENDERED = "RENDERED"
    QA_RUNNING = "QA_RUNNING"
    QA_PASSED = "QA_PASSED"
    FAILED = "FAILED"
    DEFERRED = "DEFERRED"


class PlatformStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    PUBLISHED = "PUBLISHED"
    DRAFT_UPLOADED = "DRAFT_UPLOADED"
    DRY_RUN_PLANNED = "DRY_RUN_PLANNED"
    FAILED = "FAILED"


class SystemConfig(BaseModel):
    enabled: bool = True
    daily_spend_cap_usd: float = 0.0
    max_daily_publishes_per_platform: int = 2
    ai_disclosure_enabled: bool = True
    active_tts_provider: Literal["auto", "elevenlabs", "edge_tts"] = "auto"
    tiktok_mode: Literal["inbox_draft", "audited_scheduler"] = "inbox_draft"
    longform_enabled: bool = True
    shortform_enabled: bool = True
    max_weekly_longform_publishes: int = 4
    schema_version: int = 2
    updated_at: datetime = Field(default_factory=utc_now)


class RankingWeights(BaseModel):
    originality_w: float = 0.40
    search_demand_w: float = 0.25
    visual_metaphor_w: float = 0.35
    template_scores: dict[str, float] = Field(
        default_factory=lambda: {
            "story_frame": 1.2,
            "before_after": 1.2,
            "stat_punch": 1.15,
            "aperture_iris": 1.0,
            "shutter_curtain": 1.0,
            "light_prism": 1.0,
            "thirds_grid": 1.0,
            "focal_depth": 1.0,
            "exposure_meter": 1.0,
        }
    )
    hook_style_scores: dict[str, float] = Field(
        default_factory=lambda: {
            "metaphor_reframe": 1.0,
            "myth_bust": 1.0,
            "time_paradox": 1.0,
            "emotion_question": 1.0,
        }
    )
    updated_at: datetime = Field(default_factory=utc_now)


class SourceRef(BaseModel):
    url: str
    title: str
    fetched_at: datetime = Field(default_factory=utc_now)


class Topic(BaseModel):
    topic_id: str
    slug: str
    title: str
    metaphor_angle: str
    category: str
    hook_style: str = "metaphor_reframe"
    suggested_templates: list[str]
    originality_score: float = Field(ge=0.0, le=10.0)
    search_demand_score: float = Field(ge=0.0, le=10.0)
    visual_metaphor_score: float = Field(ge=0.0, le=10.0)
    composite_score: float = 0.0
    embedding_tokens: list[str] = Field(default_factory=list)
    source_urls: list[SourceRef]
    factual_anchors: list[str] = Field(default_factory=list)
    pipeline_type: PipelineType = "SHORT_FORM"
    status: Literal["NEW", "RESERVED", "PRODUCED", "REJECTED"] = "NEW"
    created_at: datetime = Field(default_factory=utc_now)


class WordTiming(BaseModel):
    word: str
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)


class CaptionSegment(BaseModel):
    """i18n-ready caption structure (English populated, Greek slot reserved)."""

    segment_id: str
    en: str
    el: str | None = None
    role: Literal["hook", "body", "loop_payoff"] = "body"
    emphasis_words: list[str] = Field(default_factory=list)


class SceneCue(BaseModel):
    scene_id: str
    template: Literal[
        "intro_sting",
        "story_frame",
        "before_after",
        "stat_punch",
        "aperture_iris",
        "shutter_curtain",
        "light_prism",
        "thirds_grid",
        "focal_depth",
        "exposure_meter",
        "loop_outro",
    ]
    segment_ids: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    transition: Literal["fade", "iris_wipe", "curtain_cut", "drift_dissolve"] = "drift_dissolve"


class PlatformMetadata(BaseModel):
    youtube_title: str = Field(max_length=99)
    youtube_description: str
    youtube_tags: list[str]
    instagram_caption: str
    instagram_hashtags: list[str]
    tiktok_caption: str
    tiktok_hashtags: list[str]
    contains_synthetic_media: bool = True


class ScriptDocument(BaseModel):
    topic_id: str
    title: str
    hook_text: str
    loop_connector: str
    full_narration_en: str
    caption_segments: list[CaptionSegment]
    scenes: list[SceneCue]
    metadata: PlatformMetadata
    source_urls: list[SourceRef]
    hook_style: str = "metaphor_reframe"
    language: str = "en"
    created_at: datetime = Field(default_factory=utc_now)


class QACheckResult(BaseModel):
    name: str
    passed: bool
    details: str
    metrics: dict[str, Any] = Field(default_factory=dict)


class QAReport(BaseModel):
    video_id: str
    attempt: int
    passed: bool
    checks: list[QACheckResult]
    failure_reasons: list[str] = Field(default_factory=list)
    checked_at: datetime = Field(default_factory=utc_now)


class PlatformPublishState(BaseModel):
    status: PlatformStatus = PlatformStatus.PENDING
    external_id: str | None = None
    published_at: datetime | None = None
    last_error: str | None = None
    retries: int = 0
    ai_disclosure_applied: bool = False
    mode: str | None = None



class EvidenceRecord(BaseModel):
    """Structured verifiable factual claim linked to a credible source."""

    claim_id: str
    video_id: str
    pipeline_type: PipelineType
    claim_text: str
    source_url: str
    source_title: str
    category: Literal["date", "person", "attribution", "event", "technical", "statistic", "quotation", "general"] = "general"
    verified: bool = True
    verified_at: datetime = Field(default_factory=utc_now)


class AssetRecord(BaseModel):
    """Governance record for every visual/audio asset with provenance & cross-pipeline isolation."""

    asset_id: str
    pipeline_type: PipelineType
    video_id: str
    scene_id: str
    file_path: str
    source_url: str = ""
    creator: str = "Unknown"
    source: str = "local"
    license: str = "Public Domain / Editorial"
    attribution: str = ""
    ai_generated: bool = False
    sha256: str = ""
    width: int = 0
    height: int = 0
    validation_status: Literal["VALID", "INVALID", "DUPLICATE_BLOCKED", "CROSS_PIPELINE_BLOCKED"] = "VALID"
    downloaded_at: datetime = Field(default_factory=utc_now)


class MonetizationRiskReport(BaseModel):
    """Automated YouTube Partner Program & policy-readiness risk audit (never guarantees monetization)."""

    video_id: str
    pipeline_type: PipelineType
    risk_level: Literal["LOW", "MEDIUM", "HIGH"] = "LOW"
    passed: bool = True
    ai_disclosure_applied: bool = True
    originality_similarity_max: float = 0.0
    asset_provenance_verified: bool = True
    checks: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    audited_at: datetime = Field(default_factory=utc_now)


class VideoJob(BaseModel):
    video_id: str
    topic_id: str
    pipeline_type: PipelineType = "SHORT_FORM"
    config_version: str = "v8.0"
    state: VideoState = VideoState.QUEUED
    attempt: int = 1
    script: ScriptDocument | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)
    qa_history: list[QAReport] = Field(default_factory=list)
    platforms: dict[str, PlatformPublishState] = Field(
        default_factory=lambda: {
            "youtube": PlatformPublishState(),
            "instagram": PlatformPublishState(),
            "tiktok": PlatformPublishState(),
        }
    )
    error_details: str | None = None
    execution_sec: float | None = None
    scheduled_publish_at: str | None = None
    remote_verified: bool = False
    monetization_report: MonetizationRiskReport | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class PlatformMetricSnapshot(BaseModel):
    views: int = 0
    avg_view_duration_sec: float | None = None
    retention_pct: float | None = None
    retention_is_estimate: bool = False
    shares: int = 0
    likes: int = 0
    comments: int = 0
    follower_conversions: int = 0
    impressions: int | None = None
    ctr_pct: float | None = None
    retention_30s_pct: float | None = None
    avg_pct_viewed: float | None = None
    viewed_vs_swiped_pct: float | None = None
    returning_viewers: int | None = None
    subscribers_gained: int | None = None


class DailyAnalytics(BaseModel):
    date: str  # YYYY-MM-DD
    video_id: str
    pipeline_type: PipelineType = "SHORT_FORM"
    templates_used: list[str] = Field(default_factory=list)
    hook_style: str = "metaphor_reframe"
    youtube: PlatformMetricSnapshot = Field(default_factory=PlatformMetricSnapshot)
    instagram: PlatformMetricSnapshot = Field(default_factory=PlatformMetricSnapshot)
    tiktok: PlatformMetricSnapshot = Field(default_factory=PlatformMetricSnapshot)
    synced_at: datetime = Field(default_factory=utc_now)


class SpendLedger(BaseModel):
    date: str  # YYYY-MM-DD
    llm_usd: float = 0.0
    tts_usd: float = 0.0
    search_usd: float = 0.0
    gcp_est_usd: float = 0.0
    calls_count: int = 0

    @property
    def total_usd(self) -> float:
        return round(self.llm_usd + self.tts_usd + self.search_usd + self.gcp_est_usd, 6)


class WeeklyReport(BaseModel):
    week: str  # YYYY-Www
    markdown_body: str
    top_hooks: list[str]
    top_templates: list[str]
    weight_deltas: dict[str, float] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class AlertRecord(BaseModel):
    alert_id: str
    severity: Literal["INFO", "WARNING", "CRITICAL"]
    category: Literal["QA_EXHAUSTED", "QUOTA", "TOKEN_EXPIRY", "SPEND_CAP", "PUBLISH_FAILURE"]
    message: str
    video_id: str | None = None
    sent_at: datetime = Field(default_factory=utc_now)


class DailyOperationsReport(BaseModel):
    """Automated daily dual-engine operational & performance summary."""

    date: str
    short_form_topics_selected: int = 0
    short_form_completed: int = 0
    short_form_published: int = 0
    short_form_failed: int = 0
    long_form_topics_selected: int = 0
    long_form_completed: int = 0
    long_form_published: int = 0
    long_form_failed: int = 0
    qa_pass_count: int = 0
    qa_fail_count: int = 0
    api_errors: list[str] = Field(default_factory=list)
    daily_spend_usd: float = 0.0
    performance_highlights: list[str] = Field(default_factory=list)
    markdown_body: str = ""
    created_at: datetime = Field(default_factory=utc_now)
