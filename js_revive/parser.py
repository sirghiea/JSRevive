"""Parse JavaScript source into a tree-sitter AST."""

from __future__ import annotations

import tree_sitter_javascript as tsjs
from tree_sitter import Language, Parser, Node, Tree


JS_LANGUAGE = Language(tsjs.language())


def parse(source: str | bytes) -> Tree:
    """Parse JavaScript source code and return the tree-sitter Tree."""
    if isinstance(source, str):
        source = source.encode("utf-8")
    parser = Parser(JS_LANGUAGE)
    return parser.parse(source)


def text_of(node: Node, source: bytes) -> str:
    """Extract the source text for a given AST node."""
    return source[node.start_byte:node.end_byte].decode("utf-8")


def walk_all(node: Node):
    """Yield every node in the tree via iterative depth-first traversal."""
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        # Push children in reverse so leftmost is visited first
        children = current.children
        for i in range(len(children) - 1, -1, -1):
            stack.append(children[i])


def find_nodes(root: Node, type_name: str):
    """Yield all descendant nodes matching the given type name."""
    for node in walk_all(root):
        if node.type == type_name:
            yield node
