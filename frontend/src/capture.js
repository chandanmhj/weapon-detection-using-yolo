/** Takes a photo of the current video frame with the detection boxes burned in. Returns a JPEG data URL. */
export function captureFrame(video, detections, minConf = 0) {
  const vw = video.videoWidth
  const vh = video.videoHeight
  if (!vw || !vh) return null
  const scale = Math.min(1, 960 / vw)
  const c = document.createElement('canvas')
  c.width = Math.round(vw * scale)
  c.height = Math.round(vh * scale)
  const ctx = c.getContext('2d')
  ctx.drawImage(video, 0, 0, c.width, c.height)

  ctx.font = '600 14px system-ui, sans-serif'
  ctx.textBaseline = 'middle'
  for (const d of detections || []) {
    if (d.conf < minConf) continue
    const [x1, y1, x2, y2] = d.box
    const x = x1 * c.width, y = y1 * c.height, w = (x2 - x1) * c.width, h = (y2 - y1) * c.height
    const color = d.weapon ? '#FF4A38' : d.label === 'person' ? '#7FB8D9' : '#C9D3D9'
    ctx.strokeStyle = color
    ctx.lineWidth = d.weapon ? 4 : 2
    ctx.strokeRect(x, y, w, h)
    const text = `${d.label} ${Math.round(d.conf * 100)}%`
    const tw = ctx.measureText(text).width + 10
    const ty = y - 20 < 0 ? y : y - 20
    ctx.fillStyle = color
    ctx.fillRect(x, ty, tw, 20)
    ctx.fillStyle = '#10181D'
    ctx.fillText(text, x + 5, ty + 10)
  }
  const stamp = new Date().toLocaleString()
  ctx.fillStyle = 'rgba(0,0,0,.6)'
  ctx.fillRect(0, c.height - 24, c.width, 24)
  ctx.fillStyle = '#fff'
  ctx.fillText(stamp, 8, c.height - 12)
  return c.toDataURL('image/jpeg', 0.85)
}