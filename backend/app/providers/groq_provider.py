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


GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# Exclude non-chat utility models when listing text-generation LLMs
GROQ_NON_CHAT_KEYWORDS = ("whisper", "guard", "tts", "orpheus", "playai")


class GroqProvider(BaseAIProvider):
    provider_name = "groq"
    display_name = "Groq Cloud"
    website_url = "https://console.groq.com/"
    requires_account_id = False

    default_models = [
        ProviderModelInfo(
            id="llama-3.3-70b-versatile",
            name="Llama 3.3 70B Versatile",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="High-accuracy 70B open-weight model on Groq free developer tier.",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="openai/gpt-oss-120b",
            name="GPT-OSS 120B",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Open-weight GPT-OSS 120B model hosted on Groq.",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="openai/gpt-oss-20b",
            name="GPT-OSS 20B",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Fast open-weight GPT-OSS 20B model hosted on Groq.",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="qwen/qwen3-32b",
            name="Qwen 3 32B",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Qwen 3 32B reasoning and multilingual model on Groq.",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="llama-3.1-8b-instant",
            name="Llama 3.1 8B Instant",
            context_length=131072,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Ultra-fast 8B model with generous Groq free-tier TPM/RPD.",
            supports_json_mode=True,
        ),
    ]

    def get_free_tier_notice(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "display_name": self.display_name,
            "website": self.website_url,
            "free_tier_available": True,
            "notes": "Groq Cloud offers a free developer tier with RPM/TPM/RPD limits across Llama, Qwen, GPT-OSS, and Whisper STT models.",
        }

    def is_model_free_verified(
        self,
        model_id: str,
        catalog_models: Optional[list[ProviderModelInfo]] = None,
    ) -> tuple[bool, str]:
        mid = (model_id or "").strip().lower()
        if mid and not any(kw in mid for kw in GROQ_NON_CHAT_KEYWORDS):
            return True, "Verified Groq Cloud free developer-tier chat model."
        return super().is_model_free_verified(model_id, catalog_models)

    async def list_models(
        self, api_key: str, account_id: Optional[str] = None
    ) -> list[ProviderModelInfo]:
        headers = {"Authorization": f"Bearer {api_key.strip()}"}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(f"{GROQ_BASE_URL}/models", headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Timed out connecting to Groq Cloud API.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Network error contacting Groq Cloud: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("Invalid or unauthorized Groq API key.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Groq Cloud rate limit exceeded.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Groq API error ({resp.status_code}): {resp.text[:250]}", resp.status_code)

        payload = resp.json()
        models: list[ProviderModelInfo] = []
        for item in payload.get("data", []):
            model_id = item.get("id", "")
            if not model_id or any(kw in model_id.lower() for kw in GROQ_NON_CHAT_KEYWORDS):
                continue
            if item.get("active") is False:
                continue
            models.append(
                ProviderModelInfo(
                    id=model_id,
                    name=model_id,
                    context_length=item.get("context_window"),
                    is_free_verified=True,
                    pricing_tier="free_tier",
                    description=f"Hosted by {item.get('owned_by', 'Groq')} (Free developer tier available).",
                    supports_json_mode=True,
                )
            )

        def _priority(m: ProviderModelInfo) -> tuple[int, str]:
            mid = m.id.lower()
            if "gpt-oss-120b" in mid or "llama-3.3-70b" in mid:
                return (0, mid)
            if "qwen" in mid or "gpt-oss-20b" in mid:
                return (1, mid)
            if "llama-3.1-8b" in mid:
                return (2, mid)
            return (3, mid)

        models.sort(key=_priority)
        return models or list(self.default_models)

    async def list_whisper_models(self, api_key: str) -> list[str]:
        headers = {"Authorization": f"Bearer {api_key.strip()}"}
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(f"{GROQ_BASE_URL}/models", headers=headers)
            if resp.status_code == 200:
                data = resp.json().get("data", [])
                whisper = [m["id"] for m in data if "whisper" in (m.get("id") or "").lower()]
                if whisper:
                    whisper.sort(key=lambda x: ("turbo" not in x, x))
                    return whisper
        except Exception:
            pass
        return ["whisper-large-v3-turbo", "whisper-large-v3"]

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
        try:
            models = await self.list_models(api_key)
            whisper = await self.list_whisper_models(api_key)
            info = self.get_free_tier_notice()
            info["whisper_models"] = whisper
            return ProviderTestResult(
                connected=True,
                status="connected",
                message=f"Connected to Groq Cloud. {len(models)} chat models & {len(whisper)} Whisper STT models available.",
                models=models,
                free_tier_info=info,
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
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                resp = await client.post(f"{GROQ_BASE_URL}/chat/completions", headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Groq Cloud timed out after {timeout}s.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Groq connection error: {exc}") from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code in (401, 403):
            raise ProviderAuthError("Groq authentication failed.", resp.status_code)
        if resp.status_code in (402, 413, 429, 503):
            raise ProviderRateLimitError(
                f"Groq model '{model}' quota, rate limit, or capacity reached (HTTP {resp.status_code}).",
                resp.status_code,
            )
        if resp.status_code == 404 or (resp.status_code == 400 and "model" in resp.text.lower()):
            raise ProviderModelUnavailableError(f"Groq model '{model}' unavailable: {resp.text[:200]}", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Groq API error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderRequestError("Groq returned empty choices.")
        text = (choices[0].get("message") or {}).get("content", "").strip()
        if not text:
            raise ProviderRequestError("Groq returned empty content.")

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
        audio_path: str,
        model: str = "whisper-large-v3-turbo",
        language: Optional[str] = None,
        timeout: int = 180,
    ) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {api_key.strip()}"}
        form_data: dict[str, str] = {
            "model": model,
            "response_format": "verbose_json",
        }
        if language:
            form_data["language"] = language

        try:
            with open(audio_path, "rb") as audio_file:
                files = {"file": (audio_path.split("\\")[-1].split("/")[-1], audio_file, "audio/mpeg")}
                async with httpx.AsyncClient(timeout=float(timeout)) as client:
                    resp = await client.post(
                        f"{GROQ_BASE_URL}/audio/transcriptions",
                        headers=headers,
                        data=form_data,
                        files=files,
                    )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Groq Whisper transcription timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Groq Whisper network error: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("Groq Whisper authentication failed.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Groq Whisper free-tier rate limit exceeded.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Groq Whisper error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        return resp.json()
