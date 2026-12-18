from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import User
from app.database.repositories import get_lecture_for_user, get_transcript_for_lecture
from app.security.authentication import get_current_user
from app.services.transcription_service import (
    parse_manual_transcript,
    run_lecture_transcription_pipeline,
    save_transcript_record,
)

router = APIRouter(prefix="/api/transcription", tags=["Transcription"])


class TranscribeRequest(BaseModel):
    language: Optional[str] = Field(default=None, max_length=16)


class ManualTranscriptRequest(BaseModel):
    text: str = Field(min_length=20)
    language: str = Field(default="en", max_length=16)


def _serialize_transcript(tr) -> dict:
    return {
        "id": tr.id,
        "lecture_id": tr.lecture_id,
        "language": tr.language,
        "source": tr.source,
        "full_text": tr.full_text,
        "segments": tr.segments_json,
        "word_count": tr.word_count,
        "created_at": tr.created_at,
    }


@router.post("/{lecture_id}")
async def trigger_transcription(
    lecture_id: int,
    payload: Optional[TranscribeRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    try:
        tr = await run_lecture_transcription_pipeline(
            db, lecture, current_user, payload.language if payload else None
        )
        return _serialize_transcript(tr)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{lecture_id}/manual")
def save_manual_transcript(
    lecture_id: int,
    payload: ManualTranscriptRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    segments = parse_manual_transcript(payload.text)
    if not segments:
        raise HTTPException(status_code=400, detail="Could not parse any valid transcript text.")
    tr = save_transcript_record(
        db, lecture, current_user.id, segments, payload.language, source="manual"
    )
    lecture.status = "ready"
    lecture.progress_percent = 100
    lecture.status_message = "Manual transcript saved and ready for AI processing."
    lecture.error_message = None
    db.commit()
    return _serialize_transcript(tr)


@router.get("/{lecture_id}")
def get_transcript(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    tr = get_transcript_for_lecture(db, lecture_id, current_user.id)
    if not tr:
        raise HTTPException(status_code=404, detail="Transcript not yet available for this lecture.")
    return _serialize_transcript(tr)


@router.get("/{lecture_id}/export.txt")
def export_transcript_txt(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    tr = get_transcript_for_lecture(db, lecture_id, current_user.id)
    if not tr:
        raise HTTPException(status_code=404, detail="Transcript not found.")
    header = f"{lecture.title}\nSource: {tr.source} | Language: {tr.language}\n{'=' * 60}\n\n"
    return PlainTextResponse(
        content=header + tr.full_text,
        headers={"Content-Disposition": f'attachment; filename="lecture_{lecture.id}_transcript.txt"'},
    )
