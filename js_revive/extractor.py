"""Extract the string array and build an index-to-string mapping.

This module works in two modes:
  1. Static: parse the array from the AST directly (no rotation support).
  2. Runtime: delegate to runtime.py to execute the array + rotation IIFE
     and get the resolved array.
"""

from __future__ import annotations

from .detector import ObfuscationInfo


def build_static_mapping(info: ObfuscationInfo) -> dict[int, str]:
    """Build {hex_arg -> resolved_string} using the raw array and offset.

    This works only when there is NO rotation IIFE, because the array order
    is the original order.
    """
    mapping: dict[int, str] = {}
    for i, s in enumerate(info.raw_strings):
        # The call site passes (offset + i), so the key is offset + i
        mapping[info.offset + i] = s
    return mapping


def build_runtime_mapping(
    info: ObfuscationInfo,
    resolved_array: list[str],
) -> dict[int, str]:
    """Build mapping from a runtime-resolved array (post-rotation).

    `resolved_array` comes from runtime.py after executing the array function
    + rotation IIFE in a sandbox.
    """
    mapping: dict[int, str] = {}
    for i, s in enumerate(resolved_array):
        mapping[info.offset + i] = s
    return mapping
