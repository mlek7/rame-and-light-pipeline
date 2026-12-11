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

STRICT RETENTION & VISUAL-COHERENCE RULES:
1. KILLER 0-1.5s HOOK: The very first sentence MUST stop someone mid-scroll using a contrarian truth, a visual mistake, or a high-curiosity challenge (e.g. "Stop taking portraits at noon—you're killing the light." or "Your camera is lying about what's actually in focus."). NEVER use sleepy clichés like "Every great photograph begins..." or "Photography is an art...".
2. VISUAL HOOK CARD (intro_sting): Set params.hook_kicker to a 2-3 word scroll-stopper (e.g. "STOP DOING THIS", "VISUAL TRUTH", "1-SECOND FIX") and params.hook_headline to a punchy 3-5 word uppercase visual hook directly matching the topic (e.g. "WHY YOUR PHOTOS LOOK FLAT").
3. STORY-FIRST TEMPLATES (NO GENERIC REPETITIVE DIAGRAMS!):
   - Start with "intro_sting" (max 1.2s visual hook), end with "loop_outro", and pick 4 fast body scenes (1.8-3.5s each) for constant visual momentum.
   - DEFAULT to our 3 story-driven templates so EVERY Short looks completely distinct and tailored to its script:
     * "story_frame": Single uncropped 3:2 editorial photograph with custom params: badge (2-3 words), headline (3-6 words matching the spoken point), subnote (short takeaway), photo_query.
     * "before_after": Dramatic two-photo visual comparison card with custom params: label (2-4 words), left_label (e.g. "BEFORE // HARSH NOON"), right_label (e.g. "AFTER // GOLDEN HOUR"), photo_query (the before/mistake shot), photo_query_b (the after/fixed shot).
     * "stat_punch": Uncropped 3:2 photo paired with a bold punchline stat/principle card with custom params: badge (2-3 words), big_stat (1-3 punchy words like "1/1000 SEC", "NO COLOR", "SHIFT 2 FEET", "LOW SUN"), caption_note (4-7 words), photo_query.
   - ONLY use technical optical diagrams ("aperture_iris", "shutter_curtain", "thirds_grid", "focal_depth", "light_prism", "exposure_meter") if the spoken line is LITERALLY teaching that exact camera mechanism (e.g. use "thirds_grid" ONLY for rule of thirds, "shutter_curtain" ONLY for shutter speed, "aperture_iris" ONLY for f-stops). NEVER slap an exposure meter or iris diagram onto an unrelated storytelling script!
4. BESPOKE PHOTO PROMPTS PER SCENE (EVERY SCENE MUST BE DIFFERENT!):
   - Every single scene MUST include params.photo_query as a concrete, specific photorealistic description matching THAT exact spoken line (name the exact subject, setting, lighting, and visual contrast—e.g. "high contrast black and white street portrait of an old musician in Paris rain with wet cobblestones" or "solitary silhouette walking across golden beach sunset long shadows").
   - Every scene in the same video MUST describe a DIFFERENT subject/shot—never repeat the same scene description twice!
   - Comparison scenes ("before_after", "shutter_curtain", "exposure_meter") MUST also include params.photo_query_b showing the contrasting after-shot.
   - Never ask for text, labels, or watermarks inside the generated photograph!
