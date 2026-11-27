import { useEffect, useState } from 'react'

const time = (t) => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })

/** Photos of the frame, taken the moment a threat is confirmed. Click one to enlarge or save it. */
export default function Captures({ items, onClear }) {
  const [open, setOpen] = useState(null)

  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && setOpen(null)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  return (
    <aside className="captures" aria-label="Captured frames">
      <div className="captures__head">
        <h2>Captured</h2>
        {items.length > 0 && <button onClick={onClear}>Clear</button>}
      </div>
      {items.length === 0 ? (
        <p className="empty">A photo of the frame is saved here the moment a weapon is confirmed.</p>
      ) : (
        <ul>
          {items.map((c) => (
            <li key={c.id}>
              <button className="captures__thumb" onClick={() => setOpen(c)} aria-label={`Enlarge capture of ${c.label}`}>
                <img src={c.img} alt={`${c.label} detected at ${time(c.at)}`} />
              </button>
              <b>{c.label} {Math.round(c.conf * 100)}%</b>
              <time>{time(c.at)}</time>
            </li>
          ))}
        </ul>
      )}
      {open && (
        <div className="lightbox" role="dialog" aria-modal="true" onClick={() => setOpen(null)}>
          <div onClick={(e) => e.stopPropagation()}>
            <img src={open.img} alt={`${open.label} capture, enlarged`} />
            <div className="lightbox__bar">
              <a href={open.img} download={`capture-${open.id}.jpg`}>Save image</a>
              <button onClick={() => setOpen(null)}>Close</button>
            </div>
          </div>
        </div>
      )}
    </aside>
  )
}