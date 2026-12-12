"""Zero-cost neural TTS provider using edge-tts with exact WordBoundary events."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import edge_tts

from pipeline.state.models import WordTiming
from pipeline.tts.base import (
    TTSProvider,
    TTSResult,
    resample_to_48k_wav,
    save_timestamps_json,
)

logger = logging.getLogger(__name__)

# Edge TTS offsets and durations are in 100-nanosecond ticks (1e7 ticks per second)
TICKS_PER_SECOND = 10_000_000.0


def _distribute_words_proportionally(text: str, duration_sec: float) -> list[WordTiming]:
    """Fallback alignment if WordBoundary chunks are absent (proportional to syllable/char weight)."""
    raw_words = [w for w in text.split() if w.strip()]
    if not raw_words:
        return []
    weights = [max(2, len(w)) + (3 if w[-1:] in ".,!?;:" else 0) for w in raw_words]
    total_w = sum(weights)
    cursor = 0.08
    usable = max(0.5, duration_sec - 0.16)
    out: list[WordTiming] = []
    for word, wt in zip(raw_words, weights):
        span = usable * (wt / total_w)
        out.append(
            WordTiming(
                word=word,
                start_sec=round(cursor, 4),
                end_sec=round(cursor + max(0.05, span * 0.92), 4),
            )
        )
        cursor += span
    return out


class EdgeTTSProvider(TTSProvider):
    """Zero-cost neural voiceover via Microsoft Edge Neural TTS (WordBoundary)."""

    def __init__(self, voice: str = "en-US-AndrewNeural", rate: str = "-3%") -> None:
        self.voice = voice
        self.rate = rate

    async def _synthesize_async(self, text: str, mp3_path: Path) -> list[WordTiming]:
        communicate = edge_tts.Communicate(
            text=text,
            voice=self.voice,
            rate=self.rate,
            boundary="WordBoundary",
        )
        words: list[WordTiming] = []
        with mp3_path.open("wb") as audio_file:
            async for chunk in communicate.stream():
                ctype = chunk.get("type")
                if ctype == "audio":
                    audio_file.write(chunk["data"])
                elif ctype == "WordBoundary":
                    offset = float(chunk["offset"]) / TICKS_PER_SECOND
                    duration = float(chunk["duration"]) / TICKS_PER_SECOND
                    word_text = str(chunk["text"]).strip()
                    if word_text:
                        words.append(
                            WordTiming(
                                word=word_text,
                                start_sec=round(offset, 4),
                                end_sec=round(offset + max(0.04, duration), 4),
                            )
                        )
        return words

    def synthesize(self, text: str, output_dir: Path) -> TTSResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        raw_mp3 = output_dir / "voiceover_raw.mp3"
        wav_path = output_dir / "audio_48k.wav"

        words = asyncio.run(self._synthesize_async(text, raw_mp3))
        duration_sec = resample_to_48k_wav(raw_mp3, wav_path)
        raw_mp3.unlink(missing_ok=True)

        if not words:
            logger.warning(
                "edge-tts returned no WordBoundary events; falling back to proportional word timings."
            )
            words = _distribute_words_proportionally(text, duration_sec)

        ts_path = output_dir / "timestamps.json"
        save_timestamps_json(
            ts_path,
            provider="edge_tts",
            voice_id=self.voice,
            duration_sec=duration_sec,
            words=words,
        )

        return TTSResult(
            audio_path=wav_path,
            timestamps_path=ts_path,
            duration_sec=duration_sec,
            provider="edge_tts",
            voice_id=self.voice,
            words=words,
        )
