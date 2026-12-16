const vscode = require('vscode');
const { exec } = require('child_process');
const fs = require('fs');
const path = require('path');
const http = require('http');

const LISTENER_PROMPT = 'Listen for my mobile companion prompts and keep the listener active.';
let statusBarItem;

function getSettings() {
    const cfg = vscode.workspace.getConfiguration('antigravity.companion');
    return {
        port: Number(cfg.get('port', 8765)) || 8765,
        enableTunnel: cfg.get('enableTunnel', true),
        tunnelProvider: String(cfg.get('tunnelProvider', 'ngrok') || 'ngrok'),
        ngrokAuthtoken: String(cfg.get('ngrokAuthtoken', '') || '').trim(),
        ngrokDomain: String(cfg.get('ngrokDomain', '') || '').trim(),
        secretToken: String(cfg.get('secretToken', '') || '').trim()
    };
}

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

function buildDaemonEnv(root) {
    const s = getSettings();
    const env = {
        PLUGIN_ROOT: root,
        COMPANION_PORT: String(s.port),
        ENABLE_TUNNEL: s.enableTunnel ? 'true' : 'false',
        TUNNEL_PROVIDER: s.tunnelProvider
    };
    if (s.ngrokAuthtoken) env.NGROK_AUTHTOKEN = s.ngrokAuthtoken;
    if (s.ngrokDomain) env.NGROK_DOMAIN = s.ngrokDomain;
    if (s.secretToken) env.COMPANION_SECRET_TOKEN = s.secretToken;
    return env;
}