5. SEAMLESS LOOP ENDING: Final sentence flows grammatically back into the opening hook.
6. STRUCTURE: Include 5-6 punchy caption_segments, each with: segment_id ("seg_1"...), en (string), el (null), role ("hook"|"body"|"loop_payoff"), emphasis_words (1-2 strong words).
7. SCENES: Each scene has: scene_id ("sc_1"...), template, segment_ids (list of seg_ids), params (including photo_query, optional photo_query_b, and template-specific text fields).
8. YouTube title: high-curiosity, < 85 characters, zero spam.
9. Output ONLY valid JSON matching keys:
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
            "intro_sting", "story_frame", "before_after", "stat_punch",
            "aperture_iris", "shutter_curtain", "light_prism",
            "thirds_grid", "focal_depth", "exposure_meter", "loop_outro",
        }
        scenes: list[SceneCue] = []
        for idx, sc in enumerate(raw.get("scenes", [])):
            if not isinstance(sc, dict):
                continue
            sc.setdefault("scene_id", f"sc_{idx + 1}")
            if sc.get("template") not in valid_templates:
                sc["template"] = "story_frame"
            params = sc.setdefault("params", {})
            if sc["template"] == "intro_sting":
                params.setdefault("hook_headline", str(raw.get("title", topic.title))[:32].upper())
                params.setdefault("hook_kicker", "VISUAL TRUTH")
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
                            "hook_kicker": "VISUAL TRUTH",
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
                    scene_id="sc_story",
                    template="story_frame",
                    segment_ids=["seg_4"],
                    params=validate_template_params(
                        "story_frame",
                        {
                            "badge": "SLOW SHUTTER",
                            "headline": "LIGHT PAINTED IN TIME",
                            "subnote": "HEADLIGHTS TURN INTO AMBER RIBBONS",
                            "photo_query": "night traffic light trails city street long exposure",
                        },
                    ),
                ),
                SceneCue(
                    scene_id="sc_stat",
                    template="stat_punch",
                    segment_ids=["seg_5"],
                    params=validate_template_params(
                        "stat_punch",
                        {
                            "badge": "THE CHOICE",
                            "big_stat": "FREEZE OR FLOW",
                            "caption_note": "CHOOSE HOW TIME FEELS IN THE FRAME",
                            "photo_query": "dancer jumping frozen mid air sharp",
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
            # Story-first, visually distinct editorial fallbacks tailored to each photography pillar
            topic_lower = f"{topic.title} {topic.metaphor_angle}".lower()
            if any(k in topic_lower for k in ("black", "white", "monochrome", "bw", "b&w", "colorless")):
                hook_kicker = "VISUAL PSYCHOLOGY"
                hook_headline = "WHY BLACK & WHITE FEELS REAL"
                hook_line = "Strip color from a photo, and suddenly you cannot hide a weak story."
                body_1 = "Color seduces the eye first—bright jackets and neon signs distract from real emotion."
                body_2 = "Turn the scene monochrome, and only light, shadow, and human expression survive."
                body_3 = "That is why a sixty-year-old black and white street frame still hits harder than modern HDR."
                loop_line = "So next time a frame feels noisy, remember..."
                body_scenes = [
                    (
                        "story_frame",
                        {
                            "badge": "COLOR DISTRACTION",
                            "headline": "NOISE HIDES THE EMOTION",
                            "subnote": "BRIGHT COLORS COMPETE FOR YOUR EYE",
                            "photo_query": "crowded neon street night colorful city",
                        },
                    ),
                    (
                        "before_after",
                        {
                            "label": "STRIP THE COLOR",
                            "left_label": "COLOR // BUSY DISTRACTIONS",
                            "right_label": "MONOCHROME // PURE FORM",
                            "photo_query": "colorful market street crowd",
                            "photo_query_b": "monochrome street shadow silhouette",
                        },
                    ),
                    (
                        "stat_punch",
                        {
                            "badge": "THE TRUTH",
                            "big_stat": "LIGHT & SHADOW",
                            "caption_note": "WHEN COLOR LEAVES, HONESTY REMAINS",
                            "photo_query": "chiaroscuro window portrait shadow",
                        },
                    ),
                ]
                intro_q = "rainy street reflection umbrella monochrome"
                outro_q = "dramatic shadow staircase architecture"
            elif any(k in topic_lower for k in ("golden", "light", "noon", "sun", "hour")):
                hook_kicker = "STOP DOING THIS"
                hook_headline = "STOP SHOOTING AT NOON"
                hook_line = "Stop taking photos at noon—you're flattening every shadow."
                body_1 = "Harsh overhead sun punches dark holes under eyes and drains warmth from the scene."
                body_2 = "Wait for low-angle light, and the exact same street turns into sculpted gold."
                body_3 = "Direction of light beats a three-thousand-dollar lens every single time."
                loop_line = "So before you blame your camera again, remember..."
                body_scenes = [
                    (
                        "story_frame",
                        {
                            "badge": "MIDDAY TRAP",
                            "headline": "OVERHEAD SUN FLATTENS FACES",
                            "subnote": "HARSH TOP-DOWN SHADOWS KILL DEPTH",
                            "photo_query": "harsh midday sun city sidewalk shadow",
                        },
                    ),
                    (
                        "before_after",
                        {
                            "label": "WAIT TWO HOURS",
                            "left_label": "12:00 PM // HARSH & FLAT",
                            "right_label": "6:30 PM // SCULPTED GOLD",
                            "photo_query": "noon sunlight flat street buildings",
                            "photo_query_b": "golden hour sunset warm street shadows",
                        },
                    ),
                    (
                        "stat_punch",
                        {
                            "badge": "LIGHTING RULE",
                            "big_stat": "LOW ANGLE SUN",
                            "caption_note": "DIRECTION BEATS A $3,000 LENS",
                            "photo_query": "warm golden sunset coast ocean cliffs",
                        },
                    ),
                ]
                intro_q = "golden hour warm light cobblestone alley"
                outro_q = "sunset silhouette horizon golden ocean"
            elif any(k in topic_lower for k in ("aperture", "bokeh", "depth", "blur", "focus")):
                hook_kicker = "VISUAL TRUTH"
                hook_headline = "BLUR HIJACKS HUMAN ATTENTION"
                hook_line = "Blurred backgrounds aren't just pretty—they hijack human attention."
                body_1 = "When everything in your frame is sharp, your viewer's eye has nowhere to land."
                body_2 = "Open your aperture wide, and background clutter melts into soft painted light."
                body_3 = "Sharpness tells people where to look; blur tells them what to forget."
                loop_line = "Because the second you open that lens wide..."
                body_scenes = [
                    (
                        "before_after",
                        {
                            "label": "APERTURE CONTROL",
                            "left_label": "F/16 // CLUTTERED FRAME",
                            "right_label": "F/1.4 // PURE SUBJECT",
                            "photo_query": "busy street crowd deep focus sharp",
                            "photo_query_b": "portrait creamy bokeh city lights night",
                        },
                    ),
                    (
                        "aperture_iris",
                        {
                            "start_fstop": 16.0,
                            "end_fstop": 1.4,
                            "label": "OPEN THE IRIS",
                            "sublabel": "MELT THE BACKGROUND",
                            "photo_query": "shallow depth of field flower bokeh sunlight",
                        },
                    ),
                    (
                        "stat_punch",
                        {
                            "badge": "VISUAL FOCUS",
                            "big_stat": "F/1.4 ISOLATION",
                            "caption_note": "BLUR TELLS THE EYE WHAT TO FORGET",
                            "photo_query": "night street lantern glowing bokeh lights",
                        },
                    ),
                ]
                intro_q = "portrait shallow depth of field bokeh"
                outro_q = "vintage camera lens glass reflection"
            elif any(k in topic_lower for k in ("third", "composition", "center", "frame", "space", "line")):
                hook_kicker = "1-SECOND FIX"
                hook_headline = "STOP CENTERING YOUR SUBJECT"
                hook_line = "Stop putting your subject dead center—watch what happens when you shift."
                body_1 = "Dead-center framing feels static, like a passport photo with nowhere to breathe."
                body_2 = "Slide your subject onto a third-line intersection and empty space suddenly creates tension."
                body_3 = "Now your viewer's eye actually travels through the story instead of bouncing away."
                loop_line = "Next time you lift your lens, remember why you..."
                body_scenes = [
                    (
                        "before_after",
                        {
                            "label": "REFRAME IN 1 SECOND",
                            "left_label": "CENTERED // STATIC & FLAT",
                            "right_label": "OFF-CENTER // VISUAL TENSION",
                            "photo_query": "symmetrical straight corridor centered architecture",
                            "photo_query_b": "solitary figure minimalist beach horizon ocean",
                        },
                    ),
                    (
                        "thirds_grid",
                        {
                            "active_nodes": [1, 4],
                            "label": "RULE OF THIRDS",
                            "sublabel": "GIVE THE FRAME BREATHING ROOM",
                            "photo_query": "lone lighthouse cliff dramatic coast landscape",
                        },
                    ),
                    (
                        "stat_punch",
                        {
                            "badge": "COMPOSITION",
                            "big_stat": "NEGATIVE SPACE",
                            "caption_note": "EMPTY SPACE TURNS A SNAPSHOT INTO CINEMA",
                            "photo_query": "minimalist desert dune shadow solitude",
                        },
                    ),
                ]
                intro_q = "minimalist street shadow walker geometry"
                outro_q = "leading lines bridge architecture fog"
            else:
                short_words = [w.upper() for w in re.findall(r"[A-Za-z0-9']+", topic.title)[:5]]
                hook_kicker = "VISUAL SECRET"
                hook_headline = " ".join(short_words) or "WHY THIS FRAME WORKS"
                hook_line = f"Most people miss why this works: {topic.title.rstrip('.')}."
                body_1 = "Expensive gear won't rescue a flat frame when the visual tension is missing."
                body_2 = topic.metaphor_angle.rstrip(".") + "."
                body_3 = "Change where you stand by two feet and watch an ordinary scene turn unforgettable."
                loop_line = "Next time you raise your camera, remember..."
                base_q = " ".join(re.findall(r"[A-Za-z]+", topic.title)[:3]) or "editorial street"
                body_scenes = [
                    (
                        "story_frame",
                        {
                            "badge": "THE MISTAKE",
                            "headline": "GEAR CANNOT FIX FLAT FRAMING",
                            "subnote": "VISUAL TENSION STARTS BEFORE THE SHUTTER",
                            "photo_query": f"{base_q} street daylight",
                        },
                    ),
                    (
                        "before_after",
                        {
                            "label": "SHIFT YOUR PERSPECTIVE",
                            "left_label": "EYE-LEVEL // ORDINARY",
                            "right_label": "INTENTIONAL // CINEMATIC",
                            "photo_query": f"{base_q} urban architecture",
                            "photo_query_b": f"{base_q} dramatic shadow sunset",
                        },
                    ),
                    (
                        "stat_punch",
                        {
                            "badge": "FIELD TIP",
                            "big_stat": "MOVE 2 FEET",
                            "caption_note": "PERSPECTIVE CHANGES THE ENTIRE STORY",
                            "photo_query": f"{base_q} silhouette reflection",
                        },
                    ),
                ]
                intro_q = f"{base_q} dramatic light"
                outro_q = f"{base_q} golden hour shadow"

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
                            "photo_query": intro_q,
                        },
                    ),
                ),
                SceneCue(
                    scene_id="sc_body_1",
                    template=body_scenes[0][0],  # type: ignore[arg-type]
                    segment_ids=["seg_2"],
                    params=validate_template_params(body_scenes[0][0], body_scenes[0][1]),
                ),
                SceneCue(
                    scene_id="sc_body_2",
                    template=body_scenes[1][0],  # type: ignore[arg-type]
                    segment_ids=["seg_3"],
                    params=validate_template_params(body_scenes[1][0], body_scenes[1][1]),
                ),
                SceneCue(
                    scene_id="sc_body_3",
                    template=body_scenes[2][0],  # type: ignore[arg-type]
                    segment_ids=["seg_4"],
                    params=validate_template_params(body_scenes[2][0], body_scenes[2][1]),
                ),
                SceneCue(
                    scene_id="sc_outro",
                    template="loop_outro",
                    segment_ids=["seg_5"],
                    params=validate_template_params(
                        "loop_outro",
                        {"brand_name": brand, "photo_query": outro_q},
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
