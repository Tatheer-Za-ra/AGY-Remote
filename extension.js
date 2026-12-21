const vscode = require('vscode');
const { exec } = require('child_process');
const fs = require('fs');
const path = require('path');
const http = require('http');

const DEFAULT_PORT = 8765;
const LISTENER_PROMPT = 'Listen for my mobile companion prompts and keep the listener active.';
let statusBarItem;
let qrPanel = null;

function resolveCompanionRoot(context, scriptName) {
    const workspaceFolders = vscode.workspace.workspaceFolders;
    if (workspaceFolders && workspaceFolders.length > 0) {
        const candidate = workspaceFolders[0].uri.fsPath;
        if (fs.existsSync(path.join(candidate, scriptName))) {
            return candidate;
        }
    }
    return context.extensionPath;
}

function getPythonCmd(root) {
    const isWin = process.platform === 'win32';
    const venvWin = path.join(root, '.venv', 'Scripts', 'python.exe');
    const venvUnix = path.join(root, '.venv', 'bin', 'python');
    if (isWin && fs.existsSync(venvWin)) {
        return `"${venvWin}"`;
    }
    if (!isWin && fs.existsSync(venvUnix)) {
        return `"${venvUnix}"`;
    }
    return 'python';
}

function httpRequest(method, urlPath, timeoutMs = 1500) {
    return new Promise((resolve) => {
        const req = http.request(
            { host: '127.0.0.1', port: DEFAULT_PORT, path: urlPath, method, timeout: timeoutMs },
            (res) => {
                let data = '';
                res.on('data', (chunk) => { data += chunk; });
                res.on('end', () => resolve({ status: res.statusCode, text: data }));
            }
        );
        req.on('error', () => resolve(null));
        req.on('timeout', () => { req.destroy(); resolve(null); });
        req.end();
    });
}

async function httpJson(method, urlPath, timeoutMs = 1500) {
    const res = await httpRequest(method, urlPath, timeoutMs);
    if (!res) return null;
    try {
        return { status: res.status, body: JSON.parse(res.text) };
    } catch {
        return { status: res.status, body: null };
    }
}

async function fetchCompanionState() {
    const res = await httpJson('GET', '/api/pairing', 1000);
    if (!res || res.status !== 200 || !res.body) {
        return { mode: 'offline', listener_active: false, agent_state: 'idle' };
    }
    return {
        mode: res.body.mode || 'active',
        listener_active: Boolean(res.body.listener_active),
        agent_state: res.body.agent_state || 'idle',
        public_url: res.body.public_url || null,
        tunnel_error: res.body.tunnel_error || null
    };
}

function updateStatusBar(state) {
    if (!statusBarItem) return;
    const mode = typeof state === 'string' ? state : state.mode;
    const listenerActive = typeof state === 'object' && Boolean(state.listener_active);
    const agentWorking = typeof state === 'object' && (state.agent_state === 'working' || state.agent_state === 'thinking');

    if (mode === 'standby') {
        statusBarItem.text = '$(device-mobile) Companion: Standby';
        statusBarItem.tooltip = 'Antigravity Mobile Companion is in STANDBY.\nClick for controls.';
        statusBarItem.backgroundColor = new vscode.ThemeColor('statusBarItem.warningBackground');
    } else if (mode === 'active') {
        statusBarItem.backgroundColor = undefined;
        if (listenerActive || agentWorking) {
            statusBarItem.text = '$(device-mobile) Companion: Live';
            statusBarItem.tooltip = 'Antigravity Mobile Companion is LIVE and listening for mobile prompts.\nClick for controls.';
        } else {
            statusBarItem.text = '$(device-mobile) Companion: Listener Idle';
            statusBarItem.tooltip = 'Companion daemon is online, but no Antigravity chat is listening yet.\nClick to copy the "Listen on mobile" prompt or scan the QR code.';
        }
    } else {
        statusBarItem.text = '$(device-mobile) Companion: Offline';
        statusBarItem.tooltip = 'Antigravity Mobile Companion is OFFLINE.\nClick to start.';
        statusBarItem.backgroundColor = undefined;
    }
}

async function refreshStatusBar() {
    const state = await fetchCompanionState();
    updateStatusBar(state);
    return state;
}

async function promptToArmListener() {
    const state = await refreshStatusBar();
    if (state.mode !== 'active' || state.listener_active || state.agent_state === 'working') {
        return;
    }
    const action = await vscode.window.showInformationMessage(
        'Mobile Companion is online. Paste the listener prompt into your Antigravity chat once to start receiving mobile prompts:',
        'Copy "Listen on mobile" Prompt',
        'Show Pairing URL & QR'
    );
    if (action === 'Copy "Listen on mobile" Prompt') {
        vscode.commands.executeCommand('antigravity.companion.copyListenerPrompt');
    } else if (action === 'Show Pairing URL & QR') {
        vscode.commands.executeCommand('antigravity.companion.showQR');
    }
}

