"""Topic-matched, aspect-matched, AI-curated photography fetcher ($0.00): Pexels (optional) + Wikimedia Quality Images + Openverse + Gemini Vision selector."""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

USER_AGENT = "FrameAndLightDocumentaryBot/2.0 (https://github.com/mlek7/rame-and-light-pipeline)"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

BAD_TITLE_WORDS = (
    "concert", "live_", "live ", "band", "singer", "album", "guitar", "festival",
    "logo", "icon", "diagram", "chart", "map", "flag", "screenshot", "meme",
    "clipart", "vector", "poster", "flyer", "banner", "watermark", "selfie",
    "beer", "menorah", "motorcycle", "brough", "laptop", "computer", "skate",
    "manual", "train_bogie", "bogie", "spring_time", "rusty", "car_interior",
)


@dataclass
class FetchedPhoto:
    local_path: str
    source_url: str
    title: str
    attribution: str
    provider: str


@dataclass
class _Candidate:
    img_url: str
    thumb_url: str
    source_url: str
    title: str
    attribution: str
    provider: str
    width: int
    height: int
    score: int
    use_browser_ua: bool = False


def is_valid_image_bytes(data: bytes) -> bool:
    if len(data) < 8_000:
        return False
    return (
        data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"\x89PNG\r\n\x1a\n")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def _is_clean_title(title: str) -> bool:
    lc = title.lower()
    return not any(bad in lc for bad in BAD_TITLE_WORDS)


def _aspect_ok(width: int, height: int, orientation: str | None) -> bool:
    if width < 640 or height < 420:
        return False
    ratio = width / max(1, height)
    if orientation == "wide":
        # Match 3:2 / 16:9 horizontal gallery frames without cropping subjects
        return 1.22 <= ratio <= 1.95
    if orientation == "tall":
        return 0.55 <= ratio <= 0.95
    return 0.85 <= ratio <= 1.95


def _relevance_score(title: str, query: str) -> int:
    stop = {"the", "and", "for", "with", "photo", "photography", "dramatic", "cinematic", "editorial", "warm", "moody"}
    q_tokens = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) >= 3 and w not in stop}
    t_tokens = set(re.findall(r"[a-z0-9]+", title.lower()))
    return len(q_tokens & t_tokens)


def _search_pexels(query: str, *, used_urls: set[str], orientation: str | None) -> list[_Candidate]:
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key:
        return []
    params: dict[str, Any] = {"query": query, "per_page": 8}
    if orientation == "wide":
        params["orientation"] = "landscape"
    elif orientation == "tall":
        params["orientation"] = "portrait"
    try:
        resp = httpx.get(
            "https://api.pexels.com/v1/search",
            params=params,
            headers={"Authorization": api_key, "User-Agent": USER_AGENT},
            timeout=12.0,
        )
        if not resp.is_success:
            return []
        out: list[_Candidate] = []
        for p in resp.json().get("photos", []):
            src = p.get("src") or {}
            img_url = str(src.get("large2x") or src.get("large") or "")
            if not img_url or img_url in used_urls:
                continue
            w, h = int(p.get("width", 0)), int(p.get("height", 0))
            if not _aspect_ok(w, h, orientation):
                continue
            title = str(p.get("alt") or query)[:80]
            out.append(
                _Candidate(
                    img_url=img_url,
                    thumb_url=str(src.get("medium") or img_url),
                    source_url=str(p.get("url") or img_url),
                    title=title,
                    attribution=f"{p.get('photographer', 'Pexels')} — Pexels",
                    provider="pexels",
                    width=w,
                    height=h,
                    score=_relevance_score(title, query) + 5,
                    use_browser_ua=True,
                )
            )
        return out
    except Exception:
        return []


