"""Royalty-free background music loader, procedural warm drone synthesizer, vocal ducking & LUFS master."""

from __future__ import annotations

import json
import logging
import math
import re
import struct
import subprocess
import wave
from pathlib import Path

from pipeline.config import VIDEO_SPEC

logger = logging.getLogger(__name__)

SUPPORTED_MUSIC_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}


def find_music_track(music_dir: Path) -> Path | None:
    if not music_dir.exists():
        return None
    candidates = sorted(
        p for p in music_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_MUSIC_EXTS
    )
    return candidates[0] if candidates else None


def synthesize_ambient_drone(output_wav: Path, duration_sec: float) -> Path:
    """Programmatically synthesize a warm, minimalist D-minor ambient drone bed (48kHz stereo)."""
    sr = VIDEO_SPEC.audio_sample_rate
    total_samples = int(math.ceil((duration_sec + 0.5) * sr))
    # Warm D minor 9 voicing (D2, A2, D3, F3, E4 subtle shimmer)
    partials = [
        (73.42, 0.28, 0.11),
        (110.00, 0.22, 0.17),
        (146.83, 0.18, 0.09),
        (174.61, 0.12, 0.23),
        (220.00, 0.08, 0.13),
        (329.63, 0.04, 0.29),
    ]

    raw_wav = output_wav.with_suffix(".raw.wav")
    chunk_frames = 4096
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)

        fade_in_samples = int(1.2 * sr)
        fade_out_samples = int(1.5 * sr)

        for start in range(0, total_samples, chunk_frames):
            end = min(total_samples, start + chunk_frames)
            buf = bytearray()
            for i in range(start, end):
                t = i / sr
                env = 1.0
                if i < fade_in_samples:
                    env = i / max(1, fade_in_samples)
                elif i > total_samples - fade_out_samples:
                    env = max(0.0, (total_samples - i) / max(1, fade_out_samples))

                # Slow editorial breathing modulation
                breath = 0.78 + 0.22 * math.sin(2.0 * math.pi * 0.14 * t)
                left = 0.0
                right = 0.0
                for idx, (freq, amp, lfo_hz) in enumerate(partials):
                    detune = 0.18 if idx % 2 == 0 else -0.18
                    mod = 0.85 + 0.15 * math.sin(2.0 * math.pi * lfo_hz * t + idx)
                    left += amp * mod * math.sin(2.0 * math.pi * freq * t)
                    right += amp * mod * math.sin(2.0 * math.pi * (freq + detune) * t + 0.4)

                gain = 0.20 * env * breath
                s_l = max(-32767, min(32767, int(left * gain * 32767)))
                s_r = max(-32767, min(32767, int(right * gain * 32767)))
                buf.extend(struct.pack("<hh", s_l, s_r))
            wf.writeframes(bytes(buf))

    # Warm analog low-pass + subtle stereo shelf via FFmpeg
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(raw_wav),
        "-af",
        "lowpass=f=680:p=2,highpass=f=45:p=2,aecho=0.8:0.7:60|110:0.25|0.18",
        "-ar",
        str(sr),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    raw_wav.unlink(missing_ok=True)
    return output_wav


def measure_loudness(audio_or_video: Path) -> dict[str, float]:
    """Run FFmpeg loudnorm first-pass measurement to extract integrated LUFS and true peak."""
    cmd = [
        "ffmpeg",
        "-i",
        str(audio_or_video),
        "-af",
        f"loudnorm=I={VIDEO_SPEC.target_lufs}:TP=-1.0:LRA=9:print_format=json",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, flags=re.DOTALL)
    if not matches:
        raise RuntimeError(f"Failed to parse loudnorm metrics for {audio_or_video}")
    stats = json.loads(matches[-1])
    return {
        "input_i": float(stats["input_i"]),
        "input_tp": float(stats["input_tp"]),
        "input_lra": float(stats["input_lra"]),
        "input_thresh": float(stats["input_thresh"]),
        "target_offset": float(stats["target_offset"]),
    }


def mix_and_master_audio(
    *,
    voice_wav: Path,
    music_dir: Path,
    output_wav: Path,
    total_duration_sec: float,
    voice_offset_sec: float = 0.20,
) -> tuple[Path, str]:
    """Mix voiceover + music with automatic sidechain vocal ducking and two-pass -14 LUFS master."""
    sr = VIDEO_SPEC.audio_sample_rate
    music_track = find_music_track(music_dir)
    if music_track is not None:
        bg_source = music_track
        music_origin = f"asset:{music_track.name}"
    else:
        bg_source = output_wav.with_name("ambient_drone.wav")
        synthesize_ambient_drone(bg_source, min(total_duration_sec, 16.0))
        music_origin = "procedural:warm_d_minor_drone"

    logger.info("Audio mix using background bed: %s", music_origin)
    delay_ms = int(round(voice_offset_sec * 1000))
    pre_master = output_wav.with_name("pre_master.wav")

    fade_out_sec = 0.15 if total_duration_sec < 60.0 else 1.2
    fade_in_sec = 0.18 if total_duration_sec < 60.0 else 0.8
    # Sidechain vocal ducking: narration triggers compressor on background bed (-11 dB duck)
    filter_complex = (
        f"[0:a]aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"adelay={delay_ms}|{delay_ms},apad=whole_dur={total_duration_sec:.4f},"
        f"atrim=0:{total_duration_sec:.4f},asetpts=PTS-STARTPTS,"
        f"highpass=f=75,acompressor=threshold=-18dB:ratio=2.5:attack=8:release=120,"
        f"asplit=2[vo_mix][vo_sc];"
        f"[1:a]aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"aloop=loop=-1:size=2e+09,atrim=0:{total_duration_sec:.4f},asetpts=PTS-STARTPTS,"
        f"volume=-14dB,afade=t=in:st=0:d={fade_in_sec:.2f},afade=t=out:st={max(0.0, total_duration_sec - fade_out_sec):.3f}:d={fade_out_sec:.2f}[bg_lvl];"
        f"[bg_lvl][vo_sc]sidechaincompress=threshold=0.025:ratio=6:attack=25:release=320:makeup=1[bg_duck];"
        f"[vo_mix][bg_duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mixed]"
    )

    cmd_mix = [
        "ffmpeg",
        "-y",
        "-i",
        str(voice_wav),
        "-i",
        str(bg_source),
        "-filter_complex",
        filter_complex,
        "-map",
        "[mixed]",
        "-ar",
        str(sr),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(pre_master),
    ]
    subprocess.run(cmd_mix, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    # Two-pass EBU R128 loudnorm targeting -14.0 LUFS / -1.0 dBTP
    m = measure_loudness(pre_master)
    loudnorm_filter = (
        f"loudnorm=I={VIDEO_SPEC.target_lufs}:TP=-1.0:LRA=9:"
        f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
        f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
        f"offset={m['target_offset']}:linear=true"
    )
    cmd_norm = [
        "ffmpeg",
        "-y",
        "-i",
        str(pre_master),
        "-af",
        loudnorm_filter,
        "-ar",
        str(sr),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    subprocess.run(cmd_norm, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    pre_master.unlink(missing_ok=True)
    return output_wav, music_origin
