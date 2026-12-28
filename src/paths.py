"""Resource and data path helpers supporting both source and PyInstaller frozen builds."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Base directory containing bundled read-only assets (works with PyInstaller _MEIPASS)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def app_dir() -> Path:
    """Writable directory beside the executable (or project root when running from source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def asset_path(filename: str) -> Path:
    return resource_root() / "assets" / filename


def default_sample_path() -> Path:
    return resource_root() / "data" / "sample_data.json"


def default_db_path() -> Path:
    return app_dir() / "data" / "timetable.db"


def default_export_dir() -> Path:
    return app_dir() / "exports"
