from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import StudyMaterial, User
from app.database.repositories import (
    get_lecture_for_user,
    get_study_material_for_user,
    get_transcript_for_lecture,
)
from app.providers.ai_provider_router import NoEligibleProviderError
from app.security.authentication import get_current_user
from app.services.export_service import export_study_material_pdf
from app.services.study_material_service import MATERIAL_TYPE_LABELS, generate_study_material

router = APIRouter(prefix="/api/study-materials", tags=["Study Materials"])


class GenerateStudyMaterialRequest(BaseModel):
    lecture_id: int
    material_type: str
    provider_override: Optional[str] = None
    model_override: Optional[str] = None


def _serialize_material(m: StudyMaterial) -> dict:
    return {
        "id": m.id,
        "lecture_id": m.lecture_id,
        "lecture_title": m.lecture.title if m.lecture else "",
        "material_type": m.material_type,
        "material_type_label": MATERIAL_TYPE_LABELS.get(m.material_type, m.material_type),
        "title": m.title,
        "content": m.content_json,
        "provider_used": m.provider_used,
        "model_used": m.model_used,
        "created_at": m.created_at,
    }


@router.post("/generate")
async def create_study_material(
    payload: GenerateStudyMaterialRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, payload.lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    transcript = get_transcript_for_lecture(db, lecture.id, current_user.id)
    if not transcript:
        raise HTTPException(status_code=400, detail="Lecture transcript is required before generating study materials.")
    try:
        mat = await generate_study_material(
            db,
            current_user,
            lecture,
            transcript,
            material_type=payload.material_type,
            provider_override=payload.provider_override,
            model_override=payload.model_override,
        )
        return _serialize_material(mat)
    except NoEligibleProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_study_materials(
    lecture_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(StudyMaterial).filter(StudyMaterial.user_id == current_user.id)
    if lecture_id is not None:
        q = q.filter(StudyMaterial.lecture_id == lecture_id)
    return [_serialize_material(m) for m in q.order_by(StudyMaterial.created_at.desc()).all()]


@router.get("/{material_id}/export/pdf")
def download_study_material_pdf(
    material_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    m = get_study_material_for_user(db, material_id, current_user.id)
    if not m:
        raise HTTPException(status_code=404, detail="Study material not found.")
    lecture_title = m.lecture.title if m.lecture else m.title
    pdf_bytes = export_study_material_pdf(lecture_title, m.material_type, m.title, m.content_json)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="study_material_{m.id}.pdf"'},
    )


@router.delete("/{material_id}")
def delete_study_material(
    material_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    m = get_study_material_for_user(db, material_id, current_user.id)
    if not m:
        raise HTTPException(status_code=404, detail="Study material not found.")
    db.delete(m)
    db.commit()
    return {"status": "deleted", "id": material_id}
