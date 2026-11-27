import { snapshotUrl } from '../api.js'

const fmt = (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })

export default function Incidents({ items, summary }) {
  return (
    <section className="rail__section">
      <h2>Incidents</h2>
      <p className="muted">
        {summary ? `${summary.today} today, ${summary.critical_today} critical, ${summary.total} total` : 'Loading...'}
      </p>
      {items.length === 0 ? (
        <p className="empty">Nothing recorded yet. Incidents appear here when a weapon or violent action is detected.</p>
      ) : (
        <ul className="incidents">
          {items.map((i) => (
            <li key={i.id} className={`inc inc--${i.level}`}>
              {i.snapshot ? (
                <a href={snapshotUrl(i.snapshot)} target="_blank" rel="noreferrer">
                  <img src={snapshotUrl(i.snapshot)} alt={`${i.event} snapshot`} loading="lazy" />
                </a>
              ) : (
                <div className="inc__ph" />
              )}
              <div>
                <b>{i.event.replace(/_/g, ' ')}</b>
                <span>{i.label} {Math.round((i.confidence || 0) * 100)}%</span>
                <time>{fmt(i.ts)}{i.notify_status === 'sent' ? ', phone alert sent' : ''}</time>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
