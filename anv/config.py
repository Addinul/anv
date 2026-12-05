"""App configuration from environment (.env is loaded by the runner, not here)."""

from __future__ import annotations

import os

FEATURES = ("voice", "tts", "calendar", "digest", "waveform", "ocr")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def feature_enabled(name: str) -> bool:
    """Extras live behind feature settings (spec §15.3 rule 2); default off."""
    if name not in FEATURES:
        raise ValueError(f"unknown feature: {name!r}")
    return env(f"ANV_FEATURE_{name.upper()}", "false").lower() in ("1", "true", "yes")


def demo_daily_cap_rm() -> float:
    return float(env("ANV_DEMO_DAILY_CAP_RM", "1.0"))


def real_daily_cap_rm() -> float:
    return float(env("ANV_REAL_DAILY_CAP_RM", "2.0"))
