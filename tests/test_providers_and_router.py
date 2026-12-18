import httpx
import pytest
import respx

from app.database.models import ProviderConfiguration, ProviderUsageLog, User
from app.providers.ai_provider_router import AIProviderRouter, NoEligibleProviderError
from app.providers.base_provider import ProviderPaidModelBlockedError
from app.providers.cloudflare_provider import CloudflareProvider
from app.providers.gemini_provider import GeminiProvider
from app.providers.groq_provider import GroqProvider
from app.providers.huggingface_provider import HuggingFaceProvider
from app.providers.nvidia_provider import NvidiaProvider
from app.providers.openrouter_provider import OpenRouterProvider
from app.security.authentication import hash_password
from app.security.encryption import decrypt_secret, encrypt_secret, mask_secret


def test_encryption_and_masking_roundtrip():
    secret = "gsk_super_secret_token_1234567890"
    enc = encrypt_secret(secret)
    assert enc != secret
    assert decrypt_secret(enc) == secret
    masked = mask_secret(secret)
    assert masked.startswith("gsk_")
    assert masked.endswith("7890")
    assert "super_secret" not in masked


@pytest.mark.asyncio
async def test_all_six_providers_mocked():
    with respx.mock(assert_all_called=False) as mock:
        # Gemini
        mock.get("https://generativelanguage.googleapis.com/v1beta/models").respond(
            200,
            json={
                "models": [
                    {
                        "name": "models/gemini-3.8-flash",
                        "displayName": "Gemini 3.8 Flash",
                        "supportedGenerationMethods": ["generateContent"],
                        "inputTokenLimit": 1048576,
                    }
                ]
            },
        )
        mock.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent").respond(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "Gemini reply"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "totalTokenCount": 15},
            },
        )

        # Groq
        mock.get("https://api.groq.com/openai/v1/models").respond(
            200,
            json={"data": [{"id": "llama-3.3-70b-versatile", "active": True, "context_window": 131072}, {"id": "whisper-large-v3-turbo"}]},
        )
        mock.post("https://api.groq.com/openai/v1/chat/completions").respond(
            200,
            json={"choices": [{"message": {"content": "Groq reply"}}], "usage": {"total_tokens": 20}},
        )

        # OpenRouter
        mock.get("https://openrouter.ai/api/v1/auth/key").respond(200, json={"data": {"is_free_tier": True}})
        mock.get("https://openrouter.ai/api/v1/models").respond(
            200,
            json={
                "data": [
                    {"id": "meta-llama/llama-3.3-70b-instruct:free", "pricing": {"prompt": "0", "completion": "0"}},
                    {"id": "openai/gpt-4o", "pricing": {"prompt": "0.005", "completion": "0.015"}},
                ]
            },
        )
        mock.post("https://openrouter.ai/api/v1/chat/completions").respond(
            200,
            json={"choices": [{"message": {"content": "OpenRouter reply"}}], "usage": {"total_tokens": 25}},
        )

        # Hugging Face
        mock.get("https://huggingface.co/api/whoami-v2").respond(200, json={"name": "edu_user", "isPro": False})
        mock.get("https://router.huggingface.co/v1/models").respond(
            200, json={"data": [{"id": "Qwen/Qwen2.5-72B-Instruct", "providers": [{"provider": "together"}]}]}
        )
        mock.post("https://router.huggingface.co/v1/chat/completions").respond(
            200, json={"choices": [{"message": {"content": "HF reply"}}]}
        )

        # Cloudflare
        mock.get("https://api.cloudflare.com/client/v4/accounts/acct123/ai/models/search?task=Text%20Generation").respond(
            200, json={"result": [{"name": "@cf/meta/llama-3.1-8b-instruct-fast"}]}
        )
        mock.post("https://api.cloudflare.com/client/v4/accounts/acct123/ai/v1/chat/completions").respond(
            200, json={"choices": [{"message": {"content": "CF reply"}}], "usage": {"total_tokens": 12}}
        )

        # NVIDIA NIM
        mock.get("https://integrate.api.nvidia.com/v1/models").respond(
            200, json={"data": [{"id": "meta/llama-3.1-8b-instruct"}]}
        )
        mock.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
            200, json={"choices": [{"message": {"content": "NVIDIA reply"}}], "usage": {"total_tokens": 18}}
        )

        gemini = GeminiProvider()
        assert (await gemini.test_connection("AIzaTestKey1234567890")).connected
        assert (await gemini.generate("AIzaTestKey1234567890", "gemini-3.8-flash", [{"role": "user", "content": "hi"}])).text == "Gemini reply"

        groq = GroqProvider()
        assert (await groq.test_connection("gsk_test123")).connected
        assert (await groq.generate("gsk_test123", "llama-3.3-70b-versatile", [{"role": "user", "content": "hi"}])).text == "Groq reply"

        openrouter = OpenRouterProvider()
        or_test = await openrouter.test_connection("sk-or-v1-test")
        assert or_test.connected
        # Paid model must be excluded from auto-discovered models
        assert all(m.id.endswith(":free") for m in or_test.models)
        assert (await openrouter.generate("sk-or-v1-test", "meta-llama/llama-3.3-70b-instruct:free", [{"role": "user", "content": "hi"}])).text == "OpenRouter reply"
        with pytest.raises(ProviderPaidModelBlockedError):
            await openrouter.generate("sk-or-v1-test", "openai/gpt-4o", [{"role": "user", "content": "hi"}])

        hf = HuggingFaceProvider()
        hf_test = await hf.test_connection("hf_test123")
        assert hf_test.connected
        assert hf_test.free_tier_info["requires_approval"] is True
        assert (await hf.generate("hf_test123", "Qwen/Qwen2.5-72B-Instruct", [{"role": "user", "content": "hi"}])).text == "HF reply"

        cf = CloudflareProvider()
        assert (await cf.test_connection("cf_token", account_id="acct123")).connected
        assert (await cf.generate("cf_token", "@cf/meta/llama-3.1-8b-instruct-fast", [{"role": "user", "content": "hi"}], account_id="acct123")).text == "CF reply"

        nv = NvidiaProvider()
        assert (await nv.test_connection("nvapi-test")).connected
        assert (await nv.generate("nvapi-test", "meta/llama-3.1-8b-instruct", [{"role": "user", "content": "hi"}])).text == "NVIDIA reply"


