"""Execute JavaScript in a sandboxed environment to resolve string arrays.

Supports two backends with automatic fallback:
  1. PyMiniRacer (embedded V8) — preferred, no external process.
  2. Node.js subprocess — fallback, requires Node installed.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile

from .detector import ObfuscationInfo
from .parser import text_of


def resolve_array(info: ObfuscationInfo, source: bytes) -> list[str]:
    """Resolve the string array by executing the array function + rotation IIFE.

    Tries PyMiniRacer first, then falls back to Node subprocess.
    """
    setup_code, eval_expr = _build_extraction_code(info, source)

    # Try PyMiniRacer first
    try:
        return _resolve_with_miniracer(setup_code, eval_expr)
    except Exception:
        pass

    # Fall back to Node subprocess
    return _resolve_with_node(setup_code, eval_expr)


def _build_extraction_code(info: ObfuscationInfo, source: bytes) -> tuple[str, str]:
    """Build JS code to resolve the string array.

    Returns (setup_code, eval_expression):
      - setup_code: definitions + rotation IIFE to execute
      - eval_expression: the expression that produces the JSON result
    """
    parts: list[str] = []

    # The array function
    if info.array_func_node:
        parts.append(text_of(info.array_func_node, source))

    # The decoder function (needed by the rotation IIFE)
    if info.decoder_func_node:
        parts.append(text_of(info.decoder_func_node, source))

    # The rotation IIFE
    if info.rotation_iife_node:
        parts.append(text_of(info.rotation_iife_node, source))

    setup_code = "\n".join(parts)
    eval_expr = f"JSON.stringify({info.array_func_name}())"

    return setup_code, eval_expr


def _resolve_with_miniracer(setup_code: str, eval_expr: str) -> list[str]:
    """Execute JS using PyMiniRacer (embedded V8)."""
    from py_mini_racer import py_mini_racer  # type: ignore

    # Suppress noisy __del__ warning from older py_mini_racer versions
    _orig_del = getattr(py_mini_racer.MiniRacer, "__del__", None)
    if _orig_del:
        def _silent_del(self):
            try:
                _orig_del(self)
            except (AttributeError, TypeError):
                pass
        py_mini_racer.MiniRacer.__del__ = _silent_del

    ctx = py_mini_racer.MiniRacer()
    ctx.eval(setup_code)
    result = ctx.eval(eval_expr)
    if isinstance(result, str):
        return json.loads(result)
    return list(result)


def _resolve_with_node(setup_code: str, eval_expr: str) -> list[str]:
    """Execute JS using Node.js subprocess with safety constraints."""
    full_code = _wrap_safe_harness(setup_code, eval_expr)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".js", delete=False, encoding="utf-8"
    ) as tmp:
        tmp.write(full_code)
        tmp_path = tmp.name

    try:
        result = subprocess.run(
            ["node", "--max-old-space-size=64", tmp_path],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Node.js extraction failed: {result.stderr.strip()}"
            )
        output = result.stdout.strip()
        return json.loads(output)
    finally:
        os.unlink(tmp_path)


def _wrap_safe_harness(setup_code: str, eval_expr: str) -> str:
    """Wrap JS code in a safety harness that disables dangerous APIs."""
    return f"""\
// Safety harness
(function() {{
    if (typeof globalThis !== 'undefined') {{
        globalThis.require = undefined;
        if (globalThis.process) {{
            const _stdout = globalThis.process.stdout;
            globalThis.process.env = {{}};
            globalThis.process.exit = function() {{}};
        }}
    }}
    globalThis.fetch = undefined;
    globalThis.XMLHttpRequest = undefined;

    // Definitions and rotation
    {setup_code}

    // Output resolved array
    const __result = {eval_expr};
    process.stdout.write(__result);
}})();
"""
