import './OutputPanel.css'

export default function OutputPanel({ code, filename }) {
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
      // fallback
      const textarea = document.createElement('textarea')
      textarea.value = code
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
    }
  }

  return (
    <div className="panel">
      <div className="panel-header">
        <h2>Output</h2>
        {code && (
          <div className="output-actions">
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
