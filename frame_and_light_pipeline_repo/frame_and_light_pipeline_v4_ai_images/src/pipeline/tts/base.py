"""Base TTS interfaces, 48kHz normalization utilities, and zero-cost-aware provider router."""

from __future__ import annotations

import json
import logging
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel

from pipeline.config import VIDEO_SPEC, PipelineSettings
from pipeline.ops.guardrails import Guardrails
from pipeline.state.models import WordTiming

logger = logging.getLogger(__name__)


class TTSResult(BaseModel):
    audio_path: Path
    timestamps_path: Path
    duration_sec: float
    sample_rate: int = VIDEO_SPEC.audio_sample_rate
    provider: str
    voice_id: str
    words: list[WordTiming]


class TTSProvider(ABC):
    @abstractmethod
    def synthesize(self, text: str, output_dir: Path) -> TTSResult: ...


def probe_audio_duration(audio_path: Path) -> float:
    """Measure exact audio duration via ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def resample_to_48k_wav(src_path: Path, dst_wav: Path) -> float:
    """Transcode any audio file cleanly to 48kHz stereo 16-bit PCM WAV."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(src_path),
        "-ar",
        str(VIDEO_SPEC.audio_sample_rate),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(dst_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return probe_audio_duration(dst_wav)


def save_timestamps_json(
    path: Path,
    *,
    provider: str,
    voice_id: str,
    duration_sec: float,
    words: list[WordTiming],
    language: str = "en",
) -> None:
    payload = {
        "provider": provider,
        "voice_id": voice_id,
        "language": language,
        "sample_rate": VIDEO_SPEC.audio_sample_rate,
        "duration_sec": round(duration_sec, 4),
        "word_count": len(words),
        "words": [w.model_dump() for w in words],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def synthesize_voiceover(
    text: str,
    output_dir: Path,
    settings: PipelineSettings,
    guardrails: Guardrails,
    video_id: str | None = None,
) -> TTSResult:
    """Select ElevenLabs (if key configured & budget allows) or zero-cost neural edge-tts."""
    from pipeline.tts.edge_tts_client import EdgeTTSProvider
    from pipeline.tts.elevenlabs import ElevenLabsTTSProvider

    output_dir.mkdir(parents=True, exist_ok=True)
    el_key = settings.resolve_secret("elevenlabs_api_key")
    # Rough ElevenLabs estimate (~$0.00022/char on Creator tier)
    est_elevenlabs_cost = round(len(text) * 0.00022, 5)

    use_elevenlabs = False
    if settings.tts_provider == "elevenlabs":
        use_elevenlabs = bool(el_key)
    elif settings.tts_provider == "auto" and not settings.dry_run and el_key:
        if guardrails.can_spend(est_elevenlabs_cost):
            use_elevenlabs = True
        else:
            logger.info(
                "Zero-cost / spend-cap guardrail active (est $%.4f); routing TTS to edge-tts ($0.00).",
                est_elevenlabs_cost,
            )

    if use_elevenlabs and el_key:
        guardrails.check_and_record_spend("tts", est_elevenlabs_cost, video_id=video_id)
        provider: TTSProvider = ElevenLabsTTSProvider(
            api_key=el_key,
            voice_id=settings.elevenlabs_voice_id,
            model_id=settings.elevenlabs_model_id,
            stability=settings.elevenlabs_stability,
            similarity_boost=settings.elevenlabs_similarity_boost,
            style=settings.elevenlabs_style,
        )
        return provider.synthesize(text, output_dir)

    guardrails.check_and_record_spend("tts", 0.0, video_id=video_id)
    provider = EdgeTTSProvider(voice=settings.edge_tts_voice)
    return provider.synthesize(text, output_dir)
