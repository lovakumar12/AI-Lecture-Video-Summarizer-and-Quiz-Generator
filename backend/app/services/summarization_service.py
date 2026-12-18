import json
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.database.models import Lecture, Summary, Transcript, User
from app.providers.ai_provider_router import ai_router
from app.utils.chunking import chunk_transcript_segments, extract_json_from_response

SUMMARY_TYPE_LABELS = {
    "quick": "Quick Summary",
    "detailed": "Detailed Summary",
    "topic_wise": "Topic-wise Summary",
    "chapter_wise": "Chapter-wise Summary",
    "beginner": "Beginner-friendly Explanation",
    "technical": "Technical Summary",
    "exam_prep": "Exam Preparation Notes",
}

SUMMARY_STYLE_GUIDANCE = {
    "quick": "Keep explanations crisp, high-signal, and focused on the core thesis and major takeaways.",
    "detailed": "Provide thorough coverage of every topic, mechanism, derivation, nuance, and supporting example.",
    "topic_wise": "Organize cleanly by distinct conceptual topics and subtopics with clear boundaries.",
    "chapter_wise": "Structure chronologically into lecture chapters with timestamp ranges for each section.",
    "beginner": "Explain concepts intuitively using plain language, analogies, and step-by-step clarity without assuming deep prerequisites.",
    "technical": "Preserve exact technical terminology, architectural details, algorithms, edge cases, and formal definitions.",
    "exam_prep": "Emphasize high-yield exam concepts, testable definitions, formulas, common traps, and concise revision points.",
}


def _normalize_summary_payload(data: dict[str, Any], lecture_title: str) -> dict[str, Any]:
    return {
        "lecture_title": data.get("lecture_title") or lecture_title,
        "introduction": data.get("introduction") or "",
        "main_topics": data.get("main_topics") if isinstance(data.get("main_topics"), list) else [],
        "subtopics": data.get("subtopics") if isinstance(data.get("subtopics"), list) else [],
        "important_definitions": data.get("important_definitions") if isinstance(data.get("important_definitions"), list) else [],
        "key_concepts": data.get("key_concepts") if isinstance(data.get("key_concepts"), list) else [],
        "important_explanations": data.get("important_explanations") if isinstance(data.get("important_explanations"), list) else [],
        "examples_mentioned": data.get("examples_mentioned") if isinstance(data.get("examples_mentioned"), list) else [],
        "important_formulas": data.get("important_formulas") if isinstance(data.get("important_formulas"), list) else [],
        "key_takeaways": data.get("key_takeaways") if isinstance(data.get("key_takeaways"), list) else [],
        "final_conclusion": data.get("final_conclusion") or "",
    }


def _summary_json_schema_instructions(summary_type: str) -> str:
    label = SUMMARY_TYPE_LABELS.get(summary_type, "Detailed Summary")
    guidance = SUMMARY_STYLE_GUIDANCE.get(summary_type, SUMMARY_STYLE_GUIDANCE["detailed"])
    return f"""Produce a "{label}" strictly grounded ONLY in the provided lecture content.
Style guidance: {guidance}

Return ONLY valid JSON matching this exact schema:
{{
  "lecture_title": "string",
  "introduction": "string (2-4 sentences introducing the lecture scope and purpose)",
  "main_topics": [
    {{
      "title": "string",
      "timestamp_range": "string e.g. 00:00 - 08:30",
      "summary": "string",
      "subtopics": ["string"]
    }}
  ],
  "subtopics": ["string"],
  "important_definitions": [
    {{"term": "string", "definition": "string"}}
  ],
  "key_concepts": [
    {{"concept": "string", "explanation": "string"}}
  ],
  "important_explanations": [
    {{"topic": "string", "explanation": "string"}}
  ],
  "examples_mentioned": [
    {{"example": "string", "context": "string"}}
  ],
  "important_formulas": [
    {{"name": "string", "formula": "string", "meaning": "string"}}
  ],
  "key_takeaways": ["string"],
  "final_conclusion": "string"
}}
If no mathematical formulas were mentioned in the lecture, return an empty list [] for "important_formulas". Do not invent facts outside the transcript."""


