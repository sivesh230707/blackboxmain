from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# app.main creates a module-level app on import; keep that side effect out of %APPDATA%.
os.environ.setdefault("BLACKBOX_DATA_DIR", str(Path(tempfile.gettempdir()) / "blackbox-test-import"))

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import Settings  # noqa: E402
from app.services.container import Runtime  # noqa: E402


def make_settings(tmp_path: Path, **overrides) -> Settings:
    values = dict(
        data_dir=tmp_path / "data",
        embedding_backend="hash",
        vector_backend="sqlite",
        stt_backend="demo",
        llm_provider="demo",
        vision_provider="demo",
        allow_demo_fallback=True,
        simulation_step_seconds=0.01,
        dev_mode=True,
    )
    values.update(overrides)
    settings = Settings(**values)
    settings.ensure_dirs()
    return settings


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture()
def rt(settings: Settings) -> Runtime:
    return Runtime(settings)
