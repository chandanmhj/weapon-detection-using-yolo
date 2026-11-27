"""YOLO + ByteTrack wrapper tuned for low latency."""
import threading
import time
from pathlib import Path

import numpy as np

import config


class Detector:
    def __init__(self):
        self.lock = threading.Lock()
        self.model = None
        self.generic = False
        self.model_name = ""
        self.names = {}
        self.half = False
        self.device_label = "cpu"
        self.load_error = None
        self.last_infer_ms = None
        self._load()

    # ------------------------------------------------------------------ load
    def _load(self):
        from ultralytics import YOLO

        custom = Path(config.MODEL_PATH)
        if custom.exists():
            target, self.generic = str(custom), False
        else:
            target, self.generic = config.FALLBACK_MODEL, True   # auto-downloads yolo11s.pt once
        self.model = YOLO(target, task="detect")
        self.model_name = Path(target).name
        self.names = self.model.names if isinstance(self.model.names, dict) else dict(enumerate(self.model.names))

        # FP16 only helps on CUDA, and only for native .pt weights
        try:
            import torch
            on_cuda = (config.DEVICE in ("", "0", "cuda") or config.DEVICE.isdigit()) and torch.cuda.is_available()
            self.half = bool(on_cuda and target.endswith(".pt"))
            self.device_label = "cuda" if on_cuda else ("mps" if config.DEVICE == "mps" else "cpu")
        except Exception:
            self.half, self.device_label = False, "cpu"
        self._warmup()

    def _warmup(self):
        dummy = np.zeros((config.IMGSZ, config.IMGSZ, 3), dtype=np.uint8)
        for _ in range(3):                      # first calls are slow (graph build, allocators)
            self._run(dummy, track=False)

    # --------------------------------------------------------------- tracker
    def reset_tracker(self):
        with self.lock:
            p = getattr(self.model, "predictor", None)
            trackers = getattr(p, "trackers", None)
            if trackers:
                for t in trackers:
                    t.reset()
            else:
                self.model.predictor = None

    # ------------------------------------------------------------- inference
    def _run(self, bgr, track=True):
        kw = dict(imgsz=config.IMGSZ, conf=min(config.GUN_CONF, config.KNIFE_CONF, config.PERSON_CONF, config.DEFAULT_CONF),
                  iou=config.IOU, verbose=False, half=self.half)
        if config.DEVICE:
            kw["device"] = config.DEVICE
        if track:
            return self.model.track(bgr, persist=True, tracker="bytetrack.yaml", **kw)[0]
        return self.model.predict(bgr, **kw)[0]

    def _min_conf(self, label):
        if label in config.GUN_LIKE:
            return config.GUN_CONF
        if label == "knife":
            return config.KNIFE_CONF if not self.generic else config.DEFAULT_CONF
        if label == "person":
            return config.PERSON_CONF
        return config.DEFAULT_CONF

    def infer(self, bgr):
        """Returns list of dicts with NORMALISED xyxy boxes (resolution independent)."""
        t0 = time.perf_counter()
        with self.lock:
            r = self._run(bgr)
        self.last_infer_ms = (time.perf_counter() - t0) * 1000
        b = r.boxes
        if b is None or len(b) == 0:
            return []
        xyxyn = b.xyxyn.cpu().numpy()
        conf = b.conf.cpu().numpy()
        cls = b.cls.cpu().numpy().astype(int)
        ids = b.id.cpu().numpy().astype(int) if b.id is not None else [None] * len(cls)
        out = []
        for box, c, k, tid in zip(xyxyn, conf, cls, ids):
            label = str(self.names.get(int(k), k)).lower()
            if c < self._min_conf(label):
                continue
            out.append({
                "label": label, "conf": round(float(c), 3),
                "box": [round(float(v), 4) for v in box],
                "track": int(tid) if tid is not None else None,
                "weapon": label in (config.GENERIC_WEAPON_CLASSES if self.generic else config.WEAPON_CLASSES),
            })
        return out

    def info(self):
        return {
            "model": self.model_name, "generic_fallback": self.generic, "classes": list(self.names.values()),
            "imgsz": config.IMGSZ, "device": self.device_label, "fp16": self.half,
            "last_infer_ms": round(self.last_infer_ms, 1) if self.last_infer_ms else None,
            "warning": ("Custom weights not found - using generic COCO model. It cannot detect guns, and its 'knife' "
                    "detections are unvalidated demo flags. Put your trained weights at SV_MODEL_PATH.") if self.generic else None,
        }
