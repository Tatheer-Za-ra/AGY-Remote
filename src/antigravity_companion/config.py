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

# Precedence: IDE Settings / process env (already in os.environ) > workspace .env > package .env > user ~/.antigravity-companion/.env
for env_candidate in (Path.cwd() / ".env", PACKAGE_ROOT / ".env", USER_ENV_PATH):
    if env_candidate.is_file():
        load_dotenv(dotenv_path=env_candidate, override=False)


class CompanionConfig:
    def __init__(self):
        self.port = int(os.getenv("COMPANION_PORT", "8765"))
        # Security Token for PWA access (generated if missing)
        self.secret_token = os.getenv("COMPANION_SECRET_TOKEN", "").strip()
        if not self.secret_token:
            self.secret_token = secrets.token_urlsafe(16)

        # Tunnel options: "ngrok", "cloudflare", "none"
        self.enable_tunnel = os.getenv("ENABLE_TUNNEL", "true").lower() in ("true", "1", "yes")
        self.tunnel_provider = os.getenv("TUNNEL_PROVIDER", "ngrok").lower()
        self.ngrok_authtoken = os.getenv("NGROK_AUTHTOKEN", "").strip()
        self.ngrok_domain = os.getenv("NGROK_DOMAIN", "").strip()

    def validate(self):
        return True


config = CompanionConfig()
