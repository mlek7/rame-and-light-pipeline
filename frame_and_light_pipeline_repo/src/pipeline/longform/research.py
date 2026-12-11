"""Long-form documentary researcher: famous photographers, history of photography & Wikimedia PD fetcher."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any

import httpx

from pipeline.agents.research import extract_tokens, jaccard_similarity, slugify
from pipeline.config import PipelineSettings
from pipeline.longform.models import ArchivalImage, LongFormTopic
from pipeline.ops.guardrails import Guardrails
from pipeline.state.models import SourceRef, utc_now

logger = logging.getLogger(__name__)

LONGFORM_TOPIC_BANK: list[dict[str, Any]] = [
    {
        "title": "The 8-Hour Photograph: How the First Photo in History Was Born",
        "era": "1826 — DAWN OF PHOTOGRAPHY",
        "subject_type": "history",
        "summary": "From ancient camera obscura rooms to Nicéphore Niépce's 1826 bitumen-coated pewter plate in France—the wild physics that finally trapped a shadow permanently.",
        "wikimedia_queries": ["View from the Window at Le Gras", "Camera obscura Kircher engraving", "Daguerreotype camera", "Louis Daguerre"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/View_from_the_Window_at_Le_Gras", "title": "View from the Window at Le Gras (1826)"},
            {"url": "https://en.wikipedia.org/wiki/History_of_photography", "title": "History of Photography"},
        ],
    },
    {
        "title": "Henri Cartier-Bresson and the Geometry of the Decisive Moment",
        "era": "1932–1952 — STREET CINEMA",
        "subject_type": "photographer",
        "summary": "How a 35mm Leica, painter's geometry, and obsessive patience turned fleeting street chaos into timeless visual poetry.",
        "wikimedia_queries": ["Leica I camera", "Paris street 1930s photography", "35mm film strip", "Henri Cartier-Bresson"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/Henri_Cartier-Bresson", "title": "Henri Cartier-Bresson"},
        ],
    },
    {
        "title": "Ansel Adams and the Zone System: How He Sculpted Light in the Darkroom",
        "era": "1940 — MASTER OF TONALITY",
        "subject_type": "photographer",
        "summary": "Ansel Adams didn't just click a shutter—he treated the negative like a musical score and the darkroom print like a live performance.",
        "wikimedia_queries": ["Ansel Adams Yosemite", "Ansel Adams Tetons Snake River", "Large format view camera", "Darkroom enlarger"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/Ansel_Adams", "title": "Ansel Adams"},
            {"url": "https://en.wikipedia.org/wiki/Zone_System", "title": "The Zone System"},
        ],
    },
    {
        "title": "Vivian Maier: The Secret Nanny Who Left 150,000 Unseen Masterpieces",
        "era": "1951–1990 — HIDDEN ARCHIVE",
        "subject_type": "photographer",
        "summary": "Discovered in a $380 Chicago storage auction box, Vivian Maier's Rolleiflex negatives rewrote twentieth-century street photography overnight.",
        "wikimedia_queries": ["Rolleiflex twin lens reflex camera", "Chicago street 1950s", "Medium format 120 film", "Vintage street photography"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/Vivian_Maier", "title": "Vivian Maier"},
        ],
    },
    {
        "title": "Dorothea Lange and the Photograph That Changed America",
        "era": "1936 — DOCUMENTARY POWER",
        "subject_type": "photographer",
        "summary": "How a ten-minute detour into a California pea-pickers camp created Migrant Mother—and proved a single frame can move an entire nation.",
        "wikimedia_queries": ["Dorothea Lange Migrant Mother", "Dorothea Lange camera", "Farm Security Administration photography", "Graflex camera"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/Dorothea_Lange", "title": "Dorothea Lange"},
            {"url": "https://en.wikipedia.org/wiki/Migrant_Mother", "title": "Migrant Mother (1936)"},
        ],
    },
    {
        "title": "You Press the Button, We Do the Rest: How Kodak Gave Cameras to Everyone",
        "era": "1888 — DEMOCRATIZING LIGHT",
        "subject_type": "history",
        "summary": "Before George Eastman's 1888 roll-film box, photography required glass plates and portable chemistry labs. Kodak turned memory-keeping into a human habit.",
        "wikimedia_queries": ["Kodak No 1 camera 1888", "George Eastman", "Kodak Brownie camera", "Roll film patent"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/Kodak", "title": "History of Kodak"},
        ],
    },
    {
        "title": "Why Black and White Photography Still Feels More Honest Than Color",
        "era": "CONCEPT — VISUAL PSYCHOLOGY",
        "subject_type": "concept",
        "summary": "Strip color from a frame and the brain stops naming objects—it starts reading pure light, texture, geometry, and human emotion.",
        "wikimedia_queries": ["Chiaroscuro shadow photography", "Black and white architectural shadow", "Silver gelatin print", "High contrast monochrome street"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/Monochrome_photography", "title": "Monochrome Photography"},
        ],
    },
    {
        "title": "The 1975 Prototype That Killed Film: Inside the First Digital Camera",
        "era": "1975 — DIGITAL REVOLUTION",
        "subject_type": "history",
        "summary": "Built inside Kodak from spare parts and a cassette tape recorder, Steven Sasson's 8-pound, 0.01-megapixel invention predicted the smartphone era fifty years early.",
        "wikimedia_queries": ["First digital camera 1975 Kodak", "CCD image sensor", "Digital SLR sensor", "Vintage film camera collection"],
        "source_urls": [
            {"url": "https://en.wikipedia.org/wiki/Steven_Sasson", "title": "Steven Sasson — First Digital Camera"},
        ],
    },
]


def fetch_wikimedia_archival_image(query: str, dest_dir: Path, filename: str) -> ArchivalImage | None:
    """Fetch a verified, public-domain / CC archival photograph from Wikimedia Commons ($0.00)."""
    if not query.strip():
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "FrameAndLightDocumentaryBot/1.0 (https://github.com/mlek7/rame-and-light-pipeline)"}
    try:
        resp = httpx.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": "6",  # File: namespace
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrlimit": "6",
                "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata",
                "iiurlwidth": "1280",
            },
            headers=headers,
            timeout=15.0,
        )
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
        for page in pages.values():
            title_lc = str(page.get("title", "")).lower()
            if any(bad in title_lc for bad in ("concert", "live_", "live ", "band", "singer", "album", "guitar", "festival")):
                continue
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime", ""))
            if mime not in {"image/jpeg", "image/png"}:
                continue
            width = int(info.get("width", 0))
            if width < 500:
                continue
            img_url = info.get("thumburl") or info.get("url")
            if not img_url:
                continue

            extmeta = info.get("extmetadata", {})
            lic = (extmeta.get("LicenseShortName", {}) or {}).get("value", "Wikimedia Commons")
            artist_raw = (extmeta.get("Artist", {}) or {}).get("value", "")
            artist = re.sub(r"<[^>]+>", "", artist_raw).strip()[:60]
            attribution = f"{artist} — {lic}" if artist else f"Wikimedia Commons ({lic})"

            img_resp = httpx.get(img_url, headers=headers, timeout=20.0, follow_redirects=True)
            img_resp.raise_for_status()
            out_path = dest_dir / f"{filename}.jpg"
            out_path.write_bytes(img_resp.content)
            return ArchivalImage(
                local_path=str(out_path),
                source_url=str(info.get("descriptionurl") or img_url),
                title=str(page.get("title", query)).replace("File:", ""),
                attribution=attribution,
            )
    except Exception as exc:
        logger.debug("Wikimedia lookup failed for %r: %s", query, exc)
    return None


def score_longform_topic(item: dict[str, Any]) -> tuple[float, float, float, float]:
    """Score documentary candidates on originality, source reliability, and archival visual potential."""
    sources = item.get("source_urls") or []
    queries = item.get("wikimedia_queries") or []
    src_score = min(10.0, 6.5 + len(sources) * 1.5)
    vis_score = min(10.0, 6.5 + len(queries) * 0.85)
    orig_score = 9.0 if item.get("subject_type") in {"history", "photographer"} else 8.4
    composite = round(orig_score * 0.40 + src_score * 0.30 + vis_score * 0.30, 3)
    return orig_score, src_score, vis_score, composite


def is_near_duplicate_longform(title: str, existing: list[LongFormTopic], threshold: float = 0.60) -> bool:
    cand_slug = slugify(title)
    cand_tokens = set(extract_tokens(title))
    for ex in existing:
        if ex.slug == cand_slug:
            return True
        if cand_tokens and jaccard_similarity(cand_tokens, set(extract_tokens(ex.title))) > threshold:
            return True
    return False


class LongFormResearcher:
    def __init__(self, settings: PipelineSettings, guardrails: Guardrails, data_dir: Path) -> None:
        self.settings = settings
        self.guardrails = guardrails
        self.topics_file = data_dir / "longform_topics.json"

    def _load_topics(self) -> dict[str, LongFormTopic]:
        if not self.topics_file.exists():
            return {}
        raw = json.loads(self.topics_file.read_text(encoding="utf-8"))
        return {k: LongFormTopic.model_validate(v) for k, v in raw.items()}

    def _save_topics(self, topics: dict[str, LongFormTopic]) -> None:
        self.topics_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {k: v.model_dump(mode="json") for k, v in topics.items()}
        self.topics_file.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    def mark_produced(self, topic_id: str) -> None:
        topics = self._load_topics()
        if topic_id in topics:
            topics[topic_id].status = "PRODUCED"
            self._save_topics(topics)

    def _generate_gemini_topics(self, existing_titles: list[str], count: int = 4) -> list[dict[str, Any]]:
        api_key = self.settings.resolve_secret("gemini_api_key")
        if not api_key:
            return []
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore

            self.guardrails.check_and_record_spend("llm", 0.0)
            client = genai.Client(api_key=api_key)
            avoid = "\n".join(f"- {t}" for t in existing_titles[-30:]) or "- (none)"
            prompt = f"""
