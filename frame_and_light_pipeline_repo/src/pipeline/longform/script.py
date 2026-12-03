"""Long-form documentary Script Agent: 5-chapter (~4–6 min) Vox video essays via Gemini 3.8 Flash or rich offline script."""

from __future__ import annotations

import json
import logging

from pipeline.config import PipelineSettings
from pipeline.longform.models import LongFormChapter, LongFormScript, LongFormTopic
from pipeline.ops.guardrails import Guardrails

logger = logging.getLogger(__name__)


class LongFormScriptAgent:
    def __init__(self, settings: PipelineSettings, guardrails: Guardrails) -> None:
        self.settings = settings
        self.guardrails = guardrails

    def generate(self, topic: LongFormTopic) -> LongFormScript:
        api_key = self.settings.resolve_secret("gemini_api_key")
        if api_key:
            try:
                return self._generate_with_gemini(topic, api_key)
            except Exception as exc:
                logger.warning("Gemini long-form script failed (%s); using editorial fallback.", exc)
        return self._generate_fallback_script(topic)

    def _generate_with_gemini(self, topic: LongFormTopic, api_key: str) -> LongFormScript:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        self.guardrails.check_and_record_spend("llm", 0.0)
        client = genai.Client(api_key=api_key)
        prompt = f"""
You are the lead writer for "{self.settings.brand_name}", a Vox-style YouTube documentary channel about photography history, iconic photographers, and visual storytelling concepts.

Write an engrossing 4.5-to-6-minute YouTube documentary script (~680 to 820 total words across 5 chapters) on:
Title: {topic.title}
Era: {topic.era}
Summary: {topic.summary}
Suggested Wikimedia queries: {topic.wikimedia_queries}

Structure (EXACTLY 5 chapters):
- Chapter 1 (layout: "title_card"): Magnetic 20-second hook + visual mystery (~110 words)
- Chapter 2 (layout: "archival_split"): Historical origin / turning point (~160 words)
- Chapter 3 (layout: "timeline_focus"): The breakthrough technique, philosophy, or human story (~170 words)
- Chapter 4 (layout: "quote_spotlight"): Why it changed how humans see the world forever (~160 words)
- Chapter 5 (layout: "outro_card"): Modern takeaway for everyday photographers + thoughtful sign-off (~110 words)

Tone: Warm, cinematic, historically accurate, vivid, zero clichés, zero robotic filler.
Return ONLY valid JSON with keys:
- youtube_title (< 90 chars, high-curiosity editorial title)
- thumbnail_headline (3-5 punchy uppercase words, e.g. "THE 8-HOUR PHOTOGRAPH")
- thumbnail_kicker (2-4 uppercase words, e.g. "FRANCE • 1826")
- youtube_description_intro (2-3 crisp sentences)
- youtube_tags (list of 8-12 relevant photography tags)
- timeline_years (list of 4-5 key year strings e.g. ["1826", "1839", "1888", "1925", "TODAY"])
- chapters: list of 5 objects with keys: chapter_num (1..5), heading, year_badge, narration, pull_quote (< 14 words), callout_label (2-4 uppercase words), layout, wikimedia_query
"""
        resp = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.7),
        )
        raw = json.loads(resp.text or "{}")
        valid_layouts = {"title_card", "archival_split", "timeline_focus", "quote_spotlight", "outro_card"}
        default_layouts = ["title_card", "archival_split", "timeline_focus", "quote_spotlight", "outro_card"]
        chapters: list[LongFormChapter] = []
        for idx, ch in enumerate(raw.get("chapters", [])):
            if not isinstance(ch, dict):
                continue
            ch.setdefault("chapter_num", idx + 1)
            if ch.get("layout") not in valid_layouts:
                ch["layout"] = default_layouts[min(idx, len(default_layouts) - 1)]
            ch.setdefault("year_badge", topic.era.split("—")[0].strip())
            ch.setdefault("pull_quote", ch.get("heading", topic.title))
            ch.setdefault("callout_label", "ARCHIVAL STUDY")
            ch.setdefault("wikimedia_query", topic.wikimedia_queries[idx % max(1, len(topic.wikimedia_queries))] if topic.wikimedia_queries else topic.title)
            chapters.append(LongFormChapter.model_validate(ch))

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
            source_urls=topic.source_urls,
        )

    def _generate_fallback_script(self, topic: LongFormTopic) -> LongFormScript:
        """Rich, historically accurate 5-chapter Vox documentary script for dry-run / offline runs."""
        if "1826" in topic.era or "8-hour" in topic.slug:
            chapters = [
                LongFormChapter(
                    chapter_num=1,
                    heading="Trapping a Shadow",
                    year_badge="1826",
                    layout="title_card",
                    callout_label="SAINT-LOUP-DE-VARENNES",
                    pull_quote="Before 1826, every image in human history vanished the second the light faded.",
                    wikimedia_query="View from the Window at Le Gras",
                    narration=(
                        "Look closely at this ghostly, grainy plate of rooftops in eastern France. "
                        "Today, you can snap a razor-sharp photograph in a thousandth of a second without even thinking. "
                        "Yet in the summer of 1826, capturing this single quiet view outside a farmhouse window took at least eight hours of blazing sunlight. "
                        "Look at both sides of the courtyard walls: the sun moved so far across the sky during the exposure that shadows appear on opposite sides at the exact same moment. "
                        "This is View from the Window at Le Gras—the oldest surviving camera photograph in human history, and the day humanity finally learned how to freeze time."
                    ),
                ),
                LongFormChapter(
                    chapter_num=2,
                    heading="The Dark Room Before Film",
                    year_badge="1500s–1800",
                    layout="archival_split",
                    callout_label="CAMERA OBSCURA",
                    pull_quote="People knew how to project reality centuries before they knew how to keep it.",
                    wikimedia_query="Camera obscura Kircher engraving",
                    narration=(
                        "Long before cameras existed, astronomers and painters already knew a startling optical secret. "
                        "Poke a tiny pinhole into the wall of a completely dark room, and the entire sunlit street outside projects upside down onto the opposite wall in full living color. "
                        "Renaissance artists called it the camera obscura—literally, dark chamber. "
                        "For three hundred years, painters traced those shimmering projections by hand, longing for a chemical surface that could catch light by itself. "
                        "Every early experiment ended in heartbreak: silver salts darkened in the sun, only to turn completely black the moment anyone tried to look at the image in daylight."
                    ),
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
                        "Enter Nicéphore Niépce, a quiet French inventor who could barely draw, yet dreamed of copying etchings automatically. "
                        "Instead of fragile silver paper, Niépce coated a polished pewter plate with bitumen of Judea—a naturally occurring asphalt that hardens wherever sunlight strikes it. "
                        "He slid that sticky plate into a wooden box camera perched at his upstairs window and opened the lens. "
                        "Hour after hour, bright rooftops baked the asphalt solid while dark shadows stayed soft. "
                        "After rinsing the plate in a bath of lavender oil and white petroleum, the soft shadows washed away—leaving behind a permanent landscape etched purely by daylight."
                    ),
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
                        "Niépce partnered with theatrical designer Louis Daguerre, but died in 1833 before the world ever saw his breakthrough. "
                        "Daguerre kept pushing the chemistry forward, discovering that mercury vapor could reveal a latent image on silver-plated copper in minutes instead of hours. "
                        "When the French government bought the patent in 1839 and gifted the Daguerreotype free to the world, portrait studios exploded across Paris, London, and New York overnight. "
                        "For the first time in history, ordinary families—not just kings and nobles—could hold a mirror with a memory in the palm of their hand."
                    ),
                ),
                LongFormChapter(
                    chapter_num=5,
                    heading="Why That 8-Hour Frame Still Matters",
                    year_badge="TODAY",
                    layout="outro_card",
                    callout_label="LOOK SLOWER",
                    pull_quote="Every camera in your pocket still runs on a dark room and a patient sliver of light.",
                    wikimedia_query="Leica camera vintage",
                    narration=(
                        "Two centuries later, our sensors capture forty-eight megapixels in a heartbeat, yet the core magic hasn't changed at all. "
                        "Every photograph you take is still a miniature camera obscura—a controlled moment where light writes onto a surface that refuses to forget. "
                        "Niépce had eight hours to ask whether a single window view was worth remembering. "
                        "Next time you raise your camera or phone, steal just three extra seconds before you press the shutter. "
                        "Watch where the light falls, notice what fades into shadow, and ask what deserves to stay. "
                        "Subscribe to Frame and Light for more stories from the history and craft of seeing."
                    ),
                ),
            ]
            return LongFormScript(
                topic_id=topic.topic_id,
                youtube_title="The 8-Hour Photo That Invented Photography (1826)",
                thumbnail_headline="THE 8-HOUR PHOTOGRAPH",
                thumbnail_kicker="FRANCE • 1826",
                youtube_description_intro=(
                    "In 1826, French inventor Nicéphore Niépce aimed a wooden camera obscura out an upstairs window "
                    "and left the shutter open for eight hours—creating the oldest surviving photograph in history."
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

        # Generic 5-chapter documentary fallback for any other researched photographer/concept
        q = topic.wikimedia_queries or [topic.title]
        chapters = [
            LongFormChapter(
                chapter_num=1,
                heading="The Frame That Changed Everything",
                year_badge=topic.era.split("—")[0].strip(),
                layout="title_card",
                callout_label=topic.subject_type.upper(),
                pull_quote=topic.title,
                wikimedia_query=q[0],
                narration=(
                    f"{topic.title}. {topic.summary} "
                    "Most photography lessons drown you in menus, megapixels, and gear debates—yet the masters who shaped how we see barely cared about specs. "
                    "In the next few minutes, we're stepping back into the darkroom and the streets to see why this chapter in photography history still transforms the way you frame a shot today."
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
                    "To feel why this moment mattered, picture the photographic world right before it arrived. "
                    "Images were rigid, posed, and weighed down by convention—treated more like stiff oil portraits than living slices of human breath. "
                    "Photographers carried heavy equipment and waited for permission, missing the unguarded second right before or after someone noticed the lens."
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
                    "Instead of chasing sterile sharpness, the breakthrough came from trusting contrast, patience, and visual restraint. "
                    "Notice how shadows carve depth, how negative space gives a subject room to breathe, and how waiting two seconds longer lets elements align into unmistakable geometry."
                ),
            ),
            LongFormChapter(
                chapter_num=4,
                heading="Why It Still Resonates",
                year_badge="LEGACY",
                layout="quote_spotlight",
                callout_label="TIMELESS EYE",
                pull_quote="Cameras age in five years; a way of seeing lasts a century.",
                wikimedia_query=q[min(3, len(q) - 1)],
                narration=(
                    "Decades later, sensors have grown impossibly fast and lenses sharper than ever—yet the photographs that stop us mid-scroll still obey these exact emotional truths. "
                    "When viewers feel a quiet ache or sudden curiosity looking at a frame, they are never admiring autofocus speed; they are responding to intentional light and human empathy."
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
                    "Next time you carry your camera—even just your phone—limit yourself to one focal length and watch how light moves across walls and faces before lifting the lens. "
                    "Treat every frame like a short sentence where nothing extra belongs. "
                    "Subscribe to Frame and Light as we explore the photographers, inventions, and ideas that taught the world how to see."
                ),
            ),
        ]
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
