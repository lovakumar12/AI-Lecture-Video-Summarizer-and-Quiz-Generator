from typing import Optional
from sqlalchemy.orm import Session
from app.database.models import (
    Lecture,
    ProviderConfiguration,
    Quiz,
    QuizAttempt,
    StudyMaterial,
    Summary,
    Transcript,
    User,
)

SUPPORTED_PROVIDERS = [
    "gemini",
    "groq",
    "openrouter",
    "huggingface",
    "cloudflare",
    "nvidia",
]


def ensure_user_provider_configs(db: Session, user_id: int) -> list[ProviderConfiguration]:
    existing = {
        cfg.provider_name: cfg
        for cfg in db.query(ProviderConfiguration)
        .filter(ProviderConfiguration.user_id == user_id)
        .all()
    }
    created = False
    for name in SUPPORTED_PROVIDERS:
        if name not in existing:
            cfg = ProviderConfiguration(
                user_id=user_id,
                provider_name=name,
                enabled=False,
                status="not_configured",
            )
            db.add(cfg)
            existing[name] = cfg
            created = True
    if created:
        db.commit()
        for cfg in existing.values():
            db.refresh(cfg)
    return [existing[name] for name in SUPPORTED_PROVIDERS]


def get_lecture_for_user(db: Session, lecture_id: int, user_id: int) -> Optional[Lecture]:
    return (
        db.query(Lecture)
        .filter(Lecture.id == lecture_id, Lecture.user_id == user_id)
        .first()
    )


def get_transcript_for_lecture(db: Session, lecture_id: int, user_id: int) -> Optional[Transcript]:
    return (
        db.query(Transcript)
        .filter(Transcript.lecture_id == lecture_id, Transcript.user_id == user_id)
        .first()
    )


def get_summary_for_user(db: Session, summary_id: int, user_id: int) -> Optional[Summary]:
    return (
        db.query(Summary)
        .filter(Summary.id == summary_id, Summary.user_id == user_id)
        .first()
    )


def get_quiz_for_user(db: Session, quiz_id: int, user_id: int) -> Optional[Quiz]:
    return (
        db.query(Quiz)
        .filter(Quiz.id == quiz_id, Quiz.user_id == user_id)
        .first()
    )


def get_attempt_for_user(db: Session, attempt_id: int, user_id: int) -> Optional[QuizAttempt]:
    return (
        db.query(QuizAttempt)
        .filter(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user_id)
        .first()
    )


def get_study_material_for_user(db: Session, material_id: int, user_id: int) -> Optional[StudyMaterial]:
    return (
        db.query(StudyMaterial)
        .filter(StudyMaterial.id == material_id, StudyMaterial.user_id == user_id)
        .first()
    )
