export default function SystemPanel({ health }) {
  if (!health) {
    return (
      <section className="rail__section">
        <h2>System</h2>
        <p className="empty">Backend not reachable. Start it with <code>python app.py</code> in the backend folder.</p>
      </section>
    )
  }
  const d = health.detector
  const n = health.notifications
  return (
    <section className="rail__section">
      <h2>System</h2>
      {d.warning && <p className="callout">{d.warning}</p>}
      <dl className="kv">
        <dt>Model</dt><dd>{d.model}</dd>
        <dt>Runs on</dt><dd>{d.device}{d.fp16 ? ' (half precision)' : ''}, {d.imgsz}px</dd>
        <dt>Classes</dt><dd>{d.classes.join(', ')}</dd>
        <dt>Action model</dt><dd>{health.actions.available ? 'Active' : 'Off'}</dd>
        <dt>Phone alerts</dt><dd>{n.can_send ? 'Ready' : n.blocking_reason.replace(/_/g, ' ')}</dd>
        <dt>Database</dt><dd>{health.database}</dd>
      </dl>
      {!health.actions.available && <p className="muted">Action model: {health.actions.reason}</p>}
    </section>
  )
}
