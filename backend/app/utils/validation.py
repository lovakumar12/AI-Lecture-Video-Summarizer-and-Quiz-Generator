import re
from typing import Optional
from urllib.parse import parse_qs, urlparse


YOUTUBE_HOST_RE = re.compile(
    r"^(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)$", re.IGNORECASE
)
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

ALLOWED_MEDIA_EXTENSIONS = {".mp4", ".mov", ".webm", ".mp3", ".wav", ".m4a"}


def extract_youtube_video_id(url: str) -> Optional[str]:
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    if not raw.startswith(("http://", "https://")):
        return None
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if not YOUTUBE_HOST_RE.match(host):
        return None

    if host.endswith("youtu.be"):
        candidate = parsed.path.lstrip("/").split("/")[0]
        return candidate if YOUTUBE_ID_RE.match(candidate) else None

    if parsed.path in ("/watch", "/watch/"):
        qs = parse_qs(parsed.query)
        candidate = (qs.get("v") or [None])[0]
        return candidate if candidate and YOUTUBE_ID_RE.match(candidate) else None

    for prefix in ("/shorts/", "/embed/", "/live/", "/v/"):
        if parsed.path.startswith(prefix):
            candidate = parsed.path[len(prefix):].split("/")[0]
            return candidate if YOUTUBE_ID_RE.match(candidate) else None

    return None


def validate_youtube_url(url: str) -> str:
    video_id = extract_youtube_video_id(url)
    if not video_id:
        raise ValueError(
            "Invalid YouTube URL. Please provide a valid youtube.com or youtu.be lecture link."
        )
    return video_id


def validate_media_filename(filename: str) -> str:
    import os
    _, ext = os.path.splitext((filename or "").lower())
    if ext not in ALLOWED_MEDIA_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_MEDIA_EXTENSIONS))
        raise ValueError(f"Unsupported file format '{ext}'. Allowed formats: {allowed}")
    return ext
