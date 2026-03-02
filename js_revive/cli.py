"""CLI interface for js_revive."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .parser import parse
from .detector import detect
from .extractor import build_static_mapping, build_runtime_mapping
from .runtime import resolve_array
from .rewriter import rewrite
from .cleanup import cleanup
from .generator import generate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="js_revive",
        description="Deobfuscate JavaScript string-array lookup patterns.",
    )
    parser.add_argument("input", help="Path to obfuscated JS file")
    parser.add_argument(
        "-o", "--output",
        help="Output file path (default: stdout)",
    )
    parser.add_argument(
        "--runtime",
        action="store_true",
        default=True,
        help="Use runtime execution to resolve arrays (default: on)",
    )
    parser.add_argument(
        "--no-runtime",
        action="store_true",
        help="Disable runtime execution; use static analysis only",
    )
    parser.add_argument(
        "--beautify",
        action="store_true",
        help="Beautify output using js-beautify",
    )
    parser.add_argument(
        "--strip-iife",
        action="store_true",
        help="Remove the rotation IIFE from output",
    )
    parser.add_argument(
        "--export-map",
        help="Export the resolved string mapping to a JSON file",
    )
    parser.add_argument(
        "--no-cleanup",
        action="store_true",
        help="Keep obfuscation scaffolding in output",
    )
    parser.add_argument(
        "-v", "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress diagnostic messages",
    )

    args = parser.parse_args(argv)

    use_runtime = args.runtime and not args.no_runtime

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: {input_path} not found", file=sys.stderr)
        return 1

    source = input_path.read_bytes()
    if not args.quiet:
        print(f"[js_revive] Read {len(source)} bytes from {input_path}", file=sys.stderr)

    tree = parse(source)

    info = detect(tree.root_node, source)
    if info is None:
        print("[js_revive] No obfuscation pattern detected.", file=sys.stderr)
        _write_output(source.decode("utf-8"), args.output)
        return 0

    if not args.quiet:
        print(f"[js_revive] Found array function: {info.array_func_name}", file=sys.stderr)
        print(f"[js_revive] Found decoder function: {info.decoder_func_name}", file=sys.stderr)
        print(f"[js_revive] Offset: 0x{info.offset:x} ({info.offset})", file=sys.stderr)
        print(f"[js_revive] Raw strings: {len(info.raw_strings)}", file=sys.stderr)
        print(f"[js_revive] Call sites: {len(info.call_sites)}", file=sys.stderr)
        if info.alias_names:
            print(f"[js_revive] Aliases ({len(info.alias_names)}): {', '.join(sorted(info.alias_names)[:5])}{'...' if len(info.alias_names) > 5 else ''}", file=sys.stderr)
        if info.rotation_iife_node:
            print("[js_revive] Rotation IIFE detected", file=sys.stderr)

    if use_runtime and info.rotation_iife_node:
        if not args.quiet:
            print("[js_revive] Using runtime to resolve rotated array...", file=sys.stderr)
        try:
            resolved = resolve_array(info, source)
            mapping = build_runtime_mapping(info, resolved)
            if not args.quiet:
                print(f"[js_revive] Resolved {len(mapping)} entries via runtime", file=sys.stderr)
        except Exception as e:
            print(f"[js_revive] Runtime failed: {e}", file=sys.stderr)
            print("[js_revive] Falling back to static analysis", file=sys.stderr)
            mapping = build_static_mapping(info)
    else:
        mapping = build_static_mapping(info)
        if not args.quiet:
            print(f"[js_revive] Built static mapping: {len(mapping)} entries", file=sys.stderr)

    if args.export_map:
        map_path = Path(args.export_map)
        export = {f"0x{k:x}": v for k, v in sorted(mapping.items())}
        map_path.write_text(json.dumps(export, indent=2, ensure_ascii=False))
        if not args.quiet:
            print(f"[js_revive] Exported mapping to {map_path}", file=sys.stderr)

    # Combined rewrite + cleanup in a single pass (both use original byte offsets)
    from .transforms import transform
    result = transform(source, info, mapping, do_cleanup=not args.no_cleanup)

    output_text = generate(result, beautify=args.beautify)
    _write_output(output_text, args.output)

    if not args.quiet:
        print("[js_revive] Done.", file=sys.stderr)

    return 0


def _write_output(text: str, output_path: str | None) -> None:
    if output_path:
        Path(output_path).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    sys.exit(main())
