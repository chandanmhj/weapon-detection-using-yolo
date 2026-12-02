"""YOLO + ByteTrack wrapper tuned for low latency. Weapon model + (optional) small person model."""
import threading
import time
from pathlib import Path

import numpy as np

import config


class Detector:
    def __init__(self):
        self.lock = threading.Lock()
        self.model = None
        self.person_model = None
        self.person_cls = 0
        self.generic = False
        self.model_name = ""
        self.names = {}
        self.half = False
        self.device_label = "cpu"
        self.last_infer_ms = None
        self._frame_i = 0
        self._last_persons = []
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

        # The weapon model usually has no 'person' class -> load a small COCO model just for people.
        has_person = "person" in [str(n).lower() for n in self.names.values()]
        if config.PERSON_MODEL and not has_person:
            self.person_model = YOLO(config.PERSON_MODEL, task="detect")
            pn = self.person_model.names
            pn = pn if isinstance(pn, dict) else dict(enumerate(pn))
            self.person_cls = next((i for i, n in pn.items() if str(n).lower() == "person"), 0)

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
            if self.person_model is not None:
                self._run_person(dummy, track=False)

    # --------------------------------------------------------------- tracker
    @staticmethod
    def _reset(model):
        p = getattr(model, "predictor", None)
        trackers = getattr(p, "trackers", None)
        if trackers:
            for t in trackers:
                t.reset()
        else:
            model.predictor = None

    def reset_tracker(self):
        with self.lock:
            self._reset(self.model)
            if self.person_model is not None:
                self._reset(self.person_model)
            self._frame_i, self._last_persons = 0, []

    # ------------------------------------------------------------- inference
    def _device_kw(self):
        return {"device": config.DEVICE} if config.DEVICE else {}

    def _run(self, bgr, track=True):
        kw = dict(imgsz=config.IMGSZ, conf=min(config.GUN_CONF, config.KNIFE_CONF, config.PERSON_CONF, config.DEFAULT_CONF),
                  iou=config.IOU, verbose=False, half=self.half, **self._device_kw())
        if track:
            return self.model.track(bgr, persist=True, tracker="bytetrack.yaml", **kw)[0]
        return self.model.predict(bgr, **kw)[0]

    def _run_person(self, bgr, track=True):
        kw = dict(imgsz=config.PERSON_IMGSZ, conf=config.PERSON_CONF, iou=config.IOU, classes=[self.person_cls],
                  verbose=False, half=self.half, **self._device_kw())
        if track:
            return self.person_model.track(bgr, persist=True, tracker="bytetrack.yaml", **kw)[0]
        return self.person_model.predict(bgr, **kw)[0]

    def _min_conf(self, label):
        if label in config.GUN_LIKE:
            return config.GUN_CONF
        if label == "knife":
            return config.KNIFE_CONF if not self.generic else config.DEFAULT_CONF
        if label == "person":
            return config.PERSON_CONF
        return config.DEFAULT_CONF

    def _parse(self, r, names, is_person_model=False):
        """Result -> list of dicts with NORMALISED xyxy boxes (resolution independent)."""
        b = r.boxes
        if b is None or len(b) == 0:
            return []
        xyxyn = b.xyxyn.cpu().numpy()
        conf = b.conf.cpu().numpy()
        cls = b.cls.cpu().numpy().astype(int)
        ids = b.id.cpu().numpy().astype(int) if b.id is not None else [None] * len(cls)
        out = []
        for box, c, k, tid in zip(xyxyn, conf, cls, ids):
            label = "person" if is_person_model else str(names.get(int(k), k)).lower()
            if c < self._min_conf(label):
                continue
            weapon = (not is_person_model) and label in (config.GENERIC_WEAPON_CLASSES if self.generic else config.WEAPON_CLASSES)
            out.append({
                "label": label, "conf": round(float(c), 3),
                "box": [round(float(v), 4) for v in box],
                "track": int(tid) if tid is not None else None,
                "weapon": weapon,
            })
        return out

    def infer(self, bgr):
        t0 = time.perf_counter()
        with self.lock:
            dets = self._parse(self._run(bgr), self.names)
            if self.person_model is not None:
                self._frame_i += 1
                if (self._frame_i - 1) % config.PERSON_EVERY == 0:      # on skipped frames reuse the last boxes
                    self._last_persons = self._parse(self._run_person(bgr), None, is_person_model=True)
                dets = dets + self._last_persons
        self.last_infer_ms = (time.perf_counter() - t0) * 1000
        return dets

    def info(self):
        classes = list(self.names.values()) + (["person"] if self.person_model is not None else [])
        return {
            "model": self.model_name, "generic_fallback": self.generic, "classes": classes,
            "person_model": Path(config.PERSON_MODEL).name if self.person_model is not None else None,
            "imgsz": config.IMGSZ, "device": self.device_label, "fp16": self.half,
            "last_infer_ms": round(self.last_infer_ms, 1) if self.last_infer_ms else None,
            "warning": ("Custom weights not found - using generic COCO model. It cannot detect guns, and its 'knife' "
                        "detections are unvalidated demo flags. Put your trained weights at SV_MODEL_PATH.") if self.generic else None,
        }