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

prompt_context = sys.argv[1] if len(sys.argv) > 1 else "I am in mobile companion mode! Type your instruction on your phone and tap Send."
print(f"Entering Mobile Companion Mode...\nPrompt: {prompt_context}\nWaiting for mobile input from phone...", flush=True)

try:
    resp = httpx.post(f"http://127.0.0.1:{PORT}/api/remote_turn", json={
        "prompt_context": prompt_context,
        "timeout": 180
    }, timeout=190)
    data = resp.json()
    instruction = data.get("instruction", "")
    print("\n=========================================")
    print("  INSTRUCTION RECEIVED FROM MOBILE:")
    print(f"  '{instruction}'")
    print("=========================================")
except Exception as e:
    print("Error waiting for mobile input:", e)
