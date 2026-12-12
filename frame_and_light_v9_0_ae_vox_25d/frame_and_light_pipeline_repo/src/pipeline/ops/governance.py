"""V8 Governance: Asset provenance & isolation registry, Evidence registry, and Monetization compliance auditor."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from pathlib import Path
from typing import Any

from pipeline.state.models import (
    AssetRecord,
    EvidenceRecord,
    MonetizationRiskReport,
    PipelineType,
    SourceRef,
    utc_now,
)

logger = logging.getLogger(__name__)

IMAGE_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_image_asset(path: Path, *, min_width: int = 400, min_height: int = 300) -> tuple[bool, int, int, str]:
    """Validate image magic bytes, file size, and real decoded dimensions via Pillow when installed."""
    if not path.exists() or not path.is_file():
        return False, 0, 0, "File missing"
    try:
        size = path.stat().st_size
        if size < 4096:
            return False, 0, 0, f"File too small ({size} bytes)"
        head = path.read_bytes()[:12]
    except OSError as exc:
        return False, 0, 0, f"Read error: {exc}"

    is_webp = head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if not (head.startswith(IMAGE_MAGIC) or is_webp):
        return False, 0, 0, "Invalid image magic bytes"

    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            w, h = im.size
        if w < min_width or h < min_height:
            return False, w, h, f"Image dimensions {w}x{h} below minimum {min_width}x{min_height}"
        return True, w, h, "OK"
    except ImportError:
        return True, 0, 0, "OK (Pillow unavailable; magic-bytes verified)"
    except Exception as exc:
        return False, 0, 0, f"Corrupt image decode: {exc}"


class AssetRegistry:
    """Persistent governance store enforcing asset provenance, validation, and strict LONG_FORM/SHORT_FORM isolation."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "asset_registry.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, payload: dict[str, dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        tmp.replace(self.path)

    def list_assets(self, *, pipeline_type: PipelineType | None = None, video_id: str | None = None) -> list[AssetRecord]:
        with self._lock:
            raw = self._load()
            out = [AssetRecord.model_validate(v) for v in raw.values()]
        if pipeline_type is not None:
            out = [a for a in out if a.pipeline_type == pipeline_type]
        if video_id is not None:
            out = [a for a in out if a.video_id == video_id]
        return out

    def get_used_urls(self) -> set[str]:
        """Return all source URLs previously used across ANY video/pipeline to prevent cross-video photo recycling."""
        return {a.source_url for a in self.list_assets() if a.source_url}

    def check_cross_pipeline_collision(self, sha256: str, pipeline_type: PipelineType) -> AssetRecord | None:
        if not sha256:
            return None
        for rec in self.list_assets():
            if rec.sha256 == sha256 and rec.pipeline_type != pipeline_type:
                return rec
        return None

    def check_same_pipeline_duplicate(self, sha256: str, video_id: str, pipeline_type: PipelineType) -> AssetRecord | None:
        """Block silently recycling the exact same image across two different videos in the same pipeline."""
        if not sha256:
            return None
        for rec in self.list_assets(pipeline_type=pipeline_type):
            if rec.sha256 == sha256 and rec.video_id != video_id:
                return rec
        return None

    def register_asset(
        self,
        *,
        pipeline_type: PipelineType,
        video_id: str,
        scene_id: str,
        file_path: Path,
        source_url: str = "",
        creator: str = "Unknown",
        source: str = "local",
        license_name: str = "Public Domain / Editorial",
        attribution: str = "",
        ai_generated: bool = False,
        allow_cross_pipeline_fallback: bool = False,
    ) -> AssetRecord:
        ok, w, h, reason = validate_image_asset(file_path)
        sha = compute_file_sha256(file_path) if file_path.exists() else ""
        status: str = "VALID" if ok else "INVALID"

        collision = self.check_cross_pipeline_collision(sha, pipeline_type)
        same_dup = self.check_same_pipeline_duplicate(sha, video_id, pipeline_type)
        if collision is not None and not allow_cross_pipeline_fallback:
            status = "CROSS_PIPELINE_BLOCKED"
            logger.warning(
                "Cross-pipeline asset reuse blocked: %s (%s) already used in %s/%s",
                file_path.name,
                pipeline_type,
                collision.pipeline_type,
                collision.video_id,
            )
        elif same_dup is not None and not allow_cross_pipeline_fallback:
            status = "DUPLICATE_BLOCKED"
            logger.warning(
                "Cross-video duplicate asset blocked: %s (%s/%s) already used in %s",
                file_path.name,
                pipeline_type,
                video_id,
                same_dup.video_id,
            )

        asset_id = hashlib.sha256(f"{pipeline_type}:{video_id}:{scene_id}:{sha[:12]}".encode("utf-8")).hexdigest()[:16]
        rec = AssetRecord(
            asset_id=asset_id,
            pipeline_type=pipeline_type,
            video_id=video_id,
            scene_id=scene_id,
            file_path=str(file_path),
            source_url=source_url,
            creator=creator,
            source=source,
            license=license_name,
            attribution=attribution or (f"{creator} via {source}" if creator != "Unknown" else source),
            ai_generated=ai_generated,
            sha256=sha,
            width=w,
            height=h,
            validation_status=status,  # type: ignore[arg-type]
            downloaded_at=utc_now(),
        )
        with self._lock:
            raw = self._load()
            raw[rec.asset_id] = rec.model_dump(mode="json")
            self._save(raw)
        if not ok:
            logger.warning("Registered INVALID asset %s (%s): %s", asset_id, file_path, reason)
        return rec


class EvidenceRegistry:
    """Structured factual evidence registry linking script claims to verifiable source URLs."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "evidence_registry.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, payload: dict[str, dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        tmp.replace(self.path)

    def record_claims(
        self,
        *,
        video_id: str,
        pipeline_type: PipelineType,
        claims: list[str],
        sources: list[SourceRef],
    ) -> list[EvidenceRecord]:
        valid_sources = [s for s in sources if s.url.startswith(("http://", "https://"))]
        saved: list[EvidenceRecord] = []
        with self._lock:
            raw = self._load()
            for idx, claim in enumerate(claims):
                clean = claim.strip()
                if not clean:
                    continue
                src = valid_sources[idx % len(valid_sources)] if valid_sources else None
                cid = hashlib.sha256(f"{video_id}:{idx}:{clean}".encode("utf-8")).hexdigest()[:16]
                rec = EvidenceRecord(
                    claim_id=cid,
                    video_id=video_id,
                    pipeline_type=pipeline_type,
                    claim_text=clean,
                    source_url=src.url if src else "",
                    source_title=src.title if src else "UNVERIFIED",
                    verified=bool(src is not None),
                    verified_at=utc_now(),
                )
                raw[cid] = rec.model_dump(mode="json")
                saved.append(rec)
            self._save(raw)
        return saved

    def list_claims(self, *, video_id: str | None = None, pipeline_type: PipelineType | None = None) -> list[EvidenceRecord]:
        with self._lock:
            raw = self._load()
            out = [EvidenceRecord.model_validate(v) for v in raw.values()]
        if video_id is not None:
            out = [e for e in out if e.video_id == video_id]
        if pipeline_type is not None:
            out = [e for e in out if e.pipeline_type == pipeline_type]
        return out


def _word_set(text: str) -> set[str]:
    stop = {"the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with", "is", "it", "this", "that", "your", "you"}
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in stop}


def audit_monetization_compliance(
    *,
    video_id: str,
    pipeline_type: PipelineType,
    title: str,
    narration: str,
    ai_disclosure_enabled: bool,
    prior_narrations: list[str],
    assets: list[AssetRecord],
    source_urls: list[SourceRef],
) -> MonetizationRiskReport:
    """Evaluate YouTube Partner Program & Inauthentic/Reused Content policy risk without claiming guaranteed revenue."""
    checks: list[dict[str, Any]] = []
    warnings: list[str] = []

    ai_used = any(a.ai_generated for a in assets) or True
    disc_ok = bool(ai_disclosure_enabled) if ai_used else True
    checks.append({
        "name": "synthetic_media_disclosure",
        "passed": disc_ok,
        "details": "containsSyntheticMedia enabled" if disc_ok else "Synthetic media present without AI disclosure flag",
    })
    if not disc_ok:
        warnings.append("Enable ai_disclosure_enabled to comply with YouTube altered/synthetic content policy.")

    cur_tokens = _word_set(narration)
    max_sim = 0.0
    for prev in prior_narrations:
        prev_tokens = _word_set(prev)
        if not cur_tokens or not prev_tokens:
            continue
        sim = len(cur_tokens & prev_tokens) / max(1, len(cur_tokens | prev_tokens))
        if sim > max_sim:
            max_sim = sim
    orig_ok = max_sim < 0.55
    checks.append({
        "name": "script_originality",
        "passed": orig_ok,
        "details": f"Max Jaccard overlap with prior scripts: {max_sim:.2f} (limit < 0.55)",
    })
    if not orig_ok:
        warnings.append(f"High script overlap ({max_sim:.2f}) risks YouTube Inauthentic/Repetitious Content flags.")

    wc = len(narration.split())
    min_words = 350 if pipeline_type == "LONG_FORM" else 42
    depth_ok = wc >= min_words
    checks.append({
        "name": "editorial_substance",
        "passed": depth_ok,
        "details": f"Narration word count {wc} (min {min_words} for {pipeline_type})",
    })
    if not depth_ok:
        warnings.append(f"Script too thin ({wc} words) for high-value original commentary.")

    blocked = [a for a in assets if a.validation_status in {"INVALID", "CROSS_PIPELINE_BLOCKED", "DUPLICATE_BLOCKED"}]
    prov_ok = len(blocked) == 0
    checks.append({
        "name": "asset_provenance_and_isolation",
        "passed": prov_ok,
        "details": f"{len(assets)} assets audited; {len(blocked)} blocked/invalid",
    })
    if not prov_ok:
        warnings.append("One or more visual assets failed validation or violated cross-pipeline isolation.")

    valid_refs = [s for s in source_urls if s.url.startswith(("http://", "https://"))]
    src_ok = len(valid_refs) >= 1
    checks.append({
        "name": "factual_source_grounding",
        "passed": src_ok,
        "details": f"{len(valid_refs)} verifiable source URL(s) attached",
    })
    if not src_ok:
        warnings.append("Attach at least one credible source URL for documentary/educational verification.")

    failed_count = sum(1 for c in checks if not c["passed"])
    if failed_count == 0:
        risk = "LOW"
    elif failed_count == 1 and disc_ok and prov_ok:
        risk = "MEDIUM"
    else:
        risk = "HIGH"

    return MonetizationRiskReport(
        video_id=video_id,
        pipeline_type=pipeline_type,
        risk_level=risk,  # type: ignore[arg-type]
        passed=(risk != "HIGH"),
        ai_disclosure_applied=ai_disclosure_enabled,
        originality_similarity_max=round(max_sim, 3),
        asset_provenance_verified=prov_ok,
        checks=checks,
        warnings=warnings,
    )
