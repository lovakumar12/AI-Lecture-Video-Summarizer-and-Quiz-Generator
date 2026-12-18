from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import Summary, User
from app.database.repositories import get_lecture_for_user, get_summary_for_user, get_transcript_for_lecture
from app.providers.ai_provider_router import NoEligibleProviderError
from app.security.authentication import get_current_user
from app.services.export_service import export_summary_pdf
from app.services.summarization_service import SUMMARY_TYPE_LABELS, generate_lecture_summary

router = APIRouter(prefix="/api/summaries", tags=["Summaries"])


class GenerateSummaryRequest(BaseModel):
    lecture_id: int
    summary_type: str = Field(default="detailed")
    provider_override: Optional[str] = None
    model_override: Optional[str] = None


def _serialize_summary(s: Summary) -> dict:
    return {
        "id": s.id,
        "lecture_id": s.lecture_id,
        "lecture_title": s.lecture.title if s.lecture else "",
        "summary_type": s.summary_type,
        "summary_type_label": SUMMARY_TYPE_LABELS.get(s.summary_type, s.summary_type),
        "title": s.title,
        "content": s.content_json,
        "provider_used": s.provider_used,
        "model_used": s.model_used,
        "created_at": s.created_at,
    }


@router.post("/generate")
async def create_summary(
    payload: GenerateSummaryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, payload.lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    transcript = get_transcript_for_lecture(db, lecture.id, current_user.id)
    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="Lecture transcript is not available yet. Extract captions, transcribe audio, or enter a manual transcript first.",
        )

    try:
        summary = await generate_lecture_summary(
            db,
            current_user,
            lecture,
            transcript,
            summary_type=payload.summary_type,
            provider_override=payload.provider_override,
            model_override=payload.model_override,
        )
        return _serialize_summary(summary)
    except NoEligibleProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_summaries(
    lecture_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Summary).filter(Summary.user_id == current_user.id)
    if lecture_id is not None:
        q = q.filter(Summary.lecture_id == lecture_id)
    rows = q.order_by(Summary.created_at.desc()).all()
    return [_serialize_summary(r) for r in rows]


@router.get("/{summary_id}")
def get_summary(
    summary_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    s = get_summary_for_user(db, summary_id, current_user.id)
    if not s:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return _serialize_summary(s)


@router.get("/{summary_id}/export/pdf")
def download_summary_pdf(
    summary_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    s = get_summary_for_user(db, summary_id, current_user.id)
    if not s:
        raise HTTPException(status_code=404, detail="Summary not found.")
    lecture_title = s.lecture.title if s.lecture else s.title
    pdf_bytes = export_summary_pdf(lecture_title, s.summary_type, s.content_json, s.provider_used, s.model_used)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="summary_{s.id}.pdf"'},
    )


@router.delete("/{summary_id}")
def delete_summary(
    summary_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    s = get_summary_for_user(db, summary_id, current_user.id)
    if not s:
        raise HTTPException(status_code=404, detail="Summary not found.")
    db.delete(s)
    db.commit()
    return {"status": "deleted", "id": summary_id}
