from __future__ import annotations

import socket

from fastapi import APIRouter, Depends, HTTPException, Request

from ..deps import get_rt, require_local_admin, require_teacher
from ..models.schemas import (
    MessageOut,
    ProviderKeyIn,
    ProviderTestIn,
    ProviderTestOut,
    SettingsOut,
    SettingsUpdateIn,
)

router = APIRouter(
    prefix="/api/settings",
    tags=["settings"],
    dependencies=[Depends(require_local_admin), Depends(require_teacher)],
)


def _lan_host(rt) -> str:
    if rt.settings.host in ("0.0.0.0", "::"):
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"
    return rt.settings.host


def _settings_out(rt) -> dict:
    p = rt.providers
    return {
        "vision_provider": p.vision_name,
        "llm_provider": p.llm_name,
        "gemini_model": p.model_for("gemini"),
        "openai_model": p.model_for("openai"),
        "anthropic_model": p.model_for("anthropic"),
        "allow_demo_fallback": bool(p._opt("allow_demo_fallback")),
        "keys": {
            "gemini": p.key_status("gemini"),
            "openai": p.key_status("openai"),
            "anthropic": p.key_status("anthropic"),
        },
        "models": {
            "stt_backend": rt.stt.backend,
            "stt_model": rt.stt.model_name,
            "stt_ready": rt.stt.ready,
            "embedding_backend": rt.embeddings.backend,
            "embedding_model": rt.settings.embedding_model,
            "embedding_ready": rt.embeddings.ready,
        },
        "data_dir": str(rt.settings.data_dir),
        "lan_host": _lan_host(rt),
        "port": rt.settings.port,
    }


@router.get("", response_model=SettingsOut)
def get_settings_route(request: Request):
    return _settings_out(get_rt(request))


@router.put("", response_model=SettingsOut)
def update_settings(body: SettingsUpdateIn, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    values = body.model_dump(exclude_none=True)
    for k in ("gemini_model", "openai_model", "anthropic_model"):
        if k in values:
            values[k] = str(values[k]).strip()
            if not values[k]:
                values.pop(k)
    rt.providers.update(values)
    rt.save_provider_overrides()
    if "allow_demo_fallback" in values:
        rt.settings.allow_demo_fallback = bool(values["allow_demo_fallback"])
    return _settings_out(rt)


@router.put("/keys", response_model=SettingsOut)
def set_provider_key(body: ProviderKeyIn, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    try:
        rt.providers.set_key(body.provider, body.api_key)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _settings_out(rt)


@router.delete("/keys/{provider}", response_model=SettingsOut)
def remove_provider_key(provider: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    if provider not in ("gemini", "openai", "anthropic"):
        raise HTTPException(status_code=404, detail="Unknown provider.")
    rt.providers.remove_key(provider)
    return _settings_out(rt)


@router.post("/test", response_model=ProviderTestOut)
def test_provider(body: ProviderTestIn, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    target = body.provider or rt.providers.llm_name
    ok, message = rt.providers.test_provider(target)
    return {"ok": ok, "provider": target, "message": message}


@router.get("/providers")
def list_providers():
    return {"providers": ["gemini", "openai", "anthropic", "demo"]}


_ = MessageOut
