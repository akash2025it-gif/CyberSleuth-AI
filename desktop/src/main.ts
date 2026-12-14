import { app, BrowserWindow, dialog, ipcMain, session } from "electron";
import { spawn, type ChildProcess } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";

const DEV_UI_URL = process.env.CYBERSLEUTH_DEV_URL || "http://127.0.0.1:5173";
const USE_BUILT_FRONTEND =
  app.isPackaged || process.env.CYBERSLEUTH_USE_DIST === "1";

let backendProcess: ChildProcess | null = null;

function isAllowedLocalUrl(rawUrl: string): boolean {
  const lower = rawUrl.toLowerCase();
  if (
    lower.startsWith("file://") ||
    lower.startsWith("devtools://") ||
    lower.startsWith("data:") ||
    lower.startsWith("blob:")
  ) {
    return true;
  }
  try {
    const parsed = new URL(rawUrl);
    return (
      (parsed.protocol === "http:" || parsed.protocol === "ws:") &&
      (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost")
    );
  } catch {
    return false;
  }
}

function resolveLocalBackendTarget(): { backendDir: string; pythonExe: string } | null {
  const candidates = [
    process.env.CYBERSLEUTH_BACKEND_DIR,
    path.join(process.resourcesPath, "backend"),
    path.resolve(__dirname, "../../backend"),
    path.resolve(__dirname, "../../../../../backend"),
  ].filter((c): c is string => Boolean(c));

  for (const dir of candidates) {
    const py =
      process.env.CYBERSLEUTH_PYTHON_EXE ||
      path.join(dir, ".venv", "Scripts", "python.exe");
    if (fs.existsSync(dir) && fs.existsSync(py)) {
      return { backendDir: dir, pythonExe: py };
    }
  }
  return null;
}

function maybeStartLocalBackend(): void {
  const shouldAutoStart =
    process.env.CYBERSLEUTH_AUTO_START_BACKEND === "1" ||
    (app.isPackaged && process.env.CYBERSLEUTH_AUTO_START_BACKEND !== "0");
  if (!shouldAutoStart) {
    return;
  }
  const target = resolveLocalBackendTarget();
  if (!target) {
    return;
  }
  const userDataRoot = app.getPath("userData");
  const childEnv: NodeJS.ProcessEnv = {
    ...process.env,
    CASE_WORKSPACES_ROOT:
      process.env.CASE_WORKSPACES_ROOT || path.join(userDataRoot, "storage", "cases"),
    REPORTS_OUTPUT_ROOT:
      process.env.REPORTS_OUTPUT_ROOT || path.join(userDataRoot, "generated_reports"),
    AUDIT_EXPORT_ROOT:
      process.env.AUDIT_EXPORT_ROOT || path.join(userDataRoot, "storage", "audit_exports"),
  };
  backendProcess = spawn(
    target.pythonExe,
    ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8741"],
    { cwd: target.backendDir, env: childEnv, stdio: "ignore", windowsHide: true },
  );
  backendProcess.on("error", () => {
    backendProcess = null;
  });
}

function stopLocalBackend(): void {
  const proc = backendProcess;
  if (!proc || proc.killed) {
    backendProcess = null;
    return;
  }
  const pid = proc.pid;
  backendProcess = null;
  if (process.platform === "win32" && pid) {
    spawn("taskkill", ["/pid", String(pid), "/T", "/F"], {
      stdio: "ignore",
      windowsHide: true,
    });
  } else {
    proc.kill();
  }
}

function createMainWindow(): BrowserWindow {
  const mainWindow = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1120,
    minHeight: 720,
    backgroundColor: "#171717",
    title: "CyberSleuth AI — Digital Forensics & Intelligence Workstation",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
    },
  });

  // Block external popups and unauthorized navigation.
  mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  mainWindow.webContents.on("will-navigate", (event, targetUrl) => {
    if (!isAllowedLocalUrl(targetUrl)) {
      event.preventDefault();
    }
  });

  if (!USE_BUILT_FRONTEND) {
    void mainWindow.loadURL(DEV_UI_URL);
  } else {
    const packagedHtml = path.resolve(__dirname, "../frontend/dist/index.html");
    const devDistHtml = path.resolve(__dirname, "../../frontend/dist/index.html");
    const prodHtml = app.isPackaged ? packagedHtml : devDistHtml;
    void mainWindow.loadFile(prodHtml);
  }

  return mainWindow;
}

function registerIpcHandlers(): void {
  ipcMain.handle("cybersleuth:runtime-info", () => ({
    appVersion: app.getVersion(),
    platform: process.platform,
    electronVersion: process.versions.electron,
    offlineOnly: true,
  }));

  // Manual folder selection dialog (used in Milestone 3 per-case evidence intake).
  ipcMain.handle("cybersleuth:select-evidence-folder", async (event) => {
    const win = BrowserWindow.fromWebContents(event.sender);
    const result = win
      ? await dialog.showOpenDialog(win, {
          title: "Select Case Evidence Folder (Read-Only Scan)",
          properties: ["openDirectory"],
        })
      : await dialog.showOpenDialog({
          title: "Select Case Evidence Folder (Read-Only Scan)",
          properties: ["openDirectory"],
        });

    if (result.canceled || result.filePaths.length === 0) {
      return { canceled: true, folderPath: null };
    }
    return { canceled: false, folderPath: result.filePaths[0] };
  });
}

app.whenReady().then(() => {
  // Deny remote permission requests by default for offline workstation safety.
  session.defaultSession.setPermissionRequestHandler((_wc, _perm, callback) => {
    callback(false);
  });

  // Enforce strict offline-only network isolation: block any non-local requests.
  session.defaultSession.webRequest.onBeforeRequest((details, callback) => {
    callback({ cancel: !isAllowedLocalUrl(details.url) });
  });

  maybeStartLocalBackend();
  registerIpcHandlers();
  createMainWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow();
    }
  });
});

app.on("before-quit", () => {
  stopLocalBackend();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
