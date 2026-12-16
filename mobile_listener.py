import os
import sys
from pathlib import Path
import httpx

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    from src.antigravity_companion.config import config
    PORT = config.port
except Exception:
    PORT = int(os.getenv("COMPANION_PORT", "8765"))

# Silent background listener: waits up to 2 hours for mobile instruction
try:
    resp = httpx.post(f"http://127.0.0.1:{PORT}/api/remote_turn", json={
        "prompt_context": "",
        "timeout": 7200
    }, timeout=7210)
    data = resp.json()
    instruction = data.get("instruction", "").strip()
    if instruction:
        print("\n=========================================")
        print("  MOBILE PROMPT RECEIVED:")
        print(f"  {instruction}")
        print("=========================================")
    else:
        print("MOBILE_LISTENER_EMPTY")
except Exception as e:
    print(f"MOBILE_LISTENER_ERROR: {e}")
