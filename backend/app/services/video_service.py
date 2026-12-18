import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional
import imageio_ffmpeg
import yt_dlp

from app.config import get_settings
from app.utils.logging import get_logger
from app.utils.validation import validate_youtube_url

logger = get_logger(__name__)


def get_ffmpeg_executable() -> str:
    """Return system ffmpeg if available, otherwise bundled imageio-ffmpeg binary."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe_media_duration(media_path: Path) -> Optional[int]:
    """Detect media duration in seconds using ffmpeg stderr output without loading file into RAM."""
    ffmpeg_exe = get_ffmpeg_executable()
    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-i", str(media_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        # Parse "Duration: HH:MM:SS.xx"
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
        if match:
            hours, mins, secs = int(match.group(1)), int(match.group(2)), float(match.group(3))
            return int(hours * 3600 + mins * 60 + secs)
    except Exception as exc:
        logger.warning("Could not probe duration for %s: %s", media_path.name, exc)
    return None


def extract_audio_to_mp3(input_path: Path, output_path: Path) -> Path:
    """Extract speech-optimized mono 16kHz MP3 using FFmpeg (disk-to-disk streaming)."""
    ffmpeg_exe = get_ffmpeg_executable()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "48k",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not output_path.exists():
        err_tail = (proc.stderr or "")[-400:]
        raise RuntimeError(f"FFmpeg audio extraction failed: {err_tail}")
    return output_path


def split_audio_into_chunks(audio_path: Path, max_chunk_mb: int = 24, segment_seconds: int = 2400) -> list[tuple[Path, float]]:
    """Split large MP3 files into <= max_chunk_mb chunks for Whisper API limits. Returns [(path, start_offset_sec)]."""
    size_bytes = audio_path.stat().st_size
    if size_bytes <= max_chunk_mb * 1024 * 1024:
        return [(audio_path, 0.0)]

    ffmpeg_exe = get_ffmpeg_executable()
    chunk_dir = audio_path.parent / f"{audio_path.stem}_chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    pattern = chunk_dir / "chunk_%03d.mp3"

    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(audio_path),
        "-f",
        "segment",
        "-segment_time",
        str(segment_seconds),
        "-c",
        "copy",
        str(pattern),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to split large audio file: {(proc.stderr or '')[-300:]}")

    chunks = sorted(chunk_dir.glob("chunk_*.mp3"))
    result: list[tuple[Path, float]] = []
    offset = 0.0
    for ch in chunks:
        dur = probe_media_duration(ch) or segment_seconds
        result.append((ch, offset))
        offset += float(dur)
    return result


def fetch_youtube_metadata(url: str) -> dict[str, Any]:
    """Fetch public YouTube lecture metadata via yt-dlp without bypassing restrictions or downloading video."""
    video_id = validate_youtube_url(url)
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
        "nocheckcertificate": False,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as exc:
        msg = str(exc)
        if any(k in msg.lower() for k in ("private", "sign in", "age", "drm", "unavailable", "members-only")):
            raise ValueError(
                "This YouTube video is private, age-restricted, DRM-protected, or unavailable for public extraction."
            ) from exc
        raise ValueError(f"Unable to read YouTube metadata: {msg[:250]}") from exc

    subtitles = info.get("subtitles") or {}
    auto_captions = info.get("automatic_captions") or {}
    caption_langs: list[dict[str, Any]] = []
    seen = set()
    for code in subtitles.keys():
        if code not in seen:
            seen.add(code)
            caption_langs.append({"code": code, "type": "manual"})
    for code in auto_captions.keys():
        if code not in seen and not code.endswith("-orig"):
            seen.add(code)
            caption_langs.append({"code": code, "type": "auto"})

    return {
        "video_id": info.get("id") or video_id,
        "title": info.get("title") or f"YouTube Lecture ({video_id})",
        "channel_name": info.get("channel") or info.get("uploader"),
        "thumbnail_url": info.get("thumbnail"),
        "duration_seconds": int(info["duration"]) if info.get("duration") else None,
        "available_caption_languages": caption_langs[:40],
    }


def download_youtube_audio(url: str, output_dir: Path, lecture_id: int) -> Path:
    """Download public audio-only stream via yt-dlp and convert to speech MP3 via our FFmpeg binary."""
    validate_youtube_url(url)
    output_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(output_dir / f"yt_raw_{lecture_id}.%(ext)s")

    # Clean up any stale raw files first
    for stale in output_dir.glob(f"yt_raw_{lecture_id}.*"):
        stale.unlink(missing_ok=True)

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
        "outtmpl": out_template,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
    except yt_dlp.utils.DownloadError as exc:
        msg = str(exc)
        if any(k in msg.lower() for k in ("private", "sign in", "age", "drm", "unavailable", "members-only")):
            raise RuntimeError(
                "YouTube restricted audio extraction for this video (private, sign-in, age-gated, or DRM-protected)."
            ) from exc
        raise RuntimeError(f"Could not extract permitted YouTube audio stream: {msg[:250]}") from exc

    raw_matches = [p for p in output_dir.glob(f"yt_raw_{lecture_id}.*") if not p.name.endswith(".part")]
    if not raw_matches:
        raise RuntimeError("Audio download finished, but no audio file was written to disk.")

    raw_audio = raw_matches[0]
    expected_mp3 = output_dir / f"yt_lecture_{lecture_id}.mp3"
    try:
        return extract_audio_to_mp3(raw_audio, expected_mp3)
    finally:
        # Remove raw intermediate file immediately to minimize disk footprint
        if raw_audio.exists() and raw_audio != expected_mp3:
            raw_audio.unlink(missing_ok=True)


def cleanup_lecture_media_files(file_path: Optional[str], audio_path: Optional[str]) -> None:
    for raw in (file_path, audio_path):
        if not raw:
            continue
        p = Path(raw)
        if p.exists() and p.is_file():
            try:
                p.unlink()
            except OSError:
                pass
        chunk_dir = p.parent / f"{p.stem}_chunks"
        if chunk_dir.exists() and chunk_dir.is_dir():
            shutil.rmtree(chunk_dir, ignore_errors=True)
