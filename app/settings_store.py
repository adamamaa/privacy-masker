from __future__ import annotations

import json
import threading

from app.config import DATA_DIR, SETTINGS_FILE
from app.schemas import Settings

_lock = threading.Lock()


def load() -> Settings:
    with _lock:
        if not SETTINGS_FILE.exists():
            return Settings()
        try:
            return Settings.model_validate(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except Exception:
            return Settings()


def save(settings: Settings) -> Settings:
    with _lock:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(
            json.dumps(settings.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    return settings
