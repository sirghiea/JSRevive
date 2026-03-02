import { useState, useEffect, useCallback } from 'react'
import HistorySidebar from './components/HistorySidebar.jsx'
import DropZone from './components/DropZone.jsx'
import OutputPanel from './components/OutputPanel.jsx'

export default function App() {
  const [inputCode, setInputCode] = useState('')
  const [outputCode, setOutputCode] = useState('')
  const [filename, setFilename] = useState('')
  const [stats, setStats] = useState(null)
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState('')
  const [history, setHistory] = useState([])
  const [activeId, setActiveId] = useState(null)

  const fetchHistory = useCallback(async () => {
    try {
      const res = await fetch('/api/history')
      if (res.ok) setHistory(await res.json())
    } catch {
      // ignore
    }
  }, [])

  useEffect(() => {
    fetchHistory()
  }, [fetchHistory])

  const handleFile = async (file) => {
    setError('')
    setProcessing(true)
    setOutputCode('')
    setStats(null)

    const text = await file.text()
    setInputCode(text)
    setFilename(file.name)

    const formData = new FormData()
    formData.append('file', file)

    try {
      const res = await fetch('/api/deobfuscate', {
        method: 'POST',
        body: formData,
      })
      const data = await res.json()
      if (!res.ok) {
        setError(data.error || 'Deobfuscation failed')
        return
      }
      setOutputCode(data.output)
      setStats(data.stats)
      setActiveId(data.id)
      fetchHistory()
    } catch (e) {
      setError('Failed to connect to backend. Is the server running?')
    } finally {
      setProcessing(false)
    }
  }

  const handleHistorySelect = async (id) => {
    try {
      const res = await fetch(`/api/history/${id}`)
      if (!res.ok) return
      const data = await res.json()
      setInputCode(data.input)
      setOutputCode(data.output)
      setFilename(data.filename)
      setStats(data.stats)
      setActiveId(data.id)
      setError('')
    } catch {
      // ignore
    }
  }

  const handleHistoryDelete = async (id) => {
    try {
      await fetch(`/api/history/${id}`, { method: 'DELETE' })
      fetchHistory()
      if (activeId === id) handleNew()
    } catch {
      // ignore
    }
  }

  const handleNew = () => {
    setInputCode('')
    setOutputCode('')
    setFilename('')
    setStats(null)
    setError('')
    setActiveId(null)
  }

  return (
    <div className="app">
      <HistorySidebar
        history={history}
        activeId={activeId}
        onSelect={handleHistorySelect}
        onDelete={handleHistoryDelete}
        onNew={handleNew}
      />
      <div className="main-content">
        <div className="header">
          <h1>JSRevive</h1>
          {stats && (
            <div className="header-stats">
              <div className="stat">
                Strings: <span className="stat-value">{stats.strings_resolved}</span>
              </div>
              <div className="stat">
                Aliases: <span className="stat-value">{stats.aliases_removed}</span>
              </div>
              <div className="stat">
                Time: <span className="stat-value">{stats.time_seconds}s</span>
              </div>
            </div>
          )}
        </div>
        {error && (
          <div className="error-banner">
            <span>{error}</span>
            <button onClick={() => setError('')}>&times;</button>
          </div>
        )}
        <div className="panels">
          <DropZone
            code={inputCode}
            filename={filename}
            onFile={handleFile}
            hasOutput={!!outputCode}
          />
          <OutputPanel
            code={outputCode}
            filename={filename}
            onCodeUpdate={setOutputCode}
          />
        </div>
      </div>
      {processing && (
        <div className="processing-overlay">
          <div className="processing-spinner">
            <div className="spinner"></div>
            Deobfuscating...
          </div>
        </div>
      )}
    </div>
  )
}
