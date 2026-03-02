"""Combined rewrite + cleanup in a single pass.

Both operations need the original byte offsets from the AST, so they must be
applied together (sorted right-to-left) to avoid offset invalidation.
"""

from __future__ import annotations

import json
import re

from tree_sitter import Node

from .detector import ObfuscationInfo
from .parser import text_of
from .rewriter import _extract_call_arg, _get_subscript_index, _is_valid_js_identifier


def transform(
    source: bytes,
    info: ObfuscationInfo,
    mapping: dict[int, str],
    do_cleanup: bool = True,
) -> bytes:
    """Apply all transformations (rewrite + cleanup) in one right-to-left pass."""
    # Collect all replacements: (start_byte, end_byte, replacement_text)
    replacements: list[tuple[int, int, str]] = []

    # --- Rewrite: replace call sites with resolved strings ---
    # Always replace just the call_expression node, not the parent subscript,
    # to avoid overlapping replacements in nested expressions like:
    #   document[_0x(0x1)][_0x(0x2)].match(...)
    for call_node in info.call_sites:
        arg_value = _extract_call_arg(call_node, source)
        if arg_value is None:
            continue

        resolved = mapping.get(arg_value)
        if resolved is None:
            continue

        replacements.append((
            call_node.start_byte,
            call_node.end_byte,
            json.dumps(resolved),
        ))

    # --- Cleanup: remove obfuscation scaffolding ---
    if do_cleanup:
        cleanup_ranges = _get_cleanup_ranges(source, info)
        for start, end in cleanup_ranges:
            replacements.append((start, end, ""))

    # Filter out overlapping replacements (cleanup ranges may overlap with call sites)
    replacements = _resolve_overlaps(replacements)

    # Sort descending by start_byte for right-to-left application
    replacements.sort(key=lambda r: r[0], reverse=True)

    result = bytearray(source)
    for start, end, replacement in replacements:
        result[start:end] = replacement.encode("utf-8")

    # Post-processing: clean up text
    text = result.decode("utf-8")

    # Convert obj["identifier"] -> obj.identifier where valid
    text = _bracket_to_dot(text)

    # Clean up excessive whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.encode("utf-8")


def _get_cleanup_ranges(source: bytes, info: ObfuscationInfo) -> list[tuple[int, int]]:
    """Get byte ranges to remove for cleanup, consuming trailing whitespace."""
    ranges: list[tuple[int, int]] = []

    if info.array_func_node:
        ranges.append((info.array_func_node.start_byte, info.array_func_node.end_byte))
    if info.decoder_func_node:
        ranges.append((info.decoder_func_node.start_byte, info.decoder_func_node.end_byte))

    # Alias nodes are variable_declarator nodes.
    # If the parent declaration has only this one declarator, remove the whole declaration.
    # If there are multiple declarators, remove just this one (plus comma).
    for alias_node in info.alias_nodes:
        parent = alias_node.parent
        if parent and parent.type in ("variable_declaration", "lexical_declaration"):
            # Count declarators in the parent
            declarators = [c for c in parent.children if c.type == "variable_declarator"]
            if len(declarators) == 1:
                # Only declarator — remove the whole declaration
                ranges.append((parent.start_byte, parent.end_byte))
            else:
                # Multiple declarators — remove just this one plus comma
                start = alias_node.start_byte
                end = alias_node.end_byte
                # Consume leading comma+space or trailing comma+space
                src_text = source
                # Try consuming trailing comma
                pos = end
                while pos < len(src_text) and chr(src_text[pos]) in " \t":
                    pos += 1
                if pos < len(src_text) and chr(src_text[pos]) == ",":
                    end = pos + 1
                    # Also consume space after comma
                    while end < len(src_text) and chr(src_text[end]) in " \t":
                        end += 1
                else:
                    # Try consuming leading comma
                    pos = start - 1
                    while pos >= 0 and chr(src_text[pos]) in " \t":
                        pos -= 1
                    if pos >= 0 and chr(src_text[pos]) == ",":
                        start = pos
                ranges.append((start, end))
        else:
            ranges.append((alias_node.start_byte, alias_node.end_byte))

    if info.rotation_iife_node:
        ranges.append((info.rotation_iife_node.start_byte, info.rotation_iife_node.end_byte))

    # Expand ranges to consume trailing semicolons and whitespace
    expanded = []
    for start, end in ranges:
        while end < len(source) and chr(source[end]) in ";\n\r \t":
            end += 1
        expanded.append((start, end))

    return _merge_ranges(expanded)


