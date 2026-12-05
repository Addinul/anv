"""R1: load .env for local runs. Azure App Service app settings win:
existing environment variables are NEVER overridden. The key is never
printed. Tests skip this loader (they set their own env).

Usage at the top of scripts/entrypoints that need local secrets:
    from anv.env import load_env
    load_env()
"""

from __future__ import annotations

import os
from pathlib import Path

_ENV_NAME = ".env"


def load_env(path: str | Path | None = None) -> dict[str, str]:
    """Parse .env (KEY=VALUE lines; # comments; quotes stripped) and set
    only variables not already in the environment.

    Returns the variables that were actually set (for tests). Never
    prints values.
    """
    env_path = Path(path) if path else \
        Path(__file__).resolve().parent.parent / _ENV_NAME
    if not env_path.exists():
        return {}
    applied: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if not key:
            continue
        if key in os.environ:
            continue          # Azure app settings / shell already win
        os.environ[key] = value
        applied[key] = value
    return applied
