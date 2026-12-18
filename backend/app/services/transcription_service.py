import re
from pathlib import Path
from typing import Any, Optional
import httpx
import yt_dlp
from sqlalchemy.orm import Session
from youtube_transcript_api import YouTubeTranscriptApi

from app.config import get_settings
from app.database.models import Lecture, ProviderConfiguration, ProviderUsageLog, Transcript, User
from app.providers.cloudflare_provider import CloudflareProvider
from app.providers.gemini_provider import GeminiProvider
from app.providers.groq_provider import GroqProvider
from app.security.encryption import decrypt_secret
from app.services.video_service import (
    download_youtube_audio,
    extract_audio_to_mp3,
    split_audio_into_chunks,
)
from app.utils.logging import get_logger

logger = get_logger(__name__)

# Free-tier STT providers in priority order
STT_PROVIDER_PRIORITY = ["groq", "gemini", "cloudflare"]


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def clean_transcript_text(text: str) -> str:
    cleaned = re.sub(r"\[(?:Music|Applause|Laughter)\]", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def extract_youtube_captions(
    video_id: str,
    preferred_languages: Optional[list[str]] = None,
) -> tuple[list[dict[str, Any]], str]:
    """Fetch existing YouTube captions preserving timestamps. Returns (segments, language_code)."""
    api = YouTubeTranscriptApi()
    langs = [l for l in (preferred_languages or []) if l] or ["en", "en-US", "en-GB"]

    transcript_list = api.list(video_id)
    chosen = None
    try:
        chosen = transcript_list.find_manually_created_transcript(langs)
    except Exception:
        try:
            chosen = transcript_list.find_generated_transcript(langs)
        except Exception:
            for t in transcript_list:
                chosen = t
                break

    if chosen is None:
        raise ValueError("No captions available for this YouTube video.")

    fetched = chosen.fetch()
    segments: list[dict[str, Any]] = []
    for snippet in fetched:
        text = clean_transcript_text(getattr(snippet, "text", "") or "")
        if not text:
            continue
        start = float(getattr(snippet, "start", 0.0) or 0.0)
        duration = float(getattr(snippet, "duration", 0.0) or 0.0)
        segments.append(
            {
                "start": round(start, 2),
                "end": round(start + duration, 2),
                "timestamp": format_timestamp(start),
                "text": text,
            }
        )

    if not segments:
        raise ValueError("YouTube captions were empty.")

    return segments, getattr(chosen, "language_code", langs[0])


def extract_youtube_captions_via_ytdlp(
    url: str,
    preferred_languages: Optional[list[str]] = None,
) -> tuple[list[dict[str, Any]], str]:
    """Secondary caption extraction using yt-dlp json3 subtitle URLs when available."""
    ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    subtitles = info.get("subtitles") or {}
    auto_captions = info.get("automatic_captions") or {}
    langs = [l for l in (preferred_languages or []) if l] + ["en", "en-US", "en-GB"]

    track_list = None
    chosen_lang = "en"
    for source_dict in (subtitles, auto_captions):
        for lang in langs:
            if lang in source_dict and source_dict[lang]:
                track_list = source_dict[lang]
                chosen_lang = lang
                break
        if track_list:
            break
    if not track_list:
        for source_dict in (subtitles, auto_captions):
            for lang, tracks in source_dict.items():
                if tracks and not lang.endswith("-orig"):
                    track_list = tracks
                    chosen_lang = lang
                    break
            if track_list:
                break

    if not track_list:
        raise ValueError("No subtitle tracks reported by yt-dlp.")

    json3_track = next((t for t in track_list if t.get("ext") == "json3" and t.get("url")), None)
    if not json3_track:
        raise ValueError("No json3 subtitle track available.")

    resp = httpx.get(json3_track["url"], timeout=20.0)
    resp.raise_for_status()
    events = resp.json().get("events") or []
    segments: list[dict[str, Any]] = []
    for ev in events:
        segs = ev.get("segs") or []
        raw_text = "".join(s.get("utf8", "") for s in segs)
        text = clean_transcript_text(raw_text)
        if not text:
            continue
        start = float(ev.get("tStartMs", 0) or 0) / 1000.0
        dur = float(ev.get("dDurationMs", 0) or 0) / 1000.0
        segments.append(
            {
                "start": round(start, 2),
                "end": round(start + dur, 2),
                "timestamp": format_timestamp(start),
                "text": text,
            }
        )

    if not segments:
        raise ValueError("yt-dlp json3 captions were empty.")
    return segments, chosen_lang


def _get_configured_stt_candidates(db: Session, user: User) -> list[dict[str, Any]]:
    """Return enabled, configured free-tier STT providers ordered by user preference then priority."""
    configs = (
        db.query(ProviderConfiguration)
        .filter(
            ProviderConfiguration.user_id == user.id,
            ProviderConfiguration.provider_name.in_(STT_PROVIDER_PRIORITY),
            ProviderConfiguration.enabled == True,  # noqa: E712
        )
        .all()
    )
    cfg_map = {c.provider_name: c for c in configs}

    order = list(STT_PROVIDER_PRIORITY)
    if user.primary_provider in order and user.routing_mode in ("manual", "fallback"):
        order = [user.primary_provider] + [p for p in order if p != user.primary_provider]
    elif user.routing_mode == "manual" and user.primary_provider not in order:
        # In manual mode with a non-STT text provider (e.g. OpenRouter/NVIDIA), still allow free STT providers
        # so transcription doesn't break when a video lacks subtitles!
        pass

    candidates: list[dict[str, Any]] = []
    for name in order:
        cfg = cfg_map.get(name)
        if not cfg or not cfg.encrypted_api_key:
            continue
        if name == "cloudflare" and not (cfg.account_id and cfg.account_id.strip()):
            continue
        try:
            key = decrypt_secret(cfg.encrypted_api_key)
        except Exception:
            continue
        if not key:
            continue
        candidates.append(
            {
                "provider_name": name,
                "api_key": key,
                "account_id": cfg.account_id,
                "config": cfg,
            }
        )
    return candidates


def _normalize_stt_chunk_output(res: dict[str, Any], offset_sec: float) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    raw_segments = res.get("segments") or []
    if raw_segments:
        for seg in raw_segments:
            text = clean_transcript_text(str(seg.get("text", "")))
            if not text:
                continue
            start = float(seg.get("start", 0.0) or 0.0) + offset_sec
            end = float(seg.get("end", start) or start) + offset_sec
            segments.append(
                {
                    "start": round(start, 2),
                    "end": round(end, 2),
                    "timestamp": format_timestamp(start),
                    "text": text,
                }
            )
    elif res.get("text"):
        text = clean_transcript_text(str(res["text"]))
        if text:
            segments.append(
                {
                    "start": round(offset_sec, 2),
                    "end": round(offset_sec, 2),
                    "timestamp": format_timestamp(offset_sec),
                    "text": text,
                }
            )
    return segments


async def _run_single_provider_stt(
    db: Session,
    user: User,
    candidate: dict[str, Any],
    audio_path: Path,
    language: Optional[str] = None,
) -> tuple[list[dict[str, Any]], str, str]:
    """Run chunked STT on one provider. Returns (segments, detected_lang, model_used)."""
    name = candidate["provider_name"]
    api_key = candidate["api_key"]
    account_id = candidate["account_id"]

    if name == "groq":
        # Groq allows up to 25MB per file
        chunks = split_audio_into_chunks(audio_path, max_chunk_mb=24, segment_seconds=2400)
        provider = GroqProvider()
        model_used = "whisper-large-v3-turbo"
    elif name == "gemini":
        # Gemini inlineData request body cap is 20MB -> keep raw MP3 <= 10MB (~13.3MB base64)
        chunks = split_audio_into_chunks(audio_path, max_chunk_mb=10, segment_seconds=720)
        provider = GeminiProvider()
        # Use user's selected Flash model if compatible, otherwise gemini-3.8-flash (falling back to gemini-3.5-flash-lite)
        sel = candidate["config"].manual_model_id or candidate["config"].selected_model or ""
        model_used = sel if (sel.startswith("gemini-3") and "flash" in sel) else "gemini-3.8-flash"
    elif name == "cloudflare":
        # Keep Cloudflare Worker binary payload compact (<= 8MB)
        chunks = split_audio_into_chunks(audio_path, max_chunk_mb=8, segment_seconds=600)
        provider = CloudflareProvider()
        model_used = "@cf/openai/whisper-large-v3-turbo"
    else:
        raise RuntimeError(f"Unsupported STT provider: {name}")

    all_segments: list[dict[str, Any]] = []
    detected_lang = language or "en"

    for chunk_path, offset_sec in chunks:
        try:
            if name == "groq":
                res = await provider.transcribe_audio(
                    api_key, str(chunk_path), model=model_used, language=language
                )
            elif name == "gemini":
                res = await provider.transcribe_audio(
                    api_key, str(chunk_path), model=model_used, language=language
                )
            else:
                try:
                    res = await provider.transcribe_audio(
                        api_key, account_id, str(chunk_path), model=model_used
                    )
                except Exception:
                    model_used = "@cf/openai/whisper"
                    res = await provider.transcribe_audio(
                        api_key, account_id, str(chunk_path), model=model_used
                    )

            db.add(
                ProviderUsageLog(
                    user_id=user.id,
                    provider_name=name,
                    model_name=model_used,
                    operation="speech_to_text",
                    success=True,
                )
            )
            db.commit()
        except Exception as exc:
            db.add(
                ProviderUsageLog(
                    user_id=user.id,
                    provider_name=name,
                    model_name=model_used,
                    operation="speech_to_text",
                    success=False,
                    error_type="stt_error",
                    error_message=str(exc)[:400],
                )
            )
            db.commit()
            raise

        if res.get("language"):
            detected_lang = str(res["language"])
        all_segments.extend(_normalize_stt_chunk_output(res, offset_sec))

    if not all_segments:
        raise RuntimeError(f"{name} speech-to-text produced no recognizable speech.")
    return all_segments, detected_lang, model_used


async def transcribe_audio_with_groq(
    db: Session,
    user: User,
    audio_path: Path,
    language: Optional[str] = None,
) -> tuple[list[dict[str, Any]], str]:
    """Backwards-compatible wrapper that runs Groq Whisper STT."""
    cands = [c for c in _get_configured_stt_candidates(db, user) if c["provider_name"] == "groq"]
    if not cands:
        raise RuntimeError(
            "Groq Cloud API key is not configured or disabled. "
            "Configure Groq, Google Gemini, or Cloudflare Workers AI in Settings for free speech-to-text."
        )
    segs, lang, _ = await _run_single_provider_stt(db, user, cands[0], audio_path, language=language)
    return segs, lang


async def transcribe_audio_multi_provider(
    db: Session,
    user: User,
    audio_path: Path,
    language: Optional[str] = None,
) -> tuple[list[dict[str, Any]], str, str]:
    """Transcribe audio across configured free-tier STT providers (Groq -> Gemini -> Cloudflare). Returns (segments, lang, source_tag)."""
    candidates = _get_configured_stt_candidates(db, user)
    if not candidates:
        raise RuntimeError(
            "No free speech-to-text provider is configured. Please enable and add an API key for at least one of: "
            "Groq Cloud (Whisper), Google Gemini (Flash Audio), or Cloudflare Workers AI (Whisper) in Settings."
        )

    errors: list[str] = []
    for cand in candidates:
        pname = cand["provider_name"]
        try:
            segs, lang, model_used = await _run_single_provider_stt(
                db, user, cand, audio_path, language=language
            )
            source_tag = "groq_whisper" if pname == "groq" else f"{pname}_stt"
            logger.info("Audio transcribed via %s (%s) for user %s", pname, model_used, user.id)
            return segs, lang, source_tag
        except Exception as exc:
            logger.warning("STT provider %s failed: %s", pname, exc)
            errors.append(f"{pname}: {exc}")
            continue

    raise RuntimeError("All configured free speech-to-text providers failed: " + "; ".join(errors))


def save_transcript_record(
    db: Session,
    lecture: Lecture,
    user_id: int,
    segments: list[dict[str, Any]],
    language: str,
    source: str,
) -> Transcript:
    full_text = "\n".join(f"[{s.get('timestamp', '00:00')}] {s['text']}" for s in segments)
    word_count = sum(len(s["text"].split()) for s in segments)

    existing = db.query(Transcript).filter(Transcript.lecture_id == lecture.id).first()
    if existing:
        existing.language = language
        existing.source = source
        existing.full_text = full_text
        existing.segments_json = segments
        existing.word_count = word_count
        db.commit()
        db.refresh(existing)
        return existing

    record = Transcript(
        lecture_id=lecture.id,
        user_id=user_id,
        language=language,
        source=source,
        full_text=full_text,
        segments_json=segments,
        word_count=word_count,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def parse_manual_transcript(raw_text: str) -> list[dict[str, Any]]:
    """Parse pasted plain text or timestamped lines into structured segments."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    segments: list[dict[str, Any]] = []
    ts_re = re.compile(r"^\[?(\d{1,2}):(\d{2})(?::(\d{2}))?\]?\s*(.+)$")

    for idx, line in enumerate(lines):
        m = ts_re.match(line)
        if m:
            g1, g2, g3, content = m.groups()
            if g3 is not None:
                secs = int(g1) * 3600 + int(g2) * 60 + int(g3)
            else:
                secs = int(g1) * 60 + int(g2)
            text = clean_transcript_text(content)
            if text:
                segments.append(
                    {
                        "start": float(secs),
                        "end": float(secs),
                        "timestamp": format_timestamp(secs),
                        "text": text,
                    }
                )
        else:
            text = clean_transcript_text(line)
            if text:
                est_sec = float(idx * 15)
                segments.append(
                    {
                        "start": est_sec,
                        "end": est_sec,
                        "timestamp": format_timestamp(est_sec),
                        "text": text,
                    }
                )
    return segments


async def run_lecture_transcription_pipeline(
    db: Session,
    lecture: Lecture,
    user: User,
    preferred_language: Optional[str] = None,
) -> Transcript:
    """Orchestrate caption extraction -> audio extraction -> multi-provider free STT (Groq / Gemini / Cloudflare)."""
    settings = get_settings()
    audio_dir = settings.storage_path / "audio"

    if lecture.source_type == "youtube" and lecture.youtube_video_id:
        lecture.status = "transcribing"
        lecture.progress_percent = 25
        lecture.status_message = "Checking available YouTube captions..."
        db.commit()

        # 1. Primary caption extraction (youtube-transcript-api)
        langs = [preferred_language] if preferred_language else None
        try:
            segments, detected_lang = extract_youtube_captions(lecture.youtube_video_id, langs)
            transcript = save_transcript_record(
                db, lecture, user.id, segments, detected_lang, source="youtube_captions"
            )
            lecture.status = "ready"
            lecture.progress_percent = 100
            lecture.status_message = f"Transcript extracted from YouTube captions ({detected_lang})."
            lecture.error_message = None
            db.commit()
            return transcript
        except Exception as caption_exc:
            logger.info("youtube-transcript-api unavailable for lecture %s: %s", lecture.id, caption_exc)

        # 2. Secondary caption check (yt-dlp json3 subtitles)
        try:
            segments, detected_lang = extract_youtube_captions_via_ytdlp(lecture.source_url or "", langs)
            transcript = save_transcript_record(
                db, lecture, user.id, segments, detected_lang, source="youtube_captions"
            )
            lecture.status = "ready"
            lecture.progress_percent = 100
            lecture.status_message = f"Transcript extracted from YouTube subtitles ({detected_lang})."
            lecture.error_message = None
            db.commit()
            return transcript
        except Exception as ytdlp_cap_exc:
            logger.info("No YouTube captions found via yt-dlp for lecture %s: %s", lecture.id, ytdlp_cap_exc)

        # 3. No subtitles exist -> check configured free STT providers (Groq, Gemini, Cloudflare)
        stt_cands = _get_configured_stt_candidates(db, user)
        if not stt_cands:
            lecture.status = "needs_transcript"
            lecture.progress_percent = 50
            lecture.status_message = (
                "This YouTube video has no subtitles. To transcribe audio automatically on the free tier, "
                "configure Groq Cloud, Google Gemini, or Cloudflare Workers AI in Settings — or paste the transcript manually."
            )
            lecture.error_message = "No subtitles available and no free STT provider (Groq/Gemini/Cloudflare) configured."
            db.commit()
            raise RuntimeError(lecture.status_message)

        try:
            lecture.progress_percent = 50
            lecture.status_message = "No subtitles found. Extracting audio stream for free AI speech-to-text..."
            db.commit()
            audio_path = download_youtube_audio(lecture.source_url or "", audio_dir, lecture.id)
            lecture.audio_path = str(audio_path)

            provider_names = ", ".join(c["provider_name"] for c in stt_cands)
            lecture.progress_percent = 75
            lecture.status_message = f"Transcribing lecture audio via free AI ({provider_names})..."
            db.commit()

            segments, detected_lang, source_tag = await transcribe_audio_multi_provider(
                db, user, audio_path, language=preferred_language
            )
            transcript = save_transcript_record(
                db, lecture, user.id, segments, detected_lang, source=source_tag
            )
            lecture.status = "ready"
            lecture.progress_percent = 100
            lecture.status_message = f"Transcribed audio via {source_tag.replace('_', ' ')} ({detected_lang})."
            lecture.error_message = None
            db.commit()
            return transcript
        except Exception as stt_exc:
            lecture.status = "needs_transcript"
            lecture.progress_percent = 65
            lecture.status_message = (
                f"Subtitles were unavailable and automatic audio transcription failed: {stt_exc}. "
                "You can retry after checking Settings or paste a manual transcript below."
            )
            lecture.error_message = str(stt_exc)
            db.commit()
            raise

    # Uploaded video/audio path
    if not lecture.file_path or not Path(lecture.file_path).exists():
        lecture.status = "needs_transcript"
        lecture.error_message = "Uploaded media file not found on disk."
        db.commit()
        raise RuntimeError(lecture.error_message)

    try:
        lecture.status = "processing"
        lecture.progress_percent = 30
        lecture.status_message = "Extracting audio track via FFmpeg..."
        db.commit()

        src_path = Path(lecture.file_path)
        out_mp3 = audio_dir / f"upload_lecture_{lecture.id}.mp3"
        audio_path = extract_audio_to_mp3(src_path, out_mp3)
        lecture.audio_path = str(audio_path)
        lecture.progress_percent = 60
        lecture.status = "transcribing"
        lecture.status_message = "Audio extracted. Running free AI speech-to-text transcription..."
        db.commit()

        segments, detected_lang, source_tag = await transcribe_audio_multi_provider(
            db, user, audio_path, language=preferred_language
        )
    except Exception as exc:
        lecture.status = "needs_transcript"
        lecture.progress_percent = 65
        lecture.status_message = (
            f"Audio extracted, but free speech-to-text could not complete: {exc}. "
            "Configure Groq Cloud, Google Gemini, or Cloudflare Workers AI in Settings, or enter a transcript manually."
        )
        lecture.error_message = str(exc)
        db.commit()
        raise

    transcript = save_transcript_record(
        db, lecture, user.id, segments, detected_lang, source=source_tag
    )
    lecture.status = "ready"
    lecture.progress_percent = 100
    lecture.status_message = f"Transcribed uploaded lecture via {source_tag.replace('_', ' ')} ({detected_lang})."
    lecture.error_message = None
    db.commit()
    return transcript
