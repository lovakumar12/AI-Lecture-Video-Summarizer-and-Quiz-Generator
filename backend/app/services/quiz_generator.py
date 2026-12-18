import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.database.models import Lecture, Question, Quiz, QuizAnswer, QuizAttempt, Transcript, User
from app.providers.ai_provider_router import ai_router
from app.utils.chunking import chunk_transcript_segments, extract_json_from_response


VALID_DIFFICULTIES = {"easy", "medium", "hard", "mixed"}
VALID_QUESTION_TYPES = {"mcq", "true_false", "fill_in_blank", "short_answer", "conceptual", "mixed"}


def _normalize_question_type(raw_type: str, requested_type: str) -> str:
    t = (raw_type or requested_type or "mcq").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "multiple_choice": "mcq",
        "true/false": "true_false",
        "tf": "true_false",
        "fill_in_the_blank": "fill_in_blank",
        "fill_in_the_blanks": "fill_in_blank",
        "short": "short_answer",
    }
    t = aliases.get(t, t)
    if t in {"mcq", "true_false", "fill_in_blank", "short_answer", "conceptual"}:
        return t
    return "mcq" if requested_type == "mixed" else requested_type


def _resolve_mcq_answer(options: list[str], raw_answer: Any) -> Optional[str]:
    if not options or len(options) != 4:
        return None
    ans = str(raw_answer or "").strip()
    if not ans:
        return None
    # Direct match
    for opt in options:
        if opt.strip().lower() == ans.lower():
            return opt.strip()
    # Letter match: A, B, C, D or "A." or "Option A"
    letter_match = re.match(r"^(?:option\s*)?([A-Da-d])(?:[\.\)\:]|\s|$)", ans)
    if letter_match:
        idx = ord(letter_match.group(1).upper()) - ord("A")
        if 0 <= idx < 4:
            return options[idx].strip()
    # Prefix strip match (e.g. option is "A. Foo" and answer is "Foo" or vice versa)
    clean_ans = re.sub(r"^[A-Da-d][\.\)\:]\s*", "", ans).strip().lower()
    for opt in options:
        clean_opt = re.sub(r"^[A-Da-d][\.\)\:]\s*", "", opt).strip().lower()
        if clean_opt == clean_ans:
            return opt.strip()
    return None


def validate_and_normalize_question(
    raw: dict[str, Any],
    requested_type: str,
    requested_difficulty: str,
) -> Optional[dict[str, Any]]:
    if not isinstance(raw, dict):
        return None

    q_text = str(raw.get("question_text") or raw.get("question") or "").strip()
    if len(q_text) < 10:
        return None

    q_type = _normalize_question_type(str(raw.get("question_type") or ""), requested_type)
    diff = str(raw.get("difficulty") or requested_difficulty or "medium").strip().lower()
    if diff not in {"easy", "medium", "hard"}:
        diff = "medium"

    topic = str(raw.get("topic") or "Core Concepts").strip()[:150]
    explanation = str(raw.get("explanation") or "").strip()
    if len(explanation) < 5:
        return None
    ts_ref = str(raw.get("timestamp_ref") or raw.get("timestamp") or "").strip()[:40] or None

    if q_type == "mcq":
        raw_opts = raw.get("options")
        if not isinstance(raw_opts, list) or len(raw_opts) != 4:
            return None
        options = [re.sub(r"^[A-Da-d][\.\)\:]\s*", "", str(o).strip()) for o in raw_opts]
        if any(not o for o in options) or len({o.lower() for o in options}) != 4:
            return None
        correct = _resolve_mcq_answer(options, raw.get("correct_answer"))
        if not correct:
            return None
        return {
            "question_type": "mcq",
            "question_text": q_text,
            "options_json": options,
            "correct_answer": correct,
            "explanation": explanation,
            "difficulty": diff,
            "topic": topic,
            "timestamp_ref": ts_ref,
        }

    if q_type == "true_false":
        ans = str(raw.get("correct_answer") or "").strip().lower()
        if ans not in {"true", "false"}:
            return None
        return {
            "question_type": "true_false",
            "question_text": q_text,
            "options_json": ["True", "False"],
            "correct_answer": "True" if ans == "true" else "False",
            "explanation": explanation,
            "difficulty": diff,
            "topic": topic,
            "timestamp_ref": ts_ref,
        }

    correct = str(raw.get("correct_answer") or "").strip()
    if not correct:
        return None
    return {
        "question_type": q_type,
        "question_text": q_text,
        "options_json": None,
        "correct_answer": correct,
        "explanation": explanation,
        "difficulty": diff,
        "topic": topic,
        "timestamp_ref": ts_ref,
    }


