import { useEffect, useState } from 'react'

/** Attaches a webcam stream or an uploaded video file to the <video> element. */
export function useMediaSource(videoRef, { kind, file, active }) {
  const [ready, setReady] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    const video = videoRef.current
    if (!active || !video) return
    let stream = null
    let objectUrl = null
    let cancelled = false
    setError(null)
    setReady(false)

    async function start() {
      try {
        if (kind === 'webcam') {
          stream = await navigator.mediaDevices.getUserMedia({
            video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } },
            audio: false,
          })
          if (cancelled) return stream.getTracks().forEach((t) => t.stop())
          video.srcObject = stream
          video.loop = false
        } else {
          if (!file) throw new Error('Choose a video file first.')
          objectUrl = URL.createObjectURL(file)
          video.srcObject = null
          video.src = objectUrl
          video.loop = true
        }
        video.muted = true
        await video.play()
        if (!cancelled) setReady(true)
      } catch (e) {
        if (!cancelled) {
          setError(
            e.name === 'NotAllowedError'
              ? 'Camera permission was blocked. Allow camera access in the browser and try again.'
              : e.name === 'NotFoundError'
              ? 'No camera found on this device.'
              : e.message
          )
        }
      }
    }
    start()

    return () => {
      cancelled = true
      setReady(false)
      stream?.getTracks().forEach((t) => t.stop())
      if (objectUrl) URL.revokeObjectURL(objectUrl)
      video.pause()
      video.srcObject = null
      video.removeAttribute('src')
      video.load()
    }
  }, [videoRef, kind, file, active])

  return { ready, error }
}