function httpJson(method, urlPath, timeoutMs = 1500) {
    const { port } = getSettings();
    return new Promise((resolve) => {
        const req = http.request(
            { host: '127.0.0.1', port, path: urlPath, method, timeout: timeoutMs },
            (res) => {
                let data = '';
                res.on('data', (chunk) => { data += chunk; });
                res.on('end', () => {
                    try {
                        resolve({ status: res.statusCode, body: JSON.parse(data) });
                    } catch {
                        resolve({ status: res.statusCode, body: null });
                    }
                });
            }
        );
        req.on('error', () => resolve(null));
        req.on('timeout', () => { req.destroy(); resolve(null); });
        req.end();
    });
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
        local_url: res.body.local_url || null,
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
            statusBarItem.tooltip = 'Companion daemon is online, but no Antigravity chat is listening yet.\nClick to copy the "Listen on mobile" prompt and paste it in chat.';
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
        'Show Pairing URL'
    );
    if (action === 'Copy "Listen on mobile" Prompt') {
        vscode.commands.executeCommand('antigravity.companion.copyListenerPrompt');
    } else if (action === 'Show Pairing URL') {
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

    const terminal = vscode.window.createTerminal({
        name: 'Antigravity Companion',
        cwd: root,
        env: buildDaemonEnv(root)
    });
    terminal.show();
    terminal.sendText(`${pythonCmd} "${runScript}"`);
    vscode.window.showInformationMessage('Starting Antigravity Mobile Companion daemon...');
    setTimeout(() => promptToArmListener(), 4000);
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
            { label: '$(play) Start Companion Mode', description: 'Enable mobile control or wake from standby', action: 'start' },
            { label: '$(comment-discussion) Copy "Listen on mobile" Prompt', description: 'Paste in Antigravity chat once to connect mobile prompts', action: 'copyListenerPrompt' },
            { label: '$(debug-pause) Put into Standby', description: 'Revert desktop permissions while keeping tunnel awake', action: 'standby' },
            { label: '$(refresh) Restart Companion Daemon', description: 'Reload settings and restart tunnel', action: 'restart' },
            { label: '$(device-mobile) Show Pairing URL', description: 'Display live remote and local Wi-Fi links', action: 'showQR' },
            { label: '$(globe) Open Mobile App in Browser', description: 'Launch PWA interface in your default browser', action: 'openPWA' },
            { label: '$(gear) Companion Settings', description: 'Configure Ngrok token, domain, provider, or port', action: 'settings' }
        ];
        const selection = await vscode.window.showQuickPick(items, { placeHolder: 'Antigravity Mobile Companion Controls' });
        if (!selection) return;

        if (selection.action === 'settings') {
            vscode.commands.executeCommand('workbench.action.openSettings', 'antigravity.companion');
        } else {
            vscode.commands.executeCommand(`antigravity.companion.${selection.action}`);
        }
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
                'Show Pairing URL',
                'Restart Daemon'
            );
            if (action === 'Show Pairing URL') {
                vscode.commands.executeCommand('antigravity.companion.showQR');
            } else if (action === 'Restart Daemon') {
                vscode.commands.executeCommand('antigravity.companion.restart');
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
        exec(`${pythonCmd} "${shutdownScript}"`, { cwd: root, env: { ...process.env, ...buildDaemonEnv(root) } }, (err) => {
            if (err) {
                vscode.window.showErrorMessage(`Failed to enter Standby: ${err.message}`);
            } else {
                vscode.window.showInformationMessage('Companion Mode is now in Standby.');
                updateStatusBar({ mode: 'standby', listener_active: false, agent_state: 'idle' });
            }
        });
    });

    const restartCmd = vscode.commands.registerCommand('antigravity.companion.restart', () => {
        const root = resolveCompanionRoot(context, 'shutdown_companion.py');
        const pythonCmd = getPythonCmd(root);
        const shutdownScript = path.join(root, 'shutdown_companion.py');
        exec(`${pythonCmd} "${shutdownScript}" --kill`, { cwd: root, env: { ...process.env, ...buildDaemonEnv(root) } }, () => {
            vscode.window.terminals
                .filter((t) => t.name === 'Antigravity Companion')
                .forEach((t) => t.dispose());
            setTimeout(() => spawnDaemon(context), 800);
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

        const { public_url: publicUrl, local_url: localUrl, tunnel_error: tunnelError } = state;
        if (publicUrl) {
            const action = await vscode.window.showInformationMessage(
                `Mobile Companion URL:\n${publicUrl}`,
                'Open in Browser',
                'Copy Remote URL',
                ...(localUrl ? ['Copy Local Wi-Fi URL'] : [])
            );
            if (action === 'Open in Browser') {
                vscode.env.openExternal(vscode.Uri.parse(publicUrl));
            } else if (action === 'Copy Remote URL') {
                await vscode.env.clipboard.writeText(publicUrl);
                vscode.window.showInformationMessage('Remote pairing URL copied to clipboard!');
            } else if (action === 'Copy Local Wi-Fi URL' && localUrl) {
                await vscode.env.clipboard.writeText(localUrl);
                vscode.window.showInformationMessage('Local Wi-Fi URL copied to clipboard!');
            }
            return;
        }

        const errDetail = tunnelError || 'No public tunnel URL is active.';
        const action = await vscode.window.showWarningMessage(
            `Remote tunnel offline: ${errDetail}`,
            'Open Settings',
            ...(localUrl ? ['Open Local Wi-Fi', 'Copy Local URL'] : [])
        );
        if (action === 'Open Settings') {
            vscode.commands.executeCommand('workbench.action.openSettings', 'antigravity.companion');
        } else if (action === 'Open Local Wi-Fi' && localUrl) {
            vscode.env.openExternal(vscode.Uri.parse(localUrl));
        } else if (action === 'Copy Local URL' && localUrl) {
            await vscode.env.clipboard.writeText(localUrl);
            vscode.window.showInformationMessage('Local Wi-Fi URL copied to clipboard!');
        }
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

        const { public_url: publicUrl, local_url: localUrl, tunnel_error: tunnelError } = state;
        const target = publicUrl || localUrl;
        if (!publicUrl && tunnelError) {
            vscode.window.showWarningMessage(`Remote tunnel offline (${tunnelError}). Opening Local Wi-Fi URL instead.`);
        }
        if (target) {
            vscode.env.openExternal(vscode.Uri.parse(target));
        }
    });

    context.subscriptions.push(menuCmd, copyListenerPromptCmd, startCmd, standbyCmd, restartCmd, showQRCmd, openPWACmd);
}

function deactivate() {
    if (statusBarItem) {
        statusBarItem.dispose();
    }
}

module.exports = {
    activate,
    deactivate
};
