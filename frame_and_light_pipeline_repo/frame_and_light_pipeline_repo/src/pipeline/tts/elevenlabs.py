"""ElevenLabs /v1/text-to-speech/{voice_id}/with-timestamps provider."""

from __future__ import annotations

import base64
from pathlib import Path

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from pipeline.state.models import WordTiming
from pipeline.tts.base import (
    TTSProvider,
    TTSResult,
    resample_to_48k_wav,
    save_timestamps_json,
)


def aggregate_character_alignment_to_words(alignment: dict) -> list[WordTiming]:
    """Convert ElevenLabs character-level alignment arrays into word-level timings."""
    chars: list[str] = alignment.get("characters", [])
    starts: list[float] = alignment.get("character_start_times_seconds", [])
    ends: list[float] = alignment.get("character_end_times_seconds", [])

    words: list[WordTiming] = []
    buf: list[str] = []
    word_start: float | None = None
    word_end: float = 0.0

    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if buf and word_start is not None:
                words.append(
                    WordTiming(
                        word="".join(buf),
                        start_sec=round(word_start, 4),
                        end_sec=round(max(word_end, word_start + 0.02), 4),
                    )
                )
                buf = []
                word_start = None
        else:
            if word_start is None:
                word_start = float(s)
            word_end = float(e)
            buf.append(ch)

    if buf and word_start is not None:
        words.append(
            WordTiming(
                word="".join(buf),
                start_sec=round(word_start, 4),
                end_sec=round(max(word_end, word_start + 0.02), 4),
            )
        )
    return words


class ElevenLabsTTSProvider(TTSProvider):
    """Production neural TTS via ElevenLabs /with-timestamps endpoint."""

    BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"

    def __init__(
        self,
        *,
        api_key: str,
        voice_id: str,
        model_id: str = "eleven_multilingual_v2",
        stability: float = 0.45,
        similarity_boost: float = 0.78,
        style: float = 0.35,
        use_speaker_boost: bool = True,
        output_format: str = "mp3_44100_128",
    ) -> None:
        self.api_key = api_key
        self.voice_id = voice_id
        self.model_id = model_id
        self.stability = stability
        self.similarity_boost = similarity_boost
        self.style = style
        self.use_speaker_boost = use_speaker_boost
        self.output_format = output_format

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=12))
    def _request_with_timestamps(self, text: str) -> dict:
        url = f"{self.BASE_URL}/{self.voice_id}/with-timestamps"
        payload = {
            "text": text,
            "model_id": self.model_id,
            "voice_settings": {
                "stability": self.stability,
                "similarity_boost": self.similarity_boost,
                "style": self.style,
                "use_speaker_boost": self.use_speaker_boost,
            },
        }
        resp = httpx.post(
            url,
            params={"output_format": self.output_format},
            headers={
                "xi-api-key": self.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
            timeout=60.0,
        )
        resp.raise_for_status()
        return resp.json()

    def synthesize(self, text: str, output_dir: Path) -> TTSResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        data = self._request_with_timestamps(text)

        audio_b64 = data.get("audio_base64")
        if not audio_b64:
            raise RuntimeError("ElevenLabs response missing audio_base64 payload.")

        raw_mp3 = output_dir / "voiceover_raw.mp3"
        raw_mp3.write_bytes(base64.b64decode(audio_b64))

        wav_path = output_dir / "audio_48k.wav"
        duration_sec = resample_to_48k_wav(raw_mp3, wav_path)
        raw_mp3.unlink(missing_ok=True)

        alignment = data.get("normalized_alignment") or data.get("alignment") or {}
        words = aggregate_character_alignment_to_words(alignment)

        ts_path = output_dir / "timestamps.json"
        save_timestamps_json(
            ts_path,
            provider="elevenlabs",
            voice_id=self.voice_id,
            duration_sec=duration_sec,
            words=words,
        )

        return TTSResult(
            audio_path=wav_path,
            timestamps_path=ts_path,
            duration_sec=duration_sec,
            provider="elevenlabs",
            voice_id=self.voice_id,
            words=words,
        )
