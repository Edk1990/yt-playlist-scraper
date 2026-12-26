"""Ponto de entrada direto para execução via `python main.py`."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from yt_playlist_scraper.cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
