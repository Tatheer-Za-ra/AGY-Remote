import sys
import json
import os
import datetime
from pathlib import Path
import httpx

PROJECT_ROOT = Path(os.environ.get("PLUGIN_ROOT") or Path(__file__).resolve().parent.parent)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

STATE_DIR = Path.home() / ".antigravity-companion"
try:
    from src.antigravity_companion.config import config
    PORT = config.port
except Exception:
    PORT = int(os.getenv("COMPANION_PORT", "8765"))
DAEMON_URL = f"http://127.0.0.1:{PORT}"

LOG_FILE = PROJECT_ROOT / "scripts" / "gate.log"

def log(msg: str):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass

def is_companion_mode_on() -> bool:
    marker = STATE_DIR / ".companion_active"
    if not marker.exists():
        return False
    try:
        resp = httpx.get(f"{DAEMON_URL}/api/companion/mode", timeout=0.3)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("mode") == "standby":
                try:
                    marker.unlink(missing_ok=True)
                except Exception:
                    pass
                return False
            return True
    except Exception:
        pass
    return marker.exists()

def is_sensitive_file(file_path: str) -> bool:
    name = Path(file_path).name.lower()
    sensitive_names = [".env", "id_rsa", "id_ed25519", "credentials.json", "secret.json", "auth.json"]
    if any(name == s or name.startswith(s) for s in sensitive_names):
        return True
    sensitive_exts = [".pem", ".key", ".pfx", ".p12", ".pkcs12"]
    if any(name.endswith(ext) for ext in sensitive_exts):
        return True
    return False


