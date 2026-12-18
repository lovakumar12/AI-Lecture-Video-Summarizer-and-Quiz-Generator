import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import Quiz, QuizAttempt, User
from app.database.repositories import (
    get_attempt_for_user,
    get_lecture_for_user,
    get_quiz_for_user,
    get_transcript_for_lecture,
)
from app.providers.ai_provider_router import NoEligibleProviderError
from app.security.authentication import get_current_user
from app.services.export_service import export_quiz_pdf, export_quiz_report_pdf
from app.services.quiz_generator import generate_quiz, grade_quiz_attempt

router = APIRouter(prefix="/api/quizzes", tags=["Quizzes"])


class GenerateQuizRequest(BaseModel):
    lecture_id: int
    num_questions: int = Field(default=10, ge=1, le=50)
    difficulty: str = Field(default="mixed")
    question_type: str = Field(default="mcq")
    topics: Optional[list[str]] = None
    language: str = Field(default="English", max_length=40)
    show_explanations: bool = True
    provider_override: Optional[str] = None
    model_override: Optional[str] = None


class SubmitAnswerItem(BaseModel):
    question_id: int
    user_answer: Optional[str] = None


class SubmitQuizRequest(BaseModel):
    answers: list[SubmitAnswerItem]
    time_taken_seconds: Optional[int] = Field(default=None, ge=0)


def _serialize_question(q, include_solution: bool = True) -> dict:
    item = {
        "id": q.id,
        "question_type": q.question_type,
        "question_text": q.question_text,
        "options": q.options_json,
        "difficulty": q.difficulty,
        "topic": q.topic,
        "timestamp_ref": q.timestamp_ref,
        "order_index": q.order_index,
    }
    if include_solution:
        item["correct_answer"] = q.correct_answer
        item["explanation"] = q.explanation
    return item


def _serialize_quiz_summary(q: Quiz) -> dict:
    attempts = sorted(q.attempts, key=lambda a: a.created_at, reverse=True)
    latest = attempts[0] if attempts else None
    return {
        "id": q.id,
        "lecture_id": q.lecture_id,
        "lecture_title": q.lecture.title if q.lecture else "",
        "title": q.title,
        "difficulty": q.difficulty,
        "question_type": q.question_type,
        "language": q.language,
        "num_questions": q.num_questions,
        "show_explanations": q.show_explanations,
        "provider_used": q.provider_used,
        "model_used": q.model_used,
        "attempts_count": len(attempts),
        "latest_score": latest.score_percent if latest else None,
        "created_at": q.created_at,
    }


def _serialize_attempt(attempt: QuizAttempt, quiz: Quiz) -> dict:
    ans_map = {a.question_id: a for a in attempt.answers}
    questions = sorted(quiz.questions, key=lambda q: q.order_index)
    review = []
    for q in questions:
        ans = ans_map.get(q.id)
        review.append(
            {
                "question_id": q.id,
                "question_type": q.question_type,
                "question_text": q.question_text,
                "options": q.options_json,
                "difficulty": q.difficulty,
                "topic": q.topic,
                "timestamp_ref": q.timestamp_ref,
                "user_answer": ans.user_answer if ans else None,
                "correct_answer": q.correct_answer,
                "is_correct": ans.is_correct if ans else False,
                "explanation": q.explanation if quiz.show_explanations else "",
            }
        )
    return {
        "attempt_id": attempt.id,
        "quiz_id": quiz.id,
        "quiz_title": quiz.title,
        "total_questions": attempt.total_questions,
        "correct_count": attempt.correct_count,
        "incorrect_count": attempt.incorrect_count,
        "unanswered_count": attempt.unanswered_count,
        "score_percent": attempt.score_percent,
        "time_taken_seconds": attempt.time_taken_seconds,
        "topic_breakdown": attempt.topic_breakdown_json,
        "difficulty_breakdown": attempt.difficulty_breakdown_json,
        "weak_areas": attempt.weak_areas_json,
        "question_review": review,
        "created_at": attempt.created_at,
    }


