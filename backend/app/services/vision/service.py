from __future__ import annotations

import logging
from typing import Any

from ...models.ai import BoardExtractionModel
from ..providers import ProviderError

logger = logging.getLogger("blackbox.vision")


def _validate(raw: Any) -> BoardExtractionModel:
    if not isinstance(raw, dict):
        raise ProviderError("Vision provider did not return a JSON object.")
    # Some models wrap blocks in {"board": {...}} or return a bare list; normalise gently.
    if "blocks" not in raw and isinstance(raw.get("board"), dict):
        raw = raw["board"]
    blocks = raw.get("blocks")
    if blocks is None:
        raw = {"blocks": []}
    return BoardExtractionModel.model_validate(raw)


def extract_board(rt, image_bytes: bytes, mime_type: str, hint: str = "") -> BoardExtractionModel:
    """Call the configured vision provider and validate its structured extraction.

    One repair attempt is made if the first response is malformed.
    """
    resolved = rt.providers.resolve_vision()
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            raw = resolved.provider.extract_board(image_bytes, mime_type, hint)
            model = _validate(raw)
            rt.last_vision_is_demo = resolved.is_demo
            logger.info(
                "Board extracted by %s (%d blocks, demo=%s, attempt=%d)",
                resolved.provider.name,
                len(model.blocks),
                resolved.is_demo,
                attempt + 1,
            )
            return model
        except Exception as exc:
            last_error = exc
            if resolved.is_demo:
                break
            logger.warning("Vision attempt %d failed: %s", attempt + 1, exc)
    raise ProviderError(f"Board extraction failed: {last_error}")
