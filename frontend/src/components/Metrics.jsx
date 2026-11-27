const ms = (v) => (v ? `${Math.round(v)}` : '-')

export default function Metrics({ m }) {
  const slow = m.rtt > 250
  return (
    <section className="rail__section">
      <h2>Latency</h2>
      <dl className="metrics">
        <div className={slow ? 'is-slow' : ''}>
          <dt>Frame to boxes</dt>
          <dd>{ms(m.rtt)}<small> ms</small></dd>
        </div>
        <div>
          <dt>Slowest 5%</dt>
          <dd>{ms(m.rttP95)}<small> ms</small></dd>
        </div>
        <div>
          <dt>Server work</dt>
          <dd>{ms(m.infer)}<small> ms</small></dd>
        </div>
        <div>
          <dt>Detections / s</dt>
          <dd>{m.fps ? m.fps.toFixed(1) : '-'}</dd>
        </div>
      </dl>
      <p className="muted">
        {m.dropped > 0
          ? `${m.dropped} stale frames skipped so the boxes stay current.`
          : 'No frames skipped.'}
      </p>
    </section>
  )
}
