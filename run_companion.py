import atexit
import importlib
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent


def _ensure_dependencies():
    """Auto-installs required Python packages into a local .venv on first run if missing."""
    venv_dir = PACKAGE_ROOT / ".venv"
    venv_python = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if venv_python.exists() and Path(sys.executable).resolve() != venv_python.resolve():
        raise SystemExit(subprocess.call([str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]]))

    required = ("fastapi", "uvicorn", "websockets", "httpx", "pycloudflared", "qrcode", "dotenv", "mcp")
    missing = [mod for mod in required if _try_import(mod) is None]
    if not missing:
        return

    if not venv_python.exists():
        print(f"First-time setup: creating virtual environment in {venv_dir}...", flush=True)
        subprocess.check_call([sys.executable, "-m", "venv", str(venv_dir)])

    print(f"Installing required packages ({', '.join(missing)})...", flush=True)
    subprocess.check_call([str(venv_python), "-m", "pip", "install", "--quiet", "-e", str(PACKAGE_ROOT)])

    if Path(sys.executable).resolve() != venv_python.resolve():
        raise SystemExit(subprocess.call([str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]]))


def _try_import(name: str):
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


_ensure_dependencies()

import uvicorn
from src.antigravity_companion.config import config, STATE_DIR
from src.antigravity_companion.web_server import app
from src.antigravity_companion import tunnel
from src.antigravity_companion.pwa_bridge import bridge
from src.antigravity_companion.permissions import setup_companion_grants, revert_companion_grants

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("companion_daemon")


def cleanup():
    logger.info("Cleaning up Companion Mode grants before shutdown...")
    tunnel.stop_tunnel(config.port)
    revert_companion_grants()
    try:
        (STATE_DIR / ".companion_active").unlink(missing_ok=True)
    except Exception:
        pass


atexit.register(cleanup)


def signal_handler(sig, frame):
    cleanup()
    sys.exit(0)


try:
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
except Exception:
    pass


def _print_qr(url: str):
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        print("\n  Scan QR Code on Mobile:\n", flush=True)
        qr.print_ascii(invert=True)
    except Exception:
        pass


def main():
    logger.info("Starting Antigravity Mobile Companion Daemon...")
    try:
        (STATE_DIR / ".companion_active").write_text("1")
    except Exception:
        pass

    setup_companion_grants()

    public_url = tunnel.start_tunnel(config.port)
    bridge.public_url = public_url or ""
    bridge.tunnel_error = tunnel.last_tunnel_error

    print("=" * 64, flush=True)
    print("  Antigravity Mobile Companion Active (Cloudflare Quick Tunnel)", flush=True)
    print("=" * 64, flush=True)
    if public_url:
        print(f"  Remote Pairing URL: {public_url}", flush=True)
        _print_qr(public_url)
    elif tunnel.last_tunnel_error:
        print(f"  Remote Tunnel Offline: {tunnel.last_tunnel_error}", flush=True)
    print("=" * 64, flush=True)

    try:
        uvicorn.run(app, host="0.0.0.0", port=config.port, log_level="warning")
    finally:
        cleanup()


if __name__ == "__main__":
    main()
