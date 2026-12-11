"""Research Agent: $0 photography RSS feeds + Gemini 3.8 Flash ranking & strict deduplication."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from pipeline.config import PipelineSettings
from pipeline.ops.guardrails import Guardrails
from pipeline.state.models import RankingWeights, SourceRef, Topic, utc_now
from pipeline.state.store import StateStore

logger = logging.getLogger(__name__)

STOPWORDS = {
    "the", "a", "an", "is", "are", "of", "to", "in", "for", "and", "or", "your",
    "why", "how", "what", "with", "that", "this", "as", "by", "from", "you", "it",
}

FREE_PHOTO_RSS_FEEDS = [
    ("Photography Life", "https://photographylife.com/feed"),
    ("PetaPixel", "https://petapixel.com/feed/"),
    ("Fstoppers", "https://fstoppers.com/rss.xml"),
]

CURATED_TOPIC_BANK: list[dict[str, Any]] = [
    {
        "title": "Shutter Speed Is Not a Setting — It Is a Time Machine",
        "metaphor_angle": "Treat shutter speed as a slice of time: 1/1000s freezes a falling raindrop into glass, while 1/4s lets motion paint silk across the frame.",
        "category": "camera_settings_as_characters",
        "hook_style": "time_paradox",
        "suggested_templates": ["shutter_curtain", "light_prism", "exposure_meter"],
        "originality_score": 9.3,
        "search_demand_score": 8.6,
        "visual_metaphor_score": 9.6,
        "factual_anchors": [
            "Faster shutter speeds such as 1/1000s reduce exposure duration to freeze fast motion.",
            "Slower shutter speeds such as 1/4s record subject movement across the sensor as motion blur.",
        ],
        "source_urls": [
            {"url": "https://photographylife.com/what-is-shutter-speed-in-photography", "title": "Photography Life — Understanding Shutter Speed"},
            {"url": "https://www.cambridgeincolour.com/tutorials/camera-shutter-speed.htm", "title": "Cambridge in Colour — Camera Shutter Speed"},
        ],
    },
    {
        "title": "Aperture Is the Eye That Decides What You Forget",
        "metaphor_angle": "A wide f/1.4 iris opens like a pupil in candlelight, melting distractions into soft bokeh so only one quiet truth stays sharp.",
        "category": "camera_settings_as_characters",
        "hook_style": "metaphor_reframe",
        "suggested_templates": ["aperture_iris", "focal_depth", "exposure_meter"],
        "originality_score": 9.1,
        "search_demand_score": 8.9,
        "visual_metaphor_score": 9.5,
        "factual_anchors": [
            "A smaller f-number like f/1.4 corresponds to a wider physical aperture opening and shallower depth of field.",
            "A larger f-number like f/16 narrows the iris opening and expands depth of field.",
        ],
        "source_urls": [
            {"url": "https://www.cambridgeincolour.com/tutorials/depth-of-field.htm", "title": "Cambridge in Colour — Depth of Field"},
            {"url": "https://photographylife.com/what-is-aperture-in-photography", "title": "Photography Life — What Is Aperture"},
        ],
    },
    {
        "title": "Why Rule of Thirds Is Really a Game of Gravity",
        "metaphor_angle": "Dead-center framing feels like a paused statue; shifting your subject onto a third intersection creates visual gravity that pulls the viewer's eye across empty space.",
        "category": "composition_as_game",
        "hook_style": "myth_bust",
        "suggested_templates": ["thirds_grid", "focal_depth", "light_prism"],
        "originality_score": 8.9,
        "search_demand_score": 8.7,
        "visual_metaphor_score": 9.1,
        "factual_anchors": [
            "Placing subjects along third intersections creates asymmetric balance and directional visual flow.",
        ],
        "source_urls": [
            {"url": "https://www.adobe.com/creativecloud/photography/discover/rule-of-thirds.html", "title": "Adobe — Rule of Thirds in Photography"},
        ],
    },
    {
        "title": "Light Has a Mood Before Your Camera Ever Clicks",
        "metaphor_angle": "Noon sunlight interrogates a face with hard shadows, while golden hour whispers across the horizon at low angles that wrap texture in warm amber.",
        "category": "light_moods",
        "hook_style": "emotion_question",
        "suggested_templates": ["light_prism", "exposure_meter", "focal_depth"],
        "originality_score": 9.0,
        "search_demand_score": 8.4,
        "visual_metaphor_score": 9.4,
        "factual_anchors": [
            "Low sun angles during golden hour pass through more atmosphere, shifting color temperature warmer (~3200K–4000K) and softening shadows.",
        ],
        "source_urls": [
            {"url": "https://www.cambridgeincolour.com/tutorials/natural-light-photography.htm", "title": "Cambridge in Colour — Natural Light Photography"},
        ],
    },
    {
        "title": "ISO Is Not Brightness — It Is How Loud Your Sensor Listens",
        "metaphor_angle": "Raising ISO is like turning up a microphone in a quiet room: you hear the whisper, but you also hear the hiss of the room as organic grain.",
        "category": "photography_myths_broken",
        "hook_style": "myth_bust",
        "suggested_templates": ["exposure_meter", "light_prism", "aperture_iris"],
        "originality_score": 9.2,
        "search_demand_score": 8.8,
        "visual_metaphor_score": 9.0,
        "factual_anchors": [
            "Higher ISO amplifies the sensor signal after light hits it, increasing visible noise rather than capturing more photons.",
        ],
        "source_urls": [
            {"url": "https://photographylife.com/what-is-iso-in-photography", "title": "Photography Life — What Is ISO in Photography"},
        ],
    },
    {
        "title": "Focal Length Does Not Just Zoom — It Reshapes Space",
        "metaphor_angle": "A 24mm lens stretches distance like a wide hallway; an 85mm telephoto pulls distant mountains right behind your subject's shoulder.",
        "category": "camera_settings_as_characters",
        "hook_style": "metaphor_reframe",
        "suggested_templates": ["focal_depth", "thirds_grid", "aperture_iris"],
        "originality_score": 9.1,
        "search_demand_score": 8.7,
        "visual_metaphor_score": 9.3,
        "factual_anchors": [
            "Perspective compression comes from camera-to-subject distance when framing with longer focal lengths.",
        ],
        "source_urls": [
            {"url": "https://photographylife.com/what-is-focal-length-in-photography", "title": "Photography Life — Understanding Focal Length"},
        ],
    },
    {
        "title": "Why Shadows Tell More of the Story Than Highlights",
        "metaphor_angle": "Bright light explains every detail at once, but deep shadow leaves room for imagination—turning an ordinary doorway into cinema.",
        "category": "light_moods",
        "hook_style": "emotion_question",
        "suggested_templates": ["light_prism", "exposure_meter", "thirds_grid"],
        "originality_score": 9.0,
        "search_demand_score": 8.2,
        "visual_metaphor_score": 9.2,
        "factual_anchors": [
            "High-contrast chiaroscuro lighting uses directional shadows to create depth and visual hierarchy.",
        ],
        "source_urls": [
            {"url": "https://www.cambridgeincolour.com/tutorials/natural-light-photography.htm", "title": "Cambridge in Colour — Natural Light & Contrast"},
        ],
    },
    {
        "title": "Blue Hour Is the Quietest Twenty Minutes on Earth",
        "metaphor_angle": "Just after sunset, the sky turns deep cobalt while streetlamps ignite in warm terracotta—giving you natural complementary color harmony without a filter.",
        "category": "light_moods",
        "hook_style": "time_paradox",
        "suggested_templates": ["light_prism", "shutter_curtain", "exposure_meter"],
        "originality_score": 9.2,
        "search_demand_score": 8.5,
        "visual_metaphor_score": 9.5,
        "factual_anchors": [
            "During twilight blue hour, ambient sky light sits around 7000K–10000K while tungsten streetlights sit near 2800K–3200K.",
        ],
        "source_urls": [
            {"url": "https://photographylife.com/blue-hour-photography", "title": "Photography Life — Blue Hour Photography Guide"},
        ],
    },
]


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:64]


def extract_tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return sorted({w for w in words if len(w) > 2 and w not in STOPWORDS})


def jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def compute_composite_score(
    *,
    originality: float,
    search_demand: float,
    visual_metaphor: float,
    suggested_templates: list[str],
    hook_style: str,
    weights: RankingWeights,
) -> float:
    base = (
        originality * weights.originality_w
        + search_demand * weights.search_demand_w
        + visual_metaphor * weights.visual_metaphor_w
    )
    tpl_mults = [weights.template_scores.get(t, 1.0) for t in suggested_templates]
    avg_tpl_mult = sum(tpl_mults) / len(tpl_mults) if tpl_mults else 1.0
    hook_mult = weights.hook_style_scores.get(hook_style, 1.0)
    return round(base * ((avg_tpl_mult + hook_mult) / 2.0), 4)


def _fetch_free_rss_inspiration(max_items: int = 12) -> list[dict[str, str]]:
    """Pull real photography headlines & URLs from free public RSS feeds ($0.00, no API key)."""
    items: list[dict[str, str]] = []
    for source_name, feed_url in FREE_PHOTO_RSS_FEEDS:
        try:
            resp = httpx.get(
                feed_url,
                headers={"User-Agent": "FrameAndLightResearchBot/1.0"},
                timeout=10.0,
                follow_redirects=True,
            )
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            for elem in root.findall(".//item")[:4]:
                title = (elem.findtext("title") or "").strip()
                link = (elem.findtext("link") or "").strip()
                if title and link:
                    items.append({"source": source_name, "title": title, "url": link})
        except Exception as exc:
            logger.debug("RSS feed %s unavailable: %s", source_name, exc)
    return items[:max_items]


class ResearchAgent:
    def __init__(
        self,
        settings: PipelineSettings,
        store: StateStore,
        guardrails: Guardrails,
    ) -> None:
        self.settings = settings
        self.store = store
        self.guardrails = guardrails

    def _fetch_gemini_candidates(
        self,
        count: int,
        existing_titles: list[str],
    ) -> list[dict[str, Any]]:
        api_key = self.settings.resolve_secret("gemini_api_key")
        if not api_key:
            return []
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore

            # Free RSS headlines provide real dated source URLs without paid Search Grounding!
            rss_items = _fetch_free_rss_inspiration()
            self.guardrails.check_and_record_spend("llm", 0.0)
            client = genai.Client(api_key=api_key)
            avoid_block = "\n".join(f"- {t}" for t in existing_titles[-25:]) or "- (none yet)"
            rss_block = "\n".join(
                f"- [{it['source']}] {it['title']} ({it['url']})" for it in rss_items
            ) or "- https://photographylife.com/learn-photography (Photography Life)"

            prompt = f"""