@pytest.mark.asyncio
async def test_router_rate_limit_fallback_and_zero_cost_policy(db_session):
    user = User(
        email="router@test.edu",
        full_name="Router Tester",
        role="educator",
        password_hash=hash_password("StrongPass123"),
        routing_mode="automatic",
        free_only_mode=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # Configure Groq (primary in auto) and Gemini (backup), plus unapproved HF
    db_session.add_all(
        [
            ProviderConfiguration(
                user_id=user.id,
                provider_name="groq",
                enabled=True,
                encrypted_api_key=encrypt_secret("gsk_test_key_123456"),
                selected_model="llama-3.3-70b-versatile",
                status="connected",
            ),
            ProviderConfiguration(
                user_id=user.id,
                provider_name="gemini",
                enabled=True,
                encrypted_api_key=encrypt_secret("AIza_test_key_123456"),
                selected_model="gemini-3.8-flash",
                status="connected",
            ),
            ProviderConfiguration(
                user_id=user.id,
                provider_name="huggingface",
                enabled=True,
                encrypted_api_key=encrypt_secret("hf_test_key_123456"),
                selected_model="Qwen/Qwen2.5-72B-Instruct",
                allow_unverified_models=False,
                status="connected",
            ),
        ]
    )
    db_session.commit()

    router = AIProviderRouter()
    router._rate_limit_cooldowns.clear()

    # Verify HF unverified model is skipped in free_only_mode without approval,
    # and Tier 1 routes primary models across Groq -> Gemini before Tier 2 backup models
    cands, skipped = router.list_eligible_candidates(db_session, user)
    assert [c.provider_name for c in cands[:2]] == ["groq", "gemini"]
    assert all(c.provider_name in {"groq", "gemini"} for c in cands)
    assert any(s["provider"] == "huggingface" for s in skipped)

    with respx.mock() as mock:
        mock.post("https://api.groq.com/openai/v1/chat/completions").respond(429, text="rate limit")
        mock.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent").respond(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "Fallback from Gemini"}]}, "finishReason": "STOP"}]},
        )

        resp = await router.generate(db_session, user, [{"role": "user", "content": "Summarize"}])
        assert resp.provider_name == "gemini"
        assert resp.text == "Fallback from Gemini"

    logs = db_session.query(ProviderUsageLog).order_by(ProviderUsageLog.id.asc()).all()
    assert len(logs) == 2
    assert logs[0].provider_name == "groq" and logs[0].success is False
    assert logs[1].provider_name == "gemini" and logs[1].is_fallback is True and logs[1].fallback_from == "groq"

    # Manual mode fails without falling back when chosen provider fails
    user.routing_mode = "manual"
    user.primary_provider = "groq"
    db_session.commit()
    router._rate_limit_cooldowns.clear()

    with respx.mock() as mock:
        mock.post("https://api.groq.com/openai/v1/chat/completions").respond(429, text="rate limit")
        with pytest.raises(NoEligibleProviderError):
            await router.generate(db_session, user, [{"role": "user", "content": "Test manual"}])


