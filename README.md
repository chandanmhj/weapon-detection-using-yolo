# SmartVision - React + Flask rebuild

Real-time weapon / threat detection. Same techniques as the original (YOLO11 detector, ByteTrack
tracking, MediaPipe pose + LSTM action recognition, SQLite incidents, ntfy phone alerts), rebuilt as
a **React** front end and a **Flask** back end, with the video path redesigned for low latency.

## Run it

```bash
./start.sh            # Linux / macOS      (Windows: start.bat)
# open http://localhost:5173
```

Manual: `cd backend && pip install -r requirements.txt && python app.py`, then
`cd frontend && npm install && npm run dev`.
Needs Python 3.10+ and Node 18+. Use `localhost` (browsers only allow the camera on localhost or https).

### Model weights (important)
Put your trained weights at `backend/models/yolo11s_fine_tune_v3.pt` (or set `SV_MODEL_PATH`).
Without them the app falls back to generic `yolo11s.pt` (COCO) and says so in the System panel.
**COCO cannot detect guns**, so weapon alerts are deliberately disabled in that mode.
Class names are read from the weights; weapon classes are set with `SV_WEAPON_CLASSES`
(default `gun,pistol,handgun,rifle,knife`) - make sure they match your model's class names.

## Why it is fast

| Original (Streamlit) | This build |
|---|---|
| Annotated frames sent back as images | Browser keeps showing **its own live video**; only tiny JSON boxes come back and are drawn on a canvas overlay. Video never waits on the model. |
| Frame queue can build up | Server keeps **only the newest frame**; stale ones are dropped (`dropped` counter in the UI) |
| One frame at a time | Two frames in flight: frame N+1 is encoded and travelling while N is being inferred |
| Slow work in the loop | Snapshot, DB write and ntfy run on a worker pool, never in the inference loop |
| Cold first frames | Model is warmed up at start |
| Full-size frames | Client downsizes to 416 px wide, JPEG quality 0.6 (~15-25 KB/frame) |

Boxes are normalised (0-1), so the overlay is resolution independent.

### Tuning (env vars in `backend/.env.example`)
- `SV_IMGSZ`: 320 fastest / 416 balanced / 640 most accurate.
- CPU only? `python export_model.py openvino` (Intel) or `onnx`, then set `SV_MODEL_PATH` to the exported file.
- NVIDIA GPU: FP16 is enabled automatically; `python export_model.py engine` for TensorRT.
- UI "Frame size sent to server" trades detail for speed on the network side.
- The Latency panel shows frame-to-boxes time, 95th percentile, and server work, so you can see what each change does.

## Layout
```
backend/   app.py (REST + WebSocket)  detector.py (YOLO+ByteTrack)  actions.py (pose+LSTM, optional)
           threats.py (rules, de-dupe)  db.py (SQLite)  notifier.py (ntfy)  config.py  export_model.py
frontend/  src/hooks/useDetectionStream.js (capture + WebSocket loop)   src/components/*   src/App.jsx
```
REST: `/api/health`, `/api/incidents`, `/api/incidents/summary`, `/api/notifications/status`, `POST /api/notifications/test`.
WebSocket: `/ws/detect` (client sends 4-byte frame id + JPEG; server replies JSON detections/threats/timing).

## Phone alerts (optional)
`SV_ALERTS_ENABLED=true` and `SV_NTFY_TOPIC=<private-topic>`. Incidents are always stored; alerts are
blocked for the generic fallback model. Test with `POST /api/notifications/test`.

## Production
`pip install gunicorn` then `gunicorn -k gthread --threads 8 -w 1 -b 0.0.0.0:8000 app:app`
(keep **one** worker - tracker state lives in the process). `npm run build` and serve `frontend/dist`
behind a proxy that forwards `/api`, `/static` and `/ws` to Flask, over HTTPS.

## Known limits
- **One live stream at a time.** ByteTrack state is global; a new browser tab takes over and the old one is told so.
- **Action recognition (fighting/shooting) is off until you add** `models/pose_landmarker_lite.task`,
  `models/lstm_action_recognition_pro_v2.pth` and `pip install mediapipe`. The LSTM class in `actions.py`
  assumes a 2-layer bidirectional LSTM (hidden 128); if your checkpoint differs the System panel shows the
  load error and you adjust `ActionLSTM`. It costs extra latency per person, so it is capped by `SV_MAX_POSE_PERSONS`.
- Simplified from the original: the multi-step validation-report / operator-approval gating, Telegram/email
  notifiers and the training/dataset dashboard pages were not ported. Training scripts stay in the original repo.
