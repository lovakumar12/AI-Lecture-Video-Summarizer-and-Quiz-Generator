import time
from typing import Any, Optional
import httpx

from app.providers.base_provider import (
    BaseAIProvider,
    ProviderAuthError,
    ProviderModelInfo,
    ProviderModelUnavailableError,
    ProviderPaidModelBlockedError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponse,
    ProviderTestResult,
    ProviderTimeoutError,
)


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def _is_zero_cost_pricing(pricing: dict[str, Any]) -> bool:
    try:
        prompt = float(pricing.get("prompt", "1") or "1")
        completion = float(pricing.get("completion", "1") or "1")
        return prompt == 0.0 and completion == 0.0
    except (TypeError, ValueError):
        return False


class OpenRouterProvider(BaseAIProvider):
    provider_name = "openrouter"
    display_name = "OpenRouter"
    website_url = "https://openrouter.ai/"
    requires_account_id = False

    default_models = [
        ProviderModelInfo(
            id="meta-llama/llama-3.3-70b-instruct:free",
            name="Llama 3.3 70B Instruct (free)",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free",
            description="Zero-cost OpenRouter :free model.",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="google/gemma-3-27b-it:free",
            name="Gemma 3 27B IT (free)",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free",
            description="Zero-cost OpenRouter :free model.",
            supports_json_mode=False,
        ),
        ProviderModelInfo(
            id="qwen/qwen3-32b:free",
            name="Qwen 3 32B (free)",
            context_length=40960,
            is_free_verified=True,
            pricing_tier="free",
            description="Zero-cost OpenRouter :free model.",
            supports_json_mode=True,
        ),
    ]

    def get_free_tier_notice(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "display_name": self.display_name,
            "website": self.website_url,
            "free_tier_available": True,
            "notes": "OpenRouter ':free' models have $0 token pricing with daily/per-minute free rate limits. Paid models are strictly blocked in Free-Only mode.",
        }

    async def list_models(
        self, api_key: str, account_id: Optional[str] = None
    ) -> list[ProviderModelInfo]:
        headers = {"Authorization": f"Bearer {api_key.strip()}"} if api_key else {}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(f"{OPENROUTER_BASE_URL}/models", headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Timed out fetching OpenRouter models.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Network error contacting OpenRouter: {exc}") from exc

        if resp.status_code >= 400:
            raise ProviderRequestError(f"OpenRouter models error ({resp.status_code}): {resp.text[:200]}", resp.status_code)

        data = resp.json().get("data", [])
        free_models: list[ProviderModelInfo] = []
        for item in data:
            model_id = item.get("id", "")
            pricing = item.get("pricing") or {}
            is_free = model_id.endswith(":free") or _is_zero_cost_pricing(pricing)
            if not is_free:
                # Never include paid models in auto-discovered free list
                continue
            free_models.append(
                ProviderModelInfo(
                    id=model_id,
                    name=item.get("name") or model_id,
                    context_length=item.get("context_length"),
                    is_free_verified=True,
                    pricing_tier="free",
                    description=(item.get("description") or "Verified $0.00 OpenRouter free model.")[:160],
                    supports_json_mode=True,
                )
            )

        free_models.sort(key=lambda m: (not m.id.endswith(":free"), -(m.context_length or 0), m.id))
        return free_models or list(self.default_models)

    async def test_connection(
        self,
        api_key: str,
        account_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> ProviderTestResult:
        if not api_key or not api_key.strip():
            return ProviderTestResult(
                connected=False,
                status="not_configured",
                message="API key is required.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        headers = {"Authorization": f"Bearer {api_key.strip()}"}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                key_resp = await client.get(f"{OPENROUTER_BASE_URL}/auth/key", headers=headers)
            if key_resp.status_code in (401, 403):
                return ProviderTestResult(
                    connected=False,
                    status="error",
                    message="Invalid OpenRouter API key.",
                    models=list(self.default_models),
                    free_tier_info=self.get_free_tier_notice(),
                )
            if key_resp.status_code == 429:
                return ProviderTestResult(
                    connected=False,
                    status="rate_limited",
                    message="OpenRouter rate limit reached.",
                    models=list(self.default_models),
                    free_tier_info=self.get_free_tier_notice(),
                )

            models = await self.list_models(api_key)
            key_data = key_resp.json().get("data") or {} if key_resp.status_code == 200 else {}
            info = self.get_free_tier_notice()
            if "is_free_tier" in key_data:
                info["is_free_tier_account"] = key_data["is_free_tier"]
            if "limit_remaining" in key_data and key_data["limit_remaining"] is not None:
                info["limit_remaining"] = key_data["limit_remaining"]

            return ProviderTestResult(
                connected=True,
                status="connected",
                message=f"Connected to OpenRouter. Discovered {len(models)} verified :free models.",
                models=models,
                free_tier_info=info,
            )
        except Exception as exc:
            return ProviderTestResult(
                connected=False,
                status="error",
                message=str(exc),
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )

    def is_model_free_verified(
        self,
        model_id: str,
        catalog_models: Optional[list[ProviderModelInfo]] = None,
    ) -> tuple[bool, str]:
        if model_id.endswith(":free"):
            return True, "Verified OpenRouter :free model."
        if catalog_models:
            for m in catalog_models:
                if m.id == model_id and m.is_free_verified:
                    return True, "Verified $0.00 pricing via OpenRouter catalog."
        return False, f"OpenRouter model '{model_id}' does not carry the ':free' suffix and is blocked in Free-Only mode."

    async def generate(
        self,
        api_key: str,
        model: str,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 4096,
        json_mode: bool = False,
        account_id: Optional[str] = None,
        timeout: int = 60,
    ) -> ProviderResponse:
        # Defense-in-depth: OpenRouter adapter itself refuses unverified paid models unless :free
        if not model.endswith(":free"):
            catalog = await self.list_models(api_key)
            if not any(m.id == model and m.is_free_verified for m in catalog):
                raise ProviderPaidModelBlockedError(
                    f"Blocked non-free OpenRouter model '{model}' to guarantee zero API spend."
                )

        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ai-lecture-intelligence.local",
            "X-Title": "AI Lecture Intelligence",
        }
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                resp = await client.post(f"{OPENROUTER_BASE_URL}/chat/completions", headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"OpenRouter timed out after {timeout}s.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"OpenRouter network error: {exc}") from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code in (401, 403):
            raise ProviderAuthError("OpenRouter authentication failed.", resp.status_code)
        if resp.status_code == 402:
            raise ProviderPaidModelBlockedError("OpenRouter requires credits for this request; blocked.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("OpenRouter free-tier rate limit exceeded.", resp.status_code)
        if resp.status_code == 404:
            raise ProviderModelUnavailableError(f"OpenRouter model '{model}' unavailable.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"OpenRouter error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderRequestError("OpenRouter returned empty choices.")
        text = (choices[0].get("message") or {}).get("content", "").strip()
        if not text:
            raise ProviderRequestError("OpenRouter returned empty text.")

        usage = data.get("usage") or {}
        return ProviderResponse(
            text=text,
            provider_name=self.provider_name,
            model_name=model,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            total_tokens=usage.get("total_tokens"),
            latency_ms=latency_ms,
            raw_finish_reason=choices[0].get("finish_reason"),
        )
