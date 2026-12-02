"""All tunables in one place. Override with environment variables."""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent

# Minimal .env loader (no extra dependency). Real environment variables win over the file.
_env = BASE / ".env"
if _env.exists():
    for _line in _env.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())


def _s(name, default):
    return os.getenv(name, str(default))


def _f(name, default):
    return float(os.getenv(name, default))


def _i(name, default):
    return int(os.getenv(name, default))


def _b(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _path(name, default):
    p = Path(_s(name, default))
    return p if p.is_absolute() else BASE / p


# ---- model -----------------------------------------------------------------
MODEL_PATH = _path("SV_MODEL_PATH", "models/yolo11s_fine_tune_v3.pt")
FALLBACK_MODEL = _s("SV_FALLBACK_MODEL", "yolo11s.pt")
IMGSZ = _i("SV_IMGSZ", 416)          # 320 = fastest, 416 = balanced, 640 = most accurate
IOU = _f("SV_IOU", 0.7)
DEVICE = _s("SV_DEVICE", "")         # "" = auto, "cpu", "0" (first GPU), "mps"
# Person boxes come from a small separate COCO model, because the weapon model has no 'person' class.
# Set SV_PERSON_MODEL= (empty) to turn person detection off. Skipped automatically if the main model already detects person.
PERSON_MODEL = _s("SV_PERSON_MODEL", "yolo11n.pt")
PERSON_IMGSZ = _i("SV_PERSON_IMGSZ", 320)
PERSON_EVERY = max(_i("SV_PERSON_EVERY", 1), 1)   # 2 = run the person model on every 2nd frame (faster on weak CPUs)
# ---- thresholds ------------------------------------------------------------
GUN_CONF = _f("SV_GUN_CONF", 0.35)
KNIFE_CONF = _f("SV_KNIFE_CONF", 0.35)
PERSON_CONF = _f("SV_PERSON_CONF", 0.30)
DEFAULT_CONF = _f("SV_CONF", 0.35)
WEAPON_CLASSES = {c.strip().lower() for c in _s("SV_WEAPON_CLASSES", "gun,pistol,handgun,rifle,knife").split(",") if c.strip()}
GUN_LIKE = {"gun", "pistol", "handgun", "rifle", "firearm"}

GENERIC_WEAPON_CLASSES = {c.strip().lower() for c in _s("SV_GENERIC_WEAPON_CLASSES", "knife").split(",") if c.strip()}
CONFIRM_WINDOW = _i("SV_CONFIRM_WINDOW", 3)
CONFIRM_MIN = _i("SV_CONFIRM_MIN", 2)
CONFIRM_INSTANT_CONF = _f("SV_CONFIRM_INSTANT_CONF", 0.75)

# ---- incidents / alerts ----------------------------------------------------
DB_PATH = _path("SV_DATABASE_PATH", "data/incidents.db")
ALERTS_DIR = BASE / "static" / "alerts"
COOLDOWN_S = _i("SV_COOLDOWN_S", 30)
ALERTS_ENABLED = _b("SV_ALERTS_ENABLED", False)
NTFY_TOPIC = _s("SV_NTFY_TOPIC", "")
NTFY_SERVER = _s("SV_NTFY_SERVER", "https://ntfy.sh")
TELEGRAM_BOT_TOKEN = _s("SV_TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = _s("SV_TELEGRAM_CHAT_ID", "")
ALERT_RETRIES = min(_i("SV_ALERT_RETRY_ATTEMPTS", 3), 5)

# ---- optional action recognition (pose -> LSTM) ----------------------------
ACTIONS_ENABLED = _b("SV_ACTIONS_ENABLED", True)
POSE_MODEL = _path("SV_POSE_MODEL", "models/pose_landmarker_lite.task")
ACTION_MODEL = _path("SV_ACTION_MODEL", "models/lstm_action_recognition_pro_v2.pth")
ACTION_CONF = _f("SV_ACTION_CONFIDENCE_THRESHOLD", 0.85)
ACTION_CLASSES = ["normal", "fighting", "shooting"]
SEQ_LEN = 30
MAX_POSE_PERSONS = _i("SV_MAX_POSE_PERSONS", 2)

# ---- server ----------------------------------------------------------------
HOST = _s("HOST", "127.0.0.1")
PORT = _i("PORT", 8000)
