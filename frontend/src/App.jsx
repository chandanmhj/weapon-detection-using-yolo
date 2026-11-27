import { useEffect, useRef, useState } from 'react'
import { getHealth, getIncidents, getSummary } from './api.js'
import { useMediaSource } from './hooks/useMediaSource.js'
import { useDetectionStream } from './hooks/useDetectionStream.js'
import LiveStage from './components/LiveStage.jsx'
import StatusStrip from './components/StatusStrip.jsx'
import Metrics from './components/Metrics.jsx'
import Incidents from './components/Incidents.jsx'
import SystemPanel from './components/SystemPanel.jsx'
import Captures from './components/Captures.jsx'
import { captureFrame } from './capture.js'

export default function App() {
  const videoRef = useRef(null)
  const [kind, setKind] = useState('webcam')
  const [file, setFile] = useState(null)
  const [active, setActive] = useState(false)
  const [minConf, setMinConf] = useState(0.35)
  const [sendWidth, setSendWidth] = useState(416)
  const [health, setHealth] = useState(null)
  const [incidents, setIncidents] = useState([])
  const [summary, setSummary] = useState(null)
  const [captures, setCaptures] = useState([])
  const lastCapture = useRef(0)
  const media = useMediaSource(videoRef, { kind, file, active })
  const stream = useDetectionStream({
    videoRef,
    running: active && media.ready,
    source: kind,
    sendWidth,
  })
    // Photograph the frame the moment a (confirmed) threat appears. At most one photo every 2.5 s.
  useEffect(() => {
    if (!stream.threats.length) return
    const now = Date.now()
    const video = videoRef.current
    if (!video || now - lastCapture.current < 2500) return
    const img = captureFrame(video, stream.latest.current.detections, minConf)
    if (!img) return
    lastCapture.current = now
    const t = stream.threats[0]
    setCaptures((c) => [{ id: now, img, label: t.label, event: t.event, conf: t.conf, at: now }, ...c].slice(0, 8))
  }, [stream.threats]) // eslint-disable-line react-hooks/exhaustive-deps

  // Poll light REST data. Fast poll while a threat is on screen so the list updates promptly.
  useEffect(() => {
    let alive = true
    const load = async () => {
      try {
        const [h, i, s] = await Promise.all([getHealth(), getIncidents(12), getSummary()])
        if (alive) { setHealth(h); setIncidents(i); setSummary(s) }
      } catch {
        if (alive) setHealth(null)
      }
    }
    load()
    const t = setInterval(load, stream.threats.length ? 1500 : 5000)
    return () => { alive = false; clearInterval(t) }
  }, [stream.threats.length])

  const canStart = kind === 'webcam' || !!file
  const idleText = !active
    ? kind === 'webcam' ? 'Camera is off' : file ? 'Press Start to analyse this video' : 'Choose a video file to analyse'
    : media.error ? media.error : !media.ready ? 'Opening source...' : null

  return (
    <div className="app">
      <header className="top">
        <h1>SmartVision</h1>
        <span className={`dot dot--${health ? 'on' : 'off'}`} title={health ? 'Backend connected' : 'Backend offline'} />
        <span className="top__state">{health ? 'Backend connected' : 'Backend offline'}</span>
      </header>

      <main className="layout">
        <div className="main-col">
          <StatusStrip status={stream.status} threats={stream.threats} message={stream.message} />
          <div className="stage-row">
            <LiveStage videoRef={videoRef} latest={stream.latest} minConf={minConf} alert={stream.threats.length > 0} idle={idleText} />
            <Captures items={captures} onClear={() => setCaptures([])} />
          </div>

          <div className="controls">
            <div className="seg" role="group" aria-label="Video source">
              <button className={kind === 'webcam' ? 'on' : ''} disabled={active} onClick={() => setKind('webcam')}>Webcam</button>
              <button className={kind === 'file' ? 'on' : ''} disabled={active} onClick={() => setKind('file')}>Video file</button>
            </div>

            {kind === 'file' && (
              <label className="file">
                <input type="file" accept="video/*" disabled={active} onChange={(e) => setFile(e.target.files?.[0] || null)} />
                <span>{file ? file.name : 'Choose video'}</span>
              </label>
            )}

            <button className={`go ${active ? 'go--stop' : ''}`} disabled={!active && !canStart} onClick={() => setActive((a) => !a)}>
              {active ? 'Stop' : 'Start detection'}
            </button>
          </div>

          <div className="tuning">
            <label>
              Show detections above {Math.round(minConf * 100)}%
              <input type="range" min="0.1" max="0.9" step="0.05" value={minConf} onChange={(e) => setMinConf(+e.target.value)} />
            </label>
            <label>
              Frame size sent to server
              <select value={sendWidth} onChange={(e) => setSendWidth(+e.target.value)} disabled={active}>
                <option value={320}>320 px, fastest</option>
                <option value={416}>416 px, balanced</option>
                <option value={640}>640 px, most detail</option>
              </select>
            </label>
          </div>
        </div>

        <aside className="rail">
          <Metrics m={stream.metrics} />
          <Incidents items={incidents} summary={summary} />
          <SystemPanel health={health} />
        </aside>
      </main>
    </div>
  )
}
