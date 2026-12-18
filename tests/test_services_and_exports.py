import json
import httpx
import pytest
import respx

from app.database.models import Lecture, ProviderConfiguration, Transcript, User
from app.providers.ai_provider_router import ai_router
from app.security.authentication import hash_password
from app.security.encryption import encrypt_secret
from app.services.export_service import (
    export_quiz_pdf,
    export_quiz_report_pdf,
    export_study_material_pdf,
    export_summary_pdf,
)
from app.services.quiz_generator import generate_quiz, grade_quiz_attempt, validate_and_normalize_question
from app.services.summarization_service import generate_lecture_summary
from app.services.transcription_service import (
    parse_manual_transcript,
    run_lecture_transcription_pipeline,
    transcribe_audio_multi_provider,
    transcribe_audio_with_groq,
)
from app.utils.chunking import chunk_transcript_segments, extract_json_from_response
from app.utils.validation import validate_media_filename, validate_youtube_url


def test_url_and_file_validation():
    assert validate_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert validate_youtube_url("https://youtu.be/dQw4w9WgXcQ?t=42") == "dQw4w9WgXcQ"
    with pytest.raises(ValueError):
        validate_youtube_url("https://vimeo.com/12345")

    assert validate_media_filename("lecture.mp4") == ".mp4"
    with pytest.raises(ValueError):
        validate_media_filename("malware.exe")


def test_chunking_and_json_extraction():
    segments = [
        {"timestamp": f"00:{i:02d}", "text": "Neural networks learn representations via gradient descent. " * 20}
        for i in range(15)
    ]
    chunks = chunk_transcript_segments(segments, max_tokens_per_chunk=400, overlap_segments=1)
    assert len(chunks) > 1
    assert chunks[0]["start_timestamp"] == "00:00"
    assert chunks[0]["token_estimate"] <= 700

    parsed = extract_json_from_response("Here is your JSON:\n```json\n{\"ok\": true, \"count\": 3}\n```")
    assert parsed == {"ok": True, "count": 3}


def test_manual_transcript_and_question_validation():
    segs = parse_manual_transcript("[00:10] Intro to RAG\n[01:25] Vector databases store embeddings.")
    assert len(segs) == 2
    assert segs[1]["timestamp"] == "01:25"

    valid = validate_and_normalize_question(
        {
            "question_type": "mcq",
            "question_text": "What is the main purpose of Retrieval-Augmented Generation?",
            "options": ["Image compression", "Combining retrieval with generation", "Database normalization", "Network optimization"],
            "correct_answer": "B",
            "explanation": "RAG retrieves external context for generation.",
            "difficulty": "easy",
            "topic": "RAG",
            "timestamp_ref": "00:10",
        },
        "mcq",
        "mixed",
    )
    assert valid is not None
    assert valid["correct_answer"] == "Combining retrieval with generation"

    # Malformed MCQ (only 2 options) must be rejected
    assert (
        validate_and_normalize_question(
            {"question_type": "mcq", "question_text": "Bad question text here?", "options": ["A", "B"], "correct_answer": "A", "explanation": "bad"},
            "mcq",
            "easy",
        )
        is None
    )


