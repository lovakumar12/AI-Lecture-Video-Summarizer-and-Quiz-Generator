from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


class ProviderError(Exception):
    """Base error raised by AI providers."""
    error_type: str = "provider_error"

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class ProviderAuthError(ProviderError):
    error_type = "auth_error"


class ProviderRateLimitError(ProviderError):
    error_type = "rate_limit"


class ProviderModelUnavailableError(ProviderError):
    error_type = "model_unavailable"


class ProviderTimeoutError(ProviderError):
    error_type = "timeout"


class ProviderPaidModelBlockedError(ProviderError):
    error_type = "paid_model_blocked"


class ProviderRequestError(ProviderError):
    error_type = "request_error"


@dataclass
class ProviderModelInfo:
    id: str
    name: str
    context_length: Optional[int] = None
    is_free_verified: bool = False
    pricing_tier: str = "unverified"  # free | free_tier | unverified | paid
    description: str = ""
    supports_json_mode: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "context_length": self.context_length,
            "is_free_verified": self.is_free_verified,
            "pricing_tier": self.pricing_tier,
            "description": self.description,
            "supports_json_mode": self.supports_json_mode,
        }


@dataclass
class ProviderResponse:
    text: str
    provider_name: str
    model_name: str
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: int = 0
    raw_finish_reason: Optional[str] = None


@dataclass
class ProviderTestResult:
    connected: bool
    status: str  # connected | error | rate_limited | not_configured
    message: str
    models: list[ProviderModelInfo] = field(default_factory=list)
    free_tier_info: dict[str, Any] = field(default_factory=dict)


class BaseAIProvider(ABC):
    provider_name: str = ""
    display_name: str = ""
    website_url: str = ""
    requires_account_id: bool = False
    default_models: list[ProviderModelInfo] = []

    @abstractmethod
    async def list_models(
        self, api_key: str, account_id: Optional[str] = None
    ) -> list[ProviderModelInfo]:
        """Discover available models from provider API or curated verified list."""

    @abstractmethod
    async def test_connection(
        self,
        api_key: str,
        account_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> ProviderTestResult:
        """Verify credentials and model access against the live provider API."""

    @abstractmethod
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
        """Generate text/JSON completion from chat messages."""

    def is_model_free_verified(
        self,
        model_id: str,
        catalog_models: Optional[list[ProviderModelInfo]] = None,
    ) -> tuple[bool, str]:
        """Return (is_verified_free, reason)."""
        pool = catalog_models if catalog_models is not None else self.default_models
        for m in pool:
            if m.id == model_id:
                if m.pricing_tier == "paid":
                    return False, f"Model '{model_id}' is marked as paid."
                return m.is_free_verified, (
                    "Verified free-tier model"
                    if m.is_free_verified
                    else f"Model '{model_id}' free eligibility could not be verified."
                )
        return False, f"Model '{model_id}' is not in verified free catalog for {self.display_name}."

    def get_free_tier_notice(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "display_name": self.display_name,
            "website": self.website_url,
            "free_tier_available": True,
            "notes": "",
        }