@router.post("/generate")
async def create_quiz(
    payload: GenerateQuizRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = get_lecture_for_user(db, payload.lecture_id, current_user.id)
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    transcript = get_transcript_for_lecture(db, lecture.id, current_user.id)
    if not transcript:
        raise HTTPException(status_code=400, detail="Lecture transcript is required before generating a quiz.")

    try:
        quiz = await generate_quiz(
            db,
            current_user,
            lecture,
            transcript,
            num_questions=payload.num_questions,
            difficulty=payload.difficulty,
            question_type=payload.question_type,
            topics=payload.topics,
            language=payload.language,
            show_explanations=payload.show_explanations,
            provider_override=payload.provider_override,
            model_override=payload.model_override,
        )
        data = _serialize_quiz_summary(quiz)
        data["questions"] = [_serialize_question(q, include_solution=False) for q in quiz.questions]
        return data
    except NoEligibleProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_quizzes(
    lecture_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Quiz).filter(Quiz.user_id == current_user.id)
    if lecture_id is not None:
        q = q.filter(Quiz.lecture_id == lecture_id)
    return [_serialize_quiz_summary(item) for item in q.order_by(Quiz.created_at.desc()).all()]


@router.get("/{quiz_id}")
def get_quiz(
    quiz_id: int,
    include_answers: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    quiz = get_quiz_for_user(db, quiz_id, current_user.id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    data = _serialize_quiz_summary(quiz)
    data["questions"] = [_serialize_question(q, include_solution=include_answers) for q in quiz.questions]
    return data


@router.post("/{quiz_id}/submit")
def submit_quiz(
    quiz_id: int,
    payload: SubmitQuizRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    quiz = get_quiz_for_user(db, quiz_id, current_user.id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    answers_map = {item.question_id: item.user_answer for item in payload.answers}
    attempt = grade_quiz_attempt(
        db, quiz, current_user, answers_map, time_taken_seconds=payload.time_taken_seconds
    )
    return _serialize_attempt(attempt, quiz)


@router.get("/{quiz_id}/results")
def get_quiz_results(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    quiz = get_quiz_for_user(db, quiz_id, current_user.id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.quiz_id == quiz.id, QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.desc())
        .all()
    )
    return {
        "quiz": _serialize_quiz_summary(quiz),
        "attempts": [_serialize_attempt(a, quiz) for a in attempts],
    }


@router.get("/{quiz_id}/export/json")
def download_quiz_json(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    quiz = get_quiz_for_user(db, quiz_id, current_user.id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    payload = _serialize_quiz_summary(quiz)
    payload["questions"] = [_serialize_question(q, include_solution=True) for q in quiz.questions]
    return Response(
        content=json.dumps(payload, indent=2, default=str),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="quiz_{quiz.id}.json"'},
    )


@router.get("/{quiz_id}/export/pdf")
def download_quiz_pdf(
    quiz_id: int,
    answer_key: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    quiz = get_quiz_for_user(db, quiz_id, current_user.id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    lecture_title = quiz.lecture.title if quiz.lecture else quiz.title
    pdf_bytes = export_quiz_pdf(lecture_title, quiz.title, quiz.questions, include_answers=answer_key)
    suffix = "answer_key" if answer_key else "questions"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="quiz_{quiz.id}_{suffix}.pdf"'},
    )


@router.get("/attempts/{attempt_id}/export/pdf")
def download_attempt_report_pdf(
    attempt_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    attempt = get_attempt_for_user(db, attempt_id, current_user.id)
    if not attempt:
        raise HTTPException(status_code=404, detail="Quiz attempt not found.")
    quiz = attempt.quiz
    lecture_title = quiz.lecture.title if quiz.lecture else quiz.title
    pdf_bytes = export_quiz_report_pdf(lecture_title, quiz.title, attempt, quiz.questions)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="quiz_report_{attempt.id}.pdf"'},
    )


@router.delete("/{quiz_id}")
def delete_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    quiz = get_quiz_for_user(db, quiz_id, current_user.id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    db.delete(quiz)
    db.commit()
    return {"status": "deleted", "id": quiz_id}
