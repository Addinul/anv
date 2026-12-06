"""Where the server keeps its data (R18). No side effects on import."""

from __future__ import annotations

import logging
import os
from pathlib import Path

DEFAULT_DATA_DIR = "/home/data"


def resolve_data_dir(value: str | None, posix: bool = os.name == "posix"
                     ) -> Path:
    """On the Linux server ANV_DATA_DIR must be an absolute path.

    A mangled value (Git Bash once turned /home/data into
    'C:/Program Files/Git/home/data', a relative path on Linux that put the
    database in temporary storage) is logged loudly and replaced by the
    default: never a refusal to start during judging."""
    if not value:
        return Path(DEFAULT_DATA_DIR)
    if posix and not value.startswith("/"):
        logging.getLogger("anv").error(
            "ANV_DATA_DIR=%r is not an absolute path; using %s instead",
            value, DEFAULT_DATA_DIR)
        return Path(DEFAULT_DATA_DIR)
    return Path(value)
