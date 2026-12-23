#!/usr/bin/env python3
"""
Blackbox Pi Zero W capture client (sketch).

Streams a whiteboard photo every 20 s and a 60 s audio chunk every 60 s to the
Blackbox FastAPI backend. Nothing is hardcoded: the per-device API key is obtained
from the teacher's Settings screen (created once, shown once) and stored locally.

Requirements on the Pi:
    sudo apt-get install python3-picamera alsa-utils
    pip install requests

Usage:
    python pi_client.py --config config.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Optional

import requests


class CaptureClient:
    def __init__(self, config: dict):
        self.base_url = config["base_url"].rstrip("/")
        self.device_key = config["device_key"]          # from Settings → Capture devices
        self.lecture_id = config["lecture_id"]
        self.photo_interval = float(config.get("photo_interval", 20))
        self.audio_chunk_seconds = int(config.get("audio_chunk_seconds", 60))
        self.retry_dir = Path(config.get("retry_dir", "~/.blackbox/pi_retries")).expanduser()
        self.retry_dir.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.session.headers.update({"X-Device-Key": self.device_key})

    # ------------------------------------------------------------------ photo
    def capture_photo(self) -> Optional[bytes]:
        try:
            out = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
            out.close()
            subprocess.run(
                ["raspistill", "-o", out.name, "-t", "1000", "-n"],
                check=True, capture_output=True,
            )
            data = Path(out.name).read_bytes()
            Path(out.name).unlink(missing_ok=True)
            return data
        except Exception as exc:
            print(f"[photo] capture failed: {exc}")
            return None

    # ------------------------------------------------------------------ audio
    def record_chunk(self) -> Optional[bytes]:
        try:
            out = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
            out.close()
            subprocess.run(
                ["arecord", "-d", str(self.audio_chunk_seconds), "-f", "S16_LE",
                 "-r", "16000", "-c", "1", out.name],
                check=True, capture_output=True,
            )
            data = Path(out.name).read_bytes()
            Path(out.name).unlink(missing_ok=True)
            return data
        except Exception as exc:
            print(f"[audio] record failed: {exc}")
            return None

    # ------------------------------------------------------------------ upload
    def _retry_path(self, client_capture_id: str) -> Path:
        return self.retry_dir / f"{client_capture_id}.json"

    def _queue_retry(self, kind: str, files: dict, data: dict, client_capture_id: str):
        payload = {"kind": kind, "files": {k: (v.name, "base64placeholder") for k, v in files.items()},
                   "data": data, "client_capture_id": client_capture_id}
        # store file bytes separately is omitted for brevity; on a real Pi persist
        # the raw bytes to disk next to this json and re-read on retry.
        self._retry_path(client_capture_id).write_text(json.dumps(payload))

    def _flush_retries(self):
        for p in sorted(self.retry_dir.glob("*.json")):
            try:
                # real implementation re-reads the queued bytes and re-posts
                p.unlink()
            except Exception:
                pass

    def upload(self, kind: str, file_bytes: bytes, filename: str,
               captured_at: str, client_capture_id: str) -> dict:
        endpoint = f"/ingest/{kind}"
        files = {"file": (filename, file_bytes)}
        data = {
            "lecture_id": self.lecture_id,
            "captured_at": captured_at,
            "client_capture_id": client_capture_id,
        }
        try:
            resp = self.session.post(
                self.base_url + endpoint, data=data, files=files, timeout=30,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            print(f"[{kind}] upload failed ({exc}); queued for retry")
            self._queue_retry(kind, files, data, client_capture_id)
            return {"status": "queued"}

    # ------------------------------------------------------------------ loop
    def run(self):
        print(f"[pi] streaming into lecture {self.lecture_id} → {self.base_url}")
        last_photo = 0.0
        last_audio = 0.0
        self._flush_retries()
        while True:
            now = time.time()
            if now - last_photo >= self.photo_interval:
                data = self.capture_photo()
                if data:
                    self.upload("image", data, "board.jpg",
                                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                f"cap-{uuid.uuid4().hex[:12]}")
                    last_photo = now
            if now - last_audio >= self.audio_chunk_seconds:
                data = self.record_chunk()
                if data:
                    self.upload("audio", data, "chunk.wav",
                                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                f"cap-{uuid.uuid4().hex[:12]}")
                    last_audio = now
            time.sleep(1)


def main():
    ap = argparse.ArgumentParser(description="Blackbox Pi Zero W capture client")
    ap.add_argument("--config", required=True, help="JSON config file")
    args = ap.parse_args()
    config = json.loads(Path(args.config).read_text())
    client = CaptureClient(config)
    client.run()


if __name__ == "__main__":
    main()
