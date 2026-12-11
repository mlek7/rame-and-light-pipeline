"""Pydantic models for long-form 16:9 YouTube photography documentaries."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from pipeline.state.models import SourceRef, utc_now


class ArchivalImage(BaseModel):
    local_path: str | None = None
    source_url: str
    title: str
    attribution: str = "Wikimedia Commons (Public Domain)"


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
    wikimedia_queries: list[str] = Field(default_factory=list)
    source_urls: list[SourceRef] = Field(default_factory=list)
    status: Literal["NEW", "PRODUCED"] = "NEW"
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
    youtube_description_intro: str
    youtube_tags: list[str]
    timeline_years: list[str]
    chapters: list[LongFormChapter]
    source_urls: list[SourceRef] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

    @property
    def full_narration(self) -> str:
        return " ".join(ch.narration.strip() for ch in self.chapters)
