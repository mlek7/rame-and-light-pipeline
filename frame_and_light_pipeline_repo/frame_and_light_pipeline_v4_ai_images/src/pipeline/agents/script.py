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
You are a viral YouTube Shorts & Reels creative director for "{self.settings.brand_name}", a high-retention visual photography storytelling channel (think Vox meets Peter McKinnon).
Write a 24-32 second spoken English script (~65-82 words) for this topic:
Title: {topic.title}
Metaphor Angle: {topic.metaphor_angle}
Factual Anchors: {topic.factual_anchors}
Suggested Templates: {topic.suggested_templates}
{feedback_note}

STRICT RETENTION & COHERENCE RULES:
1. KILLER 0-1.5s HOOK: The very first sentence MUST stop someone mid-scroll using a contrarian truth, a visual mistake, or a high-curiosity challenge (e.g. "Stop taking portraits at noon—you're killing the light." or "Your camera is lying about what's actually in focus."). NEVER use sleepy clichés like "Every great photograph begins..." or "Photography is an art...".
2. VISUAL HOOK CARD (intro_sting): Set params.hook_kicker to a 2-3 word scroll-stopper (e.g. "STOP DOING THIS", "99% MISS THIS", "1-SECOND FIX") and params.hook_headline to a punchy 3-5 word uppercase visual hook directly matching the topic (e.g. "WHY YOUR PHOTOS LOOK FLAT").
3. CUSTOM AI PHOTO PROMPTS PER SCENE: Every single scene MUST include params.photo_query as a vivid, concrete 1-sentence photorealistic image generation prompt matching THAT exact spoken line (naming subject, lighting direction, lens effect, and mood—e.g. "outdoor portrait of a person under harsh overhead noon sun with dark unflattering shadows under eyes, flat contrast" or "same cobblestone street glowing in warm low-angle golden hour sunset sunlight with long sculpted shadows and warm rim light"). Comparison scenes ("shutter_curtain", "exposure_meter") MUST also include params.photo_query_b for the contrasting after-shot. Never request text or words inside the generated image!
4. SEAMLESS LOOP ENDING: Final sentence flows grammatically back into the opening hook.
5. STRUCTURE: Include 5-6 punchy caption_segments, each with: segment_id ("seg_1"...), en (string), el (null), role ("hook"|"body"|"loop_payoff"), emphasis_words (1-2 strong words).
6. SCENES: Start with "intro_sting", end with "loop_outro", and use 3 body templates from:
   aperture_iris, shutter_curtain, light_prism, thirds_grid, focal_depth, exposure_meter.
   Each scene has: scene_id ("sc_1"...), template, segment_ids (list of seg_ids), params (object including photo_query and optional photo_query_b).
7. YouTube title: high-curiosity, < 85 characters, zero spam.
8. Output ONLY valid JSON matching keys:
   title, hook_text, loop_connector, caption_segments, scenes, metadata (youtube_title, youtube_description, youtube_tags, instagram_caption, instagram_hashtags, tiktok_caption, tiktok_hashtags).
