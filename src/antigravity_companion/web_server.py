import os
import io
import json
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response
from .config import config
from .pwa_bridge import bridge

app = FastAPI(title="Antigravity Mobile Companion")

WEB_DIR = Path(__file__).parent / "web"

@app.get("/", response_class=HTMLResponse)
async def serve_index(token: str = Query(None)):
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Web assets missing")
    with open(index_file, "r", encoding="utf-8") as f:
        content = f.read()
    return HTMLResponse(content)

@app.get("/manifest.json")
async def serve_manifest():
    manifest_file = WEB_DIR / "manifest.json"
    if not manifest_file.exists():
        raise HTTPException(status_code=404, detail="Manifest missing")
    with open(manifest_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    return JSONResponse(data)

@app.post("/api/notify")
async def api_notify(payload: dict):
    title = payload.get("title", "Desktop Alert")
    message = payload.get("message", "")
    code = payload.get("code")
    await bridge.send_notification(title, message, code)
    return {"status": "delivered"}

@app.post("/api/ask")
async def api_ask(payload: dict):
    question = payload.get("question", "Approval requested")
    options = payload.get("options", ["Approve", "Deny"])
    timeout = payload.get("timeout", 300)
    title = payload.get("title")
    target = payload.get("target")
    note = payload.get("note")
    decision = await bridge.ask_approval(question, options, timeout=timeout, title=title, target=target, note=note)
    return {"decision": decision}

@app.post("/api/remote_turn")
async def api_remote_turn(payload: dict):
    prompt_context = payload.get("prompt_context", "Waiting for instruction...")
    timeout = payload.get("timeout", 600)
    instruction = await bridge.wait_for_instruction(prompt_context, timeout=timeout)
    return {"instruction": instruction}

@app.post("/api/companion/activate")
async def api_activate_companion():
    await bridge.set_companion_mode("active")
    return {"status": "activated", "mode": "active"}

@app.post("/api/companion/standby")
async def api_standby_companion():
    await bridge.set_companion_mode("standby")
    return {"status": "standby", "mode": "standby"}

@app.get("/api/companion/mode")
async def api_get_companion_mode():
    return {
        "mode": bridge.get_companion_mode(),
        "listener_active": bridge.listener_active,
        "agent_state": bridge._agent_state,
    }

@app.get("/api/pairing")
async def api_pairing():
    return {
        "mode": bridge.get_companion_mode(),
        "listener_active": bridge.listener_active,
        "agent_state": bridge._agent_state,
        "public_url": bridge.public_url or None,
        "tunnel_error": bridge.tunnel_error,
    }


@app.get("/api/pairing/qr.svg")
async def api_pairing_qr():
    if not bridge.public_url:
        raise HTTPException(status_code=503, detail="Remote tunnel URL is not active yet.")
    try:
        import qrcode
        import qrcode.image.svg
        img = qrcode.make(bridge.public_url, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
        buf = io.BytesIO()
        img.save(buf)
        return Response(content=buf.getvalue(), media_type="image/svg+xml")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate QR code: {e}")

@app.post("/api/shutdown")
async def api_shutdown(payload: dict = {}):
    message = payload.get("message", "Companion Mode is now in Standby. Desktop permissions have reverted to standard review.")
    await bridge.notify_shutdown(message)
    return {"status": "standby_notified"}

@app.post("/api/progress")
async def api_progress(payload: dict):
    step_type = payload.get("step_type", "tool_start")
    label = payload.get("label", "")
    detail = payload.get("detail", "")
    is_code = payload.get("is_code", False)
    await bridge.broadcast_step(step_type, label, detail, is_code=is_code)
    return {"status": "broadcasted"}

@app.post("/api/agent_state")
async def api_agent_state(payload: dict):
    state = payload.get("state", "idle")
    detail = payload.get("detail", "")
    await bridge.broadcast_agent_state(state, detail)
    return {"status": "broadcasted"}

@app.get("/api/state")
async def api_get_state():
    return {
        "companion_mode": bridge.get_companion_mode(),
        "listener_active": bridge.listener_active,
        "agent_state": bridge._agent_state,
        "active_step": bridge._active_step,
        "recent_steps": bridge._recent_steps[-10:],
        "queue": bridge._queued_prompts
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(None)):
    if token != config.secret_token:
        await websocket.close(code=1008)
        return

    await bridge.connect(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await bridge.handle_incoming(data)
    except WebSocketDisconnect:
        bridge.disconnect(websocket)
    except Exception:
        bridge.disconnect(websocket)
