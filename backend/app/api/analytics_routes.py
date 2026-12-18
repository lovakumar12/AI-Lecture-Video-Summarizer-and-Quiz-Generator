from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import (
    Lecture,
    ProviderConfiguration,
    ProviderUsageLog,
    Question,
    Quiz,
    QuizAttempt,
    StudyMaterial,
    Summary,
    User,
)
from app.database.repositories import ensure_user_provider_configs
from app.providers.ai_provider_router import PROVIDER_REGISTRY
from app.security.authentication import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview")
def get_analytics_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    total_lectures = db.query(func.count(Lecture.id)).filter(Lecture.user_id == current_user.id).scalar() or 0
    total_summaries = db.query(func.count(Summary.id)).filter(Summary.user_id == current_user.id).scalar() or 0
    total_quizzes = db.query(func.count(Quiz.id)).filter(Quiz.user_id == current_user.id).scalar() or 0
    total_questions = (
        db.query(func.count(Question.id))
        .join(Quiz, Question.quiz_id == Quiz.id)
        .filter(Quiz.user_id == current_user.id)
        .scalar()
        or 0
    )
    total_study_materials = (
        db.query(func.count(StudyMaterial.id)).filter(StudyMaterial.user_id == current_user.id).scalar() or 0
    )
    avg_score = (
        db.query(func.avg(QuizAttempt.score_percent)).filter(QuizAttempt.user_id == current_user.id).scalar()
    )

    # Recent activity across lectures, summaries, quizzes
    recent_lectures = (
        db.query(Lecture)
        .filter(Lecture.user_id == current_user.id)
        .order_by(Lecture.created_at.desc())
        .limit(5)
        .all()
    )
    recent_attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.desc())
        .limit(5)
        .all()
    )
    recent_activity = []
    for lec in recent_lectures:
        recent_activity.append(
            {
                "kind": "lecture",
                "id": lec.id,
                "title": lec.title,
                "status": lec.status,
                "timestamp": lec.created_at,
            }
        )
    for att in recent_attempts:
        recent_activity.append(
            {
                "kind": "quiz_attempt",
                "id": att.quiz_id,
                "title": f"{att.quiz.title if att.quiz else 'Quiz'} ({att.score_percent}%)",
                "status": "completed",
                "timestamp": att.created_at,
            }
        )
    recent_activity.sort(key=lambda x: x["timestamp"], reverse=True)

    # AI Provider usage aggregation (strictly from real recorded ProviderUsageLog rows; no fabricated counts)
    usage_logs = (
        db.query(ProviderUsageLog)
        .filter(ProviderUsageLog.user_id == current_user.id)
        .order_by(ProviderUsageLog.created_at.desc())
        .all()
    )

    by_provider_model: dict[tuple[str, str], dict] = {}
    fallback_events = []
    for log in usage_logs:
        key = (log.provider_name, log.model_name)
        bucket = by_provider_model.setdefault(
            key,
            {
                "provider_name": log.provider_name,
                "model_name": log.model_name,
                "requests_made": 0,
                "successful_requests": 0,
                "failed_requests": 0,
                "fallback_requests": 0,
                "tokens_consumed": 0,
                "tokens_reported_count": 0,
            },
        )
        bucket["requests_made"] += 1
        if log.success:
            bucket["successful_requests"] += 1
        else:
            bucket["failed_requests"] += 1
        if log.is_fallback:
            bucket["fallback_requests"] += 1
            fallback_events.append(
                {
                    "id": log.id,
                    "from_provider": log.fallback_from,
                    "to_provider": log.provider_name,
                    "model_name": log.model_name,
                    "operation": log.operation,
                    "success": log.success,
                    "timestamp": log.created_at,
                }
            )
        if log.total_tokens is not None:
            bucket["tokens_consumed"] += log.total_tokens
            bucket["tokens_reported_count"] += 1

    configs = ensure_user_provider_configs(db, current_user.id)
    provider_health = []
    for cfg in configs:
        p = PROVIDER_REGISTRY[cfg.provider_name]
        provider_health.append(
            {
                "provider_name": cfg.provider_name,
                "display_name": p.display_name,
                "enabled": cfg.enabled,
                "status": cfg.status if cfg.enabled or not cfg.encrypted_api_key else "disabled",
                "selected_model": cfg.manual_model_id or cfg.selected_model,
                "free_tier_info": cfg.free_tier_info or p.get_free_tier_notice(),
            }
        )

    return {
        "totals": {
            "lectures": total_lectures,
            "summaries": total_summaries,
            "quizzes": total_quizzes,
            "questions": total_questions,
            "study_materials": total_study_materials,
            "average_quiz_score": round(float(avg_score), 1) if avg_score is not None else None,
        },
        "recent_activity": recent_activity[:10],
        "provider_usage": [
            {
                **row,
                "tokens_consumed": row["tokens_consumed"] if row["tokens_reported_count"] > 0 else None,
            }
            for row in by_provider_model.values()
        ],
        "fallback_events": fallback_events[:20],
        "provider_health": provider_health,
        "routing_mode": current_user.routing_mode,
        "free_only_mode": current_user.free_only_mode,
    }
