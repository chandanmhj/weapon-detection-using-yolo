"""SmartVision (Flask backend).

Real-time path:  browser webcam/video -> JPEG over WebSocket -> YOLO+ByteTrack -> JSON boxes back.
The browser keeps showing its own live video and just draws the boxes on top, so the picture
itself never waits on the network or the model. Only the boxes lag (by ~one inference).

Latency rules baked in:
  * the server only ever processes the NEWEST frame; older queued frames are dropped
  * frames are small JPEGs; results are tiny JSON (normalised boxes)
  * all slow work (DB, snapshot, ntfy) runs on a worker pool, never in the inference loop
"""
import itertools
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_sock import Sock

import config
import db
import notifier
from actions import ActionRecognizer
from detector import Detector
from threats import Confirmer, Deduper, evaluate

app = Flask(__name__, static_folder="static", static_url_path="/static")
CORS(app)
sock = Sock(app)

detector = Detector()
actions = ActionRecognizer()
pool = ThreadPoolExecutor(max_workers=2)       # persistence / snapshots / notifications

_stream_ids = itertools.count(1)
_active = {"id": 0}                            # one live stream owns the tracker at a time
config.ALERTS_DIR.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------ REST ----
@app.get("/api/health")
def health():
    return jsonify({
        "backend": "ok", "database": "ok" if db.ok() else "error",
        "detector": detector.info(), "actions": actions.info(),
        "notifications": notifier.status(detector.generic),
    })


@app.get("/api/incidents")
def incidents():
    limit = max(1, min(int(request.args.get("limit", 50)), 200))
    return jsonify(db.list_incidents(limit))


@app.get("/api/incidents/summary")
def incidents_summary():
    return jsonify(db.summary())


@app.get("/api/notifications/status")
def notif_status():
    return jsonify(notifier.status(detector.generic))


@app.post("/api/notifications/test")
def notif_test():
    return jsonify(notifier.send_test())


# --------------------------------------------------- incident side effects ----
def _handle_incident(frame, dets, inc):
    """Runs on the worker pool: snapshot -> DB -> ntfy. Never blocks inference."""
    try:
        snap = frame.copy()
        h, w = snap.shape[:2]
        for d in dets:
            x1, y1, x2, y2 = (int(d["box"][0] * w), int(d["box"][1] * h), int(d["box"][2] * w), int(d["box"][3] * h))
            col = (40, 50, 220) if d.get("weapon") else (180, 140, 60)
            cv2.rectangle(snap, (x1, y1), (x2, y2), col, 2)
            cv2.putText(snap, f"{d['label']} {d['conf']:.2f}", (x1, max(y1 - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1, cv2.LINE_AA)
        name = f"{int(inc['ts'])}_{inc['idem_key'][:8]}.jpg"
        cv2.imwrite(str(config.ALERTS_DIR / name), snap, [cv2.IMWRITE_JPEG_QUALITY, 85])
        inc["snapshot"] = f"/static/alerts/{name}"
        inc_id = db.add_incident(inc)
        if inc_id:                              # None = duplicate retry, nothing more to do
            db.set_notify_status(inc_id, notifier.send_incident(inc, detector.generic))
    except Exception as e:                      # never let a side-effect crash the stream
        app.logger.error("incident handling failed: %s", e)


# ------------------------------------------------------------- WebSocket ----
@sock.route("/ws/detect")
def detect_ws(ws):
    me = next(_stream_ids)
    _active["id"] = me                          # newest connection wins; older one is closed
    detector.reset_tracker()
    actions.reset()
    confirmer = Confirmer()
    deduper = Deduper()
    source = request.args.get("source", "webcam")
    ws.send(json.dumps({"type": "ready", "detector": detector.info(), "actions": actions.info()}))

    while True:
        msg = ws.receive()                      # blocks until a frame arrives
        dropped = 0
        while True:                             # drain: keep ONLY the newest frame
            nxt = ws.receive(timeout=0)
            if nxt is None:
                break
            if isinstance(nxt, (bytes, bytearray)):
                if isinstance(msg, (bytes, bytearray)):
                    dropped += 1
                msg = nxt
            elif nxt == "ping":
                ws.send(json.dumps({"type": "pong"}))
        if isinstance(msg, str):
            if msg == "ping":
                ws.send(json.dumps({"type": "pong"}))
            continue
        if _active["id"] != me:
            ws.send(json.dumps({"type": "superseded"}))
            ws.close()
            return

        t0 = time.perf_counter()
        fid = int.from_bytes(msg[:4], "big")
        frame = cv2.imdecode(np.frombuffer(msg, np.uint8, offset=4), cv2.IMREAD_COLOR)
        if frame is None:
            ws.send(json.dumps({"type": "result", "id": fid, "error": "bad_frame", "detections": [], "threats": []}))
            continue
        t1 = time.perf_counter()

        dets = detector.infer(frame)
        t2 = time.perf_counter()

        acts = actions.update(frame, dets)
        t3 = time.perf_counter()

        threats = confirmer.filter(evaluate(dets, acts, detector.generic))
        for inc in deduper.new_incidents(threats, source):
            pool.submit(_handle_incident, frame, dets, inc)

        ws.send(json.dumps({
            "type": "result", "id": fid, "detections": dets, "actions": acts,
            "threats": [{k: t[k] for k in ("level", "event", "label", "conf", "track", "box") if k in t} for t in threats],
            "dropped": dropped,
            "timing": {"decode": round((t1 - t0) * 1000, 1), "infer": round((t2 - t1) * 1000, 1),
                       "action": round((t3 - t2) * 1000, 1), "total": round((time.perf_counter() - t0) * 1000, 1)},
        }, separators=(",", ":")))


if __name__ == "__main__":
    print(f"SmartVision backend on http://{config.HOST}:{config.PORT}  |  model: {detector.model_name}  "
          f"|  device: {detector.device_label}  |  imgsz: {config.IMGSZ}")
    # threaded dev server is fine for one camera; for production see README (gunicorn gthread, 1 worker).
    app.run(host=config.HOST, port=config.PORT, threaded=True, debug=False)