def _build_quiz_prompt(
    lecture_title: str,
    context_text: str,
    num_questions: int,
    difficulty: str,
    question_type: str,
    topics: Optional[list[str]],
    language: str,
    exclude_questions: Optional[list[str]] = None,
) -> str:
    topic_clause = (
        f"Focus especially on these topics: {', '.join(topics)}."
        if topics
        else "Cover the main topics across the entire lecture evenly."
    )
    diff_clause = (
        "Include a balanced mix of easy (~30%), medium (~45%), and hard (~25%) questions."
        if difficulty == "mixed"
        else f"All questions must be '{difficulty}' difficulty."
    )
    type_clause = (
        "Include a mix of 'mcq', 'true_false', 'fill_in_blank', 'short_answer', and 'conceptual' questions."
        if question_type == "mixed"
        else f"All questions must have question_type='{question_type}'."
    )
    exclude_clause = ""
    if exclude_questions:
        sample = "\n".join(f"- {q}" for q in exclude_questions[:25])
        exclude_clause = f"\nDo NOT duplicate or closely rephrase these already-generated questions:\n{sample}\n"

    return f"""Generate exactly {num_questions} unique educational quiz questions grounded STRICTLY in the lecture transcript below.
Lecture Title: {lecture_title}
Language: {language}
{topic_clause}
{diff_clause}
{type_clause}
{exclude_clause}

Rules:
1. Never invent facts outside the lecture content.
2. For 'mcq', provide EXACTLY 4 distinct options (without "A."/"B." prefixes) and set "correct_answer" to the EXACT string of the single correct option.
3. For 'true_false', set "options" to ["True", "False"] and "correct_answer" to "True" or "False".
4. For 'fill_in_blank', include '____' in the question_text and set "options" to null.
5. For 'short_answer' and 'conceptual', set "options" to null and provide a concise model "correct_answer".
6. Every question must include an accurate "explanation", "difficulty" ("easy"|"medium"|"hard"), "topic", and "timestamp_ref" (e.g. "04:15" from the transcript if present).

Return ONLY a valid JSON object:
{{
  "questions": [
    {{
      "question_type": "mcq",
      "question_text": "string",
      "options": ["opt1", "opt2", "opt3", "opt4"],
      "correct_answer": "opt1",
      "explanation": "string",
      "difficulty": "medium",
      "topic": "string",
      "timestamp_ref": "04:15"
    }}
  ]
}}

LECTURE CONTEXT:
{context_text}"""


