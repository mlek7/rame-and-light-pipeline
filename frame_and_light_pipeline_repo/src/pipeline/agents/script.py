"""Script Agent: creates hook-first, metaphor-driven, loop-ready JSON scripts with parameterized scenes."""

from __future__ import annotations

import json
import logging
import re

from pipeline.config import PipelineSettings
from pipeline.ops.guardrails import Guardrails
from pipeline.render.templates import validate_template_params
from pipeline.state.models import (
    CaptionSegment,
    PlatformMetadata,
    SceneCue,
    ScriptDocument,
    Topic,
)

logger = logging.getLogger(__name__)


class ScriptAgent:
    def __init__(self, settings: PipelineSettings, guardrails: Guardrails) -> None:
        self.settings = settings
        self.guardrails = guardrails

    def generate(
        self,
        topic: Topic,
        *,
        qa_feedback: list[str] | None = None,
    ) -> ScriptDocument:
        self.guardrails.assert_system_enabled()

        api_key = self.settings.resolve_secret("gemini_api_key")
        if api_key:
            try:
                return self._generate_with_gemini(topic, api_key, qa_feedback)
            except Exception as exc:
                logger.warning("Gemini script generation failed (%s); using editorial fallback.", exc)

        return self._generate_editorial_script(topic)

    def _generate_with_gemini(
        self,
        topic: Topic,
        api_key: str,
        qa_feedback: list[str] | None,
    ) -> ScriptDocument:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        self.guardrails.check_and_record_spend("llm", 0.0)
        client = genai.Client(api_key=api_key)
        feedback_note = (
            f"\nFix these QA failures from the previous attempt: {qa_feedback}"
            if qa_feedback
            else ""
        )
        prompt = f"""
You are a creative director for "{self.settings.brand_name}", a minimalist dark-editorial photography storytelling channel.
Write a 24-34 second spoken English script (~68-85 words) for this topic:
Title: {topic.title}
Metaphor Angle: {topic.metaphor_angle}
Factual Anchors: {topic.factual_anchors}
Suggested Templates: {topic.suggested_templates}
{feedback_note}

Rules:
- Hook must land in the first 1.5 seconds (first 4-6 words).
- Emotional, visual, non-tutorial storytelling.
- Seamless loop ending: final sentence leads grammatically back into the opening hook.
- Include 6-7 short caption_segments, each with: segment_id ("seg_1", "seg_2"...), en (string), el (null), role ("hook"|"body"|"loop_payoff"), emphasis_words (array of 1-2 words).
- Scenes MUST begin with "intro_sting", end with "loop_outro", and use 3 body templates from:
  aperture_iris, shutter_curtain, light_prism, thirds_grid, focal_depth, exposure_meter.
  Each scene has: scene_id ("sc_1"...), template, segment_ids (list of seg_ids), params (object).
- YouTube title must be under 95 characters, no clickbait spam.
- Output ONLY valid JSON matching keys:
  title, hook_text, loop_connector, caption_segments, scenes, metadata (with youtube_title, youtube_description, youtube_tags, instagram_caption, instagram_hashtags, tiktok_caption, tiktok_hashtags).
"""
        resp = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.65,
            ),
        )
        raw = json.loads(resp.text or "{}")
        segments: list[CaptionSegment] = []
        for idx, s in enumerate(raw.get("caption_segments", [])):
            if isinstance(s, dict):
                s.setdefault("segment_id", f"seg_{idx + 1}")
                s.setdefault("el", None)
                s.setdefault("role", "hook" if idx == 0 else "loop_payoff" if idx == len(raw["caption_segments"]) - 1 else "body")
                s.setdefault("emphasis_words", [])
                segments.append(CaptionSegment.model_validate(s))

        valid_templates = {
            "intro_sting", "aperture_iris", "shutter_curtain", "light_prism",
            "thirds_grid", "focal_depth", "exposure_meter", "loop_outro",
        }
        scenes: list[SceneCue] = []
        for idx, sc in enumerate(raw.get("scenes", [])):
            if not isinstance(sc, dict):
                continue
            sc.setdefault("scene_id", f"sc_{idx + 1}")
            if sc.get("template") not in valid_templates:
                sc["template"] = "exposure_meter"
            cue = SceneCue.model_validate(sc)
            cue.params = validate_template_params(cue.template, cue.params)
            scenes.append(cue)

        meta_raw = raw.get("metadata", {})
        meta_raw["youtube_title"] = str(meta_raw.get("youtube_title", topic.title))[:95].strip()
        meta_raw["contains_synthetic_media"] = self.settings.ai_disclosure_enabled
        meta = PlatformMetadata.model_validate(meta_raw)
        full_text = " ".join(s.en.strip() for s in segments)

        return ScriptDocument(
            topic_id=topic.topic_id,
            title=str(raw.get("title", topic.title)),
            hook_text=str(raw.get("hook_text", segments[0].en)),
            loop_connector=str(raw.get("loop_connector", segments[-1].en)),
            full_narration_en=full_text,
            caption_segments=segments,
            scenes=scenes,
            metadata=meta,
            source_urls=topic.source_urls,
            hook_style=topic.hook_style,
        )

    def _generate_editorial_script(self, topic: Topic) -> ScriptDocument:
        """High-craft deterministic editorial script generator for zero-cost dry-run & offline runs."""
        slug = topic.slug
        brand = self.settings.brand_name
        ai_flag = self.settings.ai_disclosure_enabled

        if "shutter" in slug:
            segments = [
                CaptionSegment(
                    segment_id="seg_1",
                    en="Your shutter speed is secretly a time machine.",
                    el=None,
                    role="hook",
                    emphasis_words=["time", "machine."],
                ),
                CaptionSegment(
                    segment_id="seg_2",
                    en="At one thousandth of a second, your camera slices reality so thin that falling rain turns to glass.",
                    el=None,
                    role="body",
                    emphasis_words=["slices", "glass."],
                ),
                CaptionSegment(
                    segment_id="seg_3",
                    en="Slow that curtain down to a quarter second, and motion stops hiding.",
                    el=None,
                    role="body",
                    emphasis_words=["curtain", "motion"],
                ),
                CaptionSegment(
                    segment_id="seg_4",
                    en="Headlights turn into amber ribbons. Crowds dissolve into ghosts.",
                    el=None,
                    role="body",
                    emphasis_words=["amber", "ghosts."],
                ),
                CaptionSegment(
                    segment_id="seg_5",
                    en="Every frame asks one quiet question: do you want to freeze the heartbeat, or feel the rush?",
                    el=None,
                    role="body",
                    emphasis_words=["freeze", "rush?"],
                ),
                CaptionSegment(
                    segment_id="seg_6",
                    en="Because the moment you touch that dial, you realize...",
                    el=None,
                    role="loop_payoff",
                    emphasis_words=["touch", "dial,"],
                ),
            ]
            scenes = [
                SceneCue(
                    scene_id="sc_intro",
                    template="intro_sting",
                    segment_ids=["seg_1"],
                    params=validate_template_params(
                        "intro_sting",
                        {"brand_name": brand, "hook_kicker": "TIME & MOTION"},
                    ),
                ),
                SceneCue(
                    scene_id="sc_shutter",
                    template="shutter_curtain",
                    segment_ids=["seg_2", "seg_3"],
                    params=validate_template_params(
                        "shutter_curtain",
                        {
                            "fast_label": "1/1000s",
                            "slow_label": "1/4s",
                            "mode": "compare",
                            "motion_blur_trail": 0.9,
                            "label": "SHUTTER SPEED",
                            "sublabel": "FREEZE OR FLOW",
                        },
                    ),
                ),
                SceneCue(
                    scene_id="sc_prism",
                    template="light_prism",
                    segment_ids=["seg_4"],
                    params=validate_template_params(
                        "light_prism",
                        {
                            "incident_angle_deg": 24,
                            "kelvin_start": 3200,
                            "kelvin_end": 5400,
                            "label": "MOTION TRAILS",
                            "sublabel": "LIGHT PAINTED IN TIME",
                        },
                    ),
                ),
                SceneCue(
                    scene_id="sc_meter",
                    template="exposure_meter",
                    segment_ids=["seg_5"],
                    params=validate_template_params(
                        "exposure_meter",
                        {
                            "ev_start": -1.3,
                            "ev_end": 0.0,
                            "aperture_weight": 0.55,
                            "shutter_weight": 0.92,
                            "iso_weight": 0.35,
                            "label": "EXPOSURE CHOICE",
                            "sublabel": "FEELING OVER PERFECTION",
                        },
                    ),
                ),
                SceneCue(
                    scene_id="sc_outro",
                    template="loop_outro",
                    segment_ids=["seg_6"],
                    params=validate_template_params(
                        "loop_outro",
                        {"brand_name": brand, "closing_cue": "WATCH THE LOOP"},
                    ),
                ),
            ]
            meta = PlatformMetadata(
                youtube_title="Shutter Speed Isn't a Setting — It's a Time Machine",
                youtube_description=(
                    "Shutter speed decides whether a photo freezes a single heartbeat at 1/1000s "
                    "or paints motion like silk at 1/4s.\n\n"
                    f"Series: {brand} — Photography explained through story and emotion.\n"
                    "#photography #shutterspeed #visualstorytelling #shorts"
                ),
                youtube_tags=[
                    "photography",
                    "shutter speed",
                    "camera settings",
                    "visual storytelling",
                    "photography mindset",
                ],
                instagram_caption=(
                    "Most beginners treat shutter speed like a math problem. "
                    "In reality, it is a time dial: 1/1000s turns rain to glass; 1/4s lets motion breathe. "
                    "Which mood do you shoot for?"
                ),
                instagram_hashtags=[
                    "photography",
                    "shutterspeed",
                    "creativephotography",
                    "visualstorytelling",
                    "streetphotography",
                ],
                tiktok_caption=(
                    "Once you stop memorizing shutter speed numbers and start choosing how time feels, "
                    "every photo changes."
                ),
                tiktok_hashtags=[
                    "photographytips",
                    "shutterspeed",
                    "camerasettings",
                    "storytelling",
                    "learnphotography",
                ],
                contains_synthetic_media=ai_flag,
            )
        else:
            # Generic metaphor script builder for any researched topic (aperture, thirds, light, etc.)
            t_list = [t for t in topic.suggested_templates if t not in {"intro_sting", "loop_outro"}]
            while len(t_list) < 3:
                t_list.append("exposure_meter")

            segments = [
                CaptionSegment(
                    segment_id="seg_1",
                    en=f"{topic.title.rstrip('.')}.",
                    el=None,
                    role="hook",
                    emphasis_words=re.findall(r"[A-Za-z]+", topic.title)[-2:],
                ),
                CaptionSegment(
                    segment_id="seg_2",
                    en="Every great photograph begins long before your finger ever touches the shutter button.",
                    el=None,
                    role="body",
                    emphasis_words=["great", "shutter"],
                ),
                CaptionSegment(
                    segment_id="seg_3",
                    en=topic.metaphor_angle,
                    el=None,
                    role="body",
                    emphasis_words=["light", "space", "sharp", "bokeh"],
                ),
                CaptionSegment(
                    segment_id="seg_4",
                    en="Stop chasing clinical perfection and start listening to what the frame wants to feel.",
                    el=None,
                    role="body",
                    emphasis_words=["perfection", "feel."],
                ),
                CaptionSegment(
                    segment_id="seg_5",
                    en="Next time you lift your camera, remember why...",
                    el=None,
                    role="loop_payoff",
                    emphasis_words=["lift", "remember"],
                ),
            ]
            scenes = [
                SceneCue(
                    scene_id="sc_intro",
                    template="intro_sting",
                    segment_ids=["seg_1"],
                    params=validate_template_params("intro_sting", {"brand_name": brand}),
                ),
                SceneCue(
                    scene_id="sc_body_1",
                    template=t_list[0],  # type: ignore[arg-type]
                    segment_ids=["seg_2"],
                    params=validate_template_params(t_list[0], {}),
                ),
                SceneCue(
                    scene_id="sc_body_2",
                    template=t_list[1],  # type: ignore[arg-type]
                    segment_ids=["seg_3"],
                    params=validate_template_params(t_list[1], {}),
                ),
                SceneCue(
                    scene_id="sc_body_3",
                    template=t_list[2],  # type: ignore[arg-type]
                    segment_ids=["seg_4"],
                    params=validate_template_params(t_list[2], {}),
                ),
                SceneCue(
                    scene_id="sc_outro",
                    template="loop_outro",
                    segment_ids=["seg_5"],
                    params=validate_template_params("loop_outro", {"brand_name": brand}),
                ),
            ]
            short_title = topic.title[:92].strip()
            meta = PlatformMetadata(
                youtube_title=short_title,
                youtube_description=f"{topic.metaphor_angle}\n\n{brand} — Visual photography explainers.\n#photography #shorts",
                youtube_tags=["photography", "visual storytelling", "creative photography"],
                instagram_caption=f"{topic.metaphor_angle} Save this for your next walk with a camera.",
                instagram_hashtags=["photography", "visualstorytelling", "creativephotography"],
                tiktok_caption=f"{topic.title} — photography feels different when you see it this way.",
                tiktok_hashtags=["photographytips", "photography", "storytelling"],
                contains_synthetic_media=ai_flag,
            )

        full_text = " ".join(seg.en.strip() for seg in segments)
        return ScriptDocument(
            topic_id=topic.topic_id,
            title=topic.title,
            hook_text=segments[0].en,
            loop_connector=segments[-1].en,
            full_narration_en=full_text,
            caption_segments=segments,
            scenes=scenes,
            metadata=meta,
            source_urls=topic.source_urls,
            hook_style=topic.hook_style,
        )
