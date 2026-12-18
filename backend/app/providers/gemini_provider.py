import base64
import json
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


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

# Known Gemini models eligible on the Google AI Studio free tier (updated for current active models)
VERIFIED_FREE_GEMINI_PREFIXES = (
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash-lite",
    "gemma-",
)


class GeminiProvider(BaseAIProvider):
    provider_name = "gemini"
    display_name = "Google Gemini"
    website_url = "https://aistudio.google.com/"
    requires_account_id = False

    default_models = [
        ProviderModelInfo(
            id="gemini-3.8-flash",
            name="Gemini 3.8 Flash",
            context_length=1048576,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Latest high-efficiency multimodal Flash model (AI Studio free tier).",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="gemini-3.5-flash-lite",
            name="Gemini 3.5 Flash-Lite",
            context_length=1048576,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Lightweight high-throughput Flash-Lite model (AI Studio free tier).",
            supports_json_mode=True,
        ),
        ProviderModelInfo(
            id="gemini-3.6-flash",
            name="Gemini 3.6 Flash",
            context_length=1048576,
            is_free_verified=True,
            pricing_tier="free_tier",
            description="Balanced speed and multimodal reasoning (AI Studio free tier).",
            supports_json_mode=True,
        ),
    ]

    def get_free_tier_notice(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "display_name": self.display_name,
            "website": self.website_url,
            "free_tier_available": True,
            "notes": "Google AI Studio provides free-tier RPM/RPD quotas on Flash, Flash-Lite, and Gemma models. Pro models may have restricted free quota.",
        }

    def is_model_free_verified(
        self,
        model_id: str,
        catalog_models: Optional[list[ProviderModelInfo]] = None,
    ) -> tuple[bool, str]:
        clean = (model_id or "").removeprefix("models/").strip()
        if clean.startswith(VERIFIED_FREE_GEMINI_PREFIXES) and "tts" not in clean and "image" not in clean:
            return True, "Verified Google AI Studio free-tier Gemini/Gemma model."
        return super().is_model_free_verified(clean, catalog_models)

    def _classify_gemini_model(self, raw: dict[str, Any]) -> Optional[ProviderModelInfo]:
        methods = raw.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            return None
        full_name = raw.get("name", "")
        model_id = full_name.removeprefix("models/")
        if not model_id or "embedding" in model_id or "aqa" in model_id or "imagen" in model_id:
            return None
        # Exclude experimental/paid-only pro or tts/image-only variants from auto free verification
        is_verified_free = model_id.startswith(VERIFIED_FREE_GEMINI_PREFIXES) and "tts" not in model_id and "image" not in model_id
        return ProviderModelInfo(
            id=model_id,
            name=raw.get("displayName") or model_id,
            context_length=raw.get("inputTokenLimit"),
            is_free_verified=is_verified_free,
            pricing_tier="free_tier" if is_verified_free else "unverified",
            description=(raw.get("description") or "")[:180],
            supports_json_mode=not model_id.startswith("gemma-"),
        )

    async def list_models(
        self, api_key: str, account_id: Optional[str] = None
    ) -> list[ProviderModelInfo]:
        headers = {"x-goog-api-key": api_key.strip()}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(f"{GEMINI_BASE_URL}/models", headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Timed out connecting to Google Gemini API.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Network error contacting Google Gemini: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("Invalid or unauthorized Google Gemini API key.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Google Gemini API rate limit exceeded.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Google Gemini returned HTTP {resp.status_code}: {resp.text[:250]}", resp.status_code)

        payload = resp.json()
        models: list[ProviderModelInfo] = []
        for raw in payload.get("models", []):
            info = self._classify_gemini_model(raw)
            if info:
                models.append(info)

        # Sort verified free flash models first
        models.sort(key=lambda m: (not m.is_free_verified, "3.8-flash" not in m.id, "3.5-flash" not in m.id, m.id))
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
                message="API key is required.",
                models=list(self.default_models),
                free_tier_info=self.get_free_tier_notice(),
            )
        try:
            models = await self.list_models(api_key)
            free_count = sum(1 for m in models if m.is_free_verified)
            return ProviderTestResult(
                connected=True,
                status="connected",
                message=f"Connected to Google Gemini. Discovered {len(models)} models ({free_count} free-tier verified).",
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
        system_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
        contents = []
        for m in messages:
            role = m.get("role", "user")
            if role == "system":
                continue
            gemini_role = "model" if role == "assistant" else "user"
            contents.append({"role": gemini_role, "parts": [{"text": m.get("content", "")}]})

        body: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if json_mode and not model.startswith("gemma-"):
            body["generationConfig"]["responseMimeType"] = "application/json"

        headers = {
            "x-goog-api-key": api_key.strip(),
            "Content-Type": "application/json",
        }
        url = f"{GEMINI_BASE_URL}/models/{model}:generateContent"
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                resp = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Google Gemini request timed out after {timeout}s.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Google Gemini connection error: {exc}") from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code in (401, 403):
            raise ProviderAuthError("Google Gemini authentication failed.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Google Gemini free-tier rate limit reached.", resp.status_code)
        if resp.status_code == 404:
            raise ProviderModelUnavailableError(f"Gemini model '{model}' not found or unavailable.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Gemini API error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderRequestError("Google Gemini returned no candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        if not text:
            raise ProviderRequestError("Google Gemini returned empty response text.")

        usage = data.get("usageMetadata") or {}
        return ProviderResponse(
            text=text,
            provider_name=self.provider_name,
            model_name=model,
            prompt_tokens=usage.get("promptTokenCount"),
            completion_tokens=usage.get("candidatesTokenCount"),
            total_tokens=usage.get("totalTokenCount"),
            latency_ms=latency_ms,
            raw_finish_reason=candidates[0].get("finishReason"),
        )

    async def transcribe_audio(
        self,
        api_key: str,
        audio_path: str,
        model: str = "gemini-3.8-flash",
        language: Optional[str] = None,
        timeout: int = 180,
    ) -> dict[str, Any]:
        """Transcribe an audio chunk using Gemini's free-tier multimodal audio input."""
        with open(audio_path, "rb") as f:
            audio_b64 = base64.b64encode(f.read()).decode("ascii")

        lang_hint = f" The audio language is likely '{language}'." if language else ""
        prompt = (
            "Transcribe all spoken speech in this lecture audio accurately and verbatim."
            f"{lang_hint} Return ONLY valid JSON matching:\n"
            '{"language": "iso-639-1 code", "segments": [{"start": 0.0, "end": 12.0, "text": "spoken text"}]}'
        )
        body: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": "audio/mp3", "data": audio_b64}},
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "x-goog-api-key": api_key.strip(),
            "Content-Type": "application/json",
        }
        url = f"{GEMINI_BASE_URL}/models/{model}:generateContent"

        try:
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                resp = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Gemini audio transcription timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(f"Gemini audio network error: {exc}") from exc

        if resp.status_code in (401, 403):
            raise ProviderAuthError("Gemini authentication failed during audio transcription.", resp.status_code)
        if resp.status_code == 429:
            raise ProviderRateLimitError("Gemini free-tier rate limit reached during transcription.", resp.status_code)
        if resp.status_code == 404:
            raise ProviderModelUnavailableError(f"Gemini model '{model}' unavailable for audio.", resp.status_code)
        if resp.status_code >= 400:
            raise ProviderRequestError(f"Gemini audio error ({resp.status_code}): {resp.text[:300]}", resp.status_code)

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderRequestError("Gemini audio transcription returned no candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        raw_text = "".join(p.get("text", "") for p in parts).strip()
        if not raw_text:
            raise ProviderRequestError("Gemini audio transcription returned empty text.")

        try:
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict) and (parsed.get("segments") or parsed.get("text")):
                return parsed
        except json.JSONDecodeError:
            pass
        return {"language": language or "en", "text": raw_text}