You are a creative photography researcher for "{self.settings.brand_name}".
Propose {count} BRAND-NEW, creative, non-tutorial photography storytelling explainer topics
for beginners aged 18-35 using metaphor, story, and emotion (camera settings as characters,
light moods, optical illusions, composition as a game, photography myths broken).

NEVER repeat or paraphrase any of these already-used topics:
{avoid_block}

Recent photography inspiration & real reference URLs you may cite:
{rss_block}

Return ONLY a valid JSON array of {count} objects. Each object MUST have:
- title (string, punchy editorial headline)
- metaphor_angle (string, vivid 1-2 sentence visual metaphor)
- category (string)
- hook_style ("metaphor_reframe" | "myth_bust" | "time_paradox" | "emotion_question")
- suggested_templates (array of 3 strings prioritizing: story_frame, before_after, stat_punch; ONLY include aperture_iris, shutter_curtain, light_prism, thirds_grid, focal_depth, or exposure_meter if the topic literally teaches that exact camera mechanic)
- originality_score (float 7.0-9.9)
- search_demand_score (float 7.0-9.9)
- visual_metaphor_score (float 7.0-9.9)
- factual_anchors (array of 1-2 accurate photography physics statements)
- source_urls (array of 1-2 objects with keys "url" and "title" using real photography reference URLs from above or cambridgeincolour.com / photographylife.com)
"""
            resp = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.8,
                ),
            )
            raw = resp.text or "[]"
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, list) else []
        except Exception as exc:
            logger.warning("Gemini topic research unavailable (%s); falling back to curated bank.", exc)
            return []

    def run(self, max_new_topics: int = 4) -> list[Topic]:
        self.guardrails.assert_system_enabled()
        weights = self.store.get_ranking_weights()
        existing = self.store.list_topics()
        lf_titles: list[tuple[str, set[str]]] = []
        lf_topics_file = self.settings.local_data_dir / "longform_topics.json"
        if lf_topics_file.exists():
            try:
                raw_lf = json.loads(lf_topics_file.read_text(encoding="utf-8"))
                for item in raw_lf.values() if isinstance(raw_lf, dict) else []:
                    if isinstance(item, dict) and item.get("title"):
                        lf_titles.append((slugify(str(item["title"])), set(extract_tokens(str(item["title"])))))
            except Exception:
                pass
        existing_ids = {t.topic_id for t in existing}
        existing_token_sets = [set(t.embedding_tokens) for t in existing]
        existing_titles = [t.title for t in existing]

        # Prioritize fresh Gemini + free RSS topics when GEMINI_API_KEY is configured, then curated bank
        candidates = self._fetch_gemini_candidates(max_new_topics + 2, existing_titles)
        candidates.extend(CURATED_TOPIC_BANK)

        saved: list[Topic] = []
        now = utc_now()

        for cand in candidates:
            title = str(cand.get("title", "")).strip()
            if not title:
                continue
            slug = slugify(title)
            topic_id = hashlib.sha256(slug.encode("utf-8")).hexdigest()[:16]
            tokens = extract_tokens(f"{title} {cand.get('metaphor_angle', '')}")
            token_set = set(tokens)

            title_tokens = set(extract_tokens(title))
            if any(
                slug == lf_slug
                or jaccard_similarity(title_tokens, lf_tok) >= 0.50
                or jaccard_similarity(token_set, lf_tok) >= 0.50
                for lf_slug, lf_tok in lf_titles
            ):
                logger.info("Dedup skipped Shorts topic overlapping LONG_FORM queue: %s", title)
                continue
            if topic_id in existing_ids:
                logger.info("Dedup skipped exact topic: %s", title)
                continue
            if any(jaccard_similarity(token_set, prev) >= 0.65 for prev in existing_token_sets):
                logger.info("Dedup skipped near-duplicate topic: %s", title)
                continue

            sources = [
                SourceRef(url=s["url"], title=s.get("title", "Photography Reference"), fetched_at=now)
                for s in cand.get("source_urls", [])
                if isinstance(s, dict) and s.get("url")
            ]
            if not sources:
                sources = [
                    SourceRef(
                        url="https://photographylife.com/learn-photography",
                        title="Photography Life — Photography Fundamentals",
                        fetched_at=now,
                    )
                ]

            valid_tpls = [
                t for t in cand.get("suggested_templates", [])
                if t in {
                    "story_frame", "before_after", "stat_punch",
                    "aperture_iris", "shutter_curtain", "light_prism",
                    "thirds_grid", "focal_depth", "exposure_meter",
                }
            ] or ["story_frame", "before_after", "stat_punch"]

            score = compute_composite_score(
                originality=float(cand.get("originality_score", 8.5)),
                search_demand=float(cand.get("search_demand_score", 8.2)),
                visual_metaphor=float(cand.get("visual_metaphor_score", 8.8)),
                suggested_templates=valid_tpls,
                hook_style=str(cand.get("hook_style", "metaphor_reframe")),
                weights=weights,
            )

            topic = Topic(
                topic_id=topic_id,
                slug=slug,
                title=title,
                metaphor_angle=str(cand.get("metaphor_angle", title)),
                category=str(cand.get("category", "photography_story")),
                hook_style=str(cand.get("hook_style", "metaphor_reframe")),
                suggested_templates=valid_tpls,
                originality_score=min(10.0, max(0.0, float(cand.get("originality_score", 8.5)))),
                search_demand_score=min(10.0, max(0.0, float(cand.get("search_demand_score", 8.2)))),
                visual_metaphor_score=min(10.0, max(0.0, float(cand.get("visual_metaphor_score", 8.8)))),
                composite_score=score,
                embedding_tokens=tokens,
                source_urls=sources,
                factual_anchors=list(cand.get("factual_anchors", [])),
                pipeline_type="SHORT_FORM",
                status="NEW",
            )
            self.store.save_topic(topic)
            existing_ids.add(topic_id)
            existing_token_sets.append(token_set)
            saved.append(topic)

            if len(saved) >= max_new_topics:
                break

        saved.sort(key=lambda t: t.composite_score, reverse=True)
        logger.info("Research Agent saved %d deduplicated topics.", len(saved))
        return saved
