import logging
import time
from typing import Optional
from .config import config

logger = logging.getLogger("antigravity_companion.tunnel")

current_tunnel_url: Optional[str] = None
last_tunnel_error: Optional[str] = None


def start_tunnel(port: int) -> Optional[str]:
    """Starts a zero-config Cloudflare Quick Tunnel for the local companion server."""
    global current_tunnel_url, last_tunnel_error
    current_tunnel_url = None
    last_tunnel_error = None

    try:
        from pycloudflared import try_cloudflare
    except ImportError:
        last_tunnel_error = "pycloudflared is not installed. Run: pip install pycloudflared"
        logger.error(last_tunnel_error)
        return None

    for attempt in range(1, 4):
        try:
            logger.info(f"Starting Cloudflare Quick Tunnel (attempt {attempt}/3)...")
            result = try_cloudflare(port=port, verbose=False)
            tunnel_endpoint = getattr(result, "tunnel", None) or getattr(result, "tunnel_url", None) or str(result)
            tunnel_endpoint = tunnel_endpoint.rstrip("/")
            # Give cloudflared ~2s to finish edge connection registration before displaying the QR code
            time.sleep(2.0)
            current_tunnel_url = f"{tunnel_endpoint}/?token={config.secret_token}"
            last_tunnel_error = None
            logger.info(f"Cloudflare Quick Tunnel active: {current_tunnel_url}")
            return current_tunnel_url
        except Exception as e:
            last_tunnel_error = f"Cloudflare tunnel error: {e}"
            logger.warning(f"Cloudflare tunnel attempt {attempt} failed: {e}")
            if attempt < 3:
                time.sleep(2.0)

    return None


def stop_tunnel(port: int) -> None:
    """Terminates any running Cloudflare Quick Tunnel process cleanly."""
    try:
        from pycloudflared import try_cloudflare
        if port in getattr(try_cloudflare, "running", {}):
            try_cloudflare.terminate(port)
    except Exception:
        pass
