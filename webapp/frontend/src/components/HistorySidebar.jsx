import './HistorySidebar.css'

export default function HistorySidebar({ history, activeId, onSelect, onDelete, onNew }) {
  return (
    <div className="sidebar">
      <div className="sidebar-header">
        <span className="sidebar-title">History</span>
        <button className="btn-new" onClick={onNew} title="New deobfuscation">
          + New
        </button>
      </div>
      <div className="sidebar-list">
        {history.length === 0 && (
          <div className="sidebar-empty">No runs yet</div>
        )}
        {history.map((entry) => (
          <div
            key={entry.id}
            className={`sidebar-item ${activeId === entry.id ? 'active' : ''}`}
            onClick={() => onSelect(entry.id)}
          >
            <div className="sidebar-item-name" title={entry.filename}>
              {entry.filename}
            </div>
            <div className="sidebar-item-meta">
              <span>{entry.timestamp}</span>
              <span className="sidebar-item-stat">
                {entry.stats.strings_resolved} strings
              </span>
            </div>
            <button
              className="sidebar-item-delete"
              onClick={(e) => {
                e.stopPropagation()
                onDelete(entry.id)
              }}
              title="Delete"
            >
              &times;
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}
