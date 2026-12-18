import json
import re
from typing import Any


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def chunk_transcript_segments(
    segments: list[dict[str, Any]],
    max_tokens_per_chunk: int = 3000,
    overlap_segments: int = 2,
) -> list[dict[str, Any]]:
    """Split transcript segments into token-bounded chunks preserving timestamps."""
    if not segments:
        return []

    chunks: list[dict[str, Any]] = []
    current_lines: list[str] = []
    current_segs: list[dict[str, Any]] = []
    current_tokens = 0

    for seg in segments:
        ts = seg.get("timestamp") or "00:00"
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        line = f"[{ts}] {text}"
        line_tokens = estimate_tokens(line)

        if current_segs and (current_tokens + line_tokens > max_tokens_per_chunk):
            chunks.append(
                {
                    "chunk_index": len(chunks),
                    "start_timestamp": current_segs[0].get("timestamp", "00:00"),
                    "end_timestamp": current_segs[-1].get("timestamp", "00:00"),
                    "text": "\n".join(current_lines),
                    "token_estimate": current_tokens,
                }
            )
            # Keep small overlap for cross-chunk continuity
            overlap = current_segs[-overlap_segments:] if overlap_segments > 0 else []
            current_segs = list(overlap)
            current_lines = [f"[{s.get('timestamp', '00:00')}] {s.get('text', '').strip()}" for s in overlap]
            current_tokens = sum(estimate_tokens(ln) for ln in current_lines)

        current_segs.append(seg)
        current_lines.append(line)
        current_tokens += line_tokens

    if current_segs:
        chunks.append(
            {
                "chunk_index": len(chunks),
                "start_timestamp": current_segs[0].get("timestamp", "00:00"),
                "end_timestamp": current_segs[-1].get("timestamp", "00:00"),
                "text": "\n".join(current_lines),
                "token_estimate": current_tokens,
            }
        )

    return chunks


def extract_json_from_response(raw_text: str) -> Any:
    """Robustly extract JSON object or array from an LLM response."""
    cleaned = (raw_text or "").strip()
    # Strip markdown code fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Try locating first '{' ... last '}' or '[' ... ']'
    obj_start = cleaned.find("{")
    obj_end = cleaned.rfind("}")
    arr_start = cleaned.find("[")
    arr_end = cleaned.rfind("]")

    candidates: list[str] = []
    if obj_start != -1 and obj_end > obj_start:
        candidates.append(cleaned[obj_start : obj_end + 1])
    if arr_start != -1 and arr_end > arr_start:
        candidates.append(cleaned[arr_start : arr_end + 1])

    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue

    raise ValueError("Model response did not contain valid JSON.")
