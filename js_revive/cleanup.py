"""Remove obfuscation artifacts from the rewritten source.

After rewriting, the source still contains:
  - The string-array function declaration
  - The decoder function declaration
  - All alias variable declarations (multi-level)
  - The rotation IIFE

This module removes those by byte range, from right to left.
"""

from __future__ import annotations

import re

from .detector import ObfuscationInfo


def cleanup(source: bytes, info: ObfuscationInfo) -> bytes:
    """Remove obfuscation scaffolding from the source."""
    ranges: list[tuple[int, int]] = []

    if info.array_func_node:
        ranges.append((info.array_func_node.start_byte, info.array_func_node.end_byte))

    if info.decoder_func_node:
        ranges.append((info.decoder_func_node.start_byte, info.decoder_func_node.end_byte))

    for alias_node in info.alias_nodes:
        ranges.append((alias_node.start_byte, alias_node.end_byte))

    if info.rotation_iife_node:
        ranges.append((info.rotation_iife_node.start_byte, info.rotation_iife_node.end_byte))

    if not ranges:
        return source

    # Deduplicate overlapping ranges
    ranges = _merge_ranges(ranges)

    # Sort descending by start to preserve earlier offsets
    ranges.sort(key=lambda r: r[0], reverse=True)

    result = bytearray(source)
    for start, end in ranges:
        # Consume trailing semicolons, whitespace, and newlines
        while end < len(result) and chr(result[end]) in ";\n\r \t":
            end += 1
        result[start:end] = b""

    # Remove excessive blank lines (3+ consecutive newlines -> 2)
    text = result.decode("utf-8")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.encode("utf-8")


def _merge_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge overlapping or adjacent byte ranges."""
    if not ranges:
        return []
    sorted_ranges = sorted(ranges, key=lambda r: r[0])
    merged = [sorted_ranges[0]]
    for start, end in sorted_ranges[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged
