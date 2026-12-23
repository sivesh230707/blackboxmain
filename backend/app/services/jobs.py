from __future__ import annotations

import asyncio
import json
import logging
import shutil
import traceback
from datetime import timedelta
from pathlib import Path
from typing import Any

from ..utils import iso, new_id, parse_dt, utcnow
from .ingestion import process_audio_capture, process_image_capture, register_capture
from .lecture_service import mark_lecture_finished
from .summary import generate_summary

logger = logging.getLogger("blackbox.jobs")

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "assets" / "samples"

SIMULATION_SEQUENCE: list[tuple[int, str, str]] = [
    (0, "audio", "sample_1_intro.wav"),
    (15, "image", "board_translation.png"),
    (25, "audio", "sample_2_eat.wav"),
    (50, "image", "board_eat.png"),
    (57, "audio", "sample_3_faults.wav"),
    (82, "image", "board_pagefault.png"),
]


def enqueue_job(rt, lecture_id: str | None, kind: str, payload: dict[str, Any] | None = None) -> str:
    job_id = new_id("job")
    now = iso()
    rt.db.execute(
        "INSERT INTO jobs(id, lecture_id, kind, payload_json, status, attempts, run_after, created_at, updated_at) "
        "VALUES(?,?,?,?, 'queued', 0, ?, ?, ?)",
        (job_id, lecture_id, kind, json.dumps(payload or {}), now, now, now),
    )
    if rt.worker is not None:
        rt.worker.wake()
    return job_id