@pytest.mark.asyncio
async def test_auto_switch_across_models_and_dynamic_free_models(db_session):
    """Verify: (1) dynamic free models on Gemini/Cloudflare aren't blocked, (2) exhausted model switches to another model/provider."""
    user = User(
        email="modelswitch@test.edu",
        full_name="Model Switcher",
        role="educator",
        password_hash=hash_password("StrongPass123"),
        routing_mode="automatic",
        free_only_mode=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # Single provider configured (Groq) with primary model llama-3.3-70b-versatile
    db_session.add_all(
        [
            ProviderConfiguration(
                user_id=user.id,
                provider_name="groq",
                enabled=True,
                encrypted_api_key=encrypt_secret("gsk_only_key_123"),
                selected_model="llama-3.3-70b-versatile",
                status="connected",
            ),
            # Also configure Gemini with a dynamically discovered model NOT in default_models
            ProviderConfiguration(
                user_id=user.id,
                provider_name="gemini",
                enabled=True,
                encrypted_api_key=encrypt_secret("AIza_dynamic_key_123"),
                selected_model="gemini-3.6-flash",
                status="configured",
            ),
        ]
    )
    db_session.commit()

    router = AIProviderRouter()
    router._rate_limit_cooldowns.clear()

    cands, _ = router.list_eligible_candidates(db_session, user)
    # Tier 1 must include BOTH groq AND gemini (even with dynamic model & status='configured')
    assert (cands[0].provider_name, cands[0].model_id) == ("groq", "llama-3.3-70b-versatile")
    assert (cands[1].provider_name, cands[1].model_id) == ("gemini", "gemini-3.6-flash")
    # Tier 2 must include Groq's alternative free models (e.g. openai/gpt-oss-120b, llama-3.1-8b-instant)
    assert any(c.provider_name == "groq" and c.model_id == "llama-3.1-8b-instant" for c in cands)

    # Simulate Groq llama-3.3-70b-versatile AND Gemini both hitting 429 -> router switches to Groq's next free model!
    with respx.mock() as mock:
        mock.post("https://api.groq.com/openai/v1/chat/completions").mock(
            side_effect=[
                httpx.Response(429, text="TPD exhausted for llama-3.3-70b-versatile"),
                httpx.Response(200, json={"choices": [{"message": {"content": "Switched to GPT-OSS 120B"}}]}),
            ]
        )
        mock.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent").respond(
            429, text="Gemini quota exceeded"
        )

        resp = await router.generate(db_session, user, [{"role": "user", "content": "Hello"}])
        assert resp.provider_name == "groq"
        assert resp.model_name == "openai/gpt-oss-120b"
        assert resp.text == "Switched to GPT-OSS 120B"

    # Next request must skip the cooled-down exhausted models automatically!
    cands_after, _ = router.list_eligible_candidates(db_session, user)
    assert ("groq", "llama-3.3-70b-versatile") not in [(c.provider_name, c.model_id) for c in cands_after]
    assert ("gemini", "gemini-3.6-flash") not in [(c.provider_name, c.model_id) for c in cands_after]
