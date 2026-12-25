from __future__ import annotations
import json
from app.core.paths import settings_path

DEFAULTS = {
    "app_name": "Global Research AI",
    "research_domain": "Medical and Life Sciences",
    "minimum_paper_target": 100,
    "maximum_paper_target": 0,
    "download_policy": "Open-access and legally available full text only",
    "theme": "system"
}

def load_settings() -> dict:
    path = settings_path()
    if not path.exists():
        save_settings(DEFAULTS)
        return DEFAULTS.copy()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {**DEFAULTS, **data}
    except (json.JSONDecodeError, OSError):
        return DEFAULTS.copy()

def save_settings(settings: dict) -> None:
    settings_path().write_text(
        json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
    )
