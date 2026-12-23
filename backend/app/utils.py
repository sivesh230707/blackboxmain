from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or utcnow()).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_dt(value: str | datetime | None) -> datetime:
    if value is None:
        return utcnow()
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            dt = datetime.fromtimestamp(float(value), tz=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def new_id(prefix: str = "") -> str:
    value = uuid.uuid4().hex
    return f"{prefix}_{value}" if prefix else value


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def fmt_timestamp(ms: int | float | None) -> str:
    if ms is None:
        return "[00:00]"
    total = max(0, int(round(float(ms) / 1000.0)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"[{h}:{m:02d}:{s:02d}]"
    return f"[{m:02d}:{s:02d}]"


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    s = str(value)
    if len(s) <= 8:
        return "••••"
    return f"{s[:3]}…{s[-4:]}"


def clean_latex(value: str | None) -> str:
    """Strip common wrappers and return a single clean LaTeX expression (without $ delimiters)."""
    if not value:
        return ""
    s = value.strip()
    s = re.sub(r"^```(?:latex|tex|math)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    # Remove display/inline math delimiters only when they wrap the whole expression.
    for left, right in (("$$", "$$"), ("\\[", "\\]"), ("\\(", "\\)"), ("$", "$")):
        if s.startswith(left) and s.endswith(right) and len(s) > len(left) + len(right):
            s = s[len(left) : -len(right)].strip()
    s = s.replace("\\displaystyle", "").strip()
    # Keep output safe for HTML injection in share pages.
    s = s.replace("<", "\\lt ").replace(">", "\\gt ")
    return s.strip()


def content_hash(*parts: str) -> str:
    h = hashlib.sha1()
    for p in parts:
        h.update(normalize_ws(p).lower().encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()


def relative_time_label(dt: datetime | str, now: datetime | None = None) -> str:
    d = parse_dt(dt)
    n = now or utcnow()
    delta_days = (n.date() - d.date()).days
    if delta_days == 0:
        return "Today"
    if delta_days == 1:
        return "Yesterday"
    if 0 < delta_days < 7:
        return d.strftime("%A")
    return d.strftime("%b %d")


def duration_label(seconds: int | None) -> str:
    seconds = int(seconds or 0)
    if seconds <= 0:
        return "0 min"
    minutes = round(seconds / 60)
    if minutes < 1:
        return "<1 min"
    if minutes >= 60:
        h, m = divmod(minutes, 60)
        return f"{h}h {m:02d}m" if m else f"{h}h"
    return f"{minutes} min"


def days_ago_iso(days: int = 0) -> str:
    return iso(utcnow() - timedelta(days=days))
