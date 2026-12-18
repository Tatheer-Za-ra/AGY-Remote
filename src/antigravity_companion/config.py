import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

PACKAGE_ROOT = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT = Path(os.environ.get("PLUGIN_ROOT") or PACKAGE_ROOT)
STATE_DIR = Path.home() / ".antigravity-companion"
STATE_DIR.mkdir(parents=True, exist_ok=True)
USER_ENV_PATH = STATE_DIR / ".env"

LISTENER_PROMPT = "Listen for my mobile companion prompts and keep the listener active."

for env_candidate in (Path.cwd() / ".env", PACKAGE_ROOT / ".env", USER_ENV_PATH):
    if env_candidate.is_file():
        load_dotenv(dotenv_path=env_candidate, override=False)


class CompanionConfig:
    def __init__(self):
        self.port = int(os.getenv("COMPANION_PORT", "8765"))
        self.secret_token = os.getenv("COMPANION_SECRET_TOKEN", "").strip()
        if not self.secret_token:
            self.secret_token = secrets.token_urlsafe(16)

    def validate(self):
        return True


config = CompanionConfig()
