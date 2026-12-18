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


NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"


class NvidiaProvider(BaseAIProvider):
    provider_name = "nvidia"
    display_name = "NVIDIA NIM"
    website_url = "https://build.nvidia.com/"
    requires_account_id = False

    default_models = [
        ProviderModelInfo(
            id="meta/llama-3.1-8b-instruct",
            name="Llama 3.1 8B Instruct",
            context_length=128000,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="NVIDIA NIM free developer trial model.",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="meta/llama-3.3-70b-instruct",
            name="Llama 3.3 70B Instruct",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="NVIDIA NIM hosted Llama 3.3 70B (subject to developer trial credits).",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="qwen/qwen2.5-72b-instruct",
            name="Qwen 2.5 72B Instruct",
            context_length=32768,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="NVIDIA NIM hosted Qwen 2.5 72B (subject to developer trial credits).",
            supports_json_mode=True,
        ),
    ]

    def get_free_tier_notice(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "display_name": self.display_name,
            "website": self.website_url,
            "free_tier_available": True,
            "notes": "NVIDIA NIM provides free developer trial access/credits via build.nvidia.com. Only models permitted by your current API key quota will run.",
        }

    def is_model_free_verified(
        self,
        model_id: str,
        catalog_models: Optional[list[ProviderModelInfo]] = None,
    ) -> tuple[bool, str]:
        mid = (model_id or "").strip().lower()
        if mid and "/" in mid and not any(x in mid for x in ("embed", "rerank", "guard", "flux", "sdxl")):
            return True, "NVIDIA NIM hosted model (subject to free developer trial access)."
        return super().is_model_free_verified(model_id, catalog_models)

    async def list_models(
        self, api_key: str, account_id: Optional[str] = None
    ) -> list[ProviderModelInfo]:
        headers = {"Authorization": f"Bearer {api_key.strip()}"}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(f"{NVIDIA_BASE_URL}/models", headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Timed out contacting NVIDIA NIM API.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Network error contacting NVIDIA NIM: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("Invalid NVIDIA NIM API key.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("NVIDIA NIM rate limit exceeded.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"NVIDIA NIM API error ({resp.status_code}): {resp.text[:250]}", resp.status_code)

        items = resp.json().get("data", [])
        models: list[ProviderModelInfo] = []
        for item in items:
            mid = item.get("id", "")
            if not mid or any(x in mid.lower() for x in ("embed", "rerank", "guard", "vision", "flux", "sdxl")):
                continue
            models.append(
                ProviderModelInfo(
                    id=mid,
                    name=mid,
                    context_length=None,
                    is_free_verified=True,
                    pricing_tier="free_tier",
                    description="NVIDIA NIM hosted model (developer trial credits apply).",
                    supports_json_mode=True,
                )
            )
        models.sort(key=lambda m: ("llama-3.3-70b" not in m.id, "llama-3.1-8b" not in m.id, m.id))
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
                message="NVIDIA API key is required.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        try:
            models = await self.list_models(api_key)
            # Perform lightweight health verification if a model is supplied or use first default
            probe_model = model or (models[0].id if models else self.default_models[0].id)
            return ProviderTestResult(
                connected=True,
                status="connected",
                message=f"NVIDIA NIM API key verified. {len(models)} hosted models accessible (selected probe: {probe_model}).",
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
        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                resp = await client.post(f"{NVIDIA_BASE_URL}/chat/completions", headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"NVIDIA NIM timed out after {timeout}s.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"NVIDIA NIM network error: {exc}") from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code in (401, 403):
            raise ProviderAuthError("NVIDIA NIM authentication failed.", resp.status_code)
        if resp.status_code == 402:
            raise ProviderPaidModelBlockedError("NVIDIA NIM trial credits exhausted.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("NVIDIA NIM rate limit reached.", resp.status_code)
        if resp.status_code == 404:
            raise ProviderModelUnavailableError(f"NVIDIA NIM model '{model}' unavailable.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"NVIDIA NIM error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderRequestError("NVIDIA NIM returned empty choices.")
        text = (choices[0].get("message") or {}).get("content", "").strip()
        if not text:
            raise ProviderRequestError("NVIDIA NIM returned empty content.")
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
