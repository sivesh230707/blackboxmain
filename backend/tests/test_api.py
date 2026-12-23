"""End-to-end API tests: real FastAPI app, real SQLite, real job worker, demo AI providers.

The whole demo seed is created through the production pipeline on first startup, so these
tests also guard the seed, the job worker and the WebSocket event hub.
"""
from __future__ import annotations

import io
import time
import wave
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.seed.run import MAIN_ID, PROCESSES_ID, TCP_ID
from tests.conftest import make_settings

SAMPLES = Path(__file__).resolve().parent.parent / "app" / "assets" / "samples"


@contextmanager
def make_client(tmp_path: Path, **overrides):
    settings = make_settings(tmp_path, **overrides)
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("api")
    with make_client(tmp) as c:
        yield c


def login(client: TestClient, email: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def student(client) -> dict:
    data = login(client, "student@blackbox.local", "student123")
    return {"token": data["token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['token']}"}}


@pytest.fixture(scope="module")
def teacher(client) -> dict:
    data = login(client, "teacher@blackbox.local", "teacher123")
    return {"token": data["token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['token']}"}}


def wait_for(fn, timeout: float = 30.0, interval: float = 0.05):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"Condition not met within {timeout}s (last={last!r})")


def tiny_wav(seconds: float = 0.25, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


# ---------------------------------------------------------------------------
# system + auth
# ---------------------------------------------------------------------------
def test_health_and_meta(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["data_dir"]
    assert body["demo_ai"] is True
    meta = client.get("/api/meta").json()
    assert "llm_requested" in meta["providers"]
    assert meta["vector_backend"] == "sqlite_fallback"
    assert meta["vector_count"] > 0


def test_requires_authentication(client):
    assert client.get("/api/lectures").status_code == 401
    assert client.patch("/api/lectures/x", json={"title": "x"}, headers={"Authorization": "Bearer nope"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "student@blackbox.local", "password": "wrong-password"})
    assert r.status_code == 401
    assert "incorrect" in r.json()["detail"].lower()


def test_login_me_and_logout(client, student):
    me = client.get("/api/auth/me", headers=student["headers"])
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "student@blackbox.local"
    assert me.json()["user"]["role"] == "student"
    # Use a throwaway session for the logout check so the module-scoped student stays signed in.
    other = login(client, "student@blackbox.local", "student123")
    other_headers = {"Authorization": f"Bearer {other['token']}"}
    assert client.post("/api/auth/logout", headers=other_headers).status_code == 200
    # The token is now revoked.
    assert client.get("/api/auth/me", headers=other_headers).status_code == 401
    # ...while the original session still works.
    assert client.get("/api/auth/me", headers=student["headers"]).status_code == 200


def test_register_duplicate_and_validation(client, student):
    r = client.post(
        "/api/auth/register",
        json={"name": "Alex Again", "email": "student@blackbox.local", "password": "secret12", "role": "student"},
    )
    assert r.status_code == 409
    r = client.post("/api/auth/register", json={"name": "X", "email": "not-an-email", "password": "123"})
    assert r.status_code == 422
    r = client.post(
        "/api/auth/register",
        json={"name": "New Student", "email": "new.student@example.com", "password": "secret12", "role": "student"},
    )
    assert r.status_code == 201
    assert r.json()["user"]["email"] == "new.student@example.com"
    token = r.json()["token"]
    listed = client.get("/api/lectures", headers={"Authorization": f"Bearer {token}"})
    assert listed.status_code == 200  # any signed-in user can read lectures
    _ = student


# ---------------------------------------------------------------------------
# seeded lectures
# ---------------------------------------------------------------------------
def test_seeded_lecture_list(client, student):
    r = client.get("/api/lectures", headers=student["headers"])
    assert r.status_code == 200
    lectures = r.json()
    ids = [l["id"] for l in lectures]
    assert ids == [MAIN_ID, PROCESSES_ID, TCP_ID]  # newest first
    main = lectures[0]
    assert main["title"] == "Lecture 14: Memory & Paging"
    assert main["course"] == "Operating Systems"
    assert main["date_label"] == "Today"
    assert main["duration_seconds"] == 52 * 60
    assert main["duration_label"] == "52 min"
    assert main["formula_count"] == 18
    assert main["summary_status"] == "ready"
    assert main["status"] == "completed"
    assert main["audio_available"] is False
    assert main["share_path"] is None
    assert main["device"]["name"].startswith("Pi Zero W")
    assert main["question_count"] >= 18  # 17 answered + 1 seeded refusal

    others = {l["id"]: l for l in lectures[1:]}
    assert others[PROCESSES_ID]["formula_count"] == 4
    assert others[TCP_ID]["course"] == "Computer Networks"
    assert others[TCP_ID]["date_label"] not in ("Today", "")

    # course filter + text filter
    assert [l["id"] for l in client.get("/api/lectures", params={"course": "Computer Networks"}, headers=student["headers"]).json()] == [TCP_ID]
    assert [l["id"] for l in client.get("/api/lectures", params={"q": "paging"}, headers=student["headers"]).json()] == [MAIN_ID]
    assert client.get("/api/lectures", params={"q": "zzzz"}, headers=student["headers"]).json() == []


def test_seeded_lecture_detail(client, student):
    r = client.get(f"/api/lectures/{MAIN_ID}", headers=student["headers"])
    assert r.status_code == 200
    d = r.json()
    assert len(d["transcript"]) == 72
    starts = [s["start_ms"] for s in d["transcript"]]
    assert starts == sorted(starts)
    assert d["transcript"][0]["timestamp"].startswith("[00:")
    kinds = [b["kind"] for b in d["board_items"]]
    assert len(d["board_items"]) == 23
    assert kinds.count("formula") == 18
    assert kinds.count("diagram") == 2
    assert kinds.count("text") == 3
    formulas = [b for b in d["board_items"] if b["kind"] == "formula"]
    eat = [f for f in formulas if "Effective Access Time" in f["title"]]
    assert len(eat) == 1 and "t_{\\mathrm{fault}}" in eat[0]["latex"]
    assert all(f["latex"] for f in formulas)
    diagrams = [b for b in d["board_items"] if b["kind"] == "diagram"]
    assert all(b["image_url"] for b in diagrams)
    summary = d["summary"]
    assert summary["overview"]
    assert len(summary["takeaways"]) >= 4
    assert len(summary["key_terms"]) >= 8
    assert len(summary["formula_sheet"]) == 18
    sheet_eat = [f for f in summary["formula_sheet"] if f["name"].startswith("Effective Access Time")]
    assert sheet_eat and "\\mathrm{EAT}" in sheet_eat[0]["latex"]
    assert d["captures_count"] == 4  # 1 audio provenance row + 3 board captures
    assert d["pending_captures"] == 0

    assert client.get("/api/lectures/lec_missing", headers=student["headers"]).status_code == 404
    assert client.get("/api/lectures/lec_missing/transcript", headers=student["headers"]).status_code == 404


def test_seeded_board_image_requires_auth_and_token_works(client, student):
    detail = client.get(f"/api/lectures/{MAIN_ID}", headers=student["headers"]).json()
    diagram = next(b for b in detail["board_items"] if b["image_url"])
    url = diagram["image_url"]
    assert client.get(url).status_code == 401
    r = client.get(url, params={"token": student["token"]})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/")
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    # fixture lecture has no playable audio
    assert client.get(f"/api/lectures/{MAIN_ID}/audio", params={"token": student["token"]}).status_code == 404
    # capture file endpoint used for latest-board thumbnails
    cap_diagram = next(b for b in detail["board_items"] if b["image_url"] and b.get("capture_id"))
    cap_file = client.get(f"/api/captures/{cap_diagram['capture_id']}/file", params={"token": student["token"]})
    assert cap_file.status_code == 200 and cap_file.content[:4] == b"\x89PNG"


def test_lecture_crud_permissions(client, teacher, student):
    # students cannot create lectures
    r = client.post("/api/lectures", json={"title": "Nope", "course": "OS"}, headers=student["headers"])
    assert r.status_code == 403
    r = client.post("/api/lectures", json={"title": "Extra Lecture", "course": "Operating Systems"}, headers=teacher["headers"])
    assert r.status_code == 201
    lid = r.json()["id"]
    assert r.json()["status"] == "live"
    r = client.patch(f"/api/lectures/{lid}", json={"title": "Renamed Lecture"}, headers=teacher["headers"])
    assert r.status_code == 200 and r.json()["title"] == "Renamed Lecture"
    assert client.patch(f"/api/lectures/{lid}", json={"title": "x"}, headers=student["headers"]).status_code == 403
    assert client.delete(f"/api/lectures/{lid}", headers=student["headers"]).status_code == 403
    r = client.delete(f"/api/lectures/{lid}", headers=teacher["headers"])
    assert r.status_code == 200
    assert client.get(f"/api/lectures/{lid}", headers=student["headers"]).status_code == 404
    # unknown device on create
    r = client.post("/api/lectures", json={"title": "X", "course": "OS", "device_id": "dev_nope"}, headers=teacher["headers"])
    assert r.status_code == 404


def test_seed_is_idempotent(client, student):
    # The startup seed ran once for the module-scoped client; lecturers count stays stable.
    ids = [l["id"] for l in client.get("/api/lectures", headers=student["headers"]).json()]
    assert ids.count(MAIN_ID) == 1


# ---------------------------------------------------------------------------
# Ask / RAG
# ---------------------------------------------------------------------------
def test_ask_formula_question_returns_grounded_answer_with_timestamps(client, student):
    r = client.post(
        "/api/ask",
        json={"question": "What is the effective access time formula?", "scope": "lecture", "lecture_id": MAIN_ID},
        headers=student["headers"],
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answered"] is True
    assert "EAT" in body["answer"] or "effective access time" in body["answer"].lower()
    assert body["sources"], "answer must carry at least one timestamped source"
    src = body["sources"][0]
    assert src["lecture_id"] == MAIN_ID
    assert src["timestamp"].startswith("[") and src["timestamp"].endswith("]")
    assert src["seconds"] == src["timestamp_ms"] / 1000
    assert src["kind"] in ("transcript", "formula", "board")
    assert src["chunk_id"]
    assert "[[S" not in body["answer"]
    assert body["topic"] and body["id"]


def test_ask_refuses_off_topic_with_exact_text(client, student):
    for question in ("What is the capital of France?", "How do I bake sourdough bread?"):
        r = client.post(
            "/api/ask",
            json={"question": question, "scope": "lecture", "lecture_id": MAIN_ID},
            headers=student["headers"],
        )
        assert r.status_code == 200
        body = r.json()
        assert body["answered"] is False, f"should refuse: {question}"
        assert body["answer"] == "This wasn't covered in the lecture"
        assert body["sources"] == []
        assert body["topic"] == "Outside lecture scope"


def test_ask_all_scope_and_validation(client, student):
    r = client.post(
        "/api/ask",
        json={"question": "How does slow start grow the congestion window?", "scope": "all"},
        headers=student["headers"],
    )
    assert r.status_code == 200
    body = r.json()
    assert body["answered"] is True
    assert any(s["lecture_id"] == TCP_ID for s in body["sources"])
    assert body["lecture_id"] is None and body["scope"] == "all"

    # lecture scope without a lecture id is a client error, not a refusal
    r = client.post("/api/ask", json={"question": "What is a TLB?", "scope": "lecture"}, headers=student["headers"])
    assert r.status_code == 400
    r = client.post(
        "/api/ask", json={"question": "What is a TLB?", "scope": "lecture", "lecture_id": "lec_nope"}, headers=student["headers"]
    )
    assert r.status_code == 400
    # too-short question fails validation
    r = client.post("/api/ask", json={"question": " ", "scope": "lecture", "lecture_id": MAIN_ID}, headers=student["headers"])
    assert r.status_code == 422
    # auth required
    assert client.post("/api/ask", json={"question": "What is a TLB?"}).status_code == 401


def test_questions_endpoint_and_persistence(client, student):
    before = client.get("/api/questions", params={"lecture_id": MAIN_ID, "limit": 100}, headers=student["headers"]).json()
    questions = [q["question"] for q in before]
    assert "What is the capital of France?" in questions
    refused = next(q for q in before if q["question"] == "What is the capital of France?")
    assert refused["answered"] is False and refused["answer"] == "This wasn't covered in the lecture"
    seeded = next(
        q
        for q in before
        if q["question"].lower().startswith("what is the effective access time") and q["id"].startswith("q_seed_")
    )
    assert seeded["answered"] is True and seeded["sources"]
    assert seeded["sources"][0]["ref"] == "S1"
    assert seeded["sources"][0]["timestamp"].startswith("[")


# ---------------------------------------------------------------------------
# Archive search
# ---------------------------------------------------------------------------
def test_search_archive_keyword_and_filters(client, student):
    r = client.get("/api/search", params={"q": "Belady anomaly FIFO"}, headers=student["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == len(body["results"]) > 0
    assert any("Belady" in x["text"] or "Belady" in x["snippet"] for x in body["results"])
    for x in body["results"]:
        for key in ("chunk_id", "lecture_id", "lecture_title", "course", "kind", "timestamp_ms", "timestamp", "seconds", "text", "snippet", "score", "match"):
            assert key in x

    r = client.get("/api/search", params={"q": "page fault service time", "course": "Operating Systems", "type": "formula"}, headers=student["headers"])
    body = r.json()
    assert body["total"] > 0
    assert all(x["kind"] == "formula" and x["course"] == "Operating Systems" for x in body["results"])
    assert any("Page Fault Service Time" in x["text"] for x in body["results"])

    r = client.get("/api/search", params={"q": "slow start congestion window", "course": "Computer Networks"}, headers=student["headers"])
    body = r.json()
    assert body["total"] > 0 and all(x["lecture_id"] == TCP_ID for x in body["results"])

    # board/diagram type
    body = client.get("/api/search", params={"q": "page table translation offset", "type": "board"}, headers=student["headers"]).json()
    assert body["total"] > 0 and all(x["kind"] == "board" for x in body["results"])


def test_search_validation_and_empty_queries(client, student):
    assert client.get("/api/search", params={"q": ""}, headers=student["headers"]).json()["total"] == 0
    assert client.get("/api/search", params={"q": "   "}, headers=student["headers"]).json()["results"] == []
    r = client.get("/api/search", params={"q": "memory", "type": "video"}, headers=student["headers"])
    assert r.status_code == 422
    r = client.get("/api/search", params={"q": "zzzqqqxyw"}, headers=student["headers"])
    assert r.status_code == 200 and r.json()["total"] == 0
    assert client.get("/api/search", params={"q": "memory"}).status_code == 401


def test_search_date_filter(client, student):
    from datetime import timedelta

    from app.utils import utcnow

    future_from = (utcnow() + timedelta(days=1)).strftime("%Y-%m-%d")
    assert client.get("/api/search", params={"q": "page", "date_from": future_from}, headers=student["headers"]).json()["total"] == 0
    today = utcnow().strftime("%Y-%m-%d")
    body = client.get("/api/search", params={"q": "page fault", "date_from": today, "date_to": today}, headers=student["headers"]).json()
    assert body["total"] > 0 and all(x["lecture_id"] == MAIN_ID for x in body["results"])


def test_search_filters_endpoint(client, student):
    body = client.get("/api/search/filters", headers=student["headers"]).json()
    assert body["courses"] == ["Computer Networks", "Operating Systems"]
    assert [l["id"] for l in body["lectures"]][:3] == [MAIN_ID, PROCESSES_ID, TCP_ID]
    assert all({"id", "title", "course", "started_at"} <= set(l) for l in body["lectures"])


# ---------------------------------------------------------------------------
# Teacher analytics + sharing
# ---------------------------------------------------------------------------
def test_teacher_analytics_requires_teacher(client, teacher, student):
    assert client.get("/api/teacher/analytics", headers=student["headers"]).status_code == 403
    assert client.get("/api/teacher/analytics").status_code == 401
    r = client.get("/api/teacher/analytics", headers=teacher["headers"])
    assert r.status_code == 200
    body = r.json()
    topics = [t["topic"] for t in body["top_topics"]]
    assert topics and "Outside lecture scope" not in topics
    counts = [t["count"] for t in body["top_topics"]]
    assert counts == sorted(counts, reverse=True)
    by_id = {l["lecture_id"]: l for l in body["lectures"]}
    # 17 seeded answers + live questions asked earlier in this module; refusals are not "answered".
    assert by_id[MAIN_ID]["question_count"] >= 18
    assert by_id[MAIN_ID]["answered_count"] >= 17
    assert by_id[MAIN_ID]["answered_count"] < by_id[MAIN_ID]["question_count"]
    # "All lectures" questions are not attached to a single lecture row but still count in the totals.
    unscoped = int(client.app.state.rt.db.scalar("SELECT COUNT(*) FROM questions WHERE lecture_id IS NULL") or 0)
    assert unscoped >= 1
    assert body["total_questions"] == sum(l["question_count"] for l in body["lectures"]) + unscoped
    assert body["answered_questions"] <= body["total_questions"]


def test_share_flow(client, teacher, student):
    assert client.post(f"/api/lectures/{MAIN_ID}/share", headers=student["headers"]).status_code == 403
    assert client.get(f"/api/lectures/{MAIN_ID}/share-link", headers=teacher["headers"]).status_code == 404
    r = client.post(f"/api/lectures/{MAIN_ID}/share", headers=teacher["headers"])
    assert r.status_code == 200
    share = r.json()
    token = share["token"]
    assert share["path"] == f"/share/{token}"
    assert share["url"].endswith(f"/share/{token}")
    # idempotent: same token returned again
    assert client.post(f"/api/lectures/{MAIN_ID}/share", headers=teacher["headers"]).json()["token"] == token
    assert client.get(f"/api/lectures/{MAIN_ID}/share-link", headers=teacher["headers"]).json()["token"] == token

    page = client.get(f"/share/{token}")
    assert page.status_code == 200
    html = page.text
    assert "Lecture 14: Memory &amp; Paging" in html  # title is HTML-escaped
    assert "Operating Systems" in html
    assert "Effective Access Time" in html
    assert "\\mathrm{EAT}" in html
    assert "Shared lecture notes" in html
    assert "formula" in html.lower()
    assert "noindex" in html

    # share token is reflected in the lectures list for the teacher dashboard
    lecture = client.get(f"/api/lectures/{MAIN_ID}", headers=teacher["headers"]).json()
    assert lecture["share_token"] == token

    # revoke
    assert client.delete(f"/api/lectures/{MAIN_ID}/share", headers=teacher["headers"]).status_code == 200
    assert client.get(f"/share/{token}").status_code == 404
    assert "no longer available" in client.get(f"/share/{token}").text
    assert client.get(f"/api/lectures/{MAIN_ID}", headers=teacher["headers"]).json()["share_token"] is None
    # sharing a missing lecture
    assert client.post("/api/lectures/lec_nope/share", headers=teacher["headers"]).status_code == 404


# ---------------------------------------------------------------------------
# Devices + device ingestion
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def live_device(client, teacher):
    r = client.post("/api/devices", json={"name": "Pi Zero W · Test Rig"}, headers=teacher["headers"])
    assert r.status_code == 201, r.text
    return r.json()


def test_device_management(client, teacher, student, live_device):
    assert live_device["api_key"].startswith("bbx_")
    assert live_device["api_key"].startswith(live_device["key_prefix"].rstrip("…"))
    listed = client.get("/api/devices", headers=teacher["headers"]).json()
    assert any(d["id"] == live_device["id"] for d in listed)
    assert all("api_key" not in d for d in listed)
    assert client.get("/api/devices", headers=student["headers"]).status_code == 403
    assert client.post("/api/devices", json={"name": "x"}, headers=student["headers"]).status_code == 403
    r = client.post("/api/devices", json={"name": "Orphan", "lecture_id": "lec_nope"}, headers=teacher["headers"])
    assert r.status_code == 404


def test_rotated_and_revoked_device_keys_are_rejected(client, teacher, live_device):
    # rotate: old key stops working, new key works
    r = client.post(f"/api/devices/{live_device['id']}/rotate", headers=teacher["headers"])
    assert r.status_code == 200
    new_key = r.json()["api_key"]
    assert new_key != live_device["api_key"]
    assert client.post("/device/heartbeat", headers={"X-Device-Key": live_device["api_key"]}).status_code == 401
    assert client.post("/device/heartbeat", headers={"X-Device-Key": new_key}).status_code == 200
    live_device["api_key"] = new_key

    # a second throwaway device can be revoked
    tmp = client.post("/api/devices", json={"name": "Revoke Me"}, headers=teacher["headers"]).json()
    assert client.post("/device/heartbeat", headers={"X-Device-Key": tmp["api_key"]}).status_code == 200
    assert client.delete(f"/api/devices/{tmp['id']}", headers=teacher["headers"]).status_code == 200
    assert client.post("/device/heartbeat", headers={"X-Device-Key": tmp["api_key"]}).status_code == 401
    assert client.post(f"/api/devices/{tmp['id']}/rotate", headers=teacher["headers"]).status_code == 404


def test_ingest_requires_valid_device_and_payload(client, teacher, live_device):
    lec = client.post("/api/lectures", json={"title": "Ingest Validation", "course": "OS"}, headers=teacher["headers"]).json()
    lid = lec["id"]
    wav = tiny_wav()
    form = {"lecture_id": lid, "captured_at": "2026-01-01T10:00:00Z"}
    # missing / wrong key
    r = client.post("/ingest/audio", data=form, files={"file": ("chunk.wav", wav, "audio/wav")})
    assert r.status_code == 401
    bad = {"X-Device-Key": "wrong"}
    r = client.post("/ingest/audio", data=form, files={"file": ("chunk.wav", wav, "audio/wav")}, headers=bad)
    assert r.status_code == 401
    # wrong extension
    r = client.post("/ingest/audio", data=form, files={"file": ("chunk.txt", b"hello", "text/plain")}, headers={"X-Device-Key": live_device["api_key"]})
    assert r.status_code == 415
    # empty audio
    r = client.post("/ingest/audio", data=form, files={"file": ("chunk.wav", b"", "audio/wav")}, headers={"X-Device-Key": live_device["api_key"]})
    assert r.status_code == 400
    # invalid image bytes
    r = client.post("/ingest/image", data=form, files={"file": ("board.png", b"not an image", "image/png")}, headers={"X-Device-Key": live_device["api_key"]})
    assert r.status_code == 415
    # bad timestamp
    r = client.post("/ingest/audio", data={**form, "captured_at": "yesterday"}, files={"file": ("chunk.wav", wav, "audio/wav")}, headers={"X-Device-Key": live_device["api_key"]})
    assert r.status_code == 422
    # unknown lecture
    r = client.post("/ingest/audio", data={**form, "lecture_id": "lec_nope"}, files={"file": ("chunk.wav", wav, "audio/wav")}, headers={"X-Device-Key": live_device["api_key"]})
    assert r.status_code == 404


def test_pi_ingest_audio_and_image_through_worker(client, teacher, student, live_device):
    key = {"X-Device-Key": live_device["api_key"]}
    lec = client.post("/api/lectures", json={"title": "Pi Upload Lecture", "course": "Operating Systems"}, headers=teacher["headers"]).json()
    lid = lec["id"]
    assert lec["device"] is None

    # --- audio: the bundled first narration is transcribed by the STT fixture path
    wav = (SAMPLES / "sample_1_intro.wav").read_bytes()
    form = {"lecture_id": lid, "captured_at": "2026-01-01T10:00:05Z", "client_capture_id": "pi-audio-0001"}
    r = client.post("/ingest/audio", data=form, files={"file": ("sample_1_intro.wav", wav, "audio/wav")}, headers=key)
    assert r.status_code == 202, r.text
    ack = r.json()
    assert ack["deduplicated"] is False and ack["status"] == "queued" and ack["kind"] == "audio"
    # retry with the same client_capture_id is idempotent and creates no second capture
    r2 = client.post("/ingest/audio", data=form, files={"file": ("sample_1_intro.wav", wav, "audio/wav")}, headers=key)
    assert r2.status_code == 202 and r2.json()["deduplicated"] is True and r2.json()["capture_id"] == ack["capture_id"]

    def audio_done():
        d = client.get(f"/api/lectures/{lid}", headers=student["headers"]).json()
        return d if d["transcript"] and d["pending_captures"] == 0 else None

    detail = wait_for(audio_done)
    assert len(detail["transcript"]) == 4
    assert detail["transcript"][0]["text"].startswith("Last time we looked at how a process")
    # offset_ms from captured_at - started_at is huge here, so timestamps start at the real offset
    assert detail["audio_available"] is True and detail["duration_seconds"] > 0

    # --- image: bundle eat board extracted by the demo vision provider
    png = (SAMPLES / "board_eat.png").read_bytes()
    form = {"lecture_id": lid, "captured_at": "2026-01-01T10:00:20Z", "client_capture_id": "pi-image-0001"}
    r = client.post("/ingest/image", data=form, files={"file": ("board_eat.png", png, "image/png")}, headers=key)
    assert r.status_code == 202, r.text
    img_ack = r.json()
    assert img_ack["kind"] == "image" and img_ack["deduplicated"] is False

    def image_done():
        d = client.get(f"/api/lectures/{lid}", headers=student["headers"]).json()
        return d if d["pending_captures"] == 0 and any(b["kind"] == "formula" for b in d["board_items"]) else None

    detail = wait_for(image_done)
    formulas = [b for b in detail["board_items"] if b["kind"] == "formula"]
    assert any("EAT" in (f["title"] + (f["latex"] or "")) for f in formulas)
    assert all(f["image_url"] for f in formulas)
    assert detail["formula_count"] == len(formulas)
    assert len(detail["transcript"]) == 4  # audio untouched

    # dedupe for images
    r = client.post("/ingest/image", data=form, files={"file": ("board_eat.png", png, "image/png")}, headers=key)
    assert r.status_code == 202 and r.json()["deduplicated"] is True

    # --- uploaded audio is now searchable and askable
    res = client.get("/api/search", params={"q": "translation lookaside buffer caches recent page table entries"}, headers=student["headers"]).json()
    assert any(x["lecture_id"] == lid for x in res["results"])
    ask = client.post("/api/ask", json={"question": "What does the TLB cache?", "scope": "lecture", "lecture_id": lid}, headers=student["headers"]).json()
    assert ask["answered"] is True and ask["sources"] and ask["sources"][0]["lecture_id"] == lid

    # --- finish lecture: no more captures accepted
    fin = client.post(f"/api/lectures/{lid}/finish", headers=teacher["headers"])
    assert fin.status_code == 200
    assert fin.json()["status"] == "completed"
    r = client.post(
        "/ingest/audio",
        data={**form, "client_capture_id": "pi-audio-after-finish"},
        files={"file": ("sample_1_intro.wav", wav, "audio/wav")},
        headers=key,
    )
    assert r.status_code == 409

    # summary job was queued by finish and produces a summary
    def summary_ready():
        d = client.get(f"/api/lectures/{lid}", headers=student["headers"]).json()
        return d if d["summary"] and d["summary_status"] == "ready" else None

    d = wait_for(summary_ready, timeout=30)
    assert d["summary_status"] == "ready"
    assert d["summary"]["overview"]
    assert len(d["summary"]["formula_sheet"]) >= 1

    # audio timeline is playable WAV for this lecture
    audio = client.get(f"/api/lectures/{lid}/audio", params={"token": student["token"]})
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(audio.content), "rb") as w:
        assert w.getnframes() > 0


def test_uploaded_non_sample_audio_fails_clearly_in_demo_stt(client, teacher, live_device):
    """Real uploads must never be given a fabricated transcript."""
    lec = client.post("/api/lectures", json={"title": "Real Upload", "course": "OS"}, headers=teacher["headers"]).json()
    lid = lec["id"]
    r = client.post(
        "/ingest/audio",
        data={"lecture_id": lid, "captured_at": "2026-01-01T10:00:00Z", "client_capture_id": "real-1"},
        files={"file": ("my_voice.wav", tiny_wav(0.4), "audio/wav")},
        headers={"X-Device-Key": live_device["api_key"]},
    )
    assert r.status_code == 202

    def failed():
        row = client.app.state.rt.db.query_one("SELECT status, error FROM captures WHERE id = ?", (r.json()["capture_id"],))
        return row if row and row["status"] == "failed" else None

    cap = wait_for(failed)
    err = (cap["error"] or "").lower()
    assert any(k in err for k in ("demo", "fixture", "whisper", "model")), cap["error"]
    detail = client.get(f"/api/lectures/{lid}", headers=teacher["headers"]).json()
    assert detail["transcript"] == []


def test_settings_and_provider_keys(client, teacher, student):
    assert client.get("/api/settings", headers=student["headers"]).status_code == 403
    r = client.get("/api/settings", headers=teacher["headers"])
    assert r.status_code == 200
    s = r.json()
    assert s["llm_provider"] == "demo" and s["vision_provider"] == "demo"
    assert s["keys"]["gemini"] == {"configured": False, "source": "none", "masked": None}
    assert s["models"]["embedding_backend"] == "hash"
    assert s["models"]["stt_backend"] == "demo"
    assert s["data_dir"] and s["port"] == 8765

    # update non-secret settings (persisted)
    r = client.put("/api/settings", json={"llm_provider": "demo", "gemini_model": " gemini-2.5-pro "}, headers=teacher["headers"])
    assert r.status_code == 200 and r.json()["gemini_model"] == "gemini-2.5-pro"
    r = client.put("/api/settings", json={"llm_provider": "not-a-provider"}, headers=teacher["headers"])
    assert r.status_code == 422

    # keys: validation, masking, removal
    assert client.put("/api/settings/keys", json={"provider": "openai", "api_key": "short"}, headers=teacher["headers"]).status_code == 422
    r = client.put("/api/settings/keys", json={"provider": "openai", "api_key": "sk-test-1234567890abcdef"}, headers=teacher["headers"])
    assert r.status_code == 200
    key = r.json()["keys"]["openai"]
    assert key["configured"] is True and key["source"] == "settings"
    assert key["masked"] and "1234567890abcdef" not in key["masked"] and key["masked"].startswith("sk-")
    assert "sk-test-1234567890abcdef" not in r.text
    r = client.delete("/api/settings/keys/openai", headers=teacher["headers"])
    assert r.status_code == 200 and r.json()["keys"]["openai"]["configured"] is False
    assert client.delete("/api/settings/keys/nope", headers=teacher["headers"]).status_code == 404

    # switching to a keyless external provider falls back to demo while fallback is on
    r = client.put("/api/settings", json={"llm_provider": "openai", "allow_demo_fallback": True}, headers=teacher["headers"])
    assert r.status_code == 200
    health = client.get("/health").json()
    assert health["providers"]["llm_requested"] == "openai"
    assert health["providers"]["llm_active"] == "demo"
    ask = client.post("/api/ask", json={"question": "Explain the TLB", "scope": "lecture", "lecture_id": MAIN_ID}, headers=student["headers"]).json()
    assert ask["answered"] is True

    # with fallback off, a keyless provider is a clear 502 error, not a silent demo answer
    client.put("/api/settings", json={"llm_provider": "openai", "allow_demo_fallback": False}, headers=teacher["headers"])
    r = client.post("/api/ask", json={"question": "Explain the TLB", "scope": "lecture", "lecture_id": MAIN_ID}, headers=student["headers"])
    assert r.status_code == 502 and "API key" in r.json()["detail"]

    # restore defaults for other tests in the module
    client.put("/api/settings", json={"llm_provider": "demo", "vision_provider": "demo", "allow_demo_fallback": True}, headers=teacher["headers"])
    t = client.post("/api/settings/test", json={"provider": "demo"}, headers=teacher["headers"])
    assert t.status_code == 200 and t.json()["ok"] is True
    t = client.post("/api/settings/test", json={"provider": "gemini"}, headers=teacher["headers"])
    assert t.status_code == 200 and t.json()["ok"] is False


# ---------------------------------------------------------------------------
# Simulation through the real pipeline
# ---------------------------------------------------------------------------
def test_simulation_runs_through_real_pipeline(client, teacher, student):
    assert client.post("/api/simulations", headers=student["headers"]).status_code == 403
    r = client.post("/api/simulations", headers=teacher["headers"])
    assert r.status_code == 202
    lid = r.json()["lecture_id"]
    assert r.json()["status"] == "queued"

    def finished():
        d = client.get(f"/api/lectures/{lid}", headers=student["headers"]).json()
        if d["status"] == "completed" and d["summary_status"] == "ready" and d["summary"] and d["pending_captures"] == 0:
            return d
        return None

    detail = wait_for(finished, timeout=60)

    assert len(detail["transcript"]) == 12  # 3 narrations x 4 segments
    kinds = [b["kind"] for b in detail["board_items"]]
    assert kinds.count("formula") >= 3 and kinds.count("diagram") >= 1
    assert detail["formula_count"] == kinds.count("formula")
    assert detail["audio_available"] is True
    assert detail["duration_seconds"] >= 60
    assert detail["summary"]["overview"]
    assert len(detail["summary"]["formula_sheet"]) == detail["formula_count"]
    assert detail["captures_count"] == 6

    # Ask a question about the simulated lecture: grounded in its own transcript / board.
    ask = client.post("/api/ask", json={"question": "What is the effective access time?", "scope": "lecture", "lecture_id": lid}, headers=student["headers"]).json()
    assert ask["answered"] is True
    assert all(s["lecture_id"] == lid for s in ask["sources"])
    # audio timeline is playable and contains the placed chunks
    audio = client.get(f"/api/lectures/{lid}/audio", params={"token": student["token"]})
    assert audio.status_code == 200
    with wave.open(io.BytesIO(audio.content), "rb") as w:
        seconds = w.getnframes() / w.getframerate()
    assert seconds > 30

    # Regenerating the summary returns it to pending and finishes ready again.
    regen = client.post(f"/api/lectures/{lid}/summary", headers=teacher["headers"])
    assert regen.status_code == 200

    def regenerated():
        d = client.get(f"/api/lectures/{lid}", headers=student["headers"]).json()
        return d if d["summary_status"] == "ready" and d["summary"] and d["summary"]["generated_at"] >= detail["summary"]["generated_at"] else None

    wait_for(regenerated, timeout=30)
    # the simulated lecture appears in the teacher analytics
    analytics = client.get("/api/teacher/analytics", headers=teacher["headers"]).json()
    entry = next(l for l in analytics["lectures"] if l["lecture_id"] == lid)
    assert entry["question_count"] == 1 and entry["answered_count"] == 1


def test_ws_requires_auth_and_filters_by_lecture(client, student):
    from starlette.websockets import WebSocketDisconnect

    # Without a session token the socket is closed with code 4401.
    with client.websocket_connect("/ws") as ws:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            ws.receive_json()
        assert excinfo.value.code == 4401

    rt = client.app.state.rt
    with client.websocket_connect(f"/ws?token={student['token']}&lecture_id={MAIN_ID}") as ws:
        assert ws.receive_json()["type"] == "hello"
        client.portal.call(rt.events.broadcast, {"type": "test_event", "lecture_id": MAIN_ID, "value": 42})
        msg = ws.receive_json()
        assert msg["type"] == "test_event" and msg["value"] == 42
        # Events for other lectures are filtered out for a lecture-scoped socket.
        client.portal.call(rt.events.broadcast, {"type": "other_event", "lecture_id": TCP_ID})
        client.portal.call(rt.events.broadcast, {"type": "second_event", "lecture_id": MAIN_ID})
        assert ws.receive_json()["type"] == "second_event"
        ws.send_text("ping")
        assert ws.receive_json()["type"] == "pong"