@pytest.mark.asyncio
async def test_summarization_quiz_scoring_and_pdf_export(db_session, tmp_path):
    user = User(
        email="prof@test.edu",
        full_name="Prof Test",
        role="educator",
        password_hash=hash_password("StrongPass123"),
        routing_mode="automatic",
        free_only_mode=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    db_session.add(
        ProviderConfiguration(
            user_id=user.id,
            provider_name="groq",
            enabled=True,
            encrypted_api_key=encrypt_secret("gsk_test_123456"),
            selected_model="llama-3.3-70b-versatile",
            status="connected",
        )
    )
    lecture = Lecture(
        user_id=user.id,
        title="Intro to Retrieval Augmented Generation",
        source_type="youtube",
        source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        youtube_video_id="dQw4w9WgXcQ",
        status="ready",
        progress_percent=100,
    )
    db_session.add(lecture)
    db_session.flush()

    segments = [{"start": 0.0, "end": 10.0, "timestamp": "00:00", "text": "RAG combines retrieval with LLM generation."}]
    transcript = Transcript(
        lecture_id=lecture.id,
        user_id=user.id,
        language="en",
        source="youtube_captions",
        full_text="[00:00] RAG combines retrieval with LLM generation.",
        segments_json=segments,
        word_count=7,
    )
    db_session.add(transcript)
    db_session.commit()

    ai_router._rate_limit_cooldowns.clear()

    summary_json = {
        "lecture_title": "Intro to Retrieval Augmented Generation",
        "introduction": "This lecture introduces RAG.",
        "main_topics": [{"title": "RAG Pipeline", "timestamp_range": "00:00 - 05:00", "summary": "Combines search and generation.", "subtopics": ["Embeddings"]}],
        "subtopics": ["Embeddings"],
        "important_definitions": [{"term": "RAG", "definition": "Retrieval-Augmented Generation"}],
        "key_concepts": [{"concept": "Vector Search", "explanation": "Finds relevant chunks."}],
        "important_explanations": [],
        "examples_mentioned": [],
        "important_formulas": [],
        "key_takeaways": ["Grounds LLMs in external knowledge."],
        "final_conclusion": "RAG reduces hallucinations.",
    }

    quiz_json = {
        "questions": [
            {
                "question_type": "mcq",
                "question_text": "What does RAG combine to improve LLM outputs?",
                "options": ["Retrieval and generation", "Sorting and hashing", "Compilation and linking", "Caching and DNS"],
                "correct_answer": "Retrieval and generation",
                "explanation": "RAG retrieves context and passes it to the generator.",
                "difficulty": "easy",
                "topic": "RAG Basics",
                "timestamp_ref": "00:00",
            },
            {
                "question_type": "mcq",
                "question_text": "Which benefit does RAG primarily provide?",
                "options": ["Reduces hallucinations", "Compresses MP4 files", "Encrypts SQL tables", "Replaces HTTP"],
                "correct_answer": "Reduces hallucinations",
                "explanation": "Grounding answers in retrieved documents lowers hallucination risk.",
                "difficulty": "medium",
                "topic": "RAG Benefits",
                "timestamp_ref": "00:00",
            },
        ]
    }

    with respx.mock() as mock:
        mock.post("https://api.groq.com/openai/v1/chat/completions").mock(
            side_effect=[
                httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(summary_json)}}]}),
                httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(quiz_json)}}]}),
            ]
        )

        summary = await generate_lecture_summary(db_session, user, lecture, transcript, summary_type="detailed")
        assert summary.content_json["introduction"] == "This lecture introduces RAG."

        quiz = await generate_quiz(db_session, user, lecture, transcript, num_questions=2, difficulty="mixed", question_type="mcq")
        assert len(quiz.questions) == 2

    # Score quiz: 1 correct, 1 incorrect -> 50%
    q1, q2 = quiz.questions[0], quiz.questions[1]
    attempt = grade_quiz_attempt(
        db_session,
        quiz,
        user,
        {q1.id: q1.correct_answer, q2.id: "Compresses MP4 files"},
        time_taken_seconds=45,
    )
    assert attempt.correct_count == 1
    assert attempt.incorrect_count == 1
    assert attempt.score_percent == 50.0
    assert "RAG Benefits" in attempt.weak_areas_json

    # PDF exports
    assert export_summary_pdf(lecture.title, "detailed", summary.content_json, "groq", "llama").startswith(b"%PDF-")
    assert export_quiz_pdf(lecture.title, quiz.title, quiz.questions, include_answers=False).startswith(b"%PDF-")
    assert export_quiz_pdf(lecture.title, quiz.title, quiz.questions, include_answers=True).startswith(b"%PDF-")
    assert export_quiz_report_pdf(lecture.title, quiz.title, attempt, quiz.questions).startswith(b"%PDF-")
    assert export_study_material_pdf(lecture.title, "flashcards", "Flashcards", {"cards": [{"front": "Q", "back": "A"}]}).startswith(b"%PDF-")

    # Groq Whisper STT mock
    dummy_mp3 = tmp_path / "sample.mp3"
    dummy_mp3.write_bytes(b"ID3" + b"\x00" * 100)
    with respx.mock() as mock:
        mock.post("https://api.groq.com/openai/v1/audio/transcriptions").respond(
            200,
            json={
                "language": "en",
                "segments": [{"start": 0.0, "end": 4.2, "text": "Welcome to today's lecture."}],
            },
        )
        segs, lang = await transcribe_audio_with_groq(db_session, user, dummy_mp3)
        assert lang == "en"
        assert segs[0]["text"] == "Welcome to today's lecture."


