"""Optional phone alerts (ntfy and/or Telegram). Always runs OFF the inference thread."""
import time
from pathlib import Path

import requests

import config


def _channels():
    ch = []
    if config.NTFY_TOPIC:
        ch.append("ntfy")
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        ch.append("telegram")
    return ch


def status(generic_model: bool) -> dict:
    channels = _channels()
    blocking = None
    if generic_model:
        blocking = "generic_model"        # COCO fallback cannot validate weapon alerts
    elif not config.ALERTS_ENABLED:
        blocking = "alerts_disabled"
    elif not channels:
        blocking = "no_channel"
    return {
        "channels": channels,              # names only - tokens / topics are never exposed
        "enabled": config.ALERTS_ENABLED,
        "topic_configured": "ntfy" in channels,
        "telegram_configured": "telegram" in channels,
        "generic_model": generic_model,
        "blocking_reason": blocking,
        "can_send": blocking is None,
    }


def _retry(fn) -> bool:
    for attempt in range(config.ALERT_RETRIES):
        try:
            if fn():
                return True
        except requests.RequestException:      # deliberately not printed: the message can contain the bot token
            pass
        time.sleep(min(0.5 * (2 ** attempt), 2.0))
    return False


def _ntfy(title, message, priority, tags) -> bool:
    url = f"{config.NTFY_SERVER.rstrip('/')}/{config.NTFY_TOPIC}"
    headers = {"Title": title, "Priority": priority, "Tags": tags}
    r = requests.post(url, data=message.encode("utf-8"), headers=headers, timeout=4)
    return 200 <= r.status_code < 300


def _telegram(text, photo_path=None) -> bool:
    base = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"
    if photo_path and Path(photo_path).exists():
        with open(photo_path, "rb") as f:
            r = requests.post(f"{base}/sendPhoto", data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": text[:1000]},
                              files={"photo": f}, timeout=10)
    else:
        r = requests.post(f"{base}/sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": text}, timeout=6)
    return 200 <= r.status_code < 300


def _dispatch(title, message, priority, tags, photo_path=None):
    """Send on every configured channel. Returns {channel: bool}."""
    out = {}
    channels = _channels()
    if "ntfy" in channels:
        out["ntfy"] = _retry(lambda: _ntfy(title, message, priority, tags))
    if "telegram" in channels:
        out["telegram"] = _retry(lambda: _telegram(f"{title}\n{message}", photo_path))
    return out


def send_incident(inc: dict, generic_model: bool) -> str:
    st = status(generic_model)
    if not st["can_send"]:
        return "blocked_" + st["blocking_reason"]
    snap = inc.get("snapshot")
    photo = (config.ALERTS_DIR / Path(snap).name) if snap else None
    res = _dispatch(f"SmartVision: {inc['event'].replace('_', ' ')}",
                    f"{inc.get('label', '')} {int((inc.get('confidence') or 0) * 100)}% - {inc.get('details', '')}",
                    "urgent" if inc["level"] == "critical" else "high", "rotating_light", photo)
    return "sent" if any(res.values()) else "failed"


def send_test() -> dict:
    channels = _channels()
    if not (config.ALERTS_ENABLED and channels):
        return {"ok": False, "reason": "alerts disabled or no channel configured"}
    res = _dispatch("SmartVision test", "Transport test - not a detection.", "default", "white_check_mark")
    return {"ok": any(res.values()), "results": res,
            "reason": None if any(res.values()) else "no channel returned success"}