from __future__ import annotations

from app.main import create_app
from tests.conftest import make_settings


def test_openapi_schema_is_clean_and_complete(tmp_path):
    app = create_app(make_settings(tmp_path))
    schema = app.openapi()
    paths = schema["paths"]
    # Core API surface is documented.
    for expected in (
        "/health", "/api/meta", "/api/auth/login", "/api/auth/register", "/api/auth/me", "/api/lectures",
        "/api/lectures/{lecture_id}", "/api/lectures/{lecture_id}/finish", "/api/lectures/{lecture_id}/summary",
        "/api/lectures/{lecture_id}/transcript", "/api/lectures/{lecture_id}/board", "/api/lectures/{lecture_id}/audio",
        "/api/lectures/{lecture_id}/share", "/api/ask", "/api/questions", "/api/search", "/api/search/filters",
        "/api/teacher/analytics", "/api/settings", "/api/settings/keys", "/api/settings/test",
        "/api/devices", "/api/simulations", "/ingest/audio", "/ingest/image", "/device/heartbeat", "/share/{token}",
        "/api/captures/{capture_id}/file",
    ):
        assert expected in paths, f"missing path {expected}"

    # FastAPI must never mistake a Request parameter for a query parameter.
    for path, methods in paths.items():
        for method, op in methods.items():
            for param in op.get("parameters", []):
                if param.get("in") == "query":
                    assert param["name"] not in ("request", "authorization", "user"), (method, path, param)
        for name in ("get", "post", "put", "patch", "delete"):
            if name in methods:
                assert methods[name].get("responses"), (name, path)

    # Reusable schemas exist for the public contract.
    schemas = schema["components"]["schemas"]
    for model in ("LectureOut", "LectureDetailOut", "AskOut", "SourceOut", "SearchResponse", "TeacherAnalyticsOut", "SettingsOut", "IngestAck"):
        assert model in schemas

    # Device ingest endpoints document multipart form bodies.
    audio_body = paths["/ingest/audio"]["post"]["requestBody"]["content"]
    assert "multipart/form-data" in audio_body