"""
        resp = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.72,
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
            params = sc.setdefault("params", {})
            if sc["template"] == "intro_sting":
                params.setdefault("hook_headline", str(raw.get("title", topic.title))[:32].upper())
                params.setdefault("hook_kicker", "99% MISS THIS")
            if not params.get("photo_query"):
                params["photo_query"] = f"{topic.title} photography"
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
                        {
                            "brand_name": brand,
                            "hook_kicker": "99% MISS THIS",
                            "hook_headline": "SHUTTER SPEED IS A TIME MACHINE",
                            "photo_query": "water splash frozen high speed photography",
                        },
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
                            "photo_query": "raindrops splashing water frozen sharp",
                            "photo_query_b": "long exposure silky waterfall motion blur",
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
                            "photo_query": "night traffic light trails city street long exposure",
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
                            "photo_query": "dancer jumping frozen mid air sharp",
                            "photo_query_b": "busy train station crowd motion blur",
                        },
                    ),
                ),
                SceneCue(
                    scene_id="sc_outro",
                    template="loop_outro",
                    segment_ids=["seg_6"],
                    params=validate_template_params(
                        "loop_outro",
                        {
                            "brand_name": brand,
                            "closing_cue": "WATCH THE LOOP",
                            "photo_query": "vintage film camera shutter dial closeup",
                        },
                    ),
                ),
            ]
            meta = PlatformMetadata(
                youtube_title="Your Shutter Speed Is Secretly a Time Machine",
                youtube_description=(
                    "Shutter speed decides whether a photo freezes a single heartbeat at 1/1000s "
                    "or paints motion like silk at 1/4s.\n\n"
                    f"Series: {brand} — Visual photography storytelling.\n"
                    "#photography #shutterspeed #visualstorytelling #shorts"
                ),
                youtube_tags=[
                    "photography",
                    "shutter speed",
                    "camera settings",
                    "visual storytelling",
                    "photography tips",
                ],
                instagram_caption=(
                    "Most beginners treat shutter speed like math. "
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
                    "Once you stop memorizing shutter numbers and start choosing how time feels, "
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
            # High-retention curiosity-hook fallback with coherent topic-matched photo queries
            t_list = [t for t in topic.suggested_templates if t not in {"intro_sting", "loop_outro"}]
            while len(t_list) < 3:
                t_list.append("exposure_meter")

            topic_lower = f"{topic.title} {topic.metaphor_angle}".lower()
            if any(k in topic_lower for k in ("golden", "light", "noon", "sun", "hour")):
                hook_kicker = "STOP DOING THIS"
                hook_headline = "STOP SHOOTING AT NOON"
                hook_line = "Stop taking photos at noon—you're flattening every shadow."
                body_1 = "Harsh overhead sun punches dark holes under eyes and drains color from the scene."
                body_2 = "Wait for low-angle light, and the exact same street turns into sculpted gold."
                body_3 = "Direction of light beats a three-thousand-dollar lens every single time."
                loop_line = "So before you blame your camera again, remember..."
                queries = [
                    "golden hour street sunset warm light",
                    "street shadow midday sunlight architecture",
                    "golden hour sunset beach ocean light",
                    "sunlight shadow interior window architecture",
                    "sunset silhouette horizon golden sky",
                ]
            elif any(k in topic_lower for k in ("aperture", "bokeh", "depth", "blur", "focus")):
                hook_kicker = "99% MISS THIS"
                hook_headline = "BLUR IS NOT JUST AESTHETIC"
                hook_line = "Blurred backgrounds aren't just pretty—they hijack human attention."
                body_1 = "When everything in your frame is sharp, your viewer's eye has nowhere to land."
                body_2 = "Open your aperture wide, and background clutter melts into soft painted light."
                body_3 = "Sharpness tells people where to look; blur tells them what to forget."
                loop_line = "Because the second you open that lens wide..."
                queries = [
                    "portrait shallow depth of field creamy bokeh lights",
                    "wide open camera lens aperture portrait bokeh",
                    "sharp subject blurred city lights background night",
                    "foreground subject distance depth photography",
                    "cinematic night bokeh portrait street",
                ]
            elif any(k in topic_lower for k in ("third", "composition", "center", "frame", "space", "line")):
                hook_kicker = "1-SECOND FIX"
                hook_headline = "STOP CENTERING YOUR SUBJECT"
                hook_line = "Stop putting your subject dead center—watch what happens when you shift."
                body_1 = "Dead-center framing feels static, like a passport photo with nowhere to breathe."
                body_2 = "Slide your subject onto a third-line intersection and empty space suddenly creates tension."
                body_3 = "Now your viewer's eye actually travels through the story instead of bouncing away."
                loop_line = "Next time you lift your lens, remember why you..."
                queries = [
                    "minimalist rule of thirds street photography solitary figure",
                    "leading lines architecture perspective photography",
                    "negative space dramatic ocean horizon minimalist photo",
                    "off center portrait window light composition",
                    "geometric urban shadow minimalist photography",
                ]
            else:
                short_words = [w.upper() for w in re.findall(r"[A-Za-z0-9']+", topic.title)[:5]]
                hook_kicker = "VISUAL SECRET"
                hook_headline = " ".join(short_words) or "WHY THIS FRAME WORKS"
                hook_line = f"Most people miss why this works: {topic.title.rstrip('.')}."
                body_1 = "Expensive gear won't rescue a flat frame when the visual tension is missing."
                body_2 = topic.metaphor_angle.rstrip(".") + "."
                body_3 = "Change where you stand by two feet and watch an ordinary scene turn unforgettable."
                loop_line = "Next time you raise your camera, remember..."
                base_q = " ".join(re.findall(r"[A-Za-z]+", topic.title)[:4]) or "editorial street"
                queries = [
                    f"{base_q} dramatic photography",
                    f"{base_q} light shadow photography",
                    f"{base_q} street portrait candid",
                    f"{base_q} high contrast editorial photo",
                    f"{base_q} cinematic framing photography",
                ]

            segments = [
                CaptionSegment(
                    segment_id="seg_1",
                    en=hook_line,
                    el=None,
                    role="hook",
                    emphasis_words=re.findall(r"[A-Za-z]+", hook_line)[-2:],
                ),
                CaptionSegment(
                    segment_id="seg_2",
                    en=body_1,
                    el=None,
                    role="body",
                    emphasis_words=re.findall(r"[A-Za-z]+", body_1)[-2:],
                ),
                CaptionSegment(
                    segment_id="seg_3",
                    en=body_2,
                    el=None,
                    role="body",
                    emphasis_words=re.findall(r"[A-Za-z]+", body_2)[-2:],
                ),
                CaptionSegment(
                    segment_id="seg_4",
                    en=body_3,
                    el=None,
                    role="body",
                    emphasis_words=re.findall(r"[A-Za-z]+", body_3)[-2:],
                ),
                CaptionSegment(
                    segment_id="seg_5",
                    en=loop_line,
                    el=None,
                    role="loop_payoff",
                    emphasis_words=re.findall(r"[A-Za-z]+", loop_line)[-2:],
                ),
            ]
            scenes = [
                SceneCue(
                    scene_id="sc_intro",
                    template="intro_sting",
                    segment_ids=["seg_1"],
                    params=validate_template_params(
                        "intro_sting",
                        {
                            "brand_name": brand,
                            "hook_kicker": hook_kicker,
                            "hook_headline": hook_headline,
                            "photo_query": queries[0],
                        },
                    ),
                ),
                SceneCue(
                    scene_id="sc_body_1",
                    template=t_list[0],  # type: ignore[arg-type]
                    segment_ids=["seg_2"],
                    params=validate_template_params(
                        t_list[0],
                        {"photo_query": queries[1], "photo_query_b": queries[2]},
                    ),
                ),
                SceneCue(
                    scene_id="sc_body_2",
                    template=t_list[1],  # type: ignore[arg-type]
                    segment_ids=["seg_3"],
                    params=validate_template_params(
                        t_list[1],
                        {"photo_query": queries[2], "photo_query_b": queries[3]},
                    ),
                ),
                SceneCue(
                    scene_id="sc_body_3",
                    template=t_list[2],  # type: ignore[arg-type]
                    segment_ids=["seg_4"],
                    params=validate_template_params(
                        t_list[2],
                        {"photo_query": queries[3], "photo_query_b": queries[4]},
                    ),
                ),
                SceneCue(
                    scene_id="sc_outro",
                    template="loop_outro",
                    segment_ids=["seg_5"],
                    params=validate_template_params(
                        "loop_outro",
                        {"brand_name": brand, "photo_query": queries[4]},
                    ),
                ),
            ]
            short_title = topic.title[:92].strip()
            meta = PlatformMetadata(
                youtube_title=short_title,
                youtube_description=f"{hook_line}\n{body_2}\n\n{brand} — Visual photography storytelling.\n#photography #shorts",
                youtube_tags=["photography", "photography tips", "visual storytelling", "camera composition"],
                instagram_caption=f"{hook_line} {body_2} Save this for your next walk with a camera.",
                instagram_hashtags=["photography", "photographytips", "visualstorytelling", "creativephotography"],
                tiktok_caption=f"{hook_line} — try this on your next frame.",
                tiktok_hashtags=["photographytips", "photography", "storytelling", "cameraskills"],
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
