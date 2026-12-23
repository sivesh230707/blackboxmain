from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...config import Settings
from ...utils import mask_secret
from .base import LLMProvider, ProviderConfigError, ProviderError, VisionProvider, parse_json_object
from .demo import DemoLLM, DemoVision
from .external import ExternalLLM, ExternalVision

PROVIDERS = ("gemini", "openai", "anthropic", "demo")


@dataclass
class ResolvedProvider:
    provider: Any
    requested: str
    is_demo: bool
    reason: str | None = None


class ProviderRegistry:
    """Runtime provider selection and in-memory API keys.

    Keys entered from the desktop Settings screen live only in this process's memory
    (Electron holds the encrypted copy). Environment keys are a development fallback.
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._keys: dict[str, str] = {}
        self._overrides: dict[str, Any] = {}

    # ---- persisted non-secret settings ----------------------------------
    def load_overrides(self, overrides: dict[str, Any]) -> None:
        for key in (
            "vision_provider",
            "llm_provider",
            "gemini_model",
            "openai_model",
            "anthropic_model",
            "allow_demo_fallback",
        ):
            if key in overrides and overrides[key] is not None:
                self._overrides[key] = overrides[key]

    def export_overrides(self) -> dict[str, Any]:
        return dict(self._overrides)

    def _opt(self, key: str) -> Any:
        if key in self._overrides:
            return self._overrides[key]
        return getattr(self._settings, key)

    def update(self, values: dict[str, Any]) -> None:
        for key, value in values.items():
            if value is not None:
                self._overrides[key] = value

    @property
    def llm_name(self) -> str:
        return str(self._opt("llm_provider"))

    @property
    def vision_name(self) -> str:
        return str(self._opt("vision_provider"))

    def model_for(self, provider: str) -> str:
        if provider == "gemini":
            return str(self._opt("gemini_model"))
        if provider == "openai":
            return str(self._opt("openai_model"))
        if provider == "anthropic":
            return str(self._opt("anthropic_model"))
        return "demo"

    # ---- keys ------------------------------------------------------------
    def set_key(self, provider: str, key: str) -> None:
        key = (key or "").strip()
        if provider not in ("gemini", "openai", "anthropic"):
            raise ValueError("Unknown provider")
        if len(key) < 8:
            raise ValueError("API key is too short")
        self._keys[provider] = key

    def remove_key(self, provider: str) -> None:
        self._keys.pop(provider, None)

    def get_key(self, provider: str) -> str | None:
        if provider in self._keys:
            return self._keys[provider]
        return self._settings.env_key(provider)

    def key_status(self, provider: str) -> dict[str, Any]:
        if provider in self._keys:
            return {"configured": True, "source": "settings", "masked": mask_secret(self._keys[provider])}
        env_key = self._settings.env_key(provider)
        if env_key:
            return {"configured": True, "source": "env", "masked": mask_secret(env_key)}
        return {"configured": False, "source": "none", "masked": None}

    # ---- resolution ------------------------------------------------------
    def _resolve(self, requested: str, kind: str) -> ResolvedProvider:
        requested = requested.lower()
        if requested not in PROVIDERS:
            raise ProviderConfigError(f"Unsupported provider '{requested}'.")
        if requested == "demo":
            return ResolvedProvider(
                provider=DemoLLM() if kind == "llm" else DemoVision(),
                requested=requested,
                is_demo=True,
                reason=None,
            )
        key = self.get_key(requested)
        if not key:
            if bool(self._opt("allow_demo_fallback")):
                return ResolvedProvider(
                    provider=DemoLLM() if kind == "llm" else DemoVision(),
                    requested=requested,
                    is_demo=True,
                    reason=f"No {requested} API key configured; using the local demo provider.",
                )
            raise ProviderConfigError(
                f"No API key configured for {requested}. Add one in Settings or enable demo fallback."
            )
        model = self.model_for(requested)
        if kind == "llm":
            return ResolvedProvider(ExternalLLM(requested, key, model), requested, False, None)
        return ResolvedProvider(ExternalVision(requested, key, model), requested, False, None)

    def resolve_llm(self) -> ResolvedProvider:
        return self._resolve(self.llm_name, "llm")

    def resolve_vision(self) -> ResolvedProvider:
        return self._resolve(self.vision_name, "vision")

    def test_provider(self, provider: str) -> tuple[bool, str]:
        provider = provider.lower()
        if provider == "demo":
            return True, "Demo provider is always available locally."
        if provider not in PROVIDERS:
            return False, f"Unknown provider '{provider}'."
        key = self.get_key(provider)
        if not key:
            return False, f"No API key configured for {provider}."
        try:
            llm = ExternalLLM(provider, key, self.model_for(provider))
            raw = llm.generate_json(
                "test",
                _TEST_SYSTEM,
                'Reply with {"ok": true, "message": "connected"}.',
                {},
            )
            return True, f"Connected to {provider} ({self.model_for(provider)}). Response: {raw.get('message') or raw.get('ok')}"
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"


_TEST_SYSTEM = "You are a connectivity test. Reply only with JSON."


__all__ = [
    "ProviderRegistry",
    "ResolvedProvider",
    "ProviderError",
    "ProviderConfigError",
    "PROVIDERS",
    "parse_json_object",
]
