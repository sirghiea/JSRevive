"""Rewrite the JS source by replacing obfuscated lookup calls with resolved strings.

Operates on the raw source bytes using byte offsets from tree-sitter nodes,
replacing from right to left to preserve offsets.
"""

from __future__ import annotations

import json
import re

from tree_sitter import Node

from .detector import ObfuscationInfo
from .parser import text_of


def rewrite(
    source: bytes,
    info: ObfuscationInfo,
    mapping: dict[int, str],
) -> bytes:
    """Replace all call sites with their resolved string values.

    Each call like `_0xabc(0x1a3)` becomes `"adapter"`.
    Handles computed member expressions like `obj[_0xabc(0x1a3)]` by turning
    them into `obj.adapter` when the string is a valid identifier, otherwise
    `obj["some string"]`.
    """
    if not info.call_sites:
        return source

    # Sort replacements by start_byte descending so we can replace right-to-left
    replacements: list[tuple[int, int, str]] = []

    for call_node in info.call_sites:
        arg_value = _extract_call_arg(call_node, source)
        if arg_value is None:
            continue

        resolved = mapping.get(arg_value)
        if resolved is None:
            continue

        # Check if this call is inside a computed_member_expression: obj[call(...)]
        parent = call_node.parent
        if (
            parent
            and parent.type == "subscript_expression"
            and call_node == _get_subscript_index(parent)
        ):
            # Replace the entire subscript expression
            obj_node = parent.child_by_field_name("object")
            if obj_node and _is_valid_js_identifier(resolved):
                # obj[_0x(0x1a3)] -> obj.adapter
                obj_text = text_of(obj_node, source)
                replacements.append((
                    parent.start_byte,
                    parent.end_byte,
                    f"{obj_text}.{resolved}",
                ))
            else:
                # obj[_0x(0x1a3)] -> obj["some string"]
                replacements.append((
                    call_node.start_byte,
                    call_node.end_byte,
                    json.dumps(resolved),
                ))
        else:
            # Standalone call: replace with string literal
            replacements.append((
                call_node.start_byte,
                call_node.end_byte,
                json.dumps(resolved),
            ))

    # Sort descending by start_byte
    replacements.sort(key=lambda r: r[0], reverse=True)

    result = bytearray(source)
    for start, end, replacement in replacements:
        result[start:end] = replacement.encode("utf-8")

    return bytes(result)


def _extract_call_arg(call_node: Node, source: bytes) -> int | None:
    """Extract the numeric argument from a call like `_0x1234(0x1a3)`.

    Returns the integer value, or None if the argument isn't a simple number.
    """
    args = call_node.child_by_field_name("arguments")
    if not args:
        return None

    # Get the first argument
    arg_nodes = [c for c in args.children if c.type not in ("(", ")", ",")]
    if not arg_nodes:
        return None

    arg_text = text_of(arg_nodes[0], source).strip()

    # Handle hex: 0x1a3
    if arg_text.startswith("0x") or arg_text.startswith("0X"):
        try:
            return int(arg_text, 16)
        except ValueError:
            return None

    # Handle decimal
    try:
        return int(arg_text)
    except ValueError:
        return None


def _get_subscript_index(subscript_node: Node) -> Node | None:
    """Get the index expression from a subscript_expression (obj[index])."""
    # In tree-sitter JS: subscript_expression has object and index fields
    # but the field names might differ; look for the node between [ and ]
    inside_bracket = False
    for child in subscript_node.children:
        if child.type == "[":
            inside_bracket = True
            continue
        if child.type == "]":
            break
        if inside_bracket:
            return child
    return None


_VALID_IDENT = re.compile(r"^[a-zA-Z_$][a-zA-Z0-9_$]*$")
_JS_KEYWORDS = frozenset({
    "break", "case", "catch", "continue", "debugger", "default", "delete",
    "do", "else", "finally", "for", "function", "if", "in", "instanceof",
    "new", "return", "switch", "this", "throw", "try", "typeof", "var",
    "void", "while", "with", "class", "const", "enum", "export", "extends",
    "import", "super", "implements", "interface", "let", "package", "private",
    "protected", "public", "static", "yield", "await", "async",
})


def _is_valid_js_identifier(s: str) -> bool:
    """Check if a string is a valid JS identifier (not a keyword)."""
    return bool(_VALID_IDENT.match(s)) and s not in _JS_KEYWORDS
