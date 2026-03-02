# JSRevive

A Python tool for deobfuscating JavaScript files that use string-array lookup patterns (obfuscator.io style). Available as both a **CLI tool** and a **web app**.

## What It Does

JavaScript obfuscators commonly hide readable strings behind a pattern like this:

```js
// Before (obfuscated)
const _0x4a3b = _0x5d78(0x1a2);
document[_0x4a3b]["getElementById"](_0x5d78(0x1f4));

// After (deobfuscated with JSRevive)
const _0x4a3b = "querySelector";
document.querySelector.getElementById("submit-btn");
```

JSRevive detects and reverses:
- **String array functions** — the large array holding all encoded strings
- **Decoder functions** — index + offset lookup wrappers
- **Rotation IIFEs** — array-shuffling self-executing functions
- **Multi-level alias chains** — variables referencing the decoder through layers of assignment
- **Bracket notation** — converts `obj["prop"]` to `obj.prop` where safe

## Installation

```bash
# Clone the repo
git clone https://github.com/sirghiea/JSRevive.git
cd JSRevive

# Install the Python package
pip install -e .

# Optional: install PyMiniRacer for faster V8-based resolution
pip install -e ".[v8]"
```

**Requirements:**
- Python 3.10+
- Node.js (used as fallback runtime if PyMiniRacer is not installed)

## CLI Usage

```bash
# Basic usage — outputs to <filename>.clean.js
js_revive obfuscated.js

# Specify output file
js_revive obfuscated.js -o clean.js

# Beautify the output
js_revive obfuscated.js --beautify

# Export the string mapping as JSON
js_revive obfuscated.js --export-map

# Skip cleanup (keep decoder functions and aliases in output)
js_revive obfuscated.js --no-cleanup

# Quiet mode
js_revive obfuscated.js -q
```

## Web App

A local web interface with drag-and-drop input, side-by-side diff view, and run history.

### Setup

```bash
# Install backend dependencies
pip install flask flask-cors

# Install frontend dependencies
cd webapp/frontend && npm install && cd ../..
```

### Run

Start both servers (in separate terminals):

```bash
# Terminal 1 — Flask backend (port 5174)
python webapp/server.py

# Terminal 2 — React frontend (port 5175)
cd webapp/frontend && npm run dev
```

Then open **http://localhost:5175** in your browser.

### Features

- **Drag & drop** or click to upload obfuscated `.js` files
- **Two-column layout** — input on the left, clean output on the right
- **Format** button to beautify the output with proper indentation
- **Copy** and **Download** the deobfuscated result
- **History sidebar** to revisit and manage past runs
- **Stats display** — strings resolved, aliases removed, processing time

## How It Works

1. **Parse** — tree-sitter builds an AST from the JavaScript source
2. **Detect** — identifies the array function, decoder function, rotation IIFE, and all alias chains via BFS traversal
3. **Resolve** — executes the array function + rotation IIFE in a sandboxed V8 (PyMiniRacer) or Node.js subprocess to get the final string array
4. **Map** — builds an `index → string` lookup table using the decoder's offset
5. **Transform** — single right-to-left pass replaces all obfuscated calls with their resolved strings and removes scaffolding (array func, decoder, aliases, rotation IIFE)
6. **Cleanup** — converts bracket notation to dot notation where syntactically safe

## Project Structure

```
JSRevive/
├── js_revive/              # Core Python library
│   ├── parser.py           # tree-sitter JS parsing (iterative walk)
│   ├── detector.py         # Pattern detection + alias chain BFS
│   ├── extractor.py        # Index → string mapping builder
│   ├── runtime.py          # PyMiniRacer + Node.js sandboxed execution
│   ├── rewriter.py         # Call argument extraction utilities
│   ├── transforms.py       # Combined rewrite + cleanup in single pass
│   ├── cleanup.py          # Standalone cleanup helpers
│   ├── generator.py        # Output generation + optional beautification
│   └── cli.py              # CLI entry point
├── webapp/
│   ├── server.py           # Flask API backend
│   ├── requirements.txt    # Python web dependencies
│   └── frontend/           # React + Vite frontend
│       └── src/
│           ├── App.jsx
│           └── components/
│               ├── DropZone.jsx
│               ├── OutputPanel.jsx
│               └── HistorySidebar.jsx
└── pyproject.toml
```

## License

MIT
