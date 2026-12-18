from typing import Any, Optional
from sqlalchemy.orm import Session

from app.database.models import Lecture, StudyMaterial, Transcript, User
from app.providers.ai_provider_router import ai_router
from app.utils.chunking import chunk_transcript_segments, extract_json_from_response

MATERIAL_TYPE_LABELS = {
    "lecture_notes": "Structured Lecture Notes",
    "important_questions": "Important Questions & Answers",
    "flashcards": "Study Flashcards",
    "revision_notes": "Quick Revision Notes",
    "glossary": "Concept Glossary",
    "topic_explanations": "Topic-wise Deep Explanations",
    "exam_prep": "Exam Preparation Guide",
}

MATERIAL_SCHEMAS = {
    "lecture_notes": '{"sections": [{"heading": "string", "bullet_points": ["string"], "key_insight": "string"}]}',
    "important_questions": '{"questions": [{"question": "string", "answer": "string", "difficulty": "easy|medium|hard", "topic": "string"}]}',
    "flashcards": '{"cards": [{"front": "string", "back": "string", "topic": "string", "hint": "string"}]}',
    "revision_notes": '{"high_yield_points": ["string"], "formulas_and_rules": ["string"], "common_mistakes": ["string"], "last_minute_checklist": ["string"]}',
    "glossary": '{"terms": [{"term": "string", "definition": "string", "context_example": "string"}]}',
    "topic_explanations": '{"topics": [{"topic": "string", "overview": "string", "step_by_step_breakdown": ["string"], "real_world_example": "string"}]}',
    "exam_prep": '{"key_themes": ["string"], "likely_exam_questions": [{"question": "string", "marking_rubric": ["string"]}], "study_strategy": ["string"]}',
}


async def generate_study_material(
    db: Session,
    user: User,
    lecture: Lecture,
    transcript: Transcript,
    *,
    material_type: str,
    provider_override: Optional[str] = None,
    model_override: Optional[str] = None,
) -> StudyMaterial:
    if material_type not in MATERIAL_TYPE_LABELS:
        raise ValueError(f"Unsupported material_type '{material_type}'.")

    segments = transcript.segments_json or [{"timestamp": "00:00", "text": transcript.full_text}]
    chunks = chunk_transcript_segments(segments, max_tokens_per_chunk=3500, overlap_segments=1)
    context_text = "\n\n".join(c["text"] for c in chunks[:3])

    schema_hint = MATERIAL_SCHEMAS[material_type]
    label = MATERIAL_TYPE_LABELS[material_type]

    prompt = (
        f"Create '{label}' strictly grounded in the lecture transcript below.\n"
        f"Lecture Title: {lecture.title}\n\n"
        f"Return ONLY valid JSON matching this structure:\n{schema_hint}\n\n"
        f"TRANSCRIPT:\n{context_text}"
    )

    resp = await ai_router.generate(
        db,
        user,
        [
            {
                "role": "system",
                "content": "You are an academic study-material author. Return clean, accurate JSON grounded only in the lecture.",
            },
            {"role": "user", "content": prompt},
        ],
        operation=f"study_material_{material_type}",
        temperature=0.25,
        max_tokens=4096,
        json_mode=True,
        provider_override=provider_override,
        model_override=model_override,
    )

    parsed = extract_json_from_response(resp.text)
    if not isinstance(parsed, dict):
        parsed = {"items": parsed}

    material = StudyMaterial(
        lecture_id=lecture.id,
        user_id=user.id,
        material_type=material_type,
        title=f"{label} — {lecture.title}"[:300],
        content_json=parsed,
        provider_used=resp.provider_name,
        model_used=resp.model_name,
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material
