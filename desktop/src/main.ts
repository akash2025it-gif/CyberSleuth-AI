import { app, BrowserWindow, dialog, ipcMain, session } from "electron";
import * as path from "node:path";

const DEV_UI_URL = process.env.CYBERSLEUTH_DEV_URL || "http://127.0.0.1:5173";
const USE_BUILT_FRONTEND =
  app.isPackaged || process.env.CYBERSLEUTH_USE_DIST === "1";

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
    const allowedLocal =
      targetUrl.startsWith("http://127.0.0.1:5173") ||
      targetUrl.startsWith("file://");
    if (!allowedLocal) {
      event.preventDefault();
    }
  });

  if (!USE_BUILT_FRONTEND) {
    void mainWindow.loadURL(DEV_UI_URL);
  } else {
    const prodHtml = path.resolve(__dirname, "../../frontend/dist/index.html");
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

  registerIpcHandlers();
  createMainWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow();
    }
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
