export default function StatusStrip({ status, threats, message }) {
  if (threats.length) {
    const t = threats[0]
    return (
      <div className="strip strip--alert" role="alert">
        <strong>{t.event.replace(/_/g, ' ')}</strong>
        <span>
          {t.label} {Math.round(t.conf * 100)}%{t.track != null ? `, track #${t.track}` : ''}
          {threats.length > 1 ? `, +${threats.length - 1} more` : ''}
        </span>
      </div>
    )
  }
  if (status === 'live') return <div className="strip strip--clear"><strong>Clear</strong><span>Watching the live feed</span></div>
  if (status === 'connecting') return <div className="strip"><strong>Connecting</strong><span>Opening the detection stream</span></div>
  if (status === 'error') return <div className="strip strip--warn"><strong>Stream interrupted</strong><span>{message || 'Reconnecting...'}</span></div>
  return <div className="strip"><strong>Stopped</strong><span>Start a source to begin detection</span></div>
}
