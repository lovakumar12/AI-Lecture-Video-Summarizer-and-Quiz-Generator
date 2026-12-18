from datetime import datetime
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.database.models import ProviderConfiguration, User
from app.database.repositories import SUPPORTED_PROVIDERS, ensure_user_provider_configs
from app.providers.ai_provider_router import PROVIDER_REGISTRY, ai_router
from app.security.authentication import get_current_user
from app.security.encryption import encrypt_secret, mask_secret

router = APIRouter(prefix="/api/settings", tags=["Settings & AI Providers"])


class ProviderConfigUpdateRequest(BaseModel):
    provider_name: str
    enabled: bool = True
    api_key: Optional[str] = Field(default=None, description="Provide only when setting or updating the key.")
    account_id: Optional[str] = None
    selected_model: Optional[str] = None
    manual_model_id: Optional[str] = None
    allow_unverified_models: bool = False


class RoutingPreferencesRequest(BaseModel):
    routing_mode: str = Field(pattern="^(automatic|manual|fallback)$")
    primary_provider: Optional[str] = None
    free_only_mode: bool = True


class ProviderStatusRow(BaseModel):
    provider_name: str
    display_name: str
    website_url: str
    requires_account_id: bool
    enabled: bool
    has_api_key: bool
    masked_api_key: Optional[str]
    account_id: Optional[str]
    selected_model: Optional[str]
    manual_model_id: Optional[str]
    allow_unverified_models: bool
    status: str
    last_error: Optional[str]
    free_tier_info: dict[str, Any]
    last_tested_at: Optional[datetime]
    last_connected_at: Optional[datetime]
    default_models: list[dict[str, Any]]


def _serialize_provider_row(cfg: ProviderConfiguration) -> ProviderStatusRow:
    provider = PROVIDER_REGISTRY[cfg.provider_name]
    return ProviderStatusRow(
        provider_name=cfg.provider_name,
        display_name=provider.display_name,
        website_url=provider.website_url,
        requires_account_id=provider.requires_account_id,
        enabled=cfg.enabled,
        has_api_key=bool(cfg.encrypted_api_key),
        masked_api_key=cfg.masked_api_key,
        account_id=cfg.account_id,
        selected_model=cfg.selected_model,
        manual_model_id=cfg.manual_model_id,
        allow_unverified_models=cfg.allow_unverified_models,
        status=cfg.status if cfg.enabled or not cfg.encrypted_api_key else "disabled",
        last_error=cfg.last_error,
        free_tier_info=cfg.free_tier_info or provider.get_free_tier_notice(),
        last_tested_at=cfg.last_tested_at,
        last_connected_at=cfg.last_connected_at,
        default_models=[m.to_dict() for m in provider.default_models],
    )


@router.get("/providers")
def list_providers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    configs = ensure_user_provider_configs(db, current_user.id)
    return {
        "routing_mode": current_user.routing_mode,
        "primary_provider": current_user.primary_provider,
        "free_only_mode": current_user.free_only_mode,
        "providers": [_serialize_provider_row(cfg) for cfg in configs],
    }


@router.post("/providers")
def save_provider_config(
    payload: ProviderConfigUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    name = payload.provider_name.lower().strip()
    if name not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown provider: {name}")

    configs = ensure_user_provider_configs(db, current_user.id)
    cfg = next(c for c in configs if c.provider_name == name)
    provider = PROVIDER_REGISTRY[name]

    if payload.api_key is not None and payload.api_key.strip():
        clean_key = payload.api_key.strip()
        cfg.encrypted_api_key = encrypt_secret(clean_key)
        cfg.masked_api_key = mask_secret(clean_key)
        cfg.status = "configured"
        cfg.last_error = None

    if payload.account_id is not None:
        cfg.account_id = payload.account_id.strip() or None

    if payload.selected_model is not None:
        cfg.selected_model = payload.selected_model.strip() or None

    if payload.manual_model_id is not None:
        cfg.manual_model_id = payload.manual_model_id.strip() or None

    if not cfg.selected_model and provider.default_models:
        cfg.selected_model = provider.default_models[0].id

    cfg.enabled = payload.enabled
    cfg.allow_unverified_models = payload.allow_unverified_models

    if not cfg.encrypted_api_key:
        cfg.status = "not_configured"
    elif not cfg.enabled:
        cfg.status = "disabled"

    db.commit()
    db.refresh(cfg)
    return _serialize_provider_row(cfg)


@router.delete("/providers/{provider_name}")
def delete_provider_credentials(
    provider_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    name = provider_name.lower().strip()
    if name not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown provider: {name}")

    configs = ensure_user_provider_configs(db, current_user.id)
    cfg = next(c for c in configs if c.provider_name == name)
    cfg.encrypted_api_key = None
    cfg.masked_api_key = None
    cfg.account_id = None
    cfg.enabled = False
    cfg.status = "not_configured"
    cfg.last_error = None
    cfg.last_connected_at = None

    if current_user.primary_provider == name:
        current_user.primary_provider = None

    db.commit()
    db.refresh(cfg)
    return _serialize_provider_row(cfg)


@router.post("/providers/{provider_name}/test")
async def test_provider_connection(
    provider_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    name = provider_name.lower().strip()
    if name not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown provider: {name}")

    result = await ai_router.test_provider(db, current_user, name)
    configs = ensure_user_provider_configs(db, current_user.id)
    cfg = next(c for c in configs if c.provider_name == name)
    return {
        "connected": result.connected,
        "status": result.status,
        "message": result.message,
        "models": [m.to_dict() for m in result.models],
        "free_tier_info": result.free_tier_info,
        "provider": _serialize_provider_row(cfg),
    }


@router.get("/providers/{provider_name}/models")
async def get_provider_models(
    provider_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    name = provider_name.lower().strip()
    if name not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown provider: {name}")

    try:
        models = await ai_router.list_provider_models(db, current_user, name)
        return {"provider": name, "models": [m.to_dict() for m in models]}
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/routing")
def update_routing_preferences(
    payload: RoutingPreferencesRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.primary_provider and payload.primary_provider.lower() not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=400, detail="Unsupported primary provider.")
    if payload.routing_mode == "manual" and not payload.primary_provider:
        raise HTTPException(status_code=400, detail="Manual mode requires selecting a primary provider.")

    current_user.routing_mode = payload.routing_mode
    current_user.primary_provider = payload.primary_provider.lower() if payload.primary_provider else None
    current_user.free_only_mode = payload.free_only_mode
    db.commit()
    db.refresh(current_user)
    return {
        "routing_mode": current_user.routing_mode,
        "primary_provider": current_user.primary_provider,
        "free_only_mode": current_user.free_only_mode,
    }