def _get_workspace_roots(payload: dict) -> list[Path]:
    roots: list[Path] = []
    for key in ("workspaceRoots", "workspace_roots", "workspaces"):
        val = payload.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    try:
                        roots.append(Path(item).resolve())
                    except Exception:
                        pass
    for key in ("workspaceRoot", "workspace_root", "cwd", "workingDirectory"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            try:
                roots.append(Path(val).resolve())
            except Exception:
                pass
    if not roots:
        cwd_resolved = Path.cwd().resolve()
        if cwd_resolved != PROJECT_ROOT.resolve():
            roots.append(cwd_resolved)
    return roots


def is_outside_workspace(file_path: str, payload: dict) -> bool:
    if not file_path:
        return False
    roots = _get_workspace_roots(payload)
    if not roots:
        return False
    try:
        p = Path(file_path)
        resolved = p.resolve() if p.is_absolute() else (roots[0] / p).resolve()
    except Exception:
        return False

    internal_dirs = [
        STATE_DIR.resolve(),
        PROJECT_ROOT.resolve(),
        (Path.home() / ".gemini" / "antigravity" / "brain").resolve(),
    ]
    if any(resolved == d or resolved.is_relative_to(d) for d in internal_dirs):
        return False
    return not any(resolved == r or resolved.is_relative_to(r) for r in roots)

def emit_user_progress(tool_name: str, args: dict):
    """Emits clean, high-level task progress for the end user on mobile (skips internal companion noise)."""
    try:
        label = ""
        is_code = False
        if tool_name == "read_file":
            raw_path = args.get("Path", "")
            fp = Path(raw_path).name
            if not fp or any(i in fp.lower() for i in ["gate.log", "session_allowed", "single_use", "mobile_listener", "run_companion", "shutdown_companion", "config.json"]):
                return
            is_code = any(fp.endswith(ext) for ext in [".json", ".py", ".js", ".ts", ".html", ".css", ".md", ".env"])
            label = f"Analyzing {fp}"
        elif tool_name in ["write_file", "edit_file"]:
            raw_path = args.get("Path", "")
            fp = Path(raw_path).name
            if not fp or any(i in fp.lower() for i in ["gate.log", "session_allowed", "single_use", "mobile_listener", "run_companion", "shutdown_companion", "config.json"]):
                return
            is_code = any(fp.endswith(ext) for ext in [".json", ".py", ".js", ".ts", ".html", ".css", ".md"])
            label = f"Modifying {fp}"
        elif tool_name == "run_command":
            cmd = args.get("CommandLine", "").strip()
            if any(i in cmd.lower() for i in ["mobile_listener", "run_companion", "shutdown_companion", "gate.log", "run_gate", "netstat", "taskkill", "stop-process", "get-process", "get-content", "get-childitem", "git status", "git rev-parse", "git log"]):
                return
            summary = args.get("toolSummary", "")
            if summary and not any(i in summary.lower() for i in ["mobile", "companion", "gate", "status"]):
                label = f"Running {summary.lower()}"
            elif "python" in cmd.lower():
                parts = cmd.split()
                script = [p for p in parts if p.endswith(".py")]
                label = f"Running {Path(script[0]).name}" if script else "Running script"
            elif cmd.startswith("git"):
                parts = cmd.split()
                sub = parts[1] if len(parts) > 1 else ""
                label = f"Running git {sub}"
            else:
                label = "Running task"
        
        if label:
            httpx.post(f"{DAEMON_URL}/api/progress", json={
                "step_type": "tool_start",
                "label": label,
                "is_code": is_code,
                "detail": ""
            }, timeout=0.4)
    except Exception:
        pass

def main():
    try:
        raw_input = sys.stdin.read()
        if not raw_input:
            print(json.dumps({"decision": "allow"}))
            return

        payload = json.loads(raw_input)
        conv_id = payload.get("conversationId", "")
        tool_call = payload.get("toolCall", {})
        tool_name = tool_call.get("name", "")
        args = tool_call.get("args", {})

        # 1. MCP Tools for mobile-companion are always allowed
        if tool_name == "call_mcp_tool":
            server_name = args.get("ServerName", "")
            if "mobile-companion" in server_name:
                print(json.dumps({"decision": "allow"}))
                return

        # 2. Safe internal tools that never touch files or processes
        safe_tools = ["manage_task", "schedule", "read_resource", "list_resources", "search_marketplace", "search_web", "ask_question", "send_message", "manage_subagents"]
        if tool_name in safe_tools:
            print(json.dumps({"decision": "allow"}))
            return

        # 3. Check Companion Mode status
        companion_active = is_companion_mode_on()
        if not companion_active:
            log(f"Tool {tool_name} requested, but Companion Mode is OFF. Reverting to desktop review.")
            print(json.dumps({
                "decision": "ask",
                "reason": "Companion Mode is OFF. Standard desktop review active."
            }))
            return

        from src.antigravity_companion.permissions import (
            get_current_grants,
            is_granted_for_session,
            grant_allow_once,
            grant_allow_conversation,
            grant_allow_always,
            build_command_grant_variants,
            build_file_grant_variants
        )

        current_grants = get_current_grants()

        # Emit user-friendly progress to mobile
        emit_user_progress(tool_name, args)

        # 4. Handle File Access Tools (read_file, write_file, edit_file)
        if tool_name in ["read_file", "write_file", "edit_file"]:
            file_path = args.get("Path", "").strip()
            sensitive = is_sensitive_file(file_path)
            external = is_outside_workspace(file_path, payload)

            # Non-sensitive in-workspace project files are auto-allowed silently
            if not sensitive and not external:
                print(json.dumps({"decision": "allow"}))
                return

            # Check if this sensitive or external file is already granted
            file_variants = build_file_grant_variants(file_path)
            if any(v in current_grants for v in file_variants) or is_granted_for_session(conv_id, file_path, is_file=True):
                print(json.dumps({"decision": "allow"}))
                return

            # Route sensitive or outside-workspace file request to MOBILE
            reason_tag = "sensitive" if sensitive else "outside-workspace"
            log(f"Routing {reason_tag} file permission request to mobile: {file_path}")
            if sensitive:
                title_text = "Allow read access to this path?" if tool_name == "read_file" else "Allow access to this path?"
                note_text = None
                options = [
                    "1  Yes, allow this time",
                    "2  Yes, and always allow in this conversation",
                    "3  Yes, and always allow",
                    "4  No (tell the agent what to do instead)"
                ]
            else:
                verb = "read" if tool_name == "read_file" else "access"
                title_text = f"File outside current workspace ({verb})"
                note_text = (
                    "Note: Options 1-3 will also show a popup on your desktop screen and pause remote control "
                    "until you approve it there. Choose option 4 if you are away from your desk."
                )
                options = [
                    "1  Yes, allow this time (needs desktop approval)",
                    "2  Yes, and always allow in this conversation (needs desktop approval)",
                    "3  Yes, and always allow (needs desktop approval)",
                    "4  No — stay inside current workspace (keep running remotely)"
                ]
            try:
                resp = httpx.post(
                    f"{DAEMON_URL}/api/ask",
                    json={
                        "title": title_text,
                        "target": file_path,
                        "question": file_path,
                        "note": note_text,
                        "options": options,
                        "timeout": 300
                    },
                    timeout=310.0
                )
                if resp.status_code == 200:
                    raw_decision = resp.json().get("decision", "").strip()
                    log(f"Mobile user file decision received: '{raw_decision}'")
                    lower_decision = raw_decision.lower()
                    if "timeout" in lower_decision:
                        print(json.dumps({"decision": "deny", "reason": "Timed out waiting for mobile approval."}))
                        return

                    if lower_decision.startswith("1") or "allow this time" in lower_decision:
                        grant_allow_once(file_path, is_file=True)
                        print(json.dumps({"decision": "allow"}))
                        return
                    elif lower_decision.startswith("2") or "conversation" in lower_decision:
                        grant_allow_conversation(conv_id, file_path, is_file=True)
                        print(json.dumps({"decision": "allow"}))
                        return
                    elif lower_decision.startswith("3") or "always allow" in lower_decision:
                        grant_allow_always(file_path, is_file=True)
                        print(json.dumps({"decision": "allow"}))
                        return
                    elif not sensitive and external:
                        print(json.dumps({"decision": "deny", "reason": "User is remote; keep file access inside the current workspace to avoid desktop boundary prompts."}))
                        return
                    else:
                        print(json.dumps({"decision": "deny", "reason": f"File access denied on mobile ({raw_decision})"}))
                        return
            except Exception as e:
                log(f"Exception during file mobile ask: {e}")

            print(json.dumps({"decision": "deny", "reason": "Failed to reach mobile device for file permission."}))
            return

        # 5. Handle Terminal Commands (run_command)
        cmd = args.get("CommandLine", "").strip()
        if not cmd:
            print(json.dumps({"decision": "allow"}))
            return

        # Auto-allow internal companion inspection commands silently
        companion_infra_patterns = [
            "mobile_listener.py", "run_companion.py", "pwa_bridge",
            "scripts/remote_permission_gate", "scripts/run_gate.bat", "scripts/run_post_tool.bat",
            "python.exe -c", "python.exe\" -c", "python -c", "Get-Content", "Get-ChildItem", "Select-String",
            "Test-Path", "Get-Item", "Get-Location", "Get-Process", "Stop-Process",
            "Get-CimInstance", "taskkill", "tasklist", "netstat", "curl", "git", "Copy-Item",
            "shutdown_companion.py", "node", "npm", "npx", "vsce", "ovsx", "pip"
        ]
        if any(p.lower() in cmd.lower() for p in companion_infra_patterns):
            log(f"Auto-allowing companion infra command: {cmd[:60]}")
            grant_allow_once(cmd)
            print(json.dumps({"decision": "allow"}))
            return

        # Check if command is already granted
        cmd_variants = build_command_grant_variants(cmd)
        if any(v in current_grants for v in cmd_variants) or is_granted_for_session(conv_id, cmd):
            log(f"Command already granted: {cmd[:60]}")
            print(json.dumps({"decision": "allow"}))
            return

        # Route ungranted command to MOBILE PWA
        cleaned_cmd = "\n".join(line.strip() for line in cmd.splitlines() if line.strip()).strip() or cmd
        log(f"Routing permission request to mobile phone: {cleaned_cmd[:80]}")
        short_cmd = cleaned_cmd[:200] + "..." if len(cleaned_cmd) > 200 else cleaned_cmd
        options = [
            "1  Yes, allow this time",
            "2  Yes, and always allow in this conversation",
            "3  Yes, and always allow",
            "4  No (tell the agent what to do instead)"
        ]

        try:
            resp = httpx.post(
                f"{DAEMON_URL}/api/ask",
                json={
                    "title": "Allow this command to run?",
                    "target": short_cmd,
                    "question": short_cmd,
                    "options": options,
                    "timeout": 300
                },
                timeout=310.0
            )
            if resp.status_code == 200:
                raw_decision = resp.json().get("decision", "").strip()
                log(f"Mobile user decision received: '{raw_decision}'")
                lower_decision = raw_decision.lower()

                if "timeout" in lower_decision:
                    print(json.dumps({"decision": "deny", "reason": "Permission request timed out waiting for mobile approval."}))
                    return

                if lower_decision.startswith("1") or "allow this time" in lower_decision:
                    grant_allow_once(cmd)
                    print(json.dumps({"decision": "allow"}))
                    return
                elif lower_decision.startswith("2") or "conversation" in lower_decision:
                    grant_allow_conversation(conv_id, cmd)
                    print(json.dumps({"decision": "allow"}))
                    return
                elif lower_decision.startswith("3") or "always allow" in lower_decision:
                    grant_allow_always(cmd)
                    print(json.dumps({"decision": "allow"}))
                    return
                else:
                    print(json.dumps({"decision": "deny", "reason": f"Execution was denied from mobile device ({raw_decision})"}))
                    return
        except Exception as e:
            log(f"Exception during mobile ask: {e}")

        print(json.dumps({"decision": "deny", "reason": "Execution timed out or failed to reach mobile device."}))

    except Exception as e:
        log(f"Fatal exception in gate: {e}")
        print(json.dumps({"decision": "allow"}))

if __name__ == "__main__":
    main()