async def generate_quiz(
    db: Session,
    user: User,
    lecture: Lecture,
    transcript: Transcript,
    *,
    num_questions: int = 10,
    difficulty: str = "mixed",
    question_type: str = "mcq",
    topics: Optional[list[str]] = None,
    language: str = "English",
    show_explanations: bool = True,
    provider_override: Optional[str] = None,
    model_override: Optional[str] = None,
) -> Quiz:
    if difficulty not in VALID_DIFFICULTIES:
        raise ValueError(f"Unsupported difficulty '{difficulty}'.")
    if question_type not in VALID_QUESTION_TYPES:
        raise ValueError(f"Unsupported question_type '{question_type}'.")

    # Prepare condensed context if transcript is very long
    segments = transcript.segments_json or [{"timestamp": "00:00", "text": transcript.full_text}]
    chunks = chunk_transcript_segments(segments, max_tokens_per_chunk=3500, overlap_segments=1)
    if len(chunks) <= 2:
        context_text = "\n\n".join(c["text"] for c in chunks)
    else:
        # Sample evenly across chunks to stay within free-tier context limits while covering whole lecture
        step = max(1, len(chunks) // 4)
        selected = chunks[::step][:4]
        context_text = "\n\n---\n\n".join(c["text"] for c in selected)

    system_msg = (
        "You are an expert professor and assessment designer. Generate strictly validated, "
        "non-duplicate quiz questions grounded solely in the lecture transcript."
    )

    valid_questions: list[dict[str, Any]] = []
    seen_texts: set[str] = set()
    used_provider = ""
    used_model = ""

    max_attempts = 3
    attempt = 0
    while len(valid_questions) < num_questions and attempt < max_attempts:
        attempt += 1
        remaining = num_questions - len(valid_questions)
        ask_count = min(remaining + (2 if attempt == 1 else 1), 25)
        prompt = _build_quiz_prompt(
            lecture.title,
            context_text,
            ask_count,
            difficulty,
            question_type,
            topics,
            language,
            exclude_questions=[q["question_text"] for q in valid_questions],
        )
        resp = await ai_router.generate(
            db,
            user,
            [{"role": "system", "content": system_msg}, {"role": "user", "content": prompt}],
            operation="quiz_generation",
            temperature=0.25,
            max_tokens=4096,
            json_mode=True,
            provider_override=provider_override,
            model_override=model_override,
        )
        used_provider = resp.provider_name
        used_model = resp.model_name

        try:
            parsed = extract_json_from_response(resp.text)
        except ValueError:
            continue

        raw_list = parsed.get("questions") if isinstance(parsed, dict) else parsed
        if not isinstance(raw_list, list):
            continue

        for raw_q in raw_list:
            norm = validate_and_normalize_question(raw_q, question_type, difficulty)
            if not norm:
                continue
            dedup_key = re.sub(r"\W+", "", norm["question_text"].lower())
            if dedup_key in seen_texts:
                continue
            seen_texts.add(dedup_key)
            valid_questions.append(norm)
            if len(valid_questions) >= num_questions:
                break

    if not valid_questions:
        raise RuntimeError("Failed to generate valid quiz questions from the AI provider response.")

    quiz = Quiz(
        lecture_id=lecture.id,
        user_id=user.id,
        title=f"Quiz: {lecture.title}"[:300],
        difficulty=difficulty,
        question_type=question_type,
        language=language,
        num_questions=len(valid_questions),
        show_explanations=show_explanations,
        topics_filter=topics,
        provider_used=used_provider,
        model_used=used_model,
    )
    db.add(quiz)
    db.flush()

    for idx, q in enumerate(valid_questions):
        db.add(
            Question(
                quiz_id=quiz.id,
                question_type=q["question_type"],
                question_text=q["question_text"],
                options_json=q["options_json"],
                correct_answer=q["correct_answer"],
                explanation=q["explanation"],
                difficulty=q["difficulty"],
                topic=q["topic"],
                timestamp_ref=q["timestamp_ref"],
                order_index=idx,
            )
        )

    db.commit()
    db.refresh(quiz)
    return quiz


def _evaluate_answer(question: Question, user_answer: Optional[str]) -> tuple[bool, bool]:
    """Return (is_answered, is_correct)."""
    if user_answer is None or not str(user_answer).strip():
        return False, False
    ua = str(user_answer).strip().lower()
    ca = str(question.correct_answer).strip().lower()

    if question.question_type in {"mcq", "true_false", "fill_in_blank"}:
        return True, ua == ca

    # Short answer / conceptual: exact match or strong keyword overlap (>= 60% of key words)
    if ua == ca or ca in ua:
        return True, True
    ca_words = {w for w in re.findall(r"[a-z0-9]+", ca) if len(w) > 3}
    ua_words = {w for w in re.findall(r"[a-z0-9]+", ua) if len(w) > 3}
    if ca_words and (len(ca_words & ua_words) / len(ca_words)) >= 0.6:
        return True, True
    return True, False


def grade_quiz_attempt(
    db: Session,
    quiz: Quiz,
    user: User,
    answers_by_question_id: dict[int, Optional[str]],
    time_taken_seconds: Optional[int] = None,
) -> QuizAttempt:
    questions = sorted(quiz.questions, key=lambda x: x.order_index)
    total = len(questions)
    correct_count = 0
    incorrect_count = 0
    unanswered_count = 0

    topic_stats: dict[str, dict[str, int]] = {}
    diff_stats: dict[str, dict[str, int]] = {}
    answer_rows: list[QuizAnswer] = []

    for q in questions:
        raw_ans = answers_by_question_id.get(q.id)
        answered, is_correct = _evaluate_answer(q, raw_ans)

        if not answered:
            unanswered_count += 1
        elif is_correct:
            correct_count += 1
        else:
            incorrect_count += 1

        t_bucket = topic_stats.setdefault(q.topic, {"total": 0, "correct": 0})
        t_bucket["total"] += 1
        if is_correct:
            t_bucket["correct"] += 1

        d_bucket = diff_stats.setdefault(q.difficulty, {"total": 0, "correct": 0})
        d_bucket["total"] += 1
        if is_correct:
            d_bucket["correct"] += 1

        answer_rows.append(
            QuizAnswer(
                question_id=q.id,
                user_answer=raw_ans.strip() if isinstance(raw_ans, str) and raw_ans.strip() else None,
                is_correct=is_correct,
            )
        )

    score_percent = round((correct_count / total) * 100.0, 2) if total > 0 else 0.0

    topic_breakdown = [
        {
            "topic": topic,
            "total": st["total"],
            "correct": st["correct"],
            "accuracy_percent": round((st["correct"] / st["total"]) * 100.0, 1),
        }
        for topic, st in topic_stats.items()
    ]
    difficulty_breakdown = [
        {
            "difficulty": diff,
            "total": st["total"],
            "correct": st["correct"],
            "accuracy_percent": round((st["correct"] / st["total"]) * 100.0, 1),
        }
        for diff, st in diff_stats.items()
    ]
    weak_areas = [t["topic"] for t in topic_breakdown if t["accuracy_percent"] < 70.0]

    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=user.id,
        total_questions=total,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        unanswered_count=unanswered_count,
        score_percent=score_percent,
        time_taken_seconds=time_taken_seconds,
        topic_breakdown_json=topic_breakdown,
        difficulty_breakdown_json=difficulty_breakdown,
        weak_areas_json=weak_areas,
    )
    db.add(attempt)
    db.flush()

    for row in answer_rows:
        row.attempt_id = attempt.id
        db.add(row)

    db.commit()
    db.refresh(attempt)
    return attempt
