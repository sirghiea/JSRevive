import { useState, useRef } from 'react'
import './DropZone.css'

export default function DropZone({ code, filename, onFile, hasOutput }) {
  const [dragging, setDragging] = useState(false)
  const fileInputRef = useRef(null)
  const dragCounter = useRef(0)

  const handleDragEnter = (e) => {
    e.preventDefault()
    e.stopPropagation()
    dragCounter.current++
    setDragging(true)
  }

  const handleDragLeave = (e) => {
    e.preventDefault()
    e.stopPropagation()
    dragCounter.current--
    if (dragCounter.current === 0) setDragging(false)
  }

  const handleDragOver = (e) => {
    e.preventDefault()
    e.stopPropagation()
  }

  const handleDrop = (e) => {
    e.preventDefault()
    e.stopPropagation()
    setDragging(false)
    dragCounter.current = 0
    const files = e.dataTransfer.files
    if (files.length > 0) onFile(files[0])
  }

  const handleClick = () => {
    fileInputRef.current?.click()
  }

  const handleFileChange = (e) => {
    const files = e.target.files
    if (files.length > 0) onFile(files[0])
    e.target.value = ''
  }

  return (
    <div className="panel">
      <div className="panel-header">
        <h2>{filename ? `Input — ${filename}` : 'Input'}</h2>
      </div>
      <div
        className={`panel-body dropzone ${dragging ? 'dragging' : ''} ${!code ? 'empty' : ''}`}
        onDragEnter={handleDragEnter}
        onDragLeave={handleDragLeave}
        onDragOver={handleDragOver}
        onDrop={handleDrop}
        onClick={!code ? handleClick : undefined}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".js,.mjs,.cjs,.jsx"
          onChange={handleFileChange}
          style={{ display: 'none' }}
        />
        {!code ? (
          <div className="dropzone-placeholder">
            <div className="dropzone-icon">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" y1="3" x2="12" y2="15" />
              </svg>
            </div>
            <div className="dropzone-text">
              Drop an obfuscated .js file here
            </div>
            <div className="dropzone-subtext">
              or click to browse
            </div>
          </div>
        ) : (
          <pre className="code-view">{code}</pre>
        )}
      </div>
    </div>
  )
}
