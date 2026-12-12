"""Long-form documentary Script Agent: magnetic cold-open hooks + 15 multi-beat visual cuts (~4–6 min)."""

from __future__ import annotations

import json
import logging

from pipeline.config import PipelineSettings
from pipeline.longform.models import LongFormChapter, LongFormScript, LongFormTopic, ThumbnailConcept, VisualBeat
from pipeline.ops.guardrails import Guardrails

logger = logging.getLogger(__name__)

VALID_STYLES = {
    "cold_open_hook",
    "full_bleed_cinematic",
    "detail_zoom",
    "archival_split",
    "timeline_focus",
    "stat_interrupt",
    "quote_spotlight",
    "outro_card",
}


def _build_default_beats(chapter: LongFormChapter, topic: LongFormTopic) -> list[VisualBeat]:
    """Ensure every chapter has 5 distinct visual beats (~6-9s per cut) for high YouTube retention."""
    q_base = chapter.wikimedia_query or topic.title
    if chapter.chapter_num == 1:
        return [
            VisualBeat(
                beat_style="cold_open_hook",
                headline=chapter.heading.upper(),
                callout_label="IMPOSSIBLE PHYSICS",
                photo_query=q_base,
                prefer_source="wikimedia",
            ),
            VisualBeat(
                beat_style="detail_zoom",
                headline=chapter.pull_quote,
                callout_label="LOOK CLOSER",
                photo_query=f"{q_base} close up archival detail",
                prefer_source="wikimedia",
            ),
            VisualBeat(
                beat_style="full_bleed_cinematic",
                headline=chapter.heading,
                callout_label=chapter.callout_label,
                photo_query=f"{q_base} vintage photograph",
                prefer_source="openverse",
            ),
            VisualBeat(
                beat_style="stat_interrupt",
                headline=chapter.pull_quote,
                stat_value=chapter.year_badge,
                callout_label="TURNING POINT",
                photo_query=f"{topic.title} archival camera",
                prefer_source="wikimedia",
            ),
            VisualBeat(
                beat_style="archival_split",
                headline=chapter.heading,
                callout_label="THE MYSTERY",
                photo_query=f"{topic.title} darkroom studio light",
                prefer_source="openverse",
            ),
        ]
    if chapter.chapter_num == 5:
        return [
            VisualBeat(
                beat_style="full_bleed_cinematic",
                headline=chapter.heading,
                callout_label=chapter.callout_label,
                photo_query=q_base,
                prefer_source="openverse",
            ),
            VisualBeat(
                beat_style="detail_zoom",
                headline=chapter.pull_quote,
                callout_label="MODERN PROOF",
                photo_query=f"{topic.title} dramatic light close up",
                prefer_source="openverse",
            ),
            VisualBeat(
                beat_style="quote_spotlight",
                headline=chapter.heading,
                callout_label="THE LESSON",
                photo_query=f"{topic.title} modern street photography",
                prefer_source="openverse",
            ),
            VisualBeat(
                beat_style="stat_interrupt",
                headline=chapter.pull_quote,
                stat_value="1 FRAME",
                callout_label="INTENTION",
                photo_query="photographer framing decisive moment light shadow",
                prefer_source="openverse",
            ),
            VisualBeat(
                beat_style="outro_card",
                headline=chapter.heading,
                callout_label="LOOK SLOWER",
                photo_query="vintage 35mm film camera dramatic light",
                prefer_source="openverse",
            ),
        ]

    style_a = chapter.layout if chapter.layout in VALID_STYLES else "archival_split"
    return [
        VisualBeat(
            beat_style=style_a,
            headline=chapter.heading,
            callout_label=chapter.callout_label,
            photo_query=q_base,
            prefer_source="wikimedia",
        ),
        VisualBeat(
            beat_style="detail_zoom",
            headline=chapter.pull_quote,
            callout_label=chapter.year_badge,
            photo_query=f"{q_base} close up light detail",
            prefer_source="wikimedia",
        ),
        VisualBeat(
            beat_style="full_bleed_cinematic",
            headline=chapter.pull_quote,
            callout_label=chapter.year_badge,
            photo_query=f"{q_base} photography",
            prefer_source="openverse",
        ),
        VisualBeat(
            beat_style="stat_interrupt" if chapter.chapter_num % 2 == 0 else "quote_spotlight",
            headline=chapter.pull_quote,
            stat_value=chapter.year_badge,
            callout_label=chapter.callout_label,
            photo_query=f"{topic.title} monochrome light",
            prefer_source="openverse",
        ),
        VisualBeat(
            beat_style="timeline_focus",
            headline=chapter.heading,
            callout_label="WHAT HAPPENED NEXT",
            photo_query=f"{topic.title} historical camera craft",
            prefer_source="openverse",
        ),
    ]

