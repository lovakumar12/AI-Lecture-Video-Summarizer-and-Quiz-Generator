import json
import httpx
import respx


def test_full_end_to_end_api_workflow(client):
    # 1. Register user
    reg = client.post(
        "/api/auth/register",
        json={"email": "student@college.edu", "full_name": "Student One", "password": "Password123!", "role": "student"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Check providers (keys must be masked / absent)
    prov_list = client.get("/api/settings/providers", headers=headers)
    assert prov_list.status_code == 200
    assert len(prov_list.json()["providers"]) == 6

    # 3. Save Groq key & ensure response masks key and never returns plaintext
    raw_key = "gsk_my_actual_secret_key_9999"
    save_res = client.post(
        "/api/settings/providers",
        headers=headers,
        json={"provider_name": "groq", "enabled": True, "api_key": raw_key, "selected_model": "llama-3.3-70b-versatile"},
    )
    assert save_res.status_code == 200
    assert raw_key not in save_res.text
    assert save_res.json()["masked_api_key"].endswith("9999")

    # 4. Upload small audio file (or create lecture + manual transcript)
    # Using manual transcript flow after creating a lecture via mocked YouTube preview/metadata
    with respx.mock(assert_all_called=False):
        # Directly test manual transcript endpoint on a created lecture via upload of a tiny .mp3
        up = client.post(
            "/api/videos/upload",
            headers=headers,
            files={"file": ("lecture.mp3", b"ID3dummycontent", "audio/mpeg")},
            data={"title": "Distributed Systems 101"},
        )
        assert up.status_code == 201
        lecture_id = up.json()["id"]

    tr = client.post(
        f"/api/transcription/{lecture_id}/manual",
        headers=headers,
        json={
            "text": "[00:00] Today we cover consensus algorithms like Raft and Paxos.\n[02:15] Raft separates leader election from log replication.",
            "language": "en",
        },
    )
    assert tr.status_code == 200
    assert tr.json()["word_count"] > 10

    # 5. Generate summary, study material, and quiz via mocked Groq API
    summary_payload = {
        "lecture_title": "Distributed Systems 101",
        "introduction": "Covers Raft consensus.",
        "main_topics": [{"title": "Raft", "timestamp_range": "00:00 - 03:00", "summary": "Leader election & log replication", "subtopics": []}],
        "subtopics": [],
        "important_definitions": [{"term": "Raft", "definition": "Understandable consensus algorithm"}],
        "key_concepts": [],
        "important_explanations": [],
        "examples_mentioned": [],
        "important_formulas": [],
        "key_takeaways": ["Raft decomposes consensus."],
        "final_conclusion": "Consensus ensures fault tolerance.",
    }
    quiz_payload = {
        "questions": [
            {
                "question_type": "mcq",
                "question_text": "What does Raft separate from log replication?",
                "options": ["Leader election", "Memory paging", "Packet routing", "Disk formatting"],
                "correct_answer": "Leader election",
                "explanation": "Raft separates leader election and log replication.",
                "difficulty": "easy",
                "topic": "Consensus",
                "timestamp_ref": "02:15",
            }
        ]
    }
    flashcards_payload = {"cards": [{"front": "What is Raft?", "back": "A consensus algorithm.", "topic": "Consensus"}]}

    with respx.mock() as mock:
        mock.post("https://api.groq.com/openai/v1/chat/completions").mock(
            side_effect=[
                httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(summary_payload)}}]}),
                httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(quiz_payload)}}]}),
                httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(flashcards_payload)}}]}),
            ]
        )

        s_res = client.post("/api/summaries/generate", headers=headers, json={"lecture_id": lecture_id, "summary_type": "detailed"})
        assert s_res.status_code == 200
        summary_id = s_res.json()["id"]

        q_res = client.post("/api/quizzes/generate", headers=headers, json={"lecture_id": lecture_id, "num_questions": 1, "difficulty": "easy", "question_type": "mcq"})
        assert q_res.status_code == 200
        quiz_id = q_res.json()["id"]
        q_id = q_res.json()["questions"][0]["id"]

        sm_res = client.post("/api/study-materials/generate", headers=headers, json={"lecture_id": lecture_id, "material_type": "flashcards"})
        assert sm_res.status_code == 200

    # 6. Submit quiz & check analytics & exports
    sub = client.post(
        f"/api/quizzes/{quiz_id}/submit",
        headers=headers,
        json={"answers": [{"question_id": q_id, "user_answer": "Leader election"}], "time_taken_seconds": 12},
    )
    assert sub.status_code == 200
    assert sub.json()["score_percent"] == 100.0

    pdf_res = client.get(f"/api/summaries/{summary_id}/export/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")

    analytics = client.get("/api/analytics/overview", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["totals"]["lectures"] == 1
    assert analytics.json()["totals"]["quizzes"] == 1

    # 7. Delete provider credentials
    del_res = client.delete("/api/settings/providers/groq", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["has_api_key"] is False