function spawnDaemon(context) {
    const root = resolveCompanionRoot(context, 'run_companion.py');
    const pythonCmd = getPythonCmd(root);
    const runScript = path.join(root, 'run_companion.py');

    vscode.window.terminals
        .filter((t) => t.name === 'Antigravity Companion')
        .forEach((t) => t.dispose());

    const isPowerShell = process.platform === 'win32' && (
        !vscode.env.shell ||
        vscode.env.shell.toLowerCase().includes('powershell') ||
        vscode.env.shell.toLowerCase().includes('pwsh')
    );
    const prefix = (isPowerShell && pythonCmd.startsWith('"')) ? '& ' : '';

    const terminal = vscode.window.createTerminal({
        name: 'Antigravity Companion',
        cwd: root,
        env: { PLUGIN_ROOT: root }
    });
    terminal.show();
    terminal.sendText(`${prefix}${pythonCmd} "${runScript}"`);
    vscode.window.showInformationMessage('Starting Antigravity Mobile Companion via Cloudflare Quick Tunnel...');
    setTimeout(() => promptToArmListener(), 5000);
}

function escapeHtml(value) {
    return String(value || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function buildQrHtml(publicUrl, svgMarkup) {
    const safeUrl = escapeHtml(publicUrl);
    const qrBlock = svgMarkup
        ? `<div class="qr-wrap">${svgMarkup}</div>`
        : '<p class="muted">QR preview unavailable — copy or open the link below.</p>';

    return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <style>
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      padding: 24px;
      display: flex;
      justify-content: center;
      color: var(--vscode-foreground);
      background: var(--vscode-editor-background);
    }
    .card {
      max-width: 440px;
      width: 100%;
      border: 1px solid var(--vscode-panel-border);
      border-radius: 12px;
      padding: 22px;
      text-align: center;
    }
    h2 { margin: 0 0 8px; font-size: 1.2rem; }
    .muted { opacity: 0.78; font-size: 0.88rem; margin: 0 0 18px; line-height: 1.45; }
    .qr-wrap {
      background: #ffffff;
      padding: 14px;
      border-radius: 12px;
      display: inline-block;
      margin-bottom: 16px;
    }
    .qr-wrap svg { width: 220px; height: 220px; display: block; }
    .url-box {
      background: var(--vscode-textCodeBlock-background);
      border: 1px solid var(--vscode-panel-border);
      border-radius: 8px;
      padding: 10px 12px;
      font-family: ui-monospace, Consolas, monospace;
      font-size: 0.78rem;
      word-break: break-all;
      margin-bottom: 16px;
      text-align: left;
    }
    .actions { display: flex; gap: 10px; justify-content: center; flex-wrap: wrap; }
    button {
      border: none;
      border-radius: 6px;
      padding: 8px 14px;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
      color: var(--vscode-button-foreground);
      background: var(--vscode-button-background);
    }
    button.secondary {
      color: var(--vscode-button-secondaryForeground);
      background: var(--vscode-button-secondaryBackground);
    }
  </style>
</head>
<body>
  <div class="card">
    <h2>Antigravity Mobile Companion</h2>
    <p class="muted">Scan with your phone camera to open your live Cloudflare Quick Tunnel session.</p>
    ${qrBlock}
    <div class="url-box">${safeUrl}</div>
    <div class="actions">
      <button onclick="post('copy')">Copy URL</button>
      <button class="secondary" onclick="post('open')">Open in Browser</button>
      <button class="secondary" onclick="post('copyPrompt')">Copy Listener Prompt</button>
    </div>
  </div>
  <script>
    const vscode = acquireVsCodeApi();
    function post(type) { vscode.postMessage({ type }); }
  </script>
</body>
</html>`;
}

function activate(context) {
    statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    statusBarItem.command = 'antigravity.companion.menu';
    statusBarItem.show();
    context.subscriptions.push(statusBarItem);

    refreshStatusBar();
    const interval = setInterval(() => refreshStatusBar(), 5000);
    context.subscriptions.push({ dispose: () => clearInterval(interval) });

    const menuCmd = vscode.commands.registerCommand('antigravity.companion.menu', async () => {
        const items = [
            { label: '$(play) Start Companion Mode', description: 'Launch Cloudflare Quick Tunnel or wake from standby', action: 'start' },
            { label: '$(comment-discussion) Copy "Listen on mobile" Prompt', description: 'Paste in Antigravity chat once to connect mobile prompts', action: 'copyListenerPrompt' },
            { label: '$(debug-pause) Put into Standby', description: 'Pause remote approvals while keeping tunnel awake', action: 'standby' },
            { label: '$(device-mobile) Show Pairing URL & QR', description: 'Display scannable QR code and live remote URL', action: 'showQR' },
            { label: '$(globe) Open Mobile App in Browser', description: 'Launch mobile interface in your browser', action: 'openPWA' }
        ];
        const selection = await vscode.window.showQuickPick(items, { placeHolder: 'Antigravity Mobile Companion Controls' });
        if (!selection) return;
        vscode.commands.executeCommand(`antigravity.companion.${selection.action}`);
    });

    const copyListenerPromptCmd = vscode.commands.registerCommand('antigravity.companion.copyListenerPrompt', async () => {
        await vscode.env.clipboard.writeText(LISTENER_PROMPT);
        vscode.window.showInformationMessage('Copied! Paste into your Antigravity chat and press Enter to connect mobile prompts.');
    });

    const startCmd = vscode.commands.registerCommand('antigravity.companion.start', async () => {
        const state = await fetchCompanionState();
        if (state.mode === 'active') {
            if (!state.listener_active && state.agent_state !== 'working') {
                await promptToArmListener();
                return;
            }
            const action = await vscode.window.showInformationMessage(
                'Antigravity Mobile Companion is live and listening.',
                'Show Pairing URL & QR'
            );
            if (action === 'Show Pairing URL & QR') {
                vscode.commands.executeCommand('antigravity.companion.showQR');
            }
            return;
        }
        if (state.mode === 'standby') {
            const res = await httpJson('POST', '/api/companion/activate', 2000);
            if (res && res.status === 200) {
                await promptToArmListener();
                return;
            }
        }
        spawnDaemon(context);
    });

    const standbyCmd = vscode.commands.registerCommand('antigravity.companion.standby', () => {
        const root = resolveCompanionRoot(context, 'shutdown_companion.py');
        const pythonCmd = getPythonCmd(root);
        const shutdownScript = path.join(root, 'shutdown_companion.py');
        exec(`${pythonCmd} "${shutdownScript}"`, { cwd: root, env: { ...process.env, PLUGIN_ROOT: root } }, (err) => {
            if (err) {
                vscode.window.showErrorMessage(`Failed to enter Standby: ${err.message}`);
            } else {
                vscode.window.showInformationMessage('Companion Mode is now in Standby.');
                updateStatusBar({ mode: 'standby', listener_active: false, agent_state: 'idle' });
            }
        });
    });

    const showQRCmd = vscode.commands.registerCommand('antigravity.companion.showQR', async () => {
        const state = await fetchCompanionState();
        if (state.mode === 'offline') {
            const action = await vscode.window.showWarningMessage(
                'Mobile Companion daemon is offline. Start Companion Mode first.',
                'Start Companion Mode'
            );
            if (action === 'Start Companion Mode') {
                vscode.commands.executeCommand('antigravity.companion.start');
            }
            return;
        }

        const { public_url: publicUrl, tunnel_error: tunnelError } = state;
        if (!publicUrl) {
            vscode.window.showWarningMessage(`Remote tunnel offline: ${tunnelError || 'Cloudflare Quick Tunnel is still starting. Try again in a moment.'}`);
            return;
        }

        const qrRes = await httpRequest('GET', '/api/pairing/qr.svg', 2000);
        const svgMarkup = (qrRes && qrRes.status === 200) ? qrRes.text : '';

        if (qrPanel) {
            qrPanel.reveal(vscode.ViewColumn.One);
        } else {
            qrPanel = vscode.window.createWebviewPanel(
                'antigravityCompanionQR',
                'Antigravity Mobile Pairing',
                vscode.ViewColumn.One,
                { enableScripts: true }
            );
            qrPanel.onDidDispose(() => { qrPanel = null; });
            qrPanel.webview.onDidReceiveMessage(async (msg) => {
                if (msg.type === 'copy') {
                    await vscode.env.clipboard.writeText(publicUrl);
                    vscode.window.showInformationMessage('Pairing URL copied to clipboard!');
                } else if (msg.type === 'open') {
                    vscode.env.openExternal(vscode.Uri.parse(publicUrl));
                } else if (msg.type === 'copyPrompt') {
                    vscode.commands.executeCommand('antigravity.companion.copyListenerPrompt');
                }
            });
        }
        qrPanel.webview.html = buildQrHtml(publicUrl, svgMarkup);
    });

    const openPWACmd = vscode.commands.registerCommand('antigravity.companion.openPWA', async () => {
        const state = await fetchCompanionState();
        if (state.mode === 'offline') {
            const action = await vscode.window.showWarningMessage(
                'Mobile Companion daemon is offline. Start Companion Mode first.',
                'Start Companion Mode'
            );
            if (action === 'Start Companion Mode') {
                vscode.commands.executeCommand('antigravity.companion.start');
            }
            return;
        }

        if (!state.public_url) {
            vscode.window.showWarningMessage(`Remote tunnel offline: ${state.tunnel_error || 'Cloudflare Quick Tunnel is not ready yet.'}`);
            return;
        }
        vscode.env.openExternal(vscode.Uri.parse(state.public_url));
    });

    context.subscriptions.push(menuCmd, copyListenerPromptCmd, startCmd, standbyCmd, showQRCmd, openPWACmd);
}

function deactivate() {
    if (statusBarItem) {
        statusBarItem.dispose();
    }
    if (qrPanel) {
        qrPanel.dispose();
    }
}

module.exports = {
    activate,
    deactivate
};
