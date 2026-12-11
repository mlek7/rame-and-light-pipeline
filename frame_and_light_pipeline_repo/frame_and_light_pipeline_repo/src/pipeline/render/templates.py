"""Typed parameter schemas and validation for the 8 reusable motion templates."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class IntroStingParams(BaseModel):
    brand_name: str = "FRAME & LIGHT"
    hook_kicker: str = "99% MISS THIS"
    hook_headline: str = "WHY YOUR PHOTOS LOOK FLAT"
    accent_color: str = "#D95D39"
    blade_count: int = Field(default=8, ge=6, le=12)
    photo_a: str | None = None
    photo_query: str | None = None


class ApertureIrisParams(BaseModel):
    start_fstop: float = Field(default=1.4, ge=1.0, le=22.0)
    end_fstop: float = Field(default=16.0, ge=1.0, le=22.0)
    blade_count: int = Field(default=9, ge=6, le=12)
    highlight_rays: bool = True
    speed: float = Field(default=1.0, ge=0.4, le=2.5)
    label: str = "APERTURE"
    sublabel: str = "THE EYE OF THE LENS"
    photo_a: str | None = None
    photo_query: str | None = None


class ShutterCurtainParams(BaseModel):
    fast_label: str = "1/1000s"
    slow_label: str = "1/4s"
    mode: str = Field(default="compare")  # freeze | trail | compare
    motion_blur_trail: float = Field(default=0.85, ge=0.0, le=1.0)
    speed: float = Field(default=1.0, ge=0.4, le=2.5)
    label: str = "SHUTTER SPEED"
    sublabel: str = "TIME IN A SLICE"
    photo_a: str | None = None
    photo_b: str | None = None
    photo_query: str | None = None
    photo_query_b: str | None = None


class LightPrismParams(BaseModel):
    incident_angle_deg: float = Field(default=28.0, ge=5.0, le=65.0)
    color_mood: str = Field(default="warm")  # warm | cool | contrast
    rays_count: int = Field(default=5, ge=3, le=9)
    kelvin_start: int = 3200
    kelvin_end: int = 6500
    label: str = "QUALITY OF LIGHT"
    sublabel: str = "EMOTION BEFORE EXPOSURE"
    photo_a: str | None = None
    photo_query: str | None = None


class ThirdsGridParams(BaseModel):
    active_nodes: list[int] = Field(default_factory=lambda: [1, 4])
    show_golden_spiral: bool = False
    tension_pulse: float = Field(default=1.0, ge=0.2, le=2.0)
    label: str = "RULE OF THIRDS"
    sublabel: str = "TENSION & GRAVITY"
    photo_a: str | None = None
    photo_query: str | None = None


class FocalDepthParams(BaseModel):
    focus_start: float = Field(default=0.15, ge=0.0, le=1.0)
    focus_end: float = Field(default=0.85, ge=0.0, le=1.0)
    max_blur_px: float = Field(default=14.0, ge=2.0, le=24.0)
    plane_labels: list[str] = Field(default_factory=lambda: ["FOREGROUND", "SUBJECT", "DISTANCE"])
    label: str = "DEPTH OF FIELD"
    sublabel: str = "WHAT YOU CHOOSE TO FORGET"
    photo_a: str | None = None
    photo_query: str | None = None


class ExposureMeterParams(BaseModel):
    ev_start: float = Field(default=-1.7, ge=-3.0, le=3.0)
    ev_end: float = Field(default=0.0, ge=-3.0, le=3.0)
    aperture_weight: float = Field(default=0.75, ge=0.1, le=1.0)
    shutter_weight: float = Field(default=0.65, ge=0.1, le=1.0)
    iso_weight: float = Field(default=0.35, ge=0.1, le=1.0)
    label: str = "EXPOSURE BALANCE"
    sublabel: str = "THREE VOICES, ONE FRAME"
    photo_a: str | None = None
    photo_b: str | None = None
    photo_query: str | None = None
    photo_query_b: str | None = None


class StoryFrameParams(BaseModel):
    badge: str = "VISUAL STORY"
    headline: str = "SEE THE LIGHT DIFFERENTLY"
    subnote: str = ""
    accent_color: str = "#D95D39"
    label: str = "VISUAL STORY"
    sublabel: str = ""
    photo_a: str | None = None
    photo_query: str | None = None


class BeforeAfterParams(BaseModel):
    left_label: str = "BEFORE // FLAT"
    right_label: str = "AFTER // SCULPTED"
    label: str = "VISUAL CONTRAST"
    sublabel: str = "SEE THE DIFFERENCE"
    accent_color: str = "#D95D39"
    photo_a: str | None = None
    photo_b: str | None = None
    photo_query: str | None = None
    photo_query_b: str | None = None


class StatPunchParams(BaseModel):
    badge: str = "THE DIFFERENCE"
    big_stat: str = "3 SECONDS"
    caption_note: str = "DIRECTION BEATS EXPENSIVE GEAR"
    label: str = "KEY TAKEAWAY"
    sublabel: str = ""
    accent_color: str = "#D95D39"
    photo_a: str | None = None
    photo_query: str | None = None


class LoopOutroParams(BaseModel):
    brand_name: str = "FRAME & LIGHT"
    closing_cue: str = "LOOK AGAIN"
    accent_color: str = "#D95D39"
    photo_a: str | None = None
    photo_query: str | None = None


TEMPLATE_SCHEMAS: dict[str, type[BaseModel]] = {
    "intro_sting": IntroStingParams,
    "aperture_iris": ApertureIrisParams,
    "shutter_curtain": ShutterCurtainParams,
    "light_prism": LightPrismParams,
    "thirds_grid": ThirdsGridParams,
    "focal_depth": FocalDepthParams,
    "exposure_meter": ExposureMeterParams,
    "story_frame": StoryFrameParams,
    "before_after": BeforeAfterParams,
    "stat_punch": StatPunchParams,
    "loop_outro": LoopOutroParams,
}


def validate_template_params(template: str, params: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize template parameters with safe defaults."""
    schema = TEMPLATE_SCHEMAS.get(template)
    if schema is None:
        raise ValueError(f"Unknown motion template: {template!r}")
    return schema.model_validate(params).model_dump()