async def generate_lecture_summary(
    db: Session,
    user: User,
    lecture: Lecture,
    transcript: Transcript,
    *,
    summary_type: str = "detailed",
    provider_override: Optional[str] = None,
    model_override: Optional[str] = None,
    max_tokens_per_chunk: int = 3000,
) -> Summary:
    if summary_type not in SUMMARY_TYPE_LABELS:
        raise ValueError(f"Unsupported summary_type '{summary_type}'.")

    segments = transcript.segments_json or [{"timestamp": "00:00", "text": transcript.full_text}]
    chunks = chunk_transcript_segments(segments, max_tokens_per_chunk=max_tokens_per_chunk, overlap_segments=2)

    system_msg = (
        "You are an expert academic lecture analyst. Synthesize accurate, well-structured educational notes "
        "exclusively from the supplied lecture transcript. Never hallucinate external facts."
    )

    last_provider = ""
    last_model = ""

    if len(chunks) <= 1:
        chunk_text = chunks[0]["text"] if chunks else transcript.full_text
        prompt = (
            f"Lecture Title: {lecture.title}\n\n"
            f"{_summary_json_schema_instructions(summary_type)}\n\n"
            f"TRANSCRIPT:\n{chunk_text}"
        )
        resp = await ai_router.generate(
            db,
            user,
            [{"role": "system", "content": system_msg}, {"role": "user", "content": prompt}],
            operation=f"summary_{summary_type}",
            temperature=0.2,
            max_tokens=4096,
            json_mode=True,
            provider_override=provider_override,
            model_override=model_override,
        )
        last_provider = resp.provider_name
        last_model = resp.model_name
        parsed = extract_json_from_response(resp.text)
    else:
        # Map-Reduce chunked summarization preserving timestamps and technical accuracy
        chunk_notes: list[dict[str, Any]] = []
        for ch in chunks:
            map_prompt = (
                f"Lecture Title: {lecture.title}\n"
                f"Chunk {ch['chunk_index'] + 1}/{len(chunks)} ({ch['start_timestamp']} - {ch['end_timestamp']})\n\n"
                "Extract all key topics, subtopics, definitions, formulas, examples, and explanations from this "
                "transcript segment without omitting technical details. Return JSON:\n"
                '{"timestamp_range": "string", "topics": ["string"], "definitions": [{"term": "s", "definition": "s"}], '
                '"concepts": [{"concept": "s", "explanation": "s"}], "examples": [{"example": "s", "context": "s"}], '
                '"formulas": [{"name": "s", "formula": "s", "meaning": "s"}], "segment_summary": "string"}\n\n'
                f"SEGMENT:\n{ch['text']}"
            )
            map_resp = await ai_router.generate(
                db,
                user,
                [{"role": "system", "content": system_msg}, {"role": "user", "content": map_prompt}],
                operation="summary_chunk_map",
                temperature=0.2,
                max_tokens=2048,
                json_mode=True,
                provider_override=provider_override,
                model_override=model_override,
            )
            last_provider = map_resp.provider_name
            last_model = map_resp.model_name
            try:
                chunk_notes.append(extract_json_from_response(map_resp.text))
            except Exception:
                chunk_notes.append(
                    {
                        "timestamp_range": f"{ch['start_timestamp']} - {ch['end_timestamp']}",
                        "segment_summary": map_resp.text[:2000],
                    }
                )

        reduce_prompt = (
            f"Lecture Title: {lecture.title}\n\n"
            "Combine the following sequential chunk analyses into ONE unified, non-redundant summary. "
            "Deduplicate overlapping points while preserving all timestamps, definitions, formulas, and technical concepts.\n\n"
            f"{_summary_json_schema_instructions(summary_type)}\n\n"
            f"CHUNK ANALYSES JSON:\n{json.dumps(chunk_notes, ensure_ascii=False)}"
        )
        reduce_resp = await ai_router.generate(
            db,
            user,
            [{"role": "system", "content": system_msg}, {"role": "user", "content": reduce_prompt}],
            operation=f"summary_{summary_type}_reduce",
            temperature=0.2,
            max_tokens=4096,
            json_mode=True,
            provider_override=provider_override,
            model_override=model_override,
        )
        last_provider = reduce_resp.provider_name
        last_model = reduce_resp.model_name
        parsed = extract_json_from_response(reduce_resp.text)

    if not isinstance(parsed, dict):
        raise ValueError("Summary generation did not return a JSON object.")

    normalized = _normalize_summary_payload(parsed, lecture.title)
    title = f"{SUMMARY_TYPE_LABELS[summary_type]} — {lecture.title}"[:300]

    summary = Summary(
        lecture_id=lecture.id,
        user_id=user.id,
        summary_type=summary_type,
        title=title,
        content_json=normalized,
        provider_used=last_provider,
        model_used=last_model,
    )
    db.add(summary)
    db.commit()
    db.refresh(summary)
    return summary
