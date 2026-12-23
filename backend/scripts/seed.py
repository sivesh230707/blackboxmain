"""Seed the Blackbox demo database.

Usage (from the repo root):
    .venv\\Scripts\\python.exe backend\\scripts\\seed.py            # seed data dir from BLACKBOX_DATA_DIR / %APPDATA%/Blackbox
    .venv\\Scripts\\python.exe backend\\scripts\\seed.py --data-dir .\\dev-data --force
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.seed.run import seed_demo  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed Blackbox demo data")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--force", action="store_true", help="Re-create seeded lectures")
    args = parser.parse_args()

    settings = Settings()
    if args.data_dir:
        settings.data_dir = Path(args.data_dir).resolve()
    settings.ensure_dirs()
    result = seed_demo(settings, force=args.force)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
