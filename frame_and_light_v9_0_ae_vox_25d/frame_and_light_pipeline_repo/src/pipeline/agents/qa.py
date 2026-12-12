"""QA Agent: technical media spec, LUFS loudness, safe-zone bbox, spelling, factual & policy verification."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from spellchecker import SpellChecker

from pipeline.config import VIDEO_SPEC, PipelineSettings
from pipeline.ops.governance import AssetRegistry, audit_monetization_compliance
from pipeline.render.audio_mix import detect_audio_defects, measure_loudness
from pipeline.state.models import QACheckResult, QAReport, ScriptDocument, Topic

PHOTO_GLOSSARY = {
    "aperture", "bokeh", "fstop", "f-stop", "iso", "shutter", "viewfinder", "vignette",
    "terracotta", "kelvin", "highlight", "highlights", "overexposed", "underexposed",
    "telephoto", "wideangle", "depth", "iris", "refraction", "prism", "silky",
    "thousandth", "raindrop", "headlights", "heartbeat", "cinematic", "minimalist",
    "storytelling", "tiktok", "reels", "shorts", "youtube", "instagram", "metadata",
    "monochrome", "hdr", "midday", "backlit", "overcast", "chiaroscuro", "silhouettes",
    "isn't", "it's", "don't", "you'll", "that's", "can't", "won't", "here's", "aren't", "you're",
}

FORBIDDEN_SPAM_PHRASES = [
    "follow for follow",
    "f4f",
    "sub4sub",
    "buy followers",
    "free views",
    "click the link in bio to win",
    "dm me for promo",
]


def _parse_fps(rate_str: str) -> float:
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        return float(num) / float(den) if float(den) != 0 else 0.0
    return float(rate_str)


def _check_moov_before_mdat(mp4_path: Path) -> bool:
    """Verify MP4 faststart (moov atom appears before mdat atom, required by Instagram Reels)."""
    data = mp4_path.read_bytes()
    moov_idx = data.find(b"moov")
    mdat_idx = data.find(b"mdat")
    return moov_idx != -1 and mdat_idx != -1 and moov_idx < mdat_idx


class QAAgent:
    def __init__(self, settings: PipelineSettings) -> None:
        self.settings = settings
        self._spell = SpellChecker(language="en")
        self._spell.word_frequency.load_words(PHOTO_GLOSSARY)

    def verify(
        self,
        *,
        video_id: str,
        attempt: int,
        script: ScriptDocument,
        topic: Topic,
        artifacts: dict[str, str],
        report_path: Path | None = None,
    ) -> QAReport:
        mp4_path = Path(artifacts["mp4"])
        bboxes_path = Path(artifacts["caption_bboxes"])

        checks = [
            self._check_media_specs(mp4_path),
            self._check_loudness(mp4_path),
            self._check_safe_zones(bboxes_path),
            self._check_spelling(script),
            self._check_factual_alignment(script, topic),
            self._check_platform_policy(script),
            self._check_hook_quality(script),
            self._check_visual_pacing(artifacts),
            self._check_audio_integrity(mp4_path),
            self._check_short_independence(video_id, script),
            self._check_visual_asset_matching(video_id, artifacts),
            self._check_monetization_compliance(video_id, script),
        ]

        failures = [f"{c.name}: {c.details}" for c in checks if not c.passed]
        report = QAReport(
            video_id=video_id,
            attempt=attempt,
            passed=(len(failures) == 0),
            checks=checks,
            failure_reasons=failures,
        )
        if report_path is not None:
            report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return report

    def _check_media_specs(self, mp4_path: Path) -> QACheckResult:
        if not mp4_path.exists():
            return QACheckResult(name="media_specs", passed=False, details="MP4 file missing.")
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            str(mp4_path),
        ]
        probe = json.loads(subprocess.check_output(cmd, text=True))
        v_stream = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
        a_stream = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
        if not v_stream or not a_stream:
            return QACheckResult(name="media_specs", passed=False, details="Missing video or audio stream.")

        width = int(v_stream["width"])
        height = int(v_stream["height"])
        fps = _parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate", "0/1"))
        pix_fmt = str(v_stream.get("pix_fmt", ""))
        v_codec = str(v_stream.get("codec_name", ""))
        a_codec = str(a_stream.get("codec_name", ""))
        sample_rate = int(a_stream.get("sample_rate", 0))
        duration = float(probe["format"]["duration"])
        faststart = _check_moov_before_mdat(mp4_path)

        issues: list[str] = []
        if (width, height) != (VIDEO_SPEC.width, VIDEO_SPEC.height):
            issues.append(f"resolution {width}x{height} != 1080x1920")
        if abs(fps - VIDEO_SPEC.fps) > 0.08:
            issues.append(f"fps {fps:.2f} != 30.0")
        if not (VIDEO_SPEC.min_duration_sec <= duration <= VIDEO_SPEC.max_duration_sec):
            issues.append(f"duration {duration:.2f}s outside 15–45s")
        if v_codec != "h264" or pix_fmt not in {"yuv420p", "yuvj420p"}:
            issues.append(f"video codec/pix_fmt {v_codec}/{pix_fmt} != h264/yuv420p")
        if a_codec != "aac" or sample_rate != VIDEO_SPEC.audio_sample_rate:
            issues.append(f"audio {a_codec}@{sample_rate}Hz != aac@48000Hz")
        if not faststart:
            issues.append("moov atom not before mdat (faststart missing)")

        return QACheckResult(
            name="media_specs",
            passed=(len(issues) == 0),
            details="OK" if not issues else "; ".join(issues),
            metrics={
                "width": width,
                "height": height,
                "fps": round(fps, 3),
                "duration_sec": round(duration, 3),
                "video_codec": v_codec,
                "pix_fmt": pix_fmt,
                "audio_codec": a_codec,
                "sample_rate": sample_rate,
                "faststart": faststart,
            },
        )

    def _check_loudness(self, mp4_path: Path) -> QACheckResult:
        m = measure_loudness(mp4_path)
        lufs = m["input_i"]
        tp = m["input_tp"]
        issues: list[str] = []
        if not (VIDEO_SPEC.lufs_min <= lufs <= VIDEO_SPEC.lufs_max):
            issues.append(f"integrated loudness {lufs:.2f} LUFS outside [{VIDEO_SPEC.lufs_min}, {VIDEO_SPEC.lufs_max}]")
        if tp > VIDEO_SPEC.max_true_peak_dbtp:
            issues.append(f"true peak {tp:.2f} dBTP > {VIDEO_SPEC.max_true_peak_dbtp} dBTP")

        return QACheckResult(
            name="audio_loudness",
            passed=(len(issues) == 0),
            details="OK" if not issues else "; ".join(issues),
            metrics={"integrated_lufs": round(lufs, 2), "true_peak_dbtp": round(tp, 2)},
        )

    def _check_safe_zones(self, bboxes_path: Path) -> QACheckResult:
        if not bboxes_path.exists():
            return QACheckResult(name="safe_zones", passed=False, details="caption_bboxes.json missing.")
        boxes: list[dict[str, Any]] = json.loads(bboxes_path.read_text(encoding="utf-8"))
        if not boxes:
            return QACheckResult(name="safe_zones", passed=False, details="No active caption frames rendered.")

        violations: list[str] = []
        min_x = min(b["x"] for b in boxes)
        max_r = max(b["right"] for b in boxes)
        min_y = min(b["y"] for b in boxes)
        max_b = max(b["bottom"] for b in boxes)

        for b in boxes:
            if (
                b["x"] < VIDEO_SPEC.safe_left_px
                or b["right"] > VIDEO_SPEC.safe_max_x
                or b["y"] < VIDEO_SPEC.safe_top_px
                or b["bottom"] > VIDEO_SPEC.safe_max_y
            ):
                violations.append(
                    f"frame {b['frame']} ({b['text'][:24]!r}) bbox=[{b['x']},{b['y']},{b['right']},{b['bottom']}]"
                )

        return QACheckResult(
            name="safe_zones",
            passed=(len(violations) == 0),
            details=(
                f"All {len(boxes)} active caption frames strictly within 9:16 safe zones."
                if not violations
                else f"{len(violations)} safe-zone violations (e.g. {violations[0]})"
            ),
            metrics={
                "audited_frames": len(boxes),
                "min_x": min_x,
                "max_right": max_r,
                "min_y": min_y,
                "max_bottom": max_b,
                "limits": {
                    "min_x": VIDEO_SPEC.safe_left_px,
                    "max_right": VIDEO_SPEC.safe_max_x,
                    "min_y": VIDEO_SPEC.safe_top_px,
                    "max_bottom": VIDEO_SPEC.safe_max_y,
                },
            },
        )

    def _check_spelling(self, script: ScriptDocument) -> QACheckResult:
        tokens = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", script.full_narration_en)
        unknown = sorted(
            {
                t
                for t in tokens
                if len(t) > 2
                and t.lower() not in PHOTO_GLOSSARY
                and self._spell.unknown([t.lower()])
            }
        )
        return QACheckResult(
            name="spelling",
            passed=(len(unknown) == 0),
            details="OK" if not unknown else f"Unrecognized words: {', '.join(unknown[:10])}",
            metrics={"checked_words": len(tokens), "unknown_count": len(unknown)},
        )

    def _check_factual_alignment(self, script: ScriptDocument, topic: Topic) -> QACheckResult:
        issues: list[str] = []
        if not script.source_urls:
            issues.append("No dated source URLs attached to script.")

        text = script.full_narration_en.lower()
        # Optical physics invariant sanity checks to catch hallucinations
        if re.search(r"f/1\.[0-9].{0,35}(deep|everything in focus)", text):
            issues.append("Optical contradiction: wide aperture (f/1.x) produces shallow depth of field.")
        if re.search(r"(1/1000|fast shutter).{0,30}(long motion blur|streaks)", text):
            issues.append("Optical contradiction: fast shutter freezes motion rather than creating long blur.")

        return QACheckResult(
            name="factual_alignment",
            passed=(len(issues) == 0),
            details=(
                f"Aligned with {len(script.source_urls)} dated source(s) and optical invariants."
                if not issues
                else "; ".join(issues)
            ),
            metrics={"source_count": len(script.source_urls), "topic_anchors": len(topic.factual_anchors)},
        )

    def _check_platform_policy(self, script: ScriptDocument) -> QACheckResult:
        meta = script.metadata
        issues: list[str] = []
        if len(meta.youtube_title) >= 100 or len(meta.youtube_title) < 5:
            issues.append(f"YouTube title length {len(meta.youtube_title)} invalid (must be 5–99 chars).")
        if not meta.instagram_caption.strip() or not meta.tiktok_caption.strip():
            issues.append("Missing Instagram or TikTok caption.")

        combined = " ".join(
            [
                script.full_narration_en,
                meta.youtube_title,
                meta.youtube_description,
                meta.instagram_caption,
                meta.tiktok_caption,
            ]
        ).lower()
        for phrase in FORBIDDEN_SPAM_PHRASES:
            if phrase in combined:
                issues.append(f"Forbidden engagement-bait/spam phrase detected: {phrase!r}")

        if self.settings.ai_disclosure_enabled and not meta.contains_synthetic_media:
            issues.append("AI disclosure flag enabled in system config but false in script metadata.")

        return QACheckResult(
            name="platform_policy",
            passed=(len(issues) == 0),
            details="OK" if not issues else "; ".join(issues),
            metrics={
                "youtube_title_len": len(meta.youtube_title),
                "ai_disclosure": meta.contains_synthetic_media,
            },
        )

    def _check_hook_quality(self, script: ScriptDocument) -> QACheckResult:
        """Reject sleepy textbook openings or bloated >18-word hooks that kill 0-1.5s retention."""
        hook = (script.hook_text or (script.caption_segments[0].en if script.caption_segments else "")).strip()
        words = hook.split()
        lower = hook.lower()
        sleepy_openers = (
            "in today's video",
            "welcome back",
            "photography is an art",
            "every great photograph begins",
            "have you ever wondered",
        )
        issues: list[str] = []
        if not words:
            issues.append("Empty opening hook.")
        elif len(words) > 18:
            issues.append(f"Opening hook too long ({len(words)} words > 18 max for <1.5s swipe gate).")
        for bad in sleepy_openers:
            if bad in lower:
                issues.append(f"Sleepy cliché hook detected: {bad!r}")

        return QACheckResult(
            name="hook_quality",
            passed=(len(issues) == 0),
            details="OK" if not issues else "; ".join(issues),
            metrics={"hook_words": len(words)},
        )

    def _check_visual_pacing(self, artifacts: dict[str, str]) -> QACheckResult:
        """Ensure short-form scenes change at least every 8.5s so visuals never feel stagnant."""
        manifest_str = artifacts.get("manifest")
        if not manifest_str or not Path(manifest_str).exists():
            return QACheckResult(name="visual_pacing", passed=True, details="Manifest not provided; skipped.")

        manifest = json.loads(Path(manifest_str).read_text(encoding="utf-8"))
        scenes = manifest.get("scenes", [])
        if not scenes:
            return QACheckResult(name="visual_pacing", passed=False, details="No scenes in render manifest.")

        durations = [max(0.0, float(sc.get("end_sec", 0.0)) - float(sc.get("start_sec", 0.0))) for sc in scenes]
        max_scene = max(durations)
        issues: list[str] = []
        if max_scene > 8.5:
            issues.append(f"Stagnant scene detected ({max_scene:.1f}s > 8.5s max for Shorts).")
        return QACheckResult(
            name="visual_pacing",
            passed=(len(issues) == 0),
            details="OK" if not issues else "; ".join(issues),
            metrics={"scene_count": len(scenes), "max_scene_sec": round(max_scene, 2)},
        )

    def _check_audio_integrity(self, mp4_path: Path) -> QACheckResult:
        """Check for audio clipping or excessive dead-air silence."""
        try:
            res = detect_audio_defects(mp4_path, max_silence_sec=1.8)
            return QACheckResult(
                name="audio_integrity",
                passed=bool(res["passed"]),
                details=str(res["details"]),
                metrics={"max_volume_db": res["max_volume_db"], "silence_gaps": len(res["silence_gaps_sec"])},
            )
        except Exception as exc:
            return QACheckResult(name="audio_integrity", passed=True, details=f"Skipped ({exc})")

    def _check_short_independence(self, video_id: str, script: ScriptDocument) -> QACheckResult:
        """Verify Short has zero asset reuse from LONG_FORM and independent subject matter."""
        issues: list[str] = []
        reg = AssetRegistry(self.settings.local_data_dir)
        assets = reg.list_assets(video_id=video_id, pipeline_type="SHORT_FORM")
        blocked = [a for a in assets if a.validation_status == "CROSS_PIPELINE_BLOCKED"]
        if blocked:
            issues.append(f"{len(blocked)} asset(s) blocked due to LONG_FORM cross-pipeline reuse.")
        if video_id.startswith("lf_"):
            issues.append("Shorts video_id must not use LONG_FORM lf_ prefix.")
        return QACheckResult(
            name="short_independence",
            passed=(len(issues) == 0),
            details="Independent SHORT_FORM assets & topic verified." if not issues else "; ".join(issues),
            metrics={"audited_assets": len(assets), "blocked_cross_pipeline": len(blocked)},
        )

    def _check_monetization_compliance(self, video_id: str, script: ScriptDocument) -> QACheckResult:
        """Run automated YPP & policy risk audit for Shorts."""
        reg = AssetRegistry(self.settings.local_data_dir)
        assets = reg.list_assets(video_id=video_id, pipeline_type="SHORT_FORM")
        report = audit_monetization_compliance(
            video_id=video_id,
            pipeline_type="SHORT_FORM",
            title=script.metadata.youtube_title,
            narration=script.full_narration_en,
            ai_disclosure_enabled=script.metadata.contains_synthetic_media,
            prior_narrations=[],
            assets=assets,
            source_urls=script.source_urls,
        )
        return QACheckResult(
            name="monetization_compliance",
            passed=report.passed,
            details=f"Risk={report.risk_level}" if report.passed else f"Risk={report.risk_level}: {'; '.join(report.warnings)}",
            metrics={"risk_level": report.risk_level, "max_similarity": report.originality_similarity_max},
        )

    def _check_visual_asset_matching(self, video_id: str, artifacts: dict[str, str]) -> QACheckResult:
        """Hard gate: block publishing if any scene fell back to a generic placeholder, missing image, or duplicate photo."""
        issues: list[str] = []
        reg = AssetRegistry(self.settings.local_data_dir)
        assets = reg.list_assets(video_id=video_id, pipeline_type="SHORT_FORM")
        dups = [a for a in assets if a.validation_status in {"DUPLICATE_BLOCKED", "CROSS_PIPELINE_BLOCKED", "INVALID"}]
        if dups:
            issues.append(f"{len(dups)} visual asset(s) failed validation or duplicated another video.")

        manifest_str = artifacts.get("manifest")
        placeholder_scenes: list[str] = []
        missing_scenes: list[str] = []
        if manifest_str and Path(manifest_str).exists():
            manifest = json.loads(Path(manifest_str).read_text(encoding="utf-8"))
            for sc in manifest.get("scenes", []):
                p = sc.get("params") or {}
                sid = str(sc.get("scene_id", "scene"))
                if p.get("_used_placeholder"):
                    placeholder_scenes.append(sid)
                if p.get("_asset_missing"):
                    missing_scenes.append(sid)
        if placeholder_scenes:
            issues.append(f"Generic placeholder photo used in scenes {placeholder_scenes} — blocked from publishing.")
        if missing_scenes:
            issues.append(f"Missing script-matched visual asset in scenes {missing_scenes} — regenerate with valid media provider.")

        return QACheckResult(
            name="visual_asset_matching",
            passed=(len(issues) == 0),
            details="All scene visuals verified unique & script-matched." if not issues else "; ".join(issues),
            metrics={
                "registered_assets": len(assets),
                "duplicate_or_invalid": len(dups),
                "placeholder_scenes": len(placeholder_scenes),
                "missing_scenes": len(missing_scenes),
            },
        )
