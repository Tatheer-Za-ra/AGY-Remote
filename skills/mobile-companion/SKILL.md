---
name: mobile-companion
description: Remote companion and notification controls for Google Antigravity IDE on mobile devices. Use when the user wants to monitor tasks remotely, send push notifications, request touch-button approvals on their phone, or receive turn-by-turn prompts while away from their desk.
---

# Antigravity Mobile Companion Skill

This skill allows the agent to communicate bidirectionally with the user's mobile device via a standalone Progressive Web App (PWA).

## 🛡️ Dynamic Two-State Permission Model

To provide a seamless remote experience with desktop parity and zero desktop popups, the Mobile Companion implements a dynamic two-state permission architecture:

### 1. When Companion Mode is ACTIVE (Remote Session Active):
- **Automated Communication**: All internal companion infrastructure (`mobile_listener.py`, `gate.log`, `tasklist`, `netstat`, `git`) is automatically allowed without desktop popups or mobile spam.
- **Mobile Touch Redirection**: Any ungranted terminal commands, sensitive file accesses (`.env`, certificates), or outside-workspace file paths are redirected to the user's phone screen (with an option on outside-workspace requests to keep work inside the current workspace so unattended sessions don't block on IDE workspace-boundary prompts).
  1. `Yes, allow this time`
  2. `Yes, and always allow in this conversation`
  3. `Yes, and always allow`
  4. `No (tell the agent what to do instead)` / `No — stay inside current workspace`
- **Dynamic Grant Injection**: Approved decisions inject directly into `~/.gemini/config/config.json` before execution, ensuring **zero desktop popups** on the physical monitor.
- **Single-Use Auto-Cleanup**: The `PostToolUse` lifecycle hook immediately cleans single-use grants after tool execution.

### 2. When Companion Mode is in STANDBY:
- The daemon server and Ngrok tunnel remain alive at ~0% CPU so mobile links never produce 404/502 errors.
- The lifecycle hook detects that `.companion_active` is absent and instantly reverts to standard desktop permission review (`ask`).
- All companion grants are safely reverted in `config.json`.
- The user can wake up Companion Mode at any time with a single tap on `[ ⚡ Turn On Companion Mode ]` or by typing and sending a prompt from mobile.

---

## ⏳ Strict Floating Queue & Promotion Protocol

When processing tasks:
1. **Floated Condition**: Any prompt submitted while the desktop is busy docks exclusively in a floating queued card above the input box.
2. **Sequential Promotion**: When a task completes, its response card must be pushed to the user **first**.
3. **Upload to Feed**: Only after the response is delivered is the next queued prompt promoted from the floating box into the active chat feed.

---

## ⚡ Performance Optimization & Auto-Rearm

- **Fast-Path Check**: Companion mode status is verified using the shared local marker file (`~/.antigravity-companion/.companion_active`, 0.01ms check) rather than network roundtrips.
- **Single-Turn & Auto-Rearm Loop**: Once the user starts mobile mode in a conversation (or sends a prompt while Companion Mode is active), check `/api/state` or call `mobile_remote_turn` so queued prompts drain immediately, and keep `mobile_remote_turn` (or background `mobile_listener.py`) armed at the end of each turn while Companion Mode stays ON.

---

## Available Tools

1. `mobile_notify(title: str, message: str, code: Optional[str])`:
   - Sends an instant push notification card to the user's mobile phone screen.
   - Triggers a Web Audio chime and haptic feedback.
   - Use this to report task completion, test results, build errors, or summary updates.

2. `mobile_ask(question: str, options: List[str] = ["Approve", "Deny"], timeout_seconds: int = 300)`:
   - Displays interactive touch buttons directly on the user's mobile screen.
   - Blocks execution until the user taps an option on their phone or timeout expires.

3. `mobile_remote_turn(prompt_context: str, timeout_seconds: int = 600)`:
   - Pushes an update to the user's phone and awaits their next text prompt.
