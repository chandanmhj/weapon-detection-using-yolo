"""Rule engine: detections (+ optional actions) -> threats -> confirmed threats -> de-duplicated incidents."""
import hashlib
import time
from collections import deque

import config


def _center_in(inner, outer):
    cx, cy = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    return outer[0] <= cx <= outer[2] and outer[1] <= cy <= outer[3]


def evaluate(dets, actions, generic_model):
    """Threat candidates visible in THIS frame (not yet confirmed)."""
    threats = []
    persons = [d for d in dets if d["label"] == "person"]
    prefix = "unvalidated_" if generic_model else ""      # generic COCO flags are demo-only
    for d in dets:
        if not d.get("weapon"):
            continue
        gun = d["label"] in config.GUN_LIKE
        holder = next((p for p in persons if _center_in(d["box"], p["box"])), None)
        threats.append({
            "level": "critical" if gun else "high",
            "event": f"{prefix}{'firearm' if gun else d['label']}_detected",
            "label": d["label"], "conf": d["conf"], "track": d.get("track"), "box": d["box"],
            "details": f"{d['label']} near person #{holder['track']}" if holder and holder.get("track") is not None else d["label"],
        })
    for a in actions:
        if a["label"] in ("fighting", "shooting") and a["conf"] >= config.ACTION_CONF:
            threats.append({
                "level": "critical" if a["label"] == "shooting" else "high",
                "event": f"{a['label']}_detected", "label": a["label"], "conf": a["conf"],
                "track": a.get("track"), "box": a.get("box"), "details": f"action: {a['label']}",
            })
    return threats


class Confirmer:
    """Cuts one-frame false positives. Call filter() on EVERY frame (even with no threats)."""

    def __init__(self, window=config.CONFIRM_WINDOW, need=config.CONFIRM_MIN, instant=config.CONFIRM_INSTANT_CONF):
        self.hist = deque(maxlen=max(window, 1))
        self.need = need
        self.instant = instant

    def filter(self, threats):
        self.hist.append({f"{t['event']}:{t['label']}" for t in threats})
        out = []
        for t in threats:
            key = f"{t['event']}:{t['label']}"
            seen = sum(key in frame for frame in self.hist)
            if t["conf"] >= self.instant or seen >= self.need:
                out.append(t)
        return out


class Deduper:
    """One incident per (event, label, track) per cooldown window."""

    def __init__(self, cooldown=config.COOLDOWN_S):
        self.cooldown = cooldown
        self.last = {}

    def new_incidents(self, threats, source):
        now = time.time()
        out = []
        for t in threats:
            key = (t["event"], t["label"], t.get("track"))
            if now - self.last.get(key, 0) < self.cooldown:
                continue
            self.last[key] = now
            window = int(now // self.cooldown)
            idem = hashlib.sha1(f"{source}|{key}|{window}".encode()).hexdigest()
            out.append({
                "ts": now, "level": t["level"], "event": t["event"], "label": t["label"],
                "confidence": t["conf"], "track_id": t.get("track"), "source": source,
                "details": t.get("details", ""), "idem_key": idem,
            })
        return out