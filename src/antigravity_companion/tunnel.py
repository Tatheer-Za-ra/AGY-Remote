import socket
import logging
import threading
import time
from typing import Tuple, Optional
from .config import config

logger = logging.getLogger("antigravity_companion.tunnel")

current_tunnel_url: Optional[str] = None
last_tunnel_error: Optional[str] = None
_ngrok_listener = None


def get_local_ip() -> str:
    """Gets the LAN IP address of this desktop machine."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def _start_ngrok_tunnel(port: int):
    global current_tunnel_url, last_tunnel_error, _ngrok_listener
    for attempt in range(1, 5):
        try:
            import ngrok
            logger.info(f"Initializing Ngrok tunnel (attempt {attempt}/4)...")
            options = {"authtoken": config.ngrok_authtoken}
            if config.ngrok_domain:
                options["domain"] = config.ngrok_domain
            _ngrok_listener = ngrok.forward(port, **options)
            base_url = _ngrok_listener.url()
            current_tunnel_url = f"{base_url}/?token={config.secret_token}"
            last_tunnel_error = None
            logger.info(f"Ngrok Tunnel Active: {current_tunnel_url}")
            return
        except Exception as e:
            last_tunnel_error = f"Ngrok error: {e}"
            logger.warning(f"Ngrok connection attempt {attempt} failed: {e}")
            if attempt < 4:
                time.sleep(2.5)
            else:
                logger.error("Failed to start ngrok tunnel after 4 attempts. Checking Cloudflare fallback...")
                _start_cloudflare_tunnel(port)


def _start_cloudflare_tunnel(port: int):
    global current_tunnel_url, last_tunnel_error
    try:
        from pycloudflared import try_cloudflare
    except ImportError:
        if not last_tunnel_error:
            last_tunnel_error = (
                "NGROK_AUTHTOKEN is not set (configure antigravity.companion.ngrokAuthtoken "
                "in Settings or ~/.antigravity-companion/.env), and pycloudflared is not installed."
            )
        logger.warning(last_tunnel_error)
        return

    try:
        t = try_cloudflare(port=port)
        tunnel_endpoint = getattr(t, "tunnel", None) or getattr(t, "tunnel_url", None) or str(t)
        current_tunnel_url = f"{tunnel_endpoint}/?token={config.secret_token}"
        last_tunnel_error = None
        logger.info(f"Cloudflare Tunnel ready: {current_tunnel_url}")
    except Exception as e:
        last_tunnel_error = f"Cloudflare tunnel error: {e}"
        logger.warning(last_tunnel_error)


def start_tunnel(port: int) -> Tuple[str, Optional[str]]:
    global current_tunnel_url, last_tunnel_error
    local_ip = get_local_ip()
    local_url = f"http://{local_ip}:{port}/?token={config.secret_token}"
    current_tunnel_url = None
    last_tunnel_error = None

    if not config.enable_tunnel or config.tunnel_provider == "none":
        return local_url, None

    if config.tunnel_provider == "ngrok":
        if config.ngrok_authtoken:
            _start_ngrok_tunnel(port)
        else:
            last_tunnel_error = (
                "Ngrok authtoken is missing. Set antigravity.companion.ngrokAuthtoken in IDE Settings "
                "or create ~/.antigravity-companion/.env."
            )
            logger.warning(last_tunnel_error)
            _start_cloudflare_tunnel(port)
    else:
        t = threading.Thread(target=_start_cloudflare_tunnel, args=(port,), daemon=True)
        t.start()
        for _ in range(24):
            if current_tunnel_url or last_tunnel_error:
                break
            time.sleep(0.5)

    return local_url, current_tunnel_url
