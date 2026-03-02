"""Generate clean, readable JavaScript from the rewritten source.

Currently a thin wrapper that does final formatting:
  - Consistent newlines
  - Optional beautification (delegates to an external tool if available)
"""

from __future__ import annotations

import subprocess
import shutil


def generate(source: bytes, beautify: bool = False) -> str:
    """Convert final bytes to a clean string, optionally beautifying."""
    text = source.decode("utf-8", errors="replace").strip() + "\n"

    if beautify:
        text = _try_beautify(text)

    return text


def _try_beautify(text: str) -> str:
    """Try to beautify JS using js-beautify (npx) if available."""
    # Check if npx is available
    if not shutil.which("npx"):
        return text

    try:
        result = subprocess.run(
            ["npx", "--yes", "js-beautify", "--type", "js", "-"],
            input=text,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip() + "\n"
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    return text