def _merge_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge overlapping/adjacent ranges."""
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


def _resolve_overlaps(replacements: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    """Remove replacements that fall within cleanup ranges (empty replacements).

    If a rewrite replacement is fully inside a cleanup range, skip the rewrite
    (the whole region is being deleted anyway).
    """
    # Separate cleanup ranges (empty replacements) from rewrites
    cleanups = [(s, e) for s, e, r in replacements if r == ""]
    if not cleanups:
        return replacements

    result = []
    for start, end, rep in replacements:
        if rep == "":
            result.append((start, end, rep))
            continue
        # Check if this rewrite is inside any cleanup range
        inside = False
        for cs, ce in cleanups:
            if start >= cs and end <= ce:
                inside = True
                break
        if not inside:
            result.append((start, end, rep))
    return result


# Valid JS identifier pattern for bracket-to-dot conversion
_IDENT_RE = re.compile(r'^[a-zA-Z_$][a-zA-Z0-9_$]*$')
_JS_KEYWORDS = frozenset({
    "break", "case", "catch", "continue", "debugger", "default", "delete",
    "do", "else", "finally", "for", "function", "if", "in", "instanceof",
    "new", "return", "switch", "this", "throw", "try", "typeof", "var",
    "void", "while", "with", "class", "const", "enum", "export", "extends",
    "import", "super", "implements", "interface", "let", "package", "private",
    "protected", "public", "static", "yield", "await", "async",
})


def _bracket_to_dot(text: str) -> str:
    r"""Convert bracket notation to dot notation where possible.

    obj["identifier"] -> obj.identifier
    obj['identifier'] -> obj.identifier

    Avoids converting computed property names in classes/objects like:
      async ["sleep"]() {}
      get ["prop"]() {}
    """
    # Words that, when followed by ["..."], indicate a computed property name
    # rather than property access
    _METHOD_KEYWORDS = frozenset({"async", "get", "set", "static"})

    def _replace(m: re.Match) -> str:
        preceding_context = m.group(1)
        ident = m.group(2)
        if not (_IDENT_RE.match(ident) and ident not in _JS_KEYWORDS):
            return m.group(0)

        # Check if the preceding word is a method modifier keyword
        # Extract the word ending at the bracket
        word_match = re.search(r'([a-zA-Z_$]\w*)$', preceding_context)
        if word_match and word_match.group(1) in _METHOD_KEYWORDS:
            return m.group(0)

        # Check if followed by () { — indicating a method definition
        # (the regex doesn't capture what follows, so we can't check here)
        return f"{preceding_context}.{ident}"

    # Capture the 5 chars before the bracket for context analysis,
    # then ["identifier"] or ['identifier']
    return re.sub(
        r'(.{1,20}?[\w\)\]])\[(?:"([a-zA-Z_$][a-zA-Z0-9_$]*)"|\'([a-zA-Z_$][a-zA-Z0-9_$]*)\')\]',
        lambda m: _do_bracket_replace(m),
        text,
    )


def _do_bracket_replace(m: re.Match) -> str:
    """Handle a single bracket-to-dot replacement with context checking."""
    _METHOD_KEYWORDS = frozenset({"async", "get", "set", "static"})
    prefix = m.group(1)
    ident = m.group(2) or m.group(3)

    if not ident or not (_IDENT_RE.match(ident) and ident not in _JS_KEYWORDS):
        return m.group(0)

    # Extract the preceding word
    word_match = re.search(r'([a-zA-Z_$]\w*)$', prefix)
    if word_match and word_match.group(1) in _METHOD_KEYWORDS:
        return m.group(0)

    # Don't convert if preceded by { or , or ; (likely object/class body)
    stripped = prefix.rstrip()
    if stripped and stripped[-1] in "{,;":
        return m.group(0)

    return f"{prefix}.{ident}"
