"""Optional phone alerts through ntfy. Always runs OFF the inference thread."""
import requests

import config


def status(generic_model: bool) -> dict:
    blocking = None
    if generic_model:
        blocking = "generic_model"        # COCO fallback cannot validate weapon alerts
    elif not config.ALERTS_ENABLED:
        blocking = "alerts_disabled"
    elif not config.NTFY_TOPIC:
        blocking = "no_topic"
    return {
        "transport": "ntfy",
        "enabled": config.ALERTS_ENABLED,
        "topic_configured": bool(config.NTFY_TOPIC),   # never expose the topic itself
        "generic_model": generic_model,
        "blocking_reason": blocking,
        "can_send": blocking is None,
    }


def _post(title: str, message: str, priority: str, tags: str) -> bool:
    url = f"{config.NTFY_SERVER.rstrip('/')}/{config.NTFY_TOPIC}"
    headers = {"Title": title, "Priority": priority, "Tags": tags}
    for attempt in range(config.ALERT_RETRIES):
        try:
            r = requests.post(url, data=message.encode("utf-8"), headers=headers, timeout=4)
            if 200 <= r.status_code < 300:
                return True
        except requests.RequestException:
            pass
        # tiny exponential backoff (0.5s, 1s, 2s ... capped) - we are on a worker thread
        import time
        time.sleep(min(0.5 * (2 ** attempt), 2.0))
    return False


def send_incident(inc: dict, generic_model: bool) -> str:
    st = status(generic_model)
    if not st["can_send"]:
        return "blocked_" + st["blocking_reason"]
    pr = "urgent" if inc["level"] == "critical" else "high"
    ok = _post(f"SmartVision: {inc['event'].replace('_', ' ')}",
               f"{inc.get('label', '')} {int((inc.get('confidence') or 0) * 100)}% - {inc.get('details', '')}",
               pr, "rotating_light")
    return "sent" if ok else "failed"


def send_test() -> dict:
    if not (config.NTFY_TOPIC and config.ALERTS_ENABLED):
        return {"ok": False, "reason": "alerts disabled or topic not configured"}
    ok = _post("SmartVision test", "Transport test - not a detection.", "default", "white_check_mark")
    return {"ok": ok, "reason": None if ok else "ntfy did not return 2xx"}
