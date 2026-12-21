# Antigravity Mobile Companion 📱

[![Open VSX Version](https://img.shields.io/open-vsx/v/tatheerzahra/antigravity-mobile-companion?label=Open%20VSX&color=blue)](https://open-vsx.org/extension/tatheerzahra/antigravity-mobile-companion)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

A zero-config Mobile Companion & Remote Control Progressive Web App (PWA) for **Google Antigravity IDE**, powered by **Cloudflare Quick Tunnel**.

Control your active desktop Antigravity IDE workspace, monitor progress, review execution requests, and prompt your desktop agent straight from your phone—with **no Ngrok account, no API tokens, and no `.env` setup required**.

---

## 🎬 Demo

> *Demo video coming soon — split-screen walkthrough showing phone-to-IDE prompting, floating queue, and mobile permission approval.*

---

## ✨ Key Features

- **Zero-Config Remote Access (Cloudflare Quick Tunnel):** Automatically creates a fresh encrypted `https://*.trycloudflare.com` pairing link and scannable **QR code** every session—no account sign-up or token configuration needed.
- **Bidirectional Control with Desktop Parity:** Send prompts, queue follow-up instructions, and monitor live step progress directly from your mobile browser with dedicated Stop controls.
- **Clear Listener & Queue Status:** Both the IDE status bar (`Offline` / `Standby` / `Listener Idle` / `Live`) and mobile interface tell you immediately when the chat listener is waiting and let you copy the 1-line listener prompt (`Listen for my mobile companion prompts and keep the listener active.`) in one tap.
- **Dynamic Two-State Permission Gate:**
  - **Companion Mode Active:** Safe companion commands run silently while ungranted commands, sensitive files (`.env`, keys), and outside-workspace paths route to interactive 4-option touch cards on your phone.
  - **Outside-Workspace Guardrail:** Outside-workspace requests clearly warn if desktop confirmation would also be needed and include a **`No — stay inside current workspace`** option so unattended remote runs never freeze on a desktop popup.
  - **Standby Mode:** Pause remote approvals anytime while keeping your tunnel alive; desktop permissions immediately revert to standard review.
- **Strict Floating Queue:** Prompts sent while the agent is busy stay in a floating queue card (with a `×` cancel button) and promote sequentially only after the current turn response is delivered.
- **Audio & Haptic Alerts:** Synthesized Web Audio chimes and vibration alerts notify you on mobile whenever an approval or response arrives.

---

## 🚀 How to Use (End Users)

### Prerequisites
- **Google Antigravity IDE**
- **Python 3.10+** available on your `PATH` *(required Python packages install automatically into a local `.venv` on first launch if not already present)*

### 1. Install the Extension
Install **Antigravity Mobile Companion** from Open VSX / Antigravity Extensions.

### 2. Start Companion Mode
1. Click **`Companion: Offline`** in the bottom-right status bar of Antigravity IDE.
2. Select **`Start Companion Mode`**.
   - On first run, the daemon automatically prepares its Python dependencies and launches a **Cloudflare Quick Tunnel**.
3. Click **`Show Pairing URL & QR`** from the status bar menu and scan the **QR code** with your phone camera (or copy/open the pairing link).

### 3. Connect Your Active Chat (One-Time Per Session)
1. Click **`Copy "Listen on mobile" Prompt`** in the status bar menu (or tap **Copy** on the mobile banner).
2. Paste it into your active Antigravity chat once and press **Enter**:
   ```text
   Listen for my mobile companion prompts and keep the listener active.
   ```
3. The status bar switches to **`Companion: Live`**, and the agent automatically re-arms the mobile listener after every turn while Companion Mode stays active.

> **Note on Quick Tunnel URLs:** Cloudflare Quick Tunnels generate a fresh private URL on each daemon restart. Just scan the new QR code (or click **Show Pairing URL & QR**) at the start of a new session. If your Wi-Fi router's DNS is slow to resolve newly created `*.trycloudflare.com` subdomains, use mobile data (`4G/5G`) or `1.1.1.1` / `8.8.8.8` DNS.

---

## 📦 Architecture

```text
AGY-Remote/
├── extension.js                        # IDE status bar, menu, and QR pairing Webview
├── package.json                        # Extension manifest & commands
├── plugin.json                         # Antigravity plugin manifest
├── pyproject.toml                      # Python package & dependencies
├── mcp_config.json                     # Bundled MCP server configuration
├── hooks.json                          # PreToolUse & PostToolUse lifecycle hooks
├── run_companion.py                    # Zero-config daemon + dependency bootstrap + QR output
├── shutdown_companion.py               # Standby & clean shutdown handler
├── mobile_listener.py                  # Background remote turn listener
├── run_remote_turn.py                  # Single-turn remote prompt helper
├── .github/workflows/publish.yml       # Automated Open VSX release workflow
├── assets/logo.svg                     # Extension vector logo
├── rules/
│   └── AGENTS.md                       # Zero-popup permission, queue & auto-rearm rules
├── skills/
│   └── mobile-companion/
│       └── SKILL.md                    # Companion operational skill guide
├── scripts/
│   ├── remote_permission_gate.py       # PreToolUse gate & mobile router
│   ├── remote_post_tool.py             # PostToolUse cleanup & step emitter
│   ├── package_vsix.py                 # VSIX packager (strips GitHub-only Demo section)
│   ├── run_gate.bat                    # Portable Windows gate runner
│   └── run_post_tool.bat               # Portable Windows cleanup runner
└── src/antigravity_companion/
    ├── web/
    │   ├── index.html                  # Desktop-parity responsive PWA
    │   └── manifest.json               # PWA web app manifest
    ├── server.py                       # MCP server entrypoint
    ├── web_server.py                   # FastAPI PWA, pairing & QR SVG endpoints
    ├── pwa_bridge.py                   # WebSocket & FIFO queue orchestrator
    ├── permissions.py                  # Dynamic config.json grant manager
    ├── tunnel.py                       # Cloudflare Quick Tunnel lifecycle manager
    └── config.py                       # Shared state & runtime configuration
```

---

## 🛠️ Developer / Local Source Setup

```bash
git clone https://github.com/Tatheer-Za-ra/AGY-Remote.git
cd AGY-Remote
pip install -e .
python run_companion.py
```

Package locally into a `.vsix` using:

```bash
npm run package
```

---

## 🛡️ Permission Architecture Flow

```text
┌────────────────────────────────────────────────────────────────┐
│ 📱 Mobile Companion Mode Active                                │
│                                                                │
│ 1. Companion Infra & Diagnostics: Auto-allowed (0 mobile buzz) │
│ 2. Ungranted Commands / Sensitive / External Files -> Mobile   │
│    [ 1. Yes, allow this time                         ]         │
│    [ 2. Yes, and always allow in this conversation  ]         │
│    [ 3. Yes, and always allow                        ]         │
│    [ 4. No (or stay inside current workspace)        ]         │
│                                                                │
│ 3. Mobile decision injects dynamically into config.json        │
│ 4. Desktop IDE executes command with 0 desktop dialog popups   │
│ 5. PostToolUse hook instantly cleans up single-use grants      │
│ 6. When Companion stops / Standby -> Reverts to desktop ask    │
└────────────────────────────────────────────────────────────────┘
```

> **Workspace Boundary Note:** Antigravity IDE enforces workspace boundaries at the IDE host level for paths outside your open workspace. Companion Mode surfaces outside-workspace file requests on mobile with a **"No — stay inside current workspace"** option so unattended sessions don't hang silently; for fully unattended AFK runs, keep tasks scoped to folders inside your open workspace.

---

## 📄 License

MIT © [Tatheer Zahra](https://github.com/Tatheer-Za-ra) — see [LICENSE](LICENSE).
