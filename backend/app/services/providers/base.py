from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any


class ProviderError(RuntimeError):
    pass


class ProviderConfigError(ProviderError):
    pass


class LLMProvider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    def generate_json(
        self, task: str, system_prompt: str, user_prompt: str, context: dict[str, Any]
    ) -> dict[str, Any]: ...


class VisionProvider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    def extract_board(
        self, image_bytes: bytes, mime_type: str, hint: str = ""
    ) -> dict[str, Any]: ...


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from an LLM response, tolerating markdown fences/prose."""
    if not text or not text.strip():
        raise ProviderError("The provider returned an empty response.")
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        candidate = s[start : end + 1]
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError as exc:
            raise ProviderError(f"The provider returned malformed JSON: {exc}") from exc
    raise ProviderError("The provider did not return a JSON object.")
