from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import ProviderConfiguration, ProviderUsageLog, User
from app.database.repositories import ensure_user_provider_configs
from app.providers.base_provider import (
    BaseAIProvider,
    ProviderAuthError,
    ProviderError,
    ProviderModelInfo,
    ProviderModelUnavailableError,
    ProviderPaidModelBlockedError,
    ProviderRateLimitError,
    ProviderResponse,
    ProviderTestResult,
)
from app.providers.cloudflare_provider import CloudflareProvider
from app.providers.gemini_provider import GeminiProvider
from app.providers.groq_provider import GroqProvider
from app.providers.huggingface_provider import HuggingFaceProvider
from app.providers.nvidia_provider import NvidiaProvider
from app.providers.openrouter_provider import OpenRouterProvider
from app.security.encryption import decrypt_secret
from app.utils.logging import get_logger

logger = get_logger(__name__)

# Priority order optimized for reliable free-tier speed, context, and structured JSON output
AUTO_PROVIDER_PRIORITY = [
    "groq",
    "gemini",
    "openrouter",
    "cloudflare",
    "nvidia",
    "huggingface",
]

PROVIDER_REGISTRY: dict[str, BaseAIProvider] = {
    "gemini": GeminiProvider(),
    "groq": GroqProvider(),
    "openrouter": OpenRouterProvider(),
    "huggingface": HuggingFaceProvider(),
    "cloudflare": CloudflareProvider(),
    "nvidia": NvidiaProvider(),
}


class NoEligibleProviderError(Exception):
    def __init__(self, message: str, attempts: Optional[list[dict[str, Any]]] = None):
        super().__init__(message)
        self.attempts = attempts or []


@dataclass
class ResolvedCandidate:
    provider_name: str
    provider: BaseAIProvider
    config: ProviderConfiguration
    api_key: str
    account_id: Optional[str]
    model_id: str
    is_free_verified: bool
    free_reason: str


