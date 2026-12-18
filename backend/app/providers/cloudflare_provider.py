import time
from typing import Any, Optional
import httpx

from app.providers.base_provider import (
    BaseAIProvider,
    ProviderAuthError,
    ProviderModelInfo,
    ProviderModelUnavailableError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponse,
    ProviderTestResult,
    ProviderTimeoutError,
)


CF_API_BASE = "https://api.cloudflare.com/client/v4"


class CloudflareProvider(BaseAIProvider):
    provider_name = "cloudflare"
    display_name = "Cloudflare Workers AI"
    website_url = "https://developers.cloudflare.com/workers-ai/"
    requires_account_id = True

    default_models = [
        ProviderModelInfo(
            id="@cf/meta/llama-3.3-70b-instruct-fp8-fast",
            name="Llama 3.3 70B Instruct FP8 Fast",
            context_length=24000,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Cloudflare Workers AI (included in 10,000 free Neurons/day).",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="@cf/meta/llama-3.1-8b-instruct-fast",
            name="Llama 3.1 8B Instruct Fast",
            context_length=128000,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Low-Neuron fast text generation on Cloudflare Workers AI.",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="@cf/qwen/qwen2.5-coder-32b-instruct",
            name="Qwen 2.5 Coder 32B Instruct",
            context_length=32768,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Qwen model on Cloudflare Workers AI free daily allowance.",
            supports_json_mode=True,
        ),
    ]

    def get_free_tier_notice(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "display_name": self.display_name,
            "website": self.website_url,
            "free_tier_available": True,
            "daily_free_neurons": 10000,
            "notes": "Cloudflare Workers AI includes 10,000 free Neurons per day. Requires both Account ID and Workers AI API Token.",
        }

    def is_model_free_verified(
        self,
        model_id: str,
        catalog_models: Optional[list[ProviderModelInfo]] = None,
    ) -> tuple[bool, str]:
        mid = (model_id or "").strip()
        if mid.startswith("@cf/") or mid.startswith("@hf/"):
            return True, "Eligible under Cloudflare Workers AI 10,000 free Neurons/day allowance."
        return super().is_model_free_verified(model_id, catalog_models)

    async def list_models(
        self, api_key: str, account_id: Optional[str] = None
    ) -> list[ProviderModelInfo]:
        if not account_id or not account_id.strip():
            return list(self.default_models)
        headers = {"Authorization": f"Bearer {api_key.strip()}"}
        url = f"{CF_API_BASE}/accounts/{account_id.strip()}/ai/models/search?task=Text%20Generation"
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(url, headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Timed out contacting Cloudflare Workers AI.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Network error contacting Cloudflare: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("Invalid Cloudflare API token or Account ID.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Cloudflare Workers AI rate limit exceeded.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Cloudflare API error ({resp.status_code}): {resp.text[:250]}", resp.status_code)

        items = resp.json().get("result") or []
        models: list[ProviderModelInfo] = []
        for item in items:
            name = item.get("name", "")
            if not name:
                continue
            models.append(
                ProviderModelInfo(
                    id=name,
                    name=name,
                    context_length=None,
                    is_free_verified=True,
                    pricing_tier="free_tier",
                    description=(item.get("description") or "Cloudflare Workers AI text generation model.")[:160],
                    supports_json_mode=True,
                )
            )
        return models or list(self.default_models)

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
                message="Cloudflare API token is required.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        if not account_id or not account_id.strip():
            return ProviderTestResult(
                connected=False,
                status="error",
                message="Cloudflare Account ID is required.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        try:
            models = await self.list_models(api_key, account_id=account_id)
            return ProviderTestResult(
                connected=True,
                status="connected",
                message=f"Connected to Cloudflare Workers AI. {len(models)} text-generation models available (10,000 free Neurons/day).",
                models=models,
                free_tier_info=self.get_free_tier_notice(),
            )
        except ProviderRateLimitError as exc:
            return ProviderTestResult(
                connected=False,
                status="rate_limited",
                message=str(exc),
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        except Exception as exc:
            return ProviderTestResult(
                connected=False,
                status="error",
                message=str(exc),
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )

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
        if not account_id or not account_id.strip():
            raise ProviderAuthError("Cloudflare Account ID is missing.")

        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        }
        url = f"{CF_API_BASE}/accounts/{account_id.strip()}/ai/v1/chat/completions"
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                resp = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Cloudflare Workers AI timed out after {timeout}s.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Cloudflare network error: {exc}") from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code in (401, 403):
            raise ProviderAuthError("Cloudflare authentication failed.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Cloudflare daily free Neuron quota or rate limit exceeded.", resp.status_code)
        if resp.status_code == 404:
            raise ProviderModelUnavailableError(f"Cloudflare model '{model}' not found.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Cloudflare API error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            # Fallback if Cloudflare returned {result: {response: ...}}
            result_text = (data.get("result") or {}).get("response", "").strip()
            if not result_text:
                raise ProviderRequestError("Cloudflare Workers AI returned empty response.")
            return ProviderResponse(
                text=result_text,
                provider_name=self.provider_name,
                model_name=model,
                latency_ms=latency_ms,
            )

        text = (choices[0].get("message") or {}).get("content", "").strip()
        if not text:
            raise ProviderRequestError("Cloudflare returned empty message content.")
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

    async def transcribe_audio(
        self,
        api_key: str,
        account_id: str,
        audio_path: str,
        model: str = "@cf/openai/whisper-large-v3-turbo",
        timeout: int = 180,
    ) -> dict[str, Any]:
        """Transcribe audio using Cloudflare Workers AI Whisper (included in 10,000 free Neurons/day)."""
        if not account_id or not account_id.strip():
            raise ProviderAuthError("Cloudflare Account ID is missing.")

        with open(audio_path, "rb") as f:
            audio_bytes = f.read()

        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/octet-stream",
        }
        url = f"{CF_API_BASE}/accounts/{account_id.strip()}/ai/run/{model}"

        try:
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                resp = await client.post(url, headers=headers, content=audio_bytes)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Cloudflare Whisper transcription timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Cloudflare Whisper network error: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("Cloudflare authentication failed during transcription.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Cloudflare free daily Neuron quota or rate limit exceeded.", resp.status_code)
        if resp.status_code == 404:
            raise ProviderModelUnavailableError(f"Cloudflare Whisper model '{model}' not found.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Cloudflare Whisper error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        result = data.get("result") or {}
        if not result.get("text") and not result.get("segments"):
            raise ProviderRequestError("Cloudflare Whisper returned no transcription output.")
        return result