Propose {count} captivating 5-minute YouTube documentary topics for "Frame & Light" about:
- Famous photographers throughout history (e.g., Saul Leiter, Fan Ho, Gordon Parks, Robert Capa, Diane Arbus, Ernst Haas, Imogen Cunningham)
- Milestones in the history of photography (e.g., Kodachrome, Polaroid instant film, 35mm Leica revolution, Lumière Autochrome color)
- Deep visual concepts (e.g., Gestalt composition, Rembrandt chiaroscuro, color psychology in street photography)

NEVER repeat any of these existing topics:
{avoid}

Return ONLY a JSON array of {count} objects with keys:
- title (compelling documentary title < 85 chars)
- era (short badge like "1957 — COLOR STREET PIONEER")
- subject_type ("photographer" | "history" | "concept")
- summary (2 sentence pitch)
- wikimedia_queries (array of 4 short search terms likely to find public-domain historical photos on Wikimedia Commons)
- source_urls (array of 1-2 objects with "url" and "title", e.g. Wikipedia links)
"""
            resp = client.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.8),
            )
            parsed = json.loads(resp.text or "[]")
            return parsed if isinstance(parsed, list) else []
        except Exception as exc:
            logger.warning("Gemini long-form research unavailable (%s); using curated archive.", exc)
            return []

    def get_next_topic(self) -> LongFormTopic:
        topics = self._load_topics()
        for t in topics.values():
            if t.status == "NEW":
                return t

        existing_titles = [t.title for t in topics.values()]
        candidates = list(LONGFORM_TOPIC_BANK)
        # Once curated classics are mostly used (or if API key is present), append fresh Gemini topics
        candidates.extend(self._generate_gemini_topics(existing_titles, count=4))

        now = utc_now()
        added: list[LongFormTopic] = []
        for cand in candidates:
            title = str(cand.get("title", "")).strip()
            if not title:
                continue
            slug = slugify(title)
            tid = hashlib.sha256(slug.encode("utf-8")).hexdigest()[:16]
            if tid in topics:
                continue
            sources = [
                SourceRef(url=s["url"], title=s.get("title", title), fetched_at=now)
                for s in cand.get("source_urls", [])
                if isinstance(s, dict) and s.get("url")
            ]
            topic = LongFormTopic(
                topic_id=tid,
                slug=slug,
                title=title,
                era=str(cand.get("era", "PHOTOGRAPHY HISTORY")),
                subject_type=cand.get("subject_type", "history")
                if cand.get("subject_type") in {"photographer", "history", "concept"}
                else "history",
                summary=str(cand.get("summary", title)),
                wikimedia_queries=list(cand.get("wikimedia_queries", [title])),
                source_urls=sources,
                status="NEW",
            )
            topics[tid] = topic
            added.append(topic)

        self._save_topics(topics)
        if not added:
            raise RuntimeError("No new long-form photography topics available.")
        return added[0]