@pytest.mark.asyncio
async def test_subtitleless_video_multi_provider_stt_fallback(db_session, tmp_path, monkeypatch):
    user = User(
        email="stt@test.edu",
        full_name="STT Tester",
        role="student",
        password_hash=hash_password("StrongPass123"),
        routing_mode="automatic",
        free_only_mode=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # User configured Gemini + Cloudflare (no Groq key) -> must still transcribe subtitleless video!
    db_session.add_all(
        [
            ProviderConfiguration(
                user_id=user.id,
                provider_name="gemini",
                enabled=True,
                encrypted_api_key=encrypt_secret("AIza_test_stt_key"),
                selected_model="gemini-3.8-flash",
                status="connected",
            ),
            ProviderConfiguration(
                user_id=user.id,
                provider_name="cloudflare",
                enabled=True,
                encrypted_api_key=encrypt_secret("cf_test_stt_token"),
                account_id="acct_stt_123",
                selected_model="@cf/meta/llama-3.1-8b-instruct-fast",
                status="connected",
            ),
        ]
    )
    lecture = Lecture(
        user_id=user.id,
        title="Lecture Without Subtitles",
        source_type="youtube",
        source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        youtube_video_id="dQw4w9WgXcQ",
        status="processing",
        progress_percent=10,
    )
    db_session.add(lecture)
    db_session.commit()
    db_session.refresh(lecture)

    dummy_mp3 = tmp_path / "yt_lecture_1.mp3"
    dummy_mp3.write_bytes(b"ID3" + b"\x00" * 128)

    # Simulate no YouTube captions, and audio download returning our dummy mp3
    monkeypatch.setattr(
        "app.services.transcription_service.extract_youtube_captions",
        lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("Subtitles disabled")),
    )
    monkeypatch.setattr(
        "app.services.transcription_service.extract_youtube_captions_via_ytdlp",
        lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("No yt-dlp captions")),
    )
    monkeypatch.setattr(
        "app.services.transcription_service.download_youtube_audio",
        lambda *_a, **_kw: dummy_mp3,
    )

    # Gemini hits 429 rate limit -> automatically falls back to Cloudflare Workers AI Whisper!
    with respx.mock() as mock:
        mock.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent").respond(
            429, text="rate limit"
        )
        mock.post("https://api.cloudflare.com/client/v4/accounts/acct_stt_123/ai/run/@cf/openai/whisper-large-v3-turbo").respond(
            200,
            json={"result": {"text": "Transcribed by Cloudflare Whisper without subtitles."}},
        )

        tr = await run_lecture_transcription_pipeline(db_session, lecture, user)
        assert tr.source == "cloudflare_stt"
        assert "Transcribed by Cloudflare Whisper" in tr.full_text
        assert lecture.status == "ready"
        assert lecture.progress_percent == 100

    # Also test Gemini Audio STT directly
    with respx.mock() as mock:
        mock.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent").respond(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "language": "en",
                                            "segments": [
                                                {"start": 0.0, "end": 5.5, "text": "Transcribed by Gemini Audio."}
                                            ],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )
        segs, lang, src = await transcribe_audio_multi_provider(db_session, user, dummy_mp3)
        assert src == "gemini_stt"
        assert lang == "en"
        assert segs[0]["text"] == "Transcribed by Gemini Audio."
