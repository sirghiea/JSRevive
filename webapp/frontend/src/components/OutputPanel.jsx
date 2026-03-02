import { useState } from 'react'
import './OutputPanel.css'

export default function OutputPanel({ code, filename, onCodeUpdate }) {
  const [formatting, setFormatting] = useState(false)

  const handleDownload = () => {
    const blob = new Blob([code], { type: 'application/javascript' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    const cleanName = filename
      ? filename.replace(/\.js$/, '.clean.js')
      : 'deobfuscated.js'
    a.href = url
    a.download = cleanName
    a.click()
    URL.revokeObjectURL(url)
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code)
    } catch {
      const textarea = document.createElement('textarea')
      textarea.value = code
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
    }
  }

  const handleFormat = async () => {
    setFormatting(true)
    try {
      const res = await fetch('/api/format', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code }),
      })
      const data = await res.json()
      if (res.ok && data.formatted) {
        onCodeUpdate(data.formatted)
      }
    } catch {
      // ignore
    } finally {
      setFormatting(false)
    }
  }

  return (
    <div className="panel">
      <div className="panel-header">
        <h2>Output</h2>
        {code && (
          <div className="output-actions">
            <button
              className="btn-action"
              onClick={handleFormat}
              disabled={formatting}
              title="Beautify code"
            >
              {formatting ? 'Formatting...' : 'Format'}
            </button>
            <button className="btn-action" onClick={handleCopy} title="Copy to clipboard">
              Copy
            </button>
            <button className="btn-action btn-download" onClick={handleDownload} title="Download clean file">
              Download
            </button>
          </div>
        )}
      </div>
      <div className="panel-body">
        {code ? (
          <pre className="code-view output-code">{code}</pre>
        ) : (
          <div className="output-empty">
            <div className="output-empty-text">
              Clean output will appear here
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