class AIProviderRouter:
    """Central multi-provider router with Free-Only enforcement, Automatic/Manual/Fallback modes, and automatic model/provider switching."""

    # Per-(user, provider, model) cooldown map so one exhausted model doesn't block other free models/providers
    _rate_limit_cooldowns: dict[tuple[int, str, str], datetime] = {}

    def get_provider(self, provider_name: str) -> BaseAIProvider:
        provider = PROVIDER_REGISTRY.get(provider_name.lower())
        if not provider:
            raise ValueError(f"Unsupported AI provider: {provider_name}")
        return provider

    def _is_in_cooldown(self, user_id: int, provider_name: str, model_id: str) -> bool:
        until = self._rate_limit_cooldowns.get((user_id, provider_name, model_id))
        if not until:
            return False
        if datetime.now(timezone.utc) >= until:
            self._rate_limit_cooldowns.pop((user_id, provider_name, model_id), None)
            return False
        return True

    def _set_cooldown(
        self, user_id: int, provider_name: str, model_id: str, seconds: int = 60
    ) -> None:
        self._rate_limit_cooldowns[(user_id, provider_name, model_id)] = datetime.now(
            timezone.utc
        ) + timedelta(seconds=seconds)

    def _clear_provider_cooldowns(self, user_id: int, provider_name: str) -> None:
        keys = [k for k in self._rate_limit_cooldowns if k[0] == user_id and k[1] == provider_name]
        for k in keys:
            self._rate_limit_cooldowns.pop(k, None)

    def _get_cached_catalog(self, cfg: ProviderConfiguration) -> list[ProviderModelInfo]:
        cached = (cfg.free_tier_info or {}).get("cached_free_models") or []
        result: list[ProviderModelInfo] = []
        for mid in cached:
            if isinstance(mid, str) and mid.strip():
                result.append(
                    ProviderModelInfo(
                        id=mid.strip(),
                        name=mid.strip(),
                        is_free_verified=True,
                        pricing_tier="free_tier",
                    )
                )
        return result

    def _resolve_models_for_config(
        self,
        provider: BaseAIProvider,
        cfg: ProviderConfiguration,
        free_only_mode: bool,
        model_override: Optional[str] = None,
        include_alternatives: bool = True,
    ) -> tuple[list[tuple[str, bool, str]], Optional[str]]:
        """Return ([(model_id, is_free_verified, reason), ...], rejection_reason_if_empty)."""
        catalog = self._get_cached_catalog(cfg) + list(provider.default_models)
        primary_choice = (
            (model_override or "").strip()
            or (cfg.manual_model_id or "").strip()
            or (cfg.selected_model or "").strip()
        )

        ordered_ids: list[str] = []
        if primary_choice:
            ordered_ids.append(primary_choice)

        if include_alternatives and not model_override:
            for m in provider.default_models:
                if m.id not in ordered_ids:
                    ordered_ids.append(m.id)
            for m in self._get_cached_catalog(cfg):
                if m.id not in ordered_ids:
                    ordered_ids.append(m.id)

        if not ordered_ids:
            return [], "No model selected."

        eligible: list[tuple[str, bool, str]] = []
        last_rejection = "No free-tier eligible model available."
        for mid in ordered_ids:
            is_verified, reason = provider.is_model_free_verified(mid, catalog_models=catalog)
            if free_only_mode and not is_verified:
                if "marked as paid" in reason.lower():
                    last_rejection = reason
                    continue
                if not cfg.allow_unverified_models:
                    last_rejection = f"{reason} Explicit user approval ('Allow unverified models') is required."
                    continue
            eligible.append((mid, is_verified, reason))

        return eligible, (None if eligible else last_rejection)

    def list_eligible_candidates(
        self,
        db: Session,
        user: User,
        *,
        provider_override: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> tuple[list[ResolvedCandidate], list[dict[str, str]]]:
        configs = ensure_user_provider_configs(db, user.id)
        cfg_map = {c.provider_name: c for c in configs}
        mode = (user.routing_mode or "automatic").lower()
        free_only = bool(user.free_only_mode)

        if provider_override:
            ordered_names = [provider_override.lower()]
        elif mode == "manual":
            if not user.primary_provider:
                return [], [{"provider": "router", "reason": "Manual mode is active but no primary provider is selected."}]
            ordered_names = [user.primary_provider.lower()]
        elif mode == "fallback" and user.primary_provider:
            primary = user.primary_provider.lower()
            ordered_names = [primary] + [p for p in AUTO_PROVIDER_PRIORITY if p != primary]
        else:
            # Automatic mode: prefer healthy/connected/configured providers first, then AUTO_PROVIDER_PRIORITY
            def _auto_rank(name: str) -> tuple[int, int]:
                c = cfg_map.get(name)
                if not c or not c.enabled or not c.encrypted_api_key:
                    return (3, AUTO_PROVIDER_PRIORITY.index(name))
                if c.status == "connected":
                    return (0, AUTO_PROVIDER_PRIORITY.index(name))
                if c.status in ("configured", "rate_limited"):
                    return (1, AUTO_PROVIDER_PRIORITY.index(name))
                return (2, AUTO_PROVIDER_PRIORITY.index(name))

            ordered_names = sorted(AUTO_PROVIDER_PRIORITY, key=_auto_rank)

        primary_tier: list[ResolvedCandidate] = []
        backup_tier: list[ResolvedCandidate] = []
        skipped: list[dict[str, str]] = []

        allow_cross_model_fallback = mode != "manual" and not model_override

        for name in ordered_names:
            cfg = cfg_map.get(name)
            provider = PROVIDER_REGISTRY.get(name)
            if not cfg or not provider:
                continue
            if not cfg.enabled:
                skipped.append({"provider": name, "reason": "Provider is disabled."})
                continue
            if not cfg.encrypted_api_key:
                skipped.append({"provider": name, "reason": "API key is not configured."})
                continue
            if provider.requires_account_id and not (cfg.account_id and cfg.account_id.strip()):
                skipped.append({"provider": name, "reason": "Account ID is required."})
                continue

            try:
                api_key = decrypt_secret(cfg.encrypted_api_key)
            except Exception as exc:
                skipped.append({"provider": name, "reason": f"Credential decryption error: {exc}"})
                continue

            if not api_key:
                skipped.append({"provider": name, "reason": "Decrypted API key is empty."})
                continue

            override_for_this = model_override if (provider_override == name or len(ordered_names) == 1) else None
            models_list, rejection = self._resolve_models_for_config(
                provider,
                cfg,
                free_only,
                model_override=override_for_this,
                include_alternatives=allow_cross_model_fallback,
            )
            if not models_list:
                skipped.append({"provider": name, "reason": rejection or "No eligible model."})
                continue

            active_for_provider: list[ResolvedCandidate] = []
            for mid, is_verified, reason in models_list:
                if self._is_in_cooldown(user.id, name, mid):
                    continue
                active_for_provider.append(
                    ResolvedCandidate(
                        provider_name=name,
                        provider=provider,
                        config=cfg,
                        api_key=api_key,
                        account_id=cfg.account_id,
                        model_id=mid,
                        is_free_verified=is_verified,
                        free_reason=reason,
                    )
                )

            if not active_for_provider:
                skipped.append({"provider": name, "reason": "All models temporarily cooling down after rate limit."})
                continue

            # Tier 1: primary non-cooled-down model of each configured provider
            primary_tier.append(active_for_provider[0])
            # Tier 2: alternative free models on the same provider (capped to 4 backups per provider)
            backup_tier.extend(active_for_provider[1:5])

        # Try primary model of every configured provider first, then switch to alternative models across providers
        return primary_tier + backup_tier, skipped

    async def test_provider(
        self,
        db: Session,
        user: User,
        provider_name: str,
    ) -> ProviderTestResult:
        configs = ensure_user_provider_configs(db, user.id)
        cfg = next((c for c in configs if c.provider_name == provider_name), None)
        provider = self.get_provider(provider_name)

        if not cfg or not cfg.encrypted_api_key:
            return ProviderTestResult(
                connected=False,
                status="not_configured",
                message="No API key configured for this provider.",
                models=list(provider.default_models),
                free_tier_info=provider.get_free_tier_notice(),
            )

        api_key = decrypt_secret(cfg.encrypted_api_key)
        model = cfg.manual_model_id or cfg.selected_model
        result = await provider.test_connection(api_key, account_id=cfg.account_id, model=model)

        now = datetime.now(timezone.utc)
        cfg.last_tested_at = now
        cfg.status = result.status
        info_payload = dict(result.free_tier_info or {})
        free_ids = [m.id for m in result.models if m.is_free_verified][:25]
        if free_ids:
            info_payload["cached_free_models"] = free_ids
        cfg.free_tier_info = info_payload

        if result.connected:
            cfg.last_connected_at = now
            cfg.last_error = None
            self._clear_provider_cooldowns(user.id, provider_name)
            if not cfg.selected_model and result.models:
                verified = [m for m in result.models if m.is_free_verified]
                cfg.selected_model = verified[0].id if verified else result.models[0].id
        else:
            cfg.last_error = result.message

        db.commit()
        db.refresh(cfg)
        return result

    async def list_provider_models(
        self,
        db: Session,
        user: User,
        provider_name: str,
    ) -> list[ProviderModelInfo]:
        configs = ensure_user_provider_configs(db, user.id)
        cfg = next((c for c in configs if c.provider_name == provider_name), None)
        provider = self.get_provider(provider_name)

        if not cfg or not cfg.encrypted_api_key:
            return list(provider.default_models)
        api_key = decrypt_secret(cfg.encrypted_api_key)
        models = await provider.list_models(api_key, account_id=cfg.account_id)
        free_ids = [m.id for m in models if m.is_free_verified][:25]
        if free_ids:
            info_payload = dict(cfg.free_tier_info or provider.get_free_tier_notice())
            info_payload["cached_free_models"] = free_ids
            cfg.free_tier_info = info_payload
            db.commit()
        return models

    def _record_usage(
        self,
        db: Session,
        *,
        user_id: int,
        provider_name: str,
        model_name: str,
        operation: str,
        success: bool,
        is_fallback: bool = False,
        fallback_from: Optional[str] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        total_tokens: Optional[int] = None,
        latency_ms: Optional[int] = None,
        error_type: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        log = ProviderUsageLog(
            user_id=user_id,
            provider_name=provider_name,
            model_name=model_name,
            operation=operation,
            success=success,
            is_fallback=is_fallback,
            fallback_from=fallback_from,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            error_type=error_type,
            error_message=error_message[:500] if error_message else None,
        )
        db.add(log)
        db.commit()

    async def generate(
        self,
        db: Session,
        user: User,
        messages: list[dict[str, str]],
        *,
        operation: str = "chat",
        temperature: float = 0.2,
        max_tokens: int = 4096,
        json_mode: bool = False,
        provider_override: Optional[str] = None,
        model_override: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> ProviderResponse:
        settings = get_settings()
        req_timeout = timeout or settings.DEFAULT_REQUEST_TIMEOUT_SECONDS
        candidates, skipped = self.list_eligible_candidates(
            db,
            user,
            provider_override=provider_override,
            model_override=model_override,
        )

        if not candidates:
            reasons = "; ".join(f"{s['provider']}: {s['reason']}" for s in skipped) or "No AI providers configured."
            raise NoEligibleProviderError(
                f"No eligible free-tier AI provider available. {reasons}",
                attempts=skipped,
            )

        attempts: list[dict[str, Any]] = []
        first_provider_name = candidates[0].provider_name
        auth_failed_providers: set[str] = set()

        for idx, cand in enumerate(candidates):
            if cand.provider_name in auth_failed_providers:
                continue

            is_fallback = idx > 0
            fallback_from = first_provider_name if is_fallback else None
            try:
                resp = await cand.provider.generate(
                    cand.api_key,
                    cand.model_id,
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    account_id=cand.account_id,
                    timeout=req_timeout,
                )
                now = datetime.now(timezone.utc)
                cand.config.status = "connected"
                cand.config.last_connected_at = now
                cand.config.last_error = None
                db.commit()

                self._record_usage(
                    db,
                    user_id=user.id,
                    provider_name=cand.provider_name,
                    model_name=cand.model_id,
                    operation=operation,
                    success=True,
                    is_fallback=is_fallback,
                    fallback_from=fallback_from,
                    prompt_tokens=resp.prompt_tokens,
                    completion_tokens=resp.completion_tokens,
                    total_tokens=resp.total_tokens,
                    latency_ms=resp.latency_ms,
                )
                return resp

            except ProviderAuthError as exc:
                auth_failed_providers.add(cand.provider_name)
                cand.config.status = "error"
                cand.config.last_error = str(exc)
                db.commit()
                self._record_usage(
                    db,
                    user_id=user.id,
                    provider_name=cand.provider_name,
                    model_name=cand.model_id,
                    operation=operation,
                    success=False,
                    is_fallback=is_fallback,
                    fallback_from=fallback_from,
                    error_type=exc.error_type,
                    error_message=str(exc),
                )
                attempts.append({"provider": cand.provider_name, "model": cand.model_id, "error": str(exc)})
                logger.warning("Provider %s auth failed; skipping remaining models on this provider.", cand.provider_name)
                continue

            except ProviderPaidModelBlockedError as exc:
                self._set_cooldown(user.id, cand.provider_name, cand.model_id, seconds=300)
                self._record_usage(
                    db,
                    user_id=user.id,
                    provider_name=cand.provider_name,
                    model_name=cand.model_id,
                    operation=operation,
                    success=False,
                    is_fallback=is_fallback,
                    fallback_from=fallback_from,
                    error_type=exc.error_type,
                    error_message=str(exc),
                )
                attempts.append({"provider": cand.provider_name, "model": cand.model_id, "error": str(exc)})
                continue

            except ProviderRateLimitError as exc:
                self._set_cooldown(user.id, cand.provider_name, cand.model_id, seconds=60)
                cand.config.status = "rate_limited"
                cand.config.last_error = str(exc)
                db.commit()
                self._record_usage(
                    db,
                    user_id=user.id,
                    provider_name=cand.provider_name,
                    model_name=cand.model_id,
                    operation=operation,
                    success=False,
                    is_fallback=is_fallback,
                    fallback_from=fallback_from,
                    error_type=exc.error_type,
                    error_message=str(exc),
                )
                attempts.append({"provider": cand.provider_name, "model": cand.model_id, "error": str(exc)})
                logger.warning(
                    "Rate limit / quota hit on %s (%s); automatically switching to next available model/provider.",
                    cand.provider_name,
                    cand.model_id,
                )
                continue

            except (ProviderModelUnavailableError, ProviderError) as exc:
                self._set_cooldown(user.id, cand.provider_name, cand.model_id, seconds=30)
                cand.config.status = "error"
                cand.config.last_error = str(exc)
                db.commit()
                self._record_usage(
                    db,
                    user_id=user.id,
                    provider_name=cand.provider_name,
                    model_name=cand.model_id,
                    operation=operation,
                    success=False,
                    is_fallback=is_fallback,
                    fallback_from=fallback_from,
                    error_type=exc.error_type,
                    error_message=str(exc),
                )
                attempts.append({"provider": cand.provider_name, "model": cand.model_id, "error": str(exc)})
                logger.warning("Model %s (%s) failed (%s): %s", cand.provider_name, cand.model_id, exc.error_type, exc)
                continue

            except Exception as exc:
                self._set_cooldown(user.id, cand.provider_name, cand.model_id, seconds=30)
                cand.config.status = "error"
                cand.config.last_error = str(exc)
                db.commit()
                self._record_usage(
                    db,
                    user_id=user.id,
                    provider_name=cand.provider_name,
                    model_name=cand.model_id,
                    operation=operation,
                    success=False,
                    is_fallback=is_fallback,
                    fallback_from=fallback_from,
                    error_type="unexpected_error",
                    error_message=str(exc),
                )
                attempts.append({"provider": cand.provider_name, "model": cand.model_id, "error": str(exc)})
                continue

        detail = "; ".join(f"{a['provider']} ({a['model']}): {a['error']}" for a in attempts)
        raise NoEligibleProviderError(
            f"All configured free AI providers and fallback models failed: {detail}",
            attempts=attempts,
        )


ai_router = AIProviderRouter()
