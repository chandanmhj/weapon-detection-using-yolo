import { useEffect, useRef } from 'react'

const STALE_MS = 800

/** Local live video with detection boxes drawn on top. Normalised boxes => no resizing maths. */
export default function LiveStage({ videoRef, latest, minConf, alert, idle }) {
  const canvasRef = useRef(null)
  const boxRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    const box = boxRef.current
    if (!canvas || !box) return
    const ctx = canvas.getContext('2d')
    let raf
    const fit = () => {
      const dpr = window.devicePixelRatio || 1
      canvas.width = Math.round(box.clientWidth * dpr)
      canvas.height = Math.round(box.clientHeight * dpr)
    }
    fit()
    const ro = new ResizeObserver(fit)
    ro.observe(box)

    const draw = () => {
      raf = requestAnimationFrame(draw)
      const W = canvas.width
      const H = canvas.height
      ctx.clearRect(0, 0, W, H)
      const { detections, actions, at } = latest.current
      if (!at || performance.now() - at > STALE_MS) return // never show boxes for a frame that is no longer live
      const dpr = window.devicePixelRatio || 1
      ctx.lineWidth = 2 * dpr
      ctx.font = `600 ${12 * dpr}px "Public Sans", system-ui, sans-serif`
      ctx.textBaseline = 'middle'
      for (const d of detections) {
        if (d.conf < minConf) continue
        const [x1, y1, x2, y2] = d.box
        const x = x1 * W
        const y = y1 * H
        const w = (x2 - x1) * W
        const h = (y2 - y1) * H
        const color = d.weapon ? '#FF4A38' : d.label === 'person' ? '#7FB8D9' : '#C9D3D9'
        ctx.strokeStyle = color
        ctx.lineWidth = (d.weapon ? 3 : 2) * dpr
        ctx.strokeRect(x, y, w, h)
        const text = `${d.label}${d.track != null ? ' #' + d.track : ''} ${Math.round(d.conf * 100)}%`
        const tw = ctx.measureText(text).width + 10 * dpr
        const th = 18 * dpr
        const ty = y - th < 0 ? y : y - th
        ctx.fillStyle = color
        ctx.fillRect(x, ty, tw, th)
        ctx.fillStyle = '#10181D'
        ctx.fillText(text, x + 5 * dpr, ty + th / 2)
      }
      for (const a of actions || []) {
        if (!a.box || a.label === 'normal') continue
        ctx.strokeStyle = '#FF4A38'
        ctx.setLineDash([8 * dpr, 6 * dpr])
        ctx.strokeRect(a.box[0] * W, a.box[1] * H, (a.box[2] - a.box[0]) * W, (a.box[3] - a.box[1]) * H)
        ctx.setLineDash([])
      }
    }
    draw()
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
    }
  }, [latest, minConf])

  return (
    <div ref={boxRef} className={`stage ${alert ? 'stage--alert' : ''}`}>
      <video ref={videoRef} playsInline muted />
      <canvas ref={canvasRef} />
      {idle && <div className="stage__idle">{idle}</div>}
    </div>
  )
}
