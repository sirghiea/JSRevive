"""Detect JavaScript string-array obfuscation patterns.

Detects the common pattern produced by tools like obfuscator.io:
  1. A top-level function that returns an array of strings.
  2. A "decoder" function that takes an index, subtracts a constant offset,
     and returns array[index].
  3. An optional rotation IIFE (shuffle wrapper) that re-orders the array.
  4. Call sites like:  _0xabc123(0x1a3)  or  a0_0x39aafa(0x2a1)

Handles multi-level alias chains:
  const a0_0x39aafa = a0_0x5d78;       // level 1 alias
  const _0x133cdd = a0_0x39aafa;       // level 2 alias
  const _0x3981a8 = _0x20c43e;         // alias of alias
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from tree_sitter import Node

from .parser import text_of, find_nodes, walk_all


@dataclass
class ObfuscationInfo:
    """All metadata about a detected obfuscation pattern."""
    # The function that returns the raw string array
    array_func_name: str = ""
    array_func_node: Node | None = None
    # The decoder/lookup function
    decoder_func_name: str = ""
    decoder_func_node: Node | None = None
    # Constant subtracted from the argument  (e.g. 0x1d4)
    offset: int = 0
    # All alias names (any level) that ultimately resolve to the decoder
    alias_names: set[str] = field(default_factory=set)
    # Alias variable_declaration nodes to remove during cleanup
    alias_nodes: list[Node] = field(default_factory=list)
    # The rotation/shuffle IIFE node
    rotation_iife_node: Node | None = None
    # All call-site nodes that invoke the decoder (or any alias)
    call_sites: list[Node] = field(default_factory=list)
    # Raw string literals from the array function body
    raw_strings: list[str] = field(default_factory=list)

    @property
    def all_decoder_names(self) -> set[str]:
        """All names that resolve to the decoder (including the decoder itself)."""
        names = {self.decoder_func_name} if self.decoder_func_name else set()
        return names | self.alias_names


# Hex-style identifier: _0x followed by hex digits, or a0_0x...
_HEX_IDENT = re.compile(r"^(?:_0x[0-9a-fA-F]{2,8}|[a-zA-Z]\d_0x[0-9a-fA-F]+)$")


def _is_hex_ident(name: str) -> bool:
    return bool(_HEX_IDENT.match(name))


def detect(root: Node, source: bytes) -> ObfuscationInfo | None:
    """Scan the AST for obfuscation patterns. Returns info or None."""
    info = ObfuscationInfo()

    # --- Step 1: Find the string-array function ---
    # The array may be:
    #   a) Directly in a return statement: return ['str1', ...]
    #   b) In a local variable: const _0x = ['str1', ...]; return _0x;
    #   c) Self-reassigning: function f() { const arr=[...]; f=()=>arr; return f(); }
    for func in find_nodes(root, "function_declaration"):
        name_node = func.child_by_field_name("name")
        if not name_node:
            continue
        fname = text_of(name_node, source)
        if not _is_hex_ident(fname):
            continue

        body = func.child_by_field_name("body")
        if not body:
            continue

        # Strategy: find any array literal with 5+ strings inside the function body
        # Check return statements first (most common)
        found = False
        for ret in find_nodes(body, "return_statement"):
            for arr in find_nodes(ret, "array"):
                strings = _extract_string_elements(arr, source)
                if len(strings) >= 5:
                    info.array_func_name = fname
                    info.array_func_node = func
                    info.raw_strings = strings
                    found = True
                    break
            if found:
                break

        # If not in return, check variable declarations in the body
        if not found:
            for arr in find_nodes(body, "array"):
                strings = _extract_string_elements(arr, source)
                if len(strings) >= 5:
                    info.array_func_name = fname
                    info.array_func_node = func
                    info.raw_strings = strings
                    found = True
                    break

        if found:
            break

    if not info.array_func_name:
        return None

    # --- Step 2: Find the decoder function ---
    for func in find_nodes(root, "function_declaration"):
        name_node = func.child_by_field_name("name")
        if not name_node:
            continue
        fname = text_of(name_node, source)
        if fname == info.array_func_name:
            continue
        if not _is_hex_ident(fname):
            continue

        body_text = text_of(func, source)
        if info.array_func_name not in body_text:
            continue

        offset = _extract_offset(func, source)
        if offset is not None:
            info.decoder_func_name = fname
            info.decoder_func_node = func
            info.offset = offset
            break

    if not info.decoder_func_name:
        return None

    # --- Step 3: Find ALL aliases (multi-level chain) ---
    # Build a map: variable_name -> assigned_value for all variable_declarators
    # Then trace chains that ultimately lead back to the decoder function.
    _collect_aliases(root, source, info)

    # --- Step 4: Find the rotation IIFE ---
    # May be wrapped in parenthesized_expression: (function(...){})(args)
    for expr_stmt in find_nodes(root, "expression_statement"):
        expr = _unwrap_expression(expr_stmt)
        if not expr:
            continue
        # Unwrap parenthesized_expression: (expr) -> expr
        call = expr
        if call.type == "parenthesized_expression":
            inner = [c for c in call.children if c.type not in ("(", ")")]
            call = inner[0] if inner else call
        if call.type != "call_expression":
            continue
        body_text = text_of(expr_stmt, source)
        if "while" in body_text and (
            info.array_func_name in body_text
            or info.decoder_func_name in body_text
        ):
            info.rotation_iife_node = expr_stmt
            break

    # --- Step 5: Collect all call sites ---
    lookup_names = info.all_decoder_names

    for call in find_nodes(root, "call_expression"):
        fn = call.child_by_field_name("function")
        if not fn:
            continue
        fn_name = text_of(fn, source)
        if fn_name not in lookup_names:
            continue
        # Skip if inside the decoder function body or rotation IIFE
        if _is_inside(call, info.decoder_func_node):
            continue
        if info.rotation_iife_node and _is_inside(call, info.rotation_iife_node):
            continue
        info.call_sites.append(call)

    return info


def _collect_aliases(root: Node, source: bytes, info: ObfuscationInfo) -> None:
    """Find all aliases at any depth that chain back to the decoder function.

    Handles patterns like:
      const a0_0x39aafa = a0_0x5d78;       // direct alias
      const _0x133cdd = a0_0x39aafa;       // alias of alias
      const _0x3981a8 = _0x20c43e;         // alias of 2nd-level alias
    """
    # Collect all simple variable assignments: name = identifier
    assignments: dict[str, tuple[str, Node]] = {}  # name -> (value, decl_node)
    for decl in find_nodes(root, "variable_declarator"):
        name_node = decl.child_by_field_name("name")
        value_node = decl.child_by_field_name("value")
        if not name_node or not value_node:
            continue
        if value_node.type != "identifier":
            continue
        vname = text_of(name_node, source)
        vvalue = text_of(value_node, source)
        assignments[vname] = (vvalue, decl)

    # BFS/iterative resolution: start from decoder name, find all aliases
    known = {info.decoder_func_name}
    changed = True
    while changed:
        changed = False
        for name, (value, decl) in assignments.items():
            if name in known:
                continue
            if value in known:
                known.add(name)
                info.alias_names.add(name)
                # Store the variable_declarator node for precise cleanup
                info.alias_nodes.append(decl)
                changed = True


def _extract_string_elements(array_node: Node, source: bytes) -> list[str]:
    """Extract string literal values from an array node."""
    strings = []
    for child in array_node.children:
        if child.type == "string":
            raw = text_of(child, source)
            strings.append(_unescape_js_string(raw))
    return strings


def _unescape_js_string(raw: str) -> str:
    """Basic JS string unescape: remove surrounding quotes and handle common escapes."""
    if len(raw) < 2:
        return raw
    quote = raw[0]
    inner = raw[1:-1]
    inner = inner.replace(f"\\{quote}", quote)
    inner = inner.replace("\\n", "\n")
    inner = inner.replace("\\t", "\t")
    inner = inner.replace("\\r", "\r")
    inner = inner.replace("\\\\", "\\")
    inner = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), inner)
    inner = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), inner)
    return inner


def _extract_offset(func_node: Node, source: bytes) -> int | None:
    """Try to find `arg = arg - 0xNNN` or `arg -= 0xNNN` in the function body."""
    body_text = text_of(func_node, source)
    # Match: _0x1234 = _0x1234 - 0x1d4  (subtraction assignment)
    m = re.search(r"=\s*\w+\s*-\s*(0x[0-9a-fA-F]+)", body_text)
    if m:
        try:
            return int(m.group(1), 16)
        except ValueError:
            pass
    # Match: _0x1234 -= 0x1d4
    m = re.search(r"-=\s*(0x[0-9a-fA-F]+)", body_text)
    if m:
        try:
            return int(m.group(1), 16)
        except ValueError:
            pass
    # Decimal fallback
    m = re.search(r"=\s*\w+\s*-\s*(\d{2,})\b", body_text)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return None


def _unwrap_expression(expr_stmt: Node) -> Node | None:
    """Unwrap expression_statement to get the inner expression."""
    for child in expr_stmt.children:
        if child.type not in ("comment", ";"):
            return child
    return None


def _is_inside(node: Node, container: Node | None) -> bool:
    """Check if node is a descendant of container."""
    if container is None:
        return False
    current = node.parent
    while current:
        if current.id == container.id:
            return True
        current = current.parent
    return False