def _search_wikimedia(
    query: str,
    *,
    used_urls: set[str],
    orientation: str | None,
    quality_only: bool = True,
    allow_historical_engraving: bool = False,
) -> list[_Candidate]:
    search_str = (
        f"{query} incategory:Quality_images filetype:bitmap"
        if quality_only
        else f"{query} filetype:bitmap"
    )
    try:
        resp = httpx.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": search_str,
                "gsrlimit": "12",
                "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata",
                "iiurlwidth": "1280",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=14.0,
        )
        if not resp.is_success:
            return []
        pages = list(resp.json().get("query", {}).get("pages", {}).values())
    except Exception:
        return []

    out: list[_Candidate] = []
    for page in pages:
        title = str(page.get("title", "")).replace("File:", "")
        if not allow_historical_engraving and not _is_clean_title(title):
            continue
        if any(b in title.lower() for b in ("concert", "live_", "live ", "band", "singer", "album", "guitar", "brough")):
            continue
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        if str(info.get("mime", "")) not in {"image/jpeg", "image/png"}:
            continue
        w, h = int(info.get("width", 0)), int(info.get("height", 0))
        if not _aspect_ok(w, h, orientation):
            continue
        img_url = str(info.get("thumburl") or info.get("url") or "")
        if not img_url or img_url in used_urls:
            continue

        rel = _relevance_score(title, query)
        if rel == 0:
            desc_raw = (info.get("extmetadata", {}).get("ImageDescription", {}) or {}).get("value", "")
            desc_clean = re.sub(r"<[^>]+>", " ", str(desc_raw))
            rel = _relevance_score(desc_clean, query)
        if rel == 0:
            continue

        extmeta = info.get("extmetadata", {})
        lic = (extmeta.get("LicenseShortName", {}) or {}).get("value", "Wikimedia Commons")
        artist_raw = (extmeta.get("Artist", {}) or {}).get("value", "")
        artist = re.sub(r"<[^>]+>", "", artist_raw).strip()[:55]
        attribution = f"{artist} — {lic}" if artist else f"Wikimedia Commons ({lic})"
        out.append(
            _Candidate(
                img_url=img_url,
                thumb_url=img_url.replace("/1280px-", "/400px-") if "/1280px-" in img_url else img_url,
                source_url=str(info.get("descriptionurl") or img_url),
                title=title[:80],
                attribution=attribution,
                provider="wikimedia_qi" if quality_only else "wikimedia",
                width=w,
                height=h,
                score=rel + (3 if quality_only else 0),
                use_browser_ua=False,
            )
        )
    out.sort(key=lambda c: c.score, reverse=True)
    return out


def _search_openverse(query: str, *, used_urls: set[str], orientation: str | None) -> list[_Candidate]:
    params: dict[str, str] = {
        "q": query,
        "page_size": "15",
        "category": "photograph",
        "mature": "false",
    }
    if orientation in {"tall", "wide", "square"}:
        params["aspect_ratio"] = orientation
    try:
        resp = httpx.get(
            "https://api.openverse.org/v1/images/",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=13.0,
        )
        if not resp.is_success:
            return []
        results = resp.json().get("results") or []
    except Exception:
        return []

    out: list[_Candidate] = []
    for item in results:
        img_url = str(item.get("url") or "")
        if not img_url or img_url in used_urls:
            continue
        if any(ext in img_url.lower() for ext in (".svg", ".gif", ".tif", ".tiff", ".pdf")):
            continue
        title = str(item.get("title") or "")
        if not title or not _is_clean_title(title):
            continue
        w, h = int(item.get("width") or 0), int(item.get("height") or 0)
        if not _aspect_ok(w, h, orientation):
            continue
        rel = _relevance_score(title, query)
        if rel == 0:
            # Require at least one keyword match in title or tags so off-topic Flickr uploads don't sneak in
            tag_text = " ".join(str(t.get("name", "")) for t in (item.get("tags") or []) if isinstance(t, dict))
            rel = _relevance_score(tag_text, query)
            if rel == 0:
                continue

        creator = str(item.get("creator") or "").strip()[:50]
        lic = str(item.get("license") or "CC").upper()
        attribution = f"{creator} — {lic}" if creator else f"Openverse ({lic})"
        out.append(
            _Candidate(
                img_url=img_url,
                thumb_url=str(item.get("thumbnail") or img_url),
                source_url=str(item.get("foreign_landing_url") or img_url),
                title=title[:80],
                attribution=attribution,
                provider="openverse",
                width=w,
                height=h,
                score=rel,
                use_browser_ua=True,
            )
        )
    out.sort(key=lambda c: c.score, reverse=True)
    return out


