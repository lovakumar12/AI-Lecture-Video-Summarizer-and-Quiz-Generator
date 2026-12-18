import asyncio
import uuid
from pathlib import Path
from typing import Optional
import aiofiles
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.database import SessionLocal, get_db
from app.database.models import Lecture, User
from app.database.repositories import get_lecture_for_user
from app.security.authentication import get_current_user
from app.services.transcription_service import run_lecture_transcription_pipeline
from app.services.video_service import (
    cleanup_lecture_media_files,
    fetch_youtube_metadata,
    probe_media_duration,
)
from app.utils.logging import get_logger
from app.utils.validation import validate_media_filename, validate_youtube_url

logger = get_logger(__name__)
router = APIRouter(prefix="/api/videos", tags=["Videos & Lectures"])


class YouTubeIngestRequest(BaseModel):
    url: str = Field(min_length=10, max_length=1000)
    language: Optional[str] = Field(default=None, max_length=16)


def _serialize_lecture(lec: Lecture) -> dict:
    return {
        "id": lec.id,
        "title": lec.title,
        "source_type": lec.source_type,
        "source_url": lec.source_url,
        "youtube_video_id": lec.youtube_video_id,
        "channel_name": lec.channel_name,
        "thumbnail_url": lec.thumbnail_url,
        "duration_seconds": lec.duration_seconds,
        "status": lec.status,
        "progress_percent": lec.progress_percent,
        "status_message": lec.status_message,
        "error_message": lec.error_message,
        "available_caption_languages": lec.available_caption_languages or [],
        "has_transcript": lec.transcript is not None,
        "summaries_count": len(lec.summaries),
        "quizzes_count": len(lec.quizzes),
        "study_materials_count": len(lec.study_materials),
        "created_at": lec.created_at,
        "updated_at": lec.updated_at,
    }


def _background_process_lecture(lecture_id: int, user_id: int, preferred_language: Optional[str]) -> None:
    db = SessionLocal()
    try:
        lecture = db.query(Lecture).filter(Lecture.id == lecture_id, Lecture.user_id == user_id).first()
        user = db.query(User).filter(User.id == user_id).first()
        if not lecture or not user:
            return
        asyncio.run(run_lecture_transcription_pipeline(db, lecture, user, preferred_language))
    except Exception as exc:
        logger.warning("Background lecture processing %s ended with notice: %s", lecture_id, exc)
    finally:
        db.close()


@router.post("/youtube", status_code=status.HTTP_201_CREATED)
def ingest_youtube_lecture(
    payload: YouTubeIngestRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        validate_youtube_url(payload.url)
        meta = fetch_youtube_metadata(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    lecture = Lecture(
        user_id=current_user.id,
        title=meta["title"],
        source_type="youtube",
        source_url=payload.url.strip(),
        youtube_video_id=meta["video_id"],
        channel_name=meta.get("channel_name"),
        thumbnail_url=meta.get("thumbnail_url"),
        duration_seconds=meta.get("duration_seconds"),
        available_caption_languages=meta.get("available_caption_languages"),
        status="processing",
        progress_percent=15,
        status_message="Metadata retrieved. Scheduling transcript extraction...",
    )
    db.add(lecture)
    db.commit()
    db.refresh(lecture)

    background_tasks.add_task(_background_process_lecture, lecture.id, current_user.id, payload.language)
    return _serialize_lecture(lecture)


@router.post("/youtube/preview")
def preview_youtube_lecture(
    payload: YouTubeIngestRequest,
    _current_user: User = Depends(get_current_user),
):
    try:
        validate_youtube_url(payload.url)
        return fetch_youtube_metadata(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_lecture_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    language: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    settings = get_settings()
    try:
        ext = validate_media_filename(file.filename or "")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    upload_dir = settings.storage_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{current_user.id}_{uuid.uuid4().hex}{ext}"
    dest_path = upload_dir / safe_name

    total_written = 0
    try:
        async with aiofiles.open(dest_path, "wb") as out_file:
            while True:
                chunk = await file.read(1024 * 1024)  # 1MB streaming chunks
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
                    )
                await out_file.write(chunk)
    except HTTPException:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    duration = probe_media_duration(dest_path)
    clean_title = (title or "").strip() or Path(file.filename or "Uploaded Lecture").stem

    lecture = Lecture(
        user_id=current_user.id,
        title=clean_title[:300],
        source_type="upload",
        file_path=str(dest_path),
        duration_seconds=duration,
        status="processing",
        progress_percent=20,
        status_message="Media uploaded. Extracting audio and preparing transcription...",
    )
    db.add(lecture)
    db.commit()
    db.refresh(lecture)

    background_tasks.add_task(_background_process_lecture, lecture.id, current_user.id, language)
    return _serialize_lecture(lecture)


@router.get("")
def list_lectures(
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Lecture).filter(Lecture.user_id == current_user.id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(Lecture.title.ilike(term))
    lectures = query.order_by(Lecture.created_at.desc()).all()
    return [_serialize_lecture(l) for l in lectures]


@router.get("/{lecture_id}")
def get_lecture(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    return _serialize_lecture(lecture)


@router.delete("/{lecture_id}")
def delete_lecture(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    cleanup_lecture_media_files(lecture.file_path, lecture.audio_path)
    db.delete(lecture)
    db.commit()
    return {"status": "deleted", "id": lecture_id}
