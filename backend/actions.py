"""Optional action recognition: MediaPipe pose on person crops -> BiLSTM over 30 frames.

Only activates when mediapipe, the pose .task file and a compatible LSTM checkpoint exist.
Otherwise it reports 'unavailable' and costs nothing.
"""
from collections import defaultdict, deque

import numpy as np

import config


class ActionRecognizer:
    def __init__(self):
        self.available = False
        self.reason = "disabled"
        self.landmarker = None
        self.model = None
        self.buffers = defaultdict(lambda: deque(maxlen=config.SEQ_LEN))
        if not config.ACTIONS_ENABLED:
            return
        try:
            self._load()
            self.available, self.reason = True, "ok"
        except Exception as e:                      # missing files / incompatible checkpoint
            self.reason = f"{type(e).__name__}: {e}"

    def _load(self):
        if not config.POSE_MODEL.exists():
            raise FileNotFoundError(f"pose model missing: {config.POSE_MODEL.name}")
        if not config.ACTION_MODEL.exists():
            raise FileNotFoundError(f"LSTM checkpoint missing: {config.ACTION_MODEL.name}")
        import mediapipe as mp
        import torch
        import torch.nn as nn
        from mediapipe.tasks import python as mp_py
        from mediapipe.tasks.python import vision

        self._mp = mp
        opts = vision.PoseLandmarkerOptions(
            base_options=mp_py.BaseOptions(model_asset_path=str(config.POSE_MODEL)),
            running_mode=vision.RunningMode.IMAGE, num_poses=1)
        self.landmarker = vision.PoseLandmarker.create_from_options(opts)

        ckpt = torch.load(str(config.ACTION_MODEL), map_location="cpu")
        cfg = ckpt.get("config", {}) if isinstance(ckpt, dict) else {}
        state = ckpt.get("state_dict") or ckpt.get("model_state_dict") or ckpt

        class ActionLSTM(nn.Module):
            def __init__(self, inp=132, hidden=128, layers=2, dropout=0.3, n_cls=3):
                super().__init__()
                self.lstm = nn.LSTM(inp, hidden, layers, batch_first=True, bidirectional=True,
                                    dropout=dropout if layers > 1 else 0.0)
                self.fc = nn.Linear(hidden * 2, n_cls)

            def forward(self, x):
                out, _ = self.lstm(x)
                return self.fc(out[:, -1, :])

        m = ActionLSTM(hidden=cfg.get("hidden_size", 128), layers=cfg.get("num_layers", 2),
                       dropout=cfg.get("dropout", 0.3), n_cls=len(config.ACTION_CLASSES))
        m.load_state_dict(state, strict=True)       # raises if your checkpoint layout differs -> adapt ActionLSTM
        m.eval()
        self.model, self._torch = m, torch

    def reset(self):
        self.buffers.clear()

    def _pose_vector(self, bgr, box):
        h, w = bgr.shape[:2]
        x1, y1, x2, y2 = int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)
        crop = bgr[max(y1, 0):y2, max(x1, 0):x2]
        if crop.size == 0:
            return None
        rgb = np.ascontiguousarray(crop[:, :, ::-1])
        res = self.landmarker.detect(self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb))
        if not res.pose_landmarks:
            return None
        v = [c for l in res.pose_landmarks[0] for c in (l.x, l.y, l.z, l.visibility)]
        return np.asarray(v, dtype=np.float32) if len(v) == 132 else None

    def update(self, bgr, dets):
        """Feed this frame's persons; returns action predictions for tracks with a full window."""
        if not self.available:
            return []
        persons = [d for d in dets if d["label"] == "person" and d.get("track") is not None]
        persons.sort(key=lambda d: (d["box"][2] - d["box"][0]) * (d["box"][3] - d["box"][1]), reverse=True)
        out = []
        for p in persons[:config.MAX_POSE_PERSONS]:
            tid = p["track"]
            vec = self._pose_vector(bgr, p["box"])
            if vec is None:
                self.buffers[tid].clear()           # a gap breaks the consecutive sequence
                continue
            self.buffers[tid].append(vec)
            if len(self.buffers[tid]) < config.SEQ_LEN:
                continue
            with self._torch.no_grad():
                x = self._torch.from_numpy(np.stack(self.buffers[tid]))[None]
                probs = self._torch.softmax(self.model(x), dim=1)[0].numpy()
            k = int(probs.argmax())
            out.append({"label": config.ACTION_CLASSES[k], "conf": round(float(probs[k]), 3),
                        "track": tid, "box": p["box"]})
        return out

    def info(self):
        return {"available": self.available, "reason": self.reason}
