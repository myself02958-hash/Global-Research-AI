from pathlib import Path
import os

APP_NAME = "GlobalResearchAI"

def app_data_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home()))
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    (path / "logs").mkdir(exist_ok=True)
    (path / "plugins").mkdir(exist_ok=True)
    return path

def database_path() -> Path:
    return app_data_dir() / "global_research_ai.sqlite3"

def settings_path() -> Path:
    return app_data_dir() / "settings.json"

def log_path() -> Path:
    return app_data_dir() / "logs" / "app.log"