def _download_candidate(cand: _Candidate) -> bytes | None:
    ua = BROWSER_UA if cand.use_browser_ua else USER_AGENT
    for url, header_ua in ((cand.img_url, ua), (cand.thumb_url, USER_AGENT)):
        if not url:
            continue
        try:
            r = httpx.get(url, headers={"User-Agent": header_ua}, timeout=14.0, follow_redirects=True)
            if r.is_success and is_valid_image_bytes(r.content):
                return r.content
        except Exception:
            continue
    return None


PROMPT_STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "for", "with", "without", "from", "into", "onto", "over", "under",
    "in", "on", "at", "by", "of", "to", "as", "is", "are", "was", "were", "be", "been", "being", "that", "this",
    "these", "those", "it", "its", "their", "your", "our", "his", "her", "who", "which", "where", "when", "why",
    "how", "very", "more", "most", "same", "exact", "every", "single", "just", "only", "real", "true", "clean",
    "photo", "photograph", "photography", "picture", "image", "frame", "shot", "scene", "visual", "view", "look",
    "dramatic", "cinematic", "editorial", "award", "winning", "photorealistic", "realistic", "authentic", "natural",
    "moody", "mood", "tone", "style", "aesthetic", "composition", "framing", "lighting", "direction", "effect",
    "contrast", "flat", "rich", "deep", "warm", "cool", "soft", "harsh", "bright", "dark", "unflattering",
    "showing", "captured", "taken", "using", "featuring", "looking", "making", "turning", "creating", "feeling",
    "35mm", "leica", "angle", "low", "high", "wide", "close",
    "after", "before", "versus", "vs", "person", "people", "subject",
}


def extract_search_keywords(query: str, max_words: int = 3) -> str:
    """Distill a verbose 15-30 word AI image prompt into 2-3 crisp photographic search nouns."""
    cleaned = re.sub(r"[^\w\s\-']", " ", query.lower())
    tokens = re.findall(r"[a-z]{3,}", cleaned)
    keywords: list[str] = []
    seen_tok: set[str] = set()
    for tok in tokens:
        if tok in PROMPT_STOP_WORDS or tok in seen_tok:
            continue
        seen_tok.add(tok)
        keywords.append(tok)
        if len(keywords) >= max_words:
            break
    if not keywords:
        fallback = [t for t in tokens if len(t) >= 3][:max_words]
        return " ".join(fallback)
    return " ".join(keywords)


def _pick_best_with_gemini_vision(
    candidates: list[tuple[_Candidate, bytes]],
    scene_context: str,
    api_key: str | None,
    *,
    min_match_score: int = 7,
) -> int | None:
    """Strict Gemini Vision art director: scores candidates 0-10 and REJECTS all (returns None) if none genuinely match the script."""
    if not candidates:
        return None
    if not api_key:
        return 0
    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        client = genai.Client(api_key=api_key)
        parts: list[Any] = [
            f"""You are a strict documentary photography director verifying images for a scene about: "{scene_context}".
Review these {len(candidates)} candidate photograph(s) (indexed 0 to {len(candidates) - 1}).
Rules:
1. Score how accurately the best candidate depicts "{scene_context}" from 0 to 10 (era, subject, lighting, visual concept).
2. REJECT any off-topic photo, wrong historical era (e.g., modern cars/neon for 19th-century history), text/watermarks, or irrelevant objects.
3. If NO candidate scores >= {min_match_score}, return {{"best_index": -1, "match_score": 0, "reason": "none match"}}.
Return ONLY JSON: {{"best_index": 0, "match_score": 8, "reason": "short explanation"}}"""
        ]
        for idx, (cand, raw_bytes) in enumerate(candidates):
            mime = "image/png" if raw_bytes.startswith(b"\x89PNG") else "image/jpeg"
            parts.append(f"Candidate {idx} ({cand.title}):")
            parts.append(types.Part.from_bytes(data=raw_bytes, mime_type=mime))

        resp = client.models.generate_content(
            model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            contents=parts,
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1),
        )
        parsed = json.loads(resp.text or "{}")
        best = int(parsed.get("best_index", -1))
        score = int(parsed.get("match_score", 0))
        if best < 0 or score < min_match_score:
            logger.info(
                "Gemini Vision REJECTED all %d stock candidates for %r (score=%d < %d): %s",
                len(candidates),
                scene_context[:60],
                score,
                min_match_score,
                parsed.get("reason", ""),
            )
            return None
        if 0 <= best < len(candidates):
            return best
    except Exception as exc:
        logger.debug("Gemini Vision photo picker skipped (%s); using top relevance score.", exc)
    return 0


