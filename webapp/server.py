"""Flask API backend for JSRevive web app."""

from __future__ import annotations

import sys
import os
import subprocess
import time
import uuid
import traceback

# Add parent directory to path so we can import js_revive
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, request, jsonify
from flask_cors import CORS

from js_revive.parser import parse
from js_revive.detector import detect
from js_revive.runtime import resolve_array
from js_revive.extractor import build_static_mapping, build_runtime_mapping
from js_revive.transforms import transform
from js_revive.generator import generate

app = Flask(__name__)
CORS(app)

# In-memory history store
history: list[dict] = []


@app.route("/api/deobfuscate", methods=["POST"])
def deobfuscate():
    """Accept a JS file and return deobfuscated output."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "Empty filename"}), 400

    source_bytes = file.read()
    source_text = source_bytes.decode("utf-8", errors="replace")

    try:
        start = time.time()

        # Parse
        tree = parse(source_bytes)

        # Detect obfuscation
        info = detect(tree.root_node, source_bytes)
        if info is None:
            return jsonify({
                "error": "No obfuscation pattern detected in this file.",
                "input": source_text,
            }), 422

        # Resolve string array
        resolved = resolve_array(info, source_bytes)

        # Build mapping
        if info.offset is not None:
            mapping = build_runtime_mapping(info, resolved)
        else:
            mapping = build_static_mapping(info)

        # Transform
        result_bytes = transform(source_bytes, info, mapping, do_cleanup=True)

        # Generate clean output
        output = generate(result_bytes, beautify=False)

        elapsed = round(time.time() - start, 2)

        # Build stats
        stats = {
            "strings_resolved": len(mapping),
            "array_size": len(resolved),
            "aliases_removed": len(info.alias_names),
            "time_seconds": elapsed,
        }

        # Save to history
        entry = {
            "id": str(uuid.uuid4())[:8],
            "filename": file.filename,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "stats": stats,
            "input": source_text,
            "output": output,
        }
        history.insert(0, entry)

        return jsonify({
            "id": entry["id"],
            "filename": file.filename,
            "output": output,
            "stats": stats,
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/format", methods=["POST"])
def format_code():
    """Beautify JavaScript code using js-beautify."""
    data = request.get_json()
    if not data or "code" not in data:
        return jsonify({"error": "No code provided"}), 400

    code = data["code"]
    try:
        result = subprocess.run(
            ["npx", "js-beautify", "--type", "js", "-"],
            input=code,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            return jsonify({"error": f"Formatting failed: {result.stderr.strip()}"}), 500
        return jsonify({"formatted": result.stdout})
    except FileNotFoundError:
        return jsonify({"error": "npx not found. Install Node.js to use formatting."}), 500
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Formatting timed out"}), 500


@app.route("/api/history", methods=["GET"])
def get_history():
    """Return list of past runs (without full input/output)."""
    return jsonify([
        {
            "id": h["id"],
            "filename": h["filename"],
            "timestamp": h["timestamp"],
            "stats": h["stats"],
        }
        for h in history
    ])


@app.route("/api/history/<entry_id>", methods=["GET"])
def get_history_entry(entry_id):
    """Return a specific run's full data."""
    for h in history:
        if h["id"] == entry_id:
            return jsonify(h)
    return jsonify({"error": "Not found"}), 404


@app.route("/api/history/<entry_id>", methods=["DELETE"])
def delete_history_entry(entry_id):
    """Delete a history entry."""
    global history
    history = [h for h in history if h["id"] != entry_id]
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5174, debug=True)
