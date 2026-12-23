from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from ...config import Settings
from .fixtures import demo_transcript_for_hint

logger = logging.getLogger("blackbox.stt")


class TranscriptionUnavailable(RuntimeError):
    pass


class TranscriptionService:
    """Local speech-to-text via faster-whisper, with a demo fixture fallback for samples."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._model: Any = None
        self._lock = threading.RLock()
        self._load_error: str | None = None
        self._loaded = False
        self._using_demo = False

    @property
    def backend(self) -> str:
        if self.settings.stt_backend.lower() == "demo":
            return "demo"
        if self._using_demo:
            return "demo_fallback"
        if self._loaded:
            return "faster_whisper"
        return "faster_whisper"

    @property
    def ready(self) -> bool:
        return self._loaded or self.settings.stt_backend.lower() == "demo"

    @property
    def model_name(self) -> str:
        return self.settings.whisper_model

    @property
    def load_error(self) -> str | None:
        return self._load_error

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            from faster_whisper import WhisperModel  # lazy heavy import

            model_dir = Path(self.settings.models_dir) / "whisper"
            model_dir.mkdir(parents=True, exist_ok=True)
            logger.info("Loading faster-whisper model %s", self.settings.whisper_model)
            self._model = WhisperModel(
                self.settings.whisper_model,
                device=self.settings.whisper_device,
                compute_type=self.settings.whisper_compute_type,
                download_root=str(model_dir),
            )
            self._loaded = True
            return self._model

    def transcribe(self, audio_path: Path | str, *, hint: str = "", language: str | None = "en") -> list[dict[str, Any]]:
        mode = (self.settings.stt_backend or "auto").lower()
        if mode == "demo":
            fixture = demo_transcript_for_hint(hint) if hint else None
            if fixture is None:
                raise TranscriptionUnavailable(
                    "STT is set to demo mode and there is no fixture for this audio file."
                )
            self._using_demo = True
            return fixture
        try:
            model = self._ensure_model()
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            fixture = demo_transcript_for_hint(hint) if hint else None
            if mode == "auto" and fixture is not None:
                logger.warning("faster-whisper unavailable (%s); using demo transcript for bundled sample", exc)
                self._using_demo = True
                return fixture
            raise TranscriptionUnavailable(
                f"Local Whisper model could not be loaded: {self._load_error}"
            ) from exc

        segments, _info = model.transcribe(
            str(audio_path),
            language=language,
            vad_filter=True,
            beam_size=5,
            condition_on_previous_text=True,
        )
        out: list[dict[str, Any]] = []
        for seg in segments:
            text = (seg.text or "").strip()
            if not text:
                continue
            out.append(
                {
                    "start_ms": max(0, int(round(seg.start * 1000))),
                    "end_ms": max(0, int(round(seg.end * 1000))),
                    "text": text,
                }
            )
        if not out:
            fixture = demo_transcript_for_hint(hint) if hint else None
            if mode == "auto" and fixture is not None:
                logger.warning("Whisper produced no segments for bundled sample; using demo fixture")
                self._using_demo = True
                return fixture
            raise TranscriptionUnavailable("No speech was detected in the audio file.")
        self._using_demo = False
        return out