def fetch_topic_photo(
    query: str,
    dest_dir: Path,
    filename: str,
    *,
    used_urls: set[str] | None = None,
    prefer: str = "wikimedia_qi",
    orientation: str | None = "wide",
    allow_historical_engraving: bool = False,
    scene_context: str = "",
    gemini_api_key: str | None = None,
) -> FetchedPhoto | None:
    """Fetch a unique, aspect-matched, visually verified real photograph ($0.00)."""
    clean_q = re.sub(r"[^\w\s\-']", " ", query).strip()
    if not clean_q:
        return None
    seen = used_urls if used_urls is not None else set()
    dest_path = dest_dir / f"{filename}.jpg"
    api_key = gemini_api_key or os.environ.get("GEMINI_API_KEY")

    # Build progressive search terms: if input is a long AI prompt sentence (>4 words), distill crisp keywords first!
    word_count = len(clean_q.split())
    search_tiers: list[str] = []
    if word_count <= 4:
        search_tiers.append(clean_q)
    kw3 = extract_search_keywords(clean_q, max_words=3)
    kw2 = extract_search_keywords(clean_q, max_words=2)
    for tier in (kw3, kw2):
        if tier and tier not in search_tiers:
            search_tiers.append(tier)

    # Gather ranked candidates across free curated photography sources
    pool: list[_Candidate] = []
    for tier_idx, q in enumerate(search_tiers):
        pool.extend(_search_pexels(q, used_urls=seen, orientation=orientation))

        if prefer == "wikimedia":
            pool.extend(_search_wikimedia(q, used_urls=seen, orientation=orientation, quality_only=False, allow_historical_engraving=allow_historical_engraving))
            pool.extend(_search_wikimedia(q, used_urls=seen, orientation=orientation, quality_only=True, allow_historical_engraving=allow_historical_engraving))
            pool.extend(_search_openverse(q, used_urls=seen, orientation=orientation))
        else:
            # Curated peer-reviewed Wikimedia Quality Images FIRST (avoids amateur Flickr noise!)
            pool.extend(_search_wikimedia(q, used_urls=seen, orientation=orientation, quality_only=True))
            pool.extend(_search_openverse(q, used_urls=seen, orientation=orientation))
            pool.extend(_search_wikimedia(q, used_urls=seen, orientation=orientation, quality_only=False))

        if len(pool) >= 2:
            break
        # On the final broadest keyword tier, relax strict orientation filter if still empty
        if not pool and tier_idx == len(search_tiers) - 1:
            pool.extend(_search_wikimedia(q, used_urls=seen, orientation=None, quality_only=True))
            pool.extend(_search_openverse(q, used_urls=seen, orientation=None))

    if not pool:
        return None

    # Deduplicate candidate URLs while keeping highest-scored hits first
    pool.sort(key=lambda c: c.score, reverse=True)
    deduped: list[_Candidate] = []
    seen_cands: set[str] = set()
    for c in pool:
        if c.img_url not in seen_cands:
            seen_cands.add(c.img_url)
            deduped.append(c)

    # Download up to 3 valid candidates if Gemini Vision is available, else just the top valid 1
    target_n = 3 if api_key else 1
    downloaded: list[tuple[_Candidate, bytes]] = []
    for cand in deduped[:8]:
        data = _download_candidate(cand)
        if data is not None:
            downloaded.append((cand, data))
            if len(downloaded) >= target_n:
                break

    if not downloaded:
        return None

    chosen_idx = _pick_best_with_gemini_vision(downloaded, scene_context or clean_q, api_key)
    if chosen_idx is None:
        return None
    best_cand, best_bytes = downloaded[chosen_idx]
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_bytes(best_bytes)
    seen.add(best_cand.img_url)
    return FetchedPhoto(
        local_path=str(dest_path),
        source_url=best_cand.source_url,
        title=best_cand.title,
        attribution=best_cand.attribution,
        provider=best_cand.provider,
    )
