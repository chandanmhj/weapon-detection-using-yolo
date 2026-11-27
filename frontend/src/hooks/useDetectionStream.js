import { useEffect, useRef, useState } from 'react'
import { wsUrl } from '../api.js'

const THREAT_HOLD_MS = 1200   // keep the alert visible briefly so it doesn't flicker frame to frame

/**
 * Low-latency detection loop.
 *
 *  video -> small canvas -> JPEG blob -> WebSocket (4-byte frame id + jpeg)
 *  server -> JSON boxes -> `latest` ref (drawn by the overlay at display refresh rate)
 *
 * Two frames may be in flight at once: while the server is running the model on frame N,
 * frame N+1 is already encoded and travelling, so network + encode time is hidden.
 * The server drops anything older than the newest frame, so a slow model can never build a backlog.
 */
export function useDetectionStream({ videoRef, running, source = 'webcam', sendWidth = 416, quality = 0.6, maxInflight = 2 }) {
  const [status, setStatus] = useState('idle') // idle | connecting | live | error
  const [message, setMessage] = useState(null)
  const [serverInfo, setServerInfo] = useState(null)
  const [metrics, setMetrics] = useState({ fps: 0, rtt: 0, rttP95: 0, infer: 0, dropped: 0 })
  const [threats, setThreats] = useState([])
  const [retry, setRetry] = useState(0)
  const latest = useRef({ detections: [], actions: [], at: 0 })

  useEffect(() => {
    if (!running) {
      setStatus('idle')
      return
    }
    let alive = true
    let retryTimer = null
    let nextId = 0
    let encoding = false
    let rvfc = null
    let raf = null
    const inflight = new Map()
    const rtts = []
    const infers = []
    const stamps = []
    let dropped = 0
    let threatRef = { list: [], at: 0, key: '' }

    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d', { alpha: false })

    setStatus('connecting')
    setMessage(null)
    const ws = new WebSocket(`${wsUrl()}?source=${source}`)

    const schedule = () => {
      const v = videoRef.current
      if (v && 'requestVideoFrameCallback' in v) rvfc = v.requestVideoFrameCallback(tick)
      else raf = requestAnimationFrame(tick)
    }

    function tick() {
      if (!alive) return
      schedule()
      const v = videoRef.current
      if (!v || v.readyState < 2 || v.videoWidth === 0 || ws.readyState !== WebSocket.OPEN) return
      const now = performance.now()
      for (const [id, t] of inflight) if (now - t > 2500) inflight.delete(id) // lost reply: free the slot
      if (encoding || inflight.size >= maxInflight) return

      const w = Math.min(sendWidth, v.videoWidth)
      canvas.width = w
      canvas.height = Math.round((v.videoHeight * w) / v.videoWidth)
      ctx.drawImage(v, 0, 0, canvas.width, canvas.height)
      const capturedAt = performance.now()
      const id = nextId++
      encoding = true
      canvas.toBlob(
        (blob) => {
          encoding = false
          if (!blob || !alive || ws.readyState !== WebSocket.OPEN) return
          const head = new ArrayBuffer(4)
          new DataView(head).setUint32(0, id)
          inflight.set(id, capturedAt)
          ws.send(new Blob([head, blob]))
        },
        'image/jpeg',
        quality
      )
    }

    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data)
      if (m.type === 'ready') {
        setServerInfo({ detector: m.detector, actions: m.actions })
        setStatus('live')
        schedule()
      } else if (m.type === 'superseded') {
        alive = false
        setStatus('error')
        setMessage('Another browser tab took over the stream.')
      } else if (m.type === 'result') {
        const now = performance.now()
        const t0 = inflight.get(m.id)
        inflight.delete(m.id)
        if (t0 !== undefined) {
          rtts.push(now - t0)
          if (rtts.length > 90) rtts.shift()
        }
        if (m.timing) {
          infers.push(m.timing.total)
          if (infers.length > 90) infers.shift()
        }
        dropped += m.dropped || 0
        stamps.push(now)
        latest.current = { detections: m.detections || [], actions: m.actions || [], at: now }

        if (m.threats && m.threats.length) {
          const key = m.threats.map((t) => `${t.event}:${t.label}`).sort().join('|')
          threatRef = { list: m.threats, at: now, key: threatRef.key }
          if (key !== threatRef.key) {
            threatRef.key = key
            setThreats(m.threats)
          }
        }
      }
    }

    ws.onerror = () => {
      if (alive) setMessage('Cannot reach the backend. Is Flask running on port 8000?')
    }
    ws.onclose = () => {
      if (!alive) return
      setStatus('error')
      retryTimer = setTimeout(() => alive && setRetry((r) => r + 1), 1500)
    }

    const publish = setInterval(() => {
      const now = performance.now()
      while (stamps.length && now - stamps[0] > 2000) stamps.shift()
      const sorted = [...rtts].sort((a, b) => a - b)
      const avg = (a) => (a.length ? a.reduce((s, x) => s + x, 0) / a.length : 0)
      setMetrics({
        fps: stamps.length / 2,
        rtt: avg(rtts),
        rttP95: sorted.length ? sorted[Math.floor(sorted.length * 0.95)] : 0,
        infer: avg(infers),
        dropped,
      })
      if (threatRef.list.length && now - threatRef.at > THREAT_HOLD_MS) {
        threatRef = { list: [], at: 0, key: '' }
        setThreats([])
      }
    }, 500)

    return () => {
      alive = false
      clearInterval(publish)
      clearTimeout(retryTimer)
      const v = videoRef.current
      if (v && rvfc != null && 'cancelVideoFrameCallback' in v) v.cancelVideoFrameCallback(rvfc)
      if (raf) cancelAnimationFrame(raf)
      ws.close()
      latest.current = { detections: [], actions: [], at: 0 }
      setThreats([])
      setStatus('idle')
    }
  }, [running, retry, source, sendWidth, quality, maxInflight, videoRef])

  return { status, message, serverInfo, metrics, threats, latest }
}
