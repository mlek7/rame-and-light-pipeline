"""Pydantic models for long-form 16:9 YouTube photography documentaries (Engine A — V8)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from pipeline.state.models import PipelineType, SourceRef, utc_now


class ArchivalImage(BaseModel):
    local_path: str | None = None
    source_url: str
    title: str
    attribution: str = "Wikimedia Commons (Public Domain)"
    ai_generated: bool = False
    creator: str = "Unknown"
    license_name: str = "Public Domain / CC"


BeatStyle = Literal[
    "cold_open_hook",
    "full_bleed_cinematic",
    "detail_zoom",
    "archival_split",
    "timeline_focus",
    "stat_interrupt",
    "quote_spotlight",
    "outro_card",
]


class ThumbnailConcept(BaseModel):
    variant_id: str = "v1"
    variant_style: Literal["full_bleed_hero", "dramatic_split", "editorial_focus"] = "full_bleed_hero"
    headline: str
    kicker: str
    beat_index: int = 0


class VisualBeat(BaseModel):
    beat_style: BeatStyle = "archival_split"
    headline: str = ""
    callout_label: str = ""
    stat_value: str = ""
    photo_query: str = ""
    prefer_source: Literal["wikimedia", "openverse"] = "wikimedia"
    image: ArchivalImage | None = None
    start_sec: float = 0.0
    end_sec: float = 0.0


class LongFormTopic(BaseModel):
    topic_id: str
    slug: str
    title: str
    era: str
    subject_type: Literal["photographer", "history", "concept"]
    summary: str
    pipeline_type: PipelineType = "LONG_FORM"
    originality_score: float = Field(default=8.5, ge=0.0, le=10.0)
    source_reliability_score: float = Field(default=8.5, ge=0.0, le=10.0)
    visual_potential_score: float = Field(default=8.5, ge=0.0, le=10.0)
    composite_score: float = 8.5
    wikimedia_queries: list[str] = Field(default_factory=list)
    source_urls: list[SourceRef] = Field(default_factory=list)
    status: Literal["NEW", "RESERVED", "PRODUCED", "DEFERRED"] = "NEW"
    created_at: datetime = Field(default_factory=utc_now)


class LongFormChapter(BaseModel):
    chapter_num: int
    heading: str
    year_badge: str
    narration: str
    pull_quote: str
    callout_label: str
    layout: BeatStyle = "archival_split"
    wikimedia_query: str = ""
    image: ArchivalImage | None = None
    beats: list[VisualBeat] = Field(default_factory=list)
    start_sec: float = 0.0
    end_sec: float = 0.0


class LongFormScript(BaseModel):
    topic_id: str
    youtube_title: str = Field(max_length=99)
    thumbnail_headline: str
    thumbnail_kicker: str
    thumbnail_variants: list[ThumbnailConcept] = Field(default_factory=list)
    youtube_description_intro: str
    youtube_tags: list[str]
    timeline_years: list[str]
    chapters: list[LongFormChapter]
    evidence_claims: list[str] = Field(default_factory=list)
    source_urls: list[SourceRef] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

    @property
    def full_narration(self) -> str:
        return " ".join(ch.narration.strip() for ch in self.chapters)
