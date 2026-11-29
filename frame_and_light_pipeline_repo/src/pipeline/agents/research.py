"""Research Agent: web-grounded photography storytelling topic discovery, ranking, and deduplication."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

from pipeline.config import PipelineSettings
from pipeline.ops.guardrails import Guardrails
from pipeline.state.models import RankingWeights, SourceRef, Topic, utc_now
from pipeline.state.store import StateStore

logger = logging.getLogger(__name__)

STOPWORDS = {
    "the", "a", "an", "is", "are", "of", "to", "in", "for", "and", "or", "your",
    "why", "how", "what", "with", "that", "this", "as", "by", "from", "you", "it",
}

CURATED_TOPIC_BANK: list[dict[str, Any]] = [
    {
        "title": "Shutter Speed Is Not a Setting — It Is a Time Machine",
        "metaphor_angle": "Treat shutter speed as a slice of time: 1/1000s freezes a falling raindrop into glass, while 1/4s lets motion paint silk across the frame.",
        "category": "camera_settings_as_characters",
        "hook_style": "time_paradox",
        "suggested_templates": ["shutter_curtain", "aperture_iris", "exposure_meter"],
        "originality_score": 9.3,
        "search_demand_score": 8.6,
        "visual_metaphor_score": 9.6,
        "factual_anchors": [
            "Faster shutter speeds such as 1/1000s reduce exposure duration to freeze fast motion.",
            "Slower shutter speeds such as 1/4s record subject movement across the sensor as motion blur.",
        ],
        "source_urls": [
            {
                "url": "https://photographylife.com/what-is-shutter-speed-in-photography",
                "title": "Photography Life — Understanding Shutter Speed",
            },
            {
                "url": "https://www.cambridgeincolour.com/tutorials/camera-shutter-speed.htm",
                "title": "Cambridge in Colour — Camera Shutter Speed",
            },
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
            {
                "url": "https://www.cambridgeincolour.com/tutorials/depth-of-field.htm",
                "title": "Cambridge in Colour — Depth of Field",
            },
            {
                "url": "https://photographylife.com/what-is-aperture-in-photography",
                "title": "Photography Life — What Is Aperture",
            },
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
            {
                "url": "https://www.adobe.com/creativecloud/photography/discover/rule-of-thirds.html",
                "title": "Adobe — Rule of Thirds in Photography",
            }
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
            {
                "url": "https://www.cambridgeincolour.com/tutorials/natural-light-photography.htm",
                "title": "Cambridge in Colour — Natural Light Photography",
            }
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

    def _fetch_gemini_candidates(self, count: int) -> list[dict[str, Any]]:
        api_key = self.settings.resolve_secret("gemini_api_key")
        if not api_key or self.settings.dry_run:
            return []
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore

            # Gemini API free tier is $0.00; log $0 spend so guardrails track call count
            self.guardrails.check_and_record_spend("search", 0.0)
            client = genai.Client(api_key=api_key)
            prompt = (
                f"Research {count} creative, non-tutorial photography storytelling video topics "
                "for beginners aged 18-35 using metaphor, emotion, and optical truth (e.g. camera "
                "settings as characters, shutter speed as time travel, light moods, myths broken). "
                "Return ONLY a JSON array where each object has: title, metaphor_angle, category, "
                "hook_style (metaphor_reframe|myth_bust|time_paradox|emotion_question), "
                "suggested_templates (subset of aperture_iris, shutter_curtain, light_prism, "
                "thirds_grid, focal_depth, exposure_meter), originality_score (0-10), "
                "search_demand_score (0-10), visual_metaphor_score (0-10), factual_anchors (list), "
                "and source_urls (list of {url, title})."
            )
            resp = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.7,
                ),
            )
            raw = resp.text or "[]"
            match = re.search(r"\[.*\]", raw, flags=re.DOTALL)
            return json.loads(match.group(0)) if match else []
        except Exception as exc:
            logger.warning("Gemini grounded search unavailable (%s); falling back to curated bank.", exc)
            return []

    def run(self, max_new_topics: int = 4) -> list[Topic]:
        self.guardrails.assert_system_enabled()
        weights = self.store.get_ranking_weights()
        existing = self.store.list_topics()
        existing_ids = {t.topic_id for t in existing}
        existing_token_sets = [set(t.embedding_tokens) for t in existing]

        candidates = self._fetch_gemini_candidates(max_new_topics + 2)
        if not candidates:
            candidates = list(CURATED_TOPIC_BANK)

        saved: list[Topic] = []
        now = utc_now()

        for cand in candidates:
            title = str(cand["title"]).strip()
            slug = slugify(title)
            topic_id = hashlib.sha256(slug.encode("utf-8")).hexdigest()[:16]
            tokens = extract_tokens(f"{title} {cand.get('metaphor_angle', '')}")
            token_set = set(tokens)

            # Strict exact + semantic deduplication
            if topic_id in existing_ids:
                logger.info("Dedup skipped exact topic: %s", title)
                continue
            if any(jaccard_similarity(token_set, prev) >= 0.65 for prev in existing_token_sets):
                logger.info("Dedup skipped near-duplicate topic: %s", title)
                continue

            sources = [
                SourceRef(url=s["url"], title=s["title"], fetched_at=now)
                for s in cand.get("source_urls", [])
                if s.get("url")
            ]
            if not sources:
                continue

            score = compute_composite_score(
                originality=float(cand.get("originality_score", 8.0)),
                search_demand=float(cand.get("search_demand_score", 8.0)),
                visual_metaphor=float(cand.get("visual_metaphor_score", 8.5)),
                suggested_templates=list(cand.get("suggested_templates", ["aperture_iris"])),
                hook_style=str(cand.get("hook_style", "metaphor_reframe")),
                weights=weights,
            )

            topic = Topic(
                topic_id=topic_id,
                slug=slug,
                title=title,
                metaphor_angle=str(cand["metaphor_angle"]),
                category=str(cand.get("category", "photography_story")),
                hook_style=str(cand.get("hook_style", "metaphor_reframe")),
                suggested_templates=list(cand.get("suggested_templates", ["aperture_iris"])),
                originality_score=float(cand.get("originality_score", 8.0)),
                search_demand_score=float(cand.get("search_demand_score", 8.0)),
                visual_metaphor_score=float(cand.get("visual_metaphor_score", 8.5)),
                composite_score=score,
                embedding_tokens=tokens,
                source_urls=sources,
                factual_anchors=list(cand.get("factual_anchors", [])),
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
