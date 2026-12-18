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


HF_WHOAMI_URL = "https://huggingface.co/api/whoami-v2"
HF_ROUTER_BASE_URL = "https://router.huggingface.co/v1"


class HuggingFaceProvider(BaseAIProvider):
    provider_name = "huggingface"
    display_name = "Hugging Face"
    website_url = "https://huggingface.co/"
    requires_account_id = False

    # Hugging Face free inference credits are monthly/limited and NOT guaranteed for every model
    default_models = [
        ProviderModelInfo(
            id="Qwen/Qwen2.5-72B-Instruct",
            name="Qwen 2.5 72B Instruct",
            context_length=32768,
            is_free_verified=False,
            pricing_tier="unverified",
            description="Requires Hugging Face monthly free inference credits (not guaranteed).",
            supports_json_mode=False,
        ),
        ProviderModelInfo(
            id="meta-llama/Llama-3.3-70B-Instruct",
            name="Llama 3.3 70B Instruct",
            context_length=131072,
            is_free_verified=False,
            pricing_tier="unverified",
            description="Requires Hugging Face monthly free inference credits (not guaranteed).",
            supports_json_mode=False,
        ),
        ProviderModelInfo(
            id="mistralai/Mistral-7B-Instruct-v0.3",
            name="Mistral 7B Instruct v0.3",
            context_length=32768,
            is_free_verified=False,
            pricing_tier="unverified",
            description="Requires Hugging Face monthly free inference credits (not guaranteed).",
            supports_json_mode=False,
        ),
    ]

    def get_free_tier_notice(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "display_name": self.display_name,
            "website": self.website_url,
            "free_tier_available": False,
            "requires_approval": True,
            "notes": "IMPORTANT: Hugging Face free inference credits are limited per month and not guaranteed across all models or endpoints. Enable 'Allow Unverified Models' if you want to use your HF inference credits.",
        }

    async def list_models(
        self, api_key: str, account_id: Optional[str] = None
    ) -> list[ProviderModelInfo]:
        headers = {"Authorization": f"Bearer {api_key.strip()}"} if api_key else {}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(f"{HF_ROUTER_BASE_URL}/models", headers=headers)
            if resp.status_code == 200:
                items = resp.json().get("data", [])
                discovered: list[ProviderModelInfo] = []
                for item in items[:60]:
                    mid = item.get("id", "")
                    if not mid:
                        continue
                    providers = [p.get("provider") for p in item.get("providers", []) if p.get("provider")]
                    provider_hint = f"Providers: {', '.join(providers[:3])}" if providers else "HF Inference Router"
                    discovered.append(
                        ProviderModelInfo(
                            id=mid,
                            name=mid,
                            context_length=None,
                            is_free_verified=False,
                            pricing_tier="unverified",
                            description=f"{provider_hint}. Free credits are limited and not guaranteed.",
                            supports_json_mode=False,
                        )
                    )
                if discovered:
                    return discovered
        except Exception:
            pass
        return list(self.default_models)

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
                message="Hugging Face access token is required.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        headers = {"Authorization": f"Bearer {api_key.strip()}"}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(HF_WHOAMI_URL, headers=headers)
        except httpx.TimeoutException:
            return ProviderTestResult(
                connected=False,
                status="error",
                message="Timed out contacting Hugging Face API.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        except httpx.HTTPError as exc:
            return ProviderTestResult(
                connected=False,
                status="error",
                message=f"Network error: {exc}",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )

        if resp.status_code in (401, 403):
            return ProviderTestResult(
                connected=False,
                status="error",
                message="Invalid Hugging Face token.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        if resp.status_code == 429:
            return ProviderTestResult(
                connected=False,
                status="rate_limited",
                message="Hugging Face rate limit reached.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        if resp.status_code >= 400:
            return ProviderTestResult(
                connected=False,
                status="error",
                message=f"Hugging Face error ({resp.status_code}).",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )

        who = resp.json()
        username = who.get("name") or who.get("fullname") or "user"
        is_pro = bool(who.get("isPro"))
        models = await self.list_models(api_key)
        notice = self.get_free_tier_notice()
        notice["account"] = username
        notice["is_pro"] = is_pro
        return ProviderTestResult(
            connected=True,
            status="connected",
            message=(
                f"Token verified for '{username}' ({'PRO' if is_pro else 'Free tier'}). "
                "Note: Free inference credits are limited and require explicit approval for unverified models."
            ),
            models=models,
            free_tier_info=notice,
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
                resp = await client.post(f"{HF_ROUTER_BASE_URL}/chat/completions", headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Hugging Face timed out after {timeout}s.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Hugging Face network error: {exc}") from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code in (401, 403):
            raise ProviderAuthError("Hugging Face token rejected or lacks Inference Providers permission.", resp.status_code)
        if resp.status_code == 402:
            raise ProviderPaidModelBlockedError(
                "Hugging Face free inference credits exhausted or payment required.", resp.status_code
            )
        if resp.status_code == 429:
            raise ProviderRateLimitError("Hugging Face rate limit reached.", resp.status_code)
        if resp.status_code == 404:
            raise ProviderModelUnavailableError(f"Hugging Face model '{model}' unavailable on inference router.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Hugging Face error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderRequestError("Hugging Face returned no choices.")
        text = (choices[0].get("message") or {}).get("content", "").strip()
        if not text:
            raise ProviderRequestError("Hugging Face returned empty text.")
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
