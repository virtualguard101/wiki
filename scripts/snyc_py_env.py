#!/usr/bin/env python3

import subprocess
import sys
from pathlib import Path


def sync_py_env():
    """Sync Python environment from uv env to requirements.txt."""
    result = subprocess.run(
        ["uv", "pip", "freeze"],
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    requirements = Path(__file__).resolve().parent.parent / "requirements.txt"
    requirements.write_text(result.stdout, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(sync_py_env() or 0)