class LongFormScriptAgent:
    def __init__(self, settings: PipelineSettings, guardrails: Guardrails) -> None:
        self.settings = settings
        self.guardrails = guardrails

    def generate(self, topic: LongFormTopic, *, qa_feedback: list[str] | None = None) -> LongFormScript:
        api_key = self.settings.resolve_secret("gemini_api_key")
        if api_key:
            try:
                script = self._generate_with_gemini(topic, api_key, qa_feedback=qa_feedback)
                return self._ensure_v8_fields(script, topic)
            except Exception as exc:
                logger.warning("Gemini long-form script failed (%s); using editorial fallback.", exc)
        return self._ensure_v8_fields(self._generate_fallback_script(topic), topic)

    @staticmethod
    def _clean_thumb_headline(text: str, max_words: int = 4) -> str:
        words = [w.strip(",:;—-") for w in text.strip().split() if w.strip(",:;—-")]
        picked = words[:max_words]
        while len(picked) > 2 and picked[-1].lower() in {"and", "or", "of", "the", "a", "an", "in", "to", "for"}:
            picked.pop()
        return " ".join(picked).upper() or "PHOTOGRAPHY HISTORY"

    def _ensure_v8_fields(self, script: LongFormScript, topic: LongFormTopic) -> LongFormScript:
        if len(script.thumbnail_variants) < 3:
            base_hl = self._clean_thumb_headline(script.thumbnail_headline or topic.title)
            base_k = (script.thumbnail_kicker or topic.era[:22]).upper()
            alt_hl = self._clean_thumb_headline(script.chapters[0].heading if script.chapters else base_hl)
            alt_hl2 = self._clean_thumb_headline(script.chapters[2].heading if len(script.chapters) > 2 else base_hl)
            script.thumbnail_variants = [
                ThumbnailConcept(variant_id="v1_hero", variant_style="full_bleed_hero", headline=base_hl, kicker=base_k, beat_index=0),
                ThumbnailConcept(variant_id="v2_split", variant_style="dramatic_split", headline=alt_hl, kicker=topic.era.split("—")[0].strip().upper()[:18], beat_index=1),
                ThumbnailConcept(variant_id="v3_focus", variant_style="editorial_focus", headline=alt_hl2, kicker="DOCUMENTARY", beat_index=2),
            ]
        if not script.evidence_claims:
            script.evidence_claims = [
                f"{ch.year_badge}: {ch.heading} — {ch.pull_quote}" for ch in script.chapters[:5]
            ]
        return script

    def _generate_with_gemini(self, topic: LongFormTopic, api_key: str, *, qa_feedback: list[str] | None = None) -> LongFormScript:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        self.guardrails.check_and_record_spend("llm", 0.0)
        client = genai.Client(api_key=api_key)
        prompt = f"""
You are the lead documentary director for "{self.settings.brand_name}", a high-retention Vox / Johnny Harris style YouTube channel about photography history, famous photographers, and visual storytelling.

Write an unforgettable 4.5-to-6-minute YouTube documentary script (~680 to 820 words across 5 chapters) on:
Title: {topic.title}
Era: {topic.era}
Summary: {topic.summary}
Suggested archival queries: {topic.wikimedia_queries}
QA fixes required from prior attempt: {qa_feedback or 'None'}

VOX-EXPLAINER WRITING ARC & MIXED-MEDIA COLLAGE RULES (from vox-style-guide.md):
1. VOX 5-STEP NARRATIVE ARC:
   - Cold Open (Ch 1): Start IN MEDIAS RES with a concrete, surprising fact, visual contradiction, or question. Never "Today we're going to talk about..."
   - Turn to Context (Ch 2): Signal the zoom-out ("To understand how, you have to go back to..." / "But that's not the whole story.").
   - Escalating Explanation (Ch 3): Present tense for historical narrative, concrete numbers written as spoken words ("two million", "the year eighteen twenty-six"), follow a long sentence with a crisp three-word punch.
   - Complication / Twist (Ch 4): The tension, cost, or irony ("But all of this depended on one fragile thing...").
   - Resolution + Reframe (Ch 5): Land the plane by returning to the cold open with new meaning and a quotable closing line.
2. EVERY CHAPTER MUST HAVE 5 DISTINCT VISUAL BEATS ("beats" array of 5 objects -> 25 total visual cuts across the video, ~6-9s per visual cut):
   - Each beat has: beat_style, headline (< 9 words), callout_label (2-4 uppercase words), stat_value (short big stat like "8 HOURS" or "1839" when beat_style is "stat_interrupt", else ""), photo_query (concrete historical subject/scene description for archival search or Vox paper-collage generation, ZERO text inside image!), prefer_source ("wikimedia" | "openverse").
   - Chapter 1 Beat 1 MUST use beat_style: "cold_open_hook" with a punchy curiosity headline.
   - Mix beat_styles across beats: "cold_open_hook", "full_bleed_cinematic", "detail_zoom", "archival_split", "timeline_focus", "stat_interrupt", "quote_spotlight", "outro_card". End Chapters 1-4 with an open-loop bridge; ban "in conclusion" or "to summarize".
3. STRUCTURE (5 Chapters, ~150 wpm documentary pace):
   - Ch 1 (~120w): Visceral cold-open mystery + visual proof
   - Ch 2 (~160w): Turn to context — the hidden world before the breakthrough
   - Ch 3 (~170w): Escalating craft, human obsession, or turning point
   - Ch 4 (~160w): The complication / twist and cultural shockwave
   - Ch 5 (~110w): Reframe of the hook + practical modern takeaway for today's photographer

Return ONLY valid JSON with keys:
- youtube_title (< 90 chars, high-curiosity editorial title)
- thumbnail_headline (3-4 punchy uppercase words)
- thumbnail_kicker (2-4 uppercase words, e.g. "FRANCE • 1826")
- youtube_description_intro (2-3 crisp sentences)
- youtube_tags (list of 8-12 relevant tags)
- timeline_years (list of 5 key year strings)
- evidence_claims: list of 5 concrete verifiable factual claims (dates, names, historical facts grounded in sources)
- chapters: list of 4 to 6 objects (5 preferred) with keys: chapter_num (1..5), heading, year_badge, narration, pull_quote (< 14 words), callout_label, layout, wikimedia_query, beats (list of 5 VisualBeat objects)
"""
        from pipeline.ops.gemini_client import generate_json_text

        raw_text = generate_json_text(
            api_key=api_key,
            contents=prompt,
            preferred_model=self.settings.gemini_model,
            temperature=0.74,
        )
        raw = json.loads(raw_text or "{}")
        default_layouts = ["cold_open_hook", "archival_split", "timeline_focus", "quote_spotlight", "outro_card"]
        chapters: list[LongFormChapter] = []
        for idx, ch in enumerate(raw.get("chapters", [])):
            if not isinstance(ch, dict):
                continue
            ch.setdefault("chapter_num", idx + 1)
            if ch.get("layout") not in VALID_STYLES:
                ch["layout"] = default_layouts[min(idx, len(default_layouts) - 1)]
            ch.setdefault("year_badge", topic.era.split("—")[0].strip())
            ch.setdefault("pull_quote", ch.get("heading", topic.title))
            ch.setdefault("callout_label", "ARCHIVAL STUDY")
            ch.setdefault(
                "wikimedia_query",
                topic.wikimedia_queries[idx % max(1, len(topic.wikimedia_queries))] if topic.wikimedia_queries else topic.title,
            )

            parsed_beats: list[VisualBeat] = []
            for b_idx, b in enumerate(ch.get("beats", [])[:5]):
                if not isinstance(b, dict):
                    continue
                if b.get("beat_style") not in VALID_STYLES:
                    b["beat_style"] = "cold_open_hook" if (idx == 0 and b_idx == 0) else "full_bleed_cinematic"
                if b.get("prefer_source") not in {"wikimedia", "openverse"}:
                    b["prefer_source"] = "wikimedia" if b_idx == 0 else "openverse"
                b.setdefault("headline", ch["heading"])
                b.setdefault("callout_label", ch["callout_label"])
                b.setdefault("photo_query", ch["wikimedia_query"])
                parsed_beats.append(VisualBeat.model_validate(b))

            ch["beats"] = []
            chapter_obj = LongFormChapter.model_validate(ch)
            chapter_obj.beats = parsed_beats if len(parsed_beats) >= 4 else _build_default_beats(chapter_obj, topic)
            chapters.append(chapter_obj)

        if len(chapters) < 3:
            raise ValueError("Gemini returned fewer than 3 chapters.")

        return LongFormScript(
            topic_id=topic.topic_id,
            youtube_title=str(raw.get("youtube_title", topic.title))[:95].strip(),
            thumbnail_headline=str(raw.get("thumbnail_headline", topic.title[:26])).upper(),
            thumbnail_kicker=str(raw.get("thumbnail_kicker", topic.era[:22])).upper(),
            youtube_description_intro=str(raw.get("youtube_description_intro", topic.summary)),
            youtube_tags=list(raw.get("youtube_tags", ["photography history", "visual storytelling", "frame and light"]))[:14],
            timeline_years=[str(y) for y in raw.get("timeline_years", ["1826", "1839", "1888", "1925", "TODAY"])][:5],
            chapters=chapters,
            evidence_claims=[str(c) for c in raw.get('evidence_claims', [])][:8],
            source_urls=topic.source_urls,
        )

    def _generate_fallback_script(self, topic: LongFormTopic) -> LongFormScript:
        """High-retention cold-open 5-chapter / 15-beat Vox documentary fallback."""
        if "1826" in topic.era or "8-hour" in topic.slug:
            chapters = [
                LongFormChapter(
                    chapter_num=1,
                    heading="The Impossible Shadow",
                    year_badge="1826",
                    layout="cold_open_hook",
                    callout_label="IMPOSSIBLE PHYSICS",
                    pull_quote="Sunlight is hitting BOTH opposite walls in this photo at the exact same moment.",
                    wikimedia_query="View from the Window at Le Gras",
                    narration=(
                        "Look closely at the two courtyard walls in this ghostly 200-year-old plate. "
                        "Sunlight is shining on BOTH opposite sides at the exact same time—something that should be physically impossible. "
                        "Today your phone captures a razor-sharp shot in a thousandth of a second without thinking. "
                        "Yet in the summer of 1826, capturing this single quiet French rooftop took at least eight brutal hours of blazing sunlight—so long that the sun crossed the entire sky while the lens stayed open. "
                        "This is View from the Window at Le Gras: the oldest surviving photograph on Earth, and the wild accident that finally trapped time."
                    ),
                    beats=[
                        VisualBeat(
                            beat_style="cold_open_hook",
                            headline="TWO SUNS IN ONE IMPOSSIBLE PHOTO",
                            callout_label="LOOK AT BOTH WALLS",
                            photo_query="View from the Window at Le Gras",
                            prefer_source="wikimedia",
                        ),
                        VisualBeat(
                            beat_style="stat_interrupt",
                            headline="One single exposure—so long the sun crossed the entire sky.",
                            stat_value="8 HOURS",
                            callout_label="SUMMER • 1826",
                            photo_query="sunlight courtyard shadow old french stone building",
                            prefer_source="openverse",
                        ),
                        VisualBeat(
                            beat_style="full_bleed_cinematic",
                            headline="The oldest surviving camera photograph in human history.",
                            callout_label="SAINT-LOUP-DE-VARENNES",
                            photo_query="french countryside stone rooftops vintage morning light",
                            prefer_source="openverse",
                        ),
                    ],
                ),
                LongFormChapter(
                    chapter_num=2,
                    heading="The Dark Room Before Film",
                    year_badge="1500s",
                    layout="archival_split",
                    callout_label="CAMERA OBSCURA",
                    pull_quote="Humans knew how to project reality 300 years before they knew how to keep it.",
                    wikimedia_query="Camera obscura pinhole projection",
                    narration=(
                        "Here is the strange twist most people never hear: the camera existed three hundred years before the photograph. "
                        "Poke a tiny pinhole into the wall of a pitch-black room, and the sunlit street outside projects upside down across the opposite wall in living, moving color. "
                        "Renaissance artists called it the camera obscura—literally, dark chamber—and spent centuries tracing those shimmering projections by hand. "
                        "Every early chemistry experiment ended in heartbreak: silver salts darkened in sunlight, then turned completely pitch-black the second anyone opened a window to admire their work."
                    ),
                    beats=[
                        VisualBeat(
                            beat_style="archival_split",
                            headline="The Dark Room Before Film",
                            callout_label="CAMERA OBSCURA",
                            photo_query="Camera obscura historical engraving",
                            prefer_source="wikimedia",
                        ),
                        VisualBeat(
                            beat_style="stat_interrupt",
                            headline="For three centuries, painters traced projected light—and watched it vanish.",
                            stat_value="300 YRS",
                            callout_label="THE MISSING HALF",
                            photo_query="renaissance artist sketch oil painting studio light",
                            prefer_source="openverse",
                        ),
                        VisualBeat(
                            beat_style="full_bleed_cinematic",
                            headline="Every silver-salt print turned pitch-black the instant daylight touched it.",
                            callout_label="CHEMICAL HEARTBREAK",
                            photo_query="vintage glass chemistry bottles darkroom moody",
                            prefer_source="openverse",
                        ),
                    ],
                ),
                LongFormChapter(
                    chapter_num=3,
                    heading="Asphalt, Lavender Oil, and Pewter",
                    year_badge="1826",
                    layout="timeline_focus",
                    callout_label="HELIOGRAPHY",
                    pull_quote="Niépce called his invention heliography—literally, sun writing.",
                    wikimedia_query="Joseph Nicephore Niepce",
                    narration=(
                        "Enter Nicéphore Niépce, a stubborn French inventor who couldn't draw well enough to make his own prints. "
                        "Instead of fragile silver paper, Niépce smeared a polished pewter sheet with bitumen of Judea—a tarry natural asphalt that hardens wherever sunlight hits it. "
                        "He slid that sticky metal plate into a wooden box camera at his upstairs window and waited all day. "
                        "Bright rooftops baked the asphalt solid while dark shadows stayed soft. "
                        "When he washed the plate in lavender oil and petroleum, the soft shadows dissolved away—leaving a permanent landscape carved purely by daylight."
                    ),
                    beats=[
                        VisualBeat(
                            beat_style="timeline_focus",
                            headline="Asphalt, Lavender Oil, and Pewter",
                            callout_label="NICÉPHORE NIÉPCE",
                            photo_query="Joseph Nicephore Niepce",
                            prefer_source="wikimedia",
                        ),
                        VisualBeat(
                            beat_style="full_bleed_cinematic",
                            headline="Sticky bitumen asphalt hardened wherever bright sunlight struck the metal.",
                            callout_label="SUN WRITING",
                            photo_query="antique wooden folding camera lens",
                            prefer_source="wikimedia",
                        ),
                        VisualBeat(
                            beat_style="quote_spotlight",
                            headline="A Bath of Lavender Oil",
                            callout_label="HELIOGRAPHY",
                            photo_query="vintage photography darkroom film developing",
                            prefer_source="wikimedia",
                        ),
                    ],
                ),
                LongFormChapter(
                    chapter_num=4,
                    heading="Daguerre and the Silver Mirror",
                    year_badge="1839",
                    layout="quote_spotlight",
                    callout_label="THE DAGUERREOTYPE",
                    pull_quote="From this day, painting is dead—declared a stunned Paris painter in 1839.",
                    wikimedia_query="Daguerreotype camera",
                    narration=(
                        "Niépce teamed up with Parisian theater designer Louis Daguerre, yet died in 1833 before the world ever knew his name. "
                        "Daguerre pushed the chemistry further, discovering that heated mercury vapor could develop an invisible image on silver-plated copper in minutes instead of hours. "
                        "In 1839, the French government bought the secret and gave the Daguerreotype free to humanity. "
                        "Overnight, portrait studios erupted across Paris, London, and New York—for the first time in history, ordinary families could hold a mirror with a memory."
                    ),
                    beats=[
                        VisualBeat(
                            beat_style="archival_split",
                            headline="Daguerre and the Silver Mirror",
                            callout_label="THE DAGUERREOTYPE",
                            photo_query="Daguerreotype camera",
                            prefer_source="wikimedia",
                        ),
                        VisualBeat(
                            beat_style="stat_interrupt",
                            headline="France bought the patent and gifted photography free to the entire world.",
                            stat_value="1839",
                            callout_label="GIFT TO HUMANITY",
                            photo_query="Louis Daguerre portrait",
                            prefer_source="wikimedia",
                        ),
                        VisualBeat(
                            beat_style="full_bleed_cinematic",
                            headline="A mirror with a memory—ordinary people saw their own faces preserved forever.",
                            callout_label="FIRST PORTRAIT ERA",
                            photo_query="19th century daguerreotype portrait vintage",
                            prefer_source="wikimedia",
                        ),
                    ],
                ),
                LongFormChapter(
                    chapter_num=5,
                    heading="Why That 8-Hour Frame Still Matters",
                    year_badge="TODAY",
                    layout="outro_card",
                    callout_label="LOOK SLOWER",
                    pull_quote="Every camera in your pocket still runs on a dark room and a patient sliver of light.",
                    wikimedia_query="vintage Leica rangefinder camera",
                    narration=(
                        "Two centuries later, our phones shoot forty-eight megapixels in a blink, yet nothing about the soul of photography has changed. "
                        "Every photo you take is still a miniature dark room letting light write onto a surface that refuses to forget. "
                        "Niépce had eight hours to decide if one window view deserved to survive. "
                        "Next time you raise your camera, steal just three quiet seconds before pressing the shutter—watch the shadows, notice the edges, and decide what deserves to stay. "
                        "Subscribe to Frame and Light for more stories from the history and craft of seeing."
                    ),
                    beats=[
                        VisualBeat(
                            beat_style="full_bleed_cinematic",
                            headline="Two centuries later, every phone is still a miniature dark room.",
                            callout_label="1826 → TODAY",
                            photo_query="photographer camera street photography",
                            prefer_source="wikimedia",
                        ),
                        VisualBeat(
                            beat_style="stat_interrupt",
                            headline="Steal three extra seconds before pressing the shutter—watch your frames transform.",
                            stat_value="3 SEC",
                            callout_label="TRY THIS TODAY",
                            photo_query="dramatic window light shadow minimalist room photography",
                            prefer_source="openverse",
                        ),
                        VisualBeat(
                            beat_style="outro_card",
                            headline="Why That 8-Hour Frame Still Matters",
                            callout_label="LOOK SLOWER",
                            photo_query="vintage Leica camera closeup moody",
                            prefer_source="openverse",
                        ),
                    ],
                ),
            ]
            return LongFormScript(
                topic_id=topic.topic_id,
                youtube_title="The Impossible 8-Hour Photo That Invented Photography (1826)",
                thumbnail_headline="THE 8-HOUR PHOTOGRAPH",
                thumbnail_kicker="FRANCE • 1826",
                youtube_description_intro=(
                    "Look closely at the oldest surviving photograph on Earth: sunlight hits BOTH opposite walls at the exact same time. "
                    "Here is the 8-hour chemical breakthrough that finally taught humanity how to freeze time."
                ),
                youtube_tags=[
                    "history of photography",
                    "first photograph",
                    "nicephore niepce",
                    "camera obscura",
                    "daguerreotype",
                    "photography documentary",
                    "visual storytelling",
                    "frame and light",
                ],
                timeline_years=["1500s", "1826", "1839", "1888", "TODAY"],
                chapters=chapters,
                source_urls=topic.source_urls,
            )

        # Generic high-retention multi-beat fallback for any other photographer / history / concept topic
        q = topic.wikimedia_queries or [topic.title]
        chapters = [
            LongFormChapter(
                chapter_num=1,
                heading="The Frame Nobody Expected",
                year_badge=topic.era.split("—")[0].strip(),
                layout="cold_open_hook",
                callout_label="WHY THIS STILL WORKS",
                pull_quote=topic.title,
                wikimedia_query=q[0],
                narration=(
                    f"Why does a single frame from {topic.era.split('—')[0].strip()} still feel more alive than ninety-nine percent of modern photos? "
                    f"{topic.summary} "
                    "Today we drown in autofocus specs and megapixel charts—yet the masters who rewired how humans see broke every polite rule of their era. "
                    "Stay for the next few minutes, because once you spot the hidden visual secret behind this story, you will never frame a photograph the same way again."
                ),
            ),
            LongFormChapter(
                chapter_num=2,
                heading="Before the Breakthrough",
                year_badge="ORIGIN",
                layout="archival_split",
                callout_label="HISTORICAL CONTEXT",
                pull_quote="Every visual revolution starts by breaking the polite rules of the previous decade.",
                wikimedia_query=q[min(1, len(q) - 1)],
                narration=(
                    "To feel why this moment shocked people, picture photography right before it arrived. "
                    "Frames were stiff, posed, and overly polite—treated like formal oil paintings instead of living slices of human breath. "
                    "Most photographers stood too far back and waited for permission, missing the raw unguarded second right before someone noticed the lens."
                ),
            ),
            LongFormChapter(
                chapter_num=3,
                heading="The Method Behind the Magic",
                year_badge="CRAFT",
                layout="timeline_focus",
                callout_label="VISUAL GRAMMAR",
                pull_quote="Light, geometry, and timing turn ordinary chaos into quiet order.",
                wikimedia_query=q[min(2, len(q) - 1)],
                narration=(
                    f"{topic.summary} "
                    "Instead of chasing sterile sharpness, the breakthrough came from trusting contrast, patience, and ruthless visual subtraction. "
                    "Notice how deep shadows carve depth, how negative space gives a subject room to breathe, and how waiting two extra seconds lets chaos snap into unmistakable geometry."
                ),
            ),
            LongFormChapter(
                chapter_num=4,
                heading="Why It Still Stops You Mid-Scroll",
                year_badge="LEGACY",
                layout="quote_spotlight",
                callout_label="TIMELESS EYE",
                pull_quote="Cameras age in five years; a way of seeing lasts a century.",
                wikimedia_query=q[min(3, len(q) - 1)],
                narration=(
                    "Decades later, cameras are faster and sharper than ever—yet the rare photographs that actually make you pause obey these exact emotional truths. "
                    "When a viewer feels a sudden ache or curiosity looking at a frame, they are never admiring sensor size; they are responding to deliberate light and human tension."
                ),
            ),
            LongFormChapter(
                chapter_num=5,
                heading="What to Try on Your Next Walk",
                year_badge="TODAY",
                layout="outro_card",
                callout_label="PRACTICE",
                pull_quote="Slow down, watch the edges of your frame, and wait for the light to speak.",
                wikimedia_query=q[0],
                narration=(
                    "Next time you carry your camera or phone, lock yourself to one focal length and watch where shadows cut across walls before raising the lens. "
                    "Strip out everything that doesn't earn its place in the rectangle. "
                    "Subscribe to Frame and Light as we uncover the photographers, inventions, and ideas that taught the world how to see."
                ),
            ),
        ]
        for ch in chapters:
            ch.beats = _build_default_beats(ch, topic)

        return LongFormScript(
            topic_id=topic.topic_id,
            youtube_title=topic.title[:92].strip(),
            thumbnail_headline=topic.title[:28].upper(),
            thumbnail_kicker=topic.era[:22].upper(),
            youtube_description_intro=topic.summary,
            youtube_tags=["photography history", "famous photographers", "visual storytelling", "frame and light"],
            timeline_years=["1826", "1925", "1955", "1975", "TODAY"],
            chapters=chapters,
            source_urls=topic.source_urls,
        )