class JobWorker:
    """Single-process durable worker.

    Jobs are claimed atomically from SQLite, processed one at a time (so CPU-heavy STT
    does not thrash the machine), and live progress is emitted through EventHub.
    """

    def __init__(self, rt, poll_interval: float = 0.5):
        self.rt = rt
        self.poll_interval = poll_interval
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stopping = False
        self.current_job_id: str | None = None

    def wake(self) -> None:
        loop = self._loop
        if loop is None:
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            self._wake.set()
        else:
            try:
                loop.call_soon_threadsafe(self._wake.set)
            except RuntimeError:
                pass

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stopping = False
        # Recover interrupted jobs from a previous run.
        self.rt.db.execute("UPDATE jobs SET status = 'queued', locked_at = NULL WHERE status = 'running'")
        self._task = asyncio.create_task(self._run(), name="blackbox-job-worker")
        self._wake.set()

    async def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        self._loop = None

    async def _run(self) -> None:
        while not self._stopping:
            try:
                job = self._claim()
                if job is None:
                    try:
                        await asyncio.wait_for(self._wake.wait(), timeout=self.poll_interval)
                    except asyncio.TimeoutError:
                        pass
                    self._wake.clear()
                    continue
                await self._process(job)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Worker loop error")
                await asyncio.sleep(0.5)

    def _claim(self) -> dict[str, Any] | None:
        now = iso()
        with self.rt.db.write() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE status = 'queued' AND run_after <= ? ORDER BY created_at ASC, rowid ASC LIMIT 1",
                (now,),
            ).fetchone()
            if not row:
                return None
            job = dict(row)
            conn.execute(
                "UPDATE jobs SET status = 'running', attempts = attempts + 1, locked_at = ?, updated_at = ? WHERE id = ?",
                (now, now, job["id"]),
            )
            job["attempts"] = int(job.get("attempts") or 0) + 1
            return job

    async def _process(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        kind = job["kind"]
        lecture_id = job.get("lecture_id")
        try:
            payload = json.loads(job.get("payload_json") or "{}")
        except Exception:
            payload = {}
        self.current_job_id = job_id
        logger.info("Job %s (%s) started for lecture %s", job_id, kind, lecture_id)
        try:
            if kind == "process_audio":
                await self._handle_audio(lecture_id, payload)
            elif kind == "process_image":
                await self._handle_image(lecture_id, payload)
            elif kind == "generate_summary":
                await self._handle_summary(lecture_id)
            elif kind == "simulate":
                await self._handle_simulation(lecture_id, payload)
            else:
                raise ValueError(f"Unknown job kind '{kind}'")
            now = iso()
            self.rt.db.execute(
                "UPDATE jobs SET status = 'done', error = NULL, updated_at = ? WHERE id = ?", (now, job_id)
            )
            logger.info("Job %s (%s) finished", job_id, kind)
        except asyncio.CancelledError:
            # Leave as running so the recovery on next start re-queues it.
            raise
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            logger.error("Job %s (%s) failed: %s\n%s", job_id, kind, err, traceback.format_exc(limit=4))
            self.rt.db.execute(
                "UPDATE jobs SET status = 'failed', error = ?, updated_at = ? WHERE id = ?",
                (err[:1200], iso(), job_id),
            )
            await self.rt.events.broadcast(
                {
                    "type": "job_failed",
                    "lecture_id": lecture_id,
                    "job_kind": kind,
                    "capture_id": payload.get("capture_id"),
                    "error": err[:500],
                }
            )
        finally:
            self.current_job_id = None

    async def _handle_audio(self, lecture_id: str | None, payload: dict[str, Any]) -> None:
        capture_id = payload.get("capture_id")
        if not capture_id:
            raise ValueError("Missing capture_id")
        result = await asyncio.to_thread(process_audio_capture, self.rt, capture_id)
        await self.rt.events.broadcast(
            {
                "type": "transcript",
                "lecture_id": lecture_id or result["lecture_id"],
                "capture_id": capture_id,
                "segments": result["segments"],
                "chunk_count": result.get("chunk_count", 0),
            }
        )
        await self.rt.events.broadcast(
            {"type": "capture", "lecture_id": lecture_id, "capture_id": capture_id, "kind": "audio", "status": "done"}
        )

    async def _handle_image(self, lecture_id: str | None, payload: dict[str, Any]) -> None:
        capture_id = payload.get("capture_id")
        if not capture_id:
            raise ValueError("Missing capture_id")
        result = await asyncio.to_thread(process_image_capture, self.rt, capture_id)
        await self.rt.events.broadcast(
            {
                "type": "board",
                "lecture_id": lecture_id or result["lecture_id"],
                "capture_id": capture_id,
                "items": result["items"],
                "unchanged": result.get("unchanged", False),
            }
        )
        await self.rt.events.broadcast(
            {"type": "capture", "lecture_id": lecture_id, "capture_id": capture_id, "kind": "image", "status": "done"}
        )

    async def _handle_summary(self, lecture_id: str | None) -> None:
        if not lecture_id:
            raise ValueError("Missing lecture_id")
        summary = await asyncio.to_thread(generate_summary, self.rt, lecture_id)
        await self.rt.events.broadcast({"type": "summary", "lecture_id": lecture_id, "status": "ready", "summary": summary})

    async def _handle_simulation(self, lecture_id: str | None, payload: dict[str, Any]) -> None:
        if not lecture_id:
            raise ValueError("Missing lecture_id for simulation")
        rt = self.rt
        lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
        if not lecture:
            raise ValueError("Simulation lecture not found")
        started = parse_dt(lecture["started_at"])
        device_id = lecture.get("device_id")
        step = float(payload.get("step_seconds", rt.settings.simulation_step_seconds) or 1.1)
        await rt.events.broadcast({"type": "simulation", "lecture_id": lecture_id, "stage": "started"})
        for rel_seconds, kind, filename in SIMULATION_SEQUENCE:
            source = SAMPLE_DIR / filename
            if not source.exists():
                raise FileNotFoundError(f"Sample asset missing: {filename}")
            if kind == "audio":
                subdir = rt.settings.uploads_dir / lecture_id / "audio"
            else:
                subdir = rt.settings.uploads_dir / lecture_id / "images"
            subdir.mkdir(parents=True, exist_ok=True)
            dest = subdir / f"{new_id('sim')}_{filename}"
            shutil.copyfile(source, dest)
            captured_at = iso(started + timedelta(seconds=rel_seconds))
            cap = register_capture(
                rt,
                lecture_id=lecture_id,
                device_id=device_id,
                kind=kind,
                file_path=dest,
                original_name=filename,
                captured_at=captured_at,
                client_capture_id=f"sim-{filename}-{rel_seconds}",
            )
            await rt.events.broadcast(
                {
                    "type": "capture_received",
                    "lecture_id": lecture_id,
                    "capture_id": cap["id"],
                    "kind": kind,
                    "original_name": filename,
                }
            )
            await asyncio.sleep(step)
            if kind == "audio":
                result = await asyncio.to_thread(process_audio_capture, rt, cap["id"])
                await rt.events.broadcast(
                    {
                        "type": "transcript",
                        "lecture_id": lecture_id,
                        "capture_id": cap["id"],
                        "segments": result["segments"],
                        "chunk_count": result.get("chunk_count", 0),
                    }
                )
            else:
                result = await asyncio.to_thread(process_image_capture, rt, cap["id"])
                await rt.events.broadcast(
                    {
                        "type": "board",
                        "lecture_id": lecture_id,
                        "capture_id": cap["id"],
                        "items": result["items"],
                        "unchanged": result.get("unchanged", False),
                    }
                )
            await rt.events.broadcast(
                {
                    "type": "capture",
                    "lecture_id": lecture_id,
                    "capture_id": cap["id"],
                    "kind": kind,
                    "status": "done",
                }
            )
            await asyncio.sleep(max(0.0, step / 3))
        mark_lecture_finished(rt, lecture_id)
        await rt.events.broadcast(
            {"type": "lecture", "lecture_id": lecture_id, "status": "completed", "summary_status": "generating"}
        )
        await self._handle_summary(lecture_id)
        await rt.events.broadcast({"type": "simulation", "lecture_id": lecture_id, "stage": "completed"})
        _ = utcnow
