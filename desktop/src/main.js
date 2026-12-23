"use strict";

// ---------------------------------------------------------------------------
// Electron main process — Blackbox desktop shell
//
// Responsibilities:
//   * Frameless window serving the Next.js static export (frontend/out)
//   * Spawning the FastAPI backend (dev: python -m app.main)
//   * Preload bridge IPC: window controls, exports, clipboard, safe storage,
//     shell links, auto-updater stub, app info
// ---------------------------------------------------------------------------

const { app, BrowserWindow, ipcMain, shell, dialog, safeStorage, clipboard } = require("electron");
const path = require("path");
const fs = require("fs");
const { spawn } = require("child_process");

const { CHANNELS } = require("./shared/ipc");

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------

let mainWindow = null;
let backendProc = null;
let apiBase = "http://127.0.0.1:8765";
const isDev = process.env.NODE_ENV === "development" || process.argv.includes("--dev");

// Resolve the repository root (desktop/src -> repo root).
function repoRoot() {
  return path.resolve(__dirname, "../../");
}

// ---------------------------------------------------------------------------
// Window
// ---------------------------------------------------------------------------

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1000,
    minHeight: 700,
    frame: false, // frameless: the renderer draws its own title bar (see TitleBar.tsx)
    titleBarStyle: "hidden",
    backgroundColor: "#F7F7F5",
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  const indexPath = path.join(repoRoot(), "frontend", "out", "index.html");
  mainWindow.loadFile(indexPath);

  mainWindow.once("ready-to-show", () => {
    mainWindow.show();
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    void shell.openExternal(url).catch(() => {});
    return { action: "deny" };
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// ---------------------------------------------------------------------------
// Backend
// ---------------------------------------------------------------------------

function findPython() {
  const candidates = [
    process.env.BLACKBOX_PYTHON,
    process.env.VENV_PYTHON,
    path.join(repoRoot(), ".venv", "Scripts", "python.exe"),
    "python",
    "python3",
  ];
  for (const c of candidates) {
    if (c) return c;
  }
  return "python";
}

function startBackend() {
  const backendDir = path.join(repoRoot(), "backend");
  const dataDir = process.env.BLACKBOX_DATA_DIR || path.join(repoRoot(), "build", "dev-data");
  const python = findPython();
  const args = ["-m", "app.main", "--port", "8765"];
  const env = { ...process.env, PYTHONUTF8: "1", BLACKBOX_DATA_DIR: dataDir };
  backendProc = spawn(python, args, { cwd: backendDir, env, stdio: ["ignore", "pipe", "pipe"] });
  backendProc.stdout.on("data", (d) => console.log("[backend]", d.toString().replace(/\n$/, "")));
  backendProc.stderr.on("data", (d) => console.error("[backend]", d.toString().replace(/\n$/, "")));
  backendProc.on("close", (code) => {
    backendProc = null;
    console.log("[backend] exited", code);
  });
  console.log(`[backend] spawned ${python} -m app.main --port 8765 (cwd=${backendDir})`);
}

function stopBackend() {
  if (backendProc) {
    try {
      backendProc.kill("SIGTERM");
    } catch {
      /* ignore */
    }
    backendProc = null;
  }
}

// ---------------------------------------------------------------------------
// App lifecycle
// ---------------------------------------------------------------------------

app.whenReady().then(() => {
  createWindow();
  startBackend();
});

app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") app.quit();
});

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});

// ---------------------------------------------------------------------------
// IPC — one-way window commands (renderer -> main)
// ---------------------------------------------------------------------------

ipcMain.on(CHANNELS.WIN_MINIMIZE, () => {
  if (mainWindow) mainWindow.minimize();
});
ipcMain.on(CHANNELS.WIN_TOGGLE_MAXIMIZE, () => {
  if (!mainWindow) return;
  if (mainWindow.isMaximized()) mainWindow.unmaximize();
  else mainWindow.maximize();
});
ipcMain.on(CHANNELS.WIN_CLOSE, () => {
  if (mainWindow) mainWindow.close();
});

// ---------------------------------------------------------------------------
// IPC — request/response handlers
// ---------------------------------------------------------------------------

ipcMain.handle(CHANNELS.WIN_IS_MAXIMIZED, () => mainWindow ? mainWindow.isMaximized() : false);

ipcMain.handle(CHANNELS.APP_INFO, () => ({
  name: app.name,
  version: app.getVersion(),
  platform: process.platform,
  apiBase,
}));

// Expose a synchronous setter the renderer can call once (used by preload bridge).
ipcMain.on("bb:app:set-api-base", (_event, value) => {
  apiBase = String(value || "http://127.0.0.1:8765");
});

ipcMain.handle(CHANNELS.EXPORT_PDF, async (_event, payload) => {
  const { html, suggestedName } = payload || {};
  const result = { saved: false, path: undefined, error: undefined };
  let pdfWin = null;
  try {
    pdfWin = new BrowserWindow({
      width: 800,
      height: 600,
      show: false,
      webPreferences: {
        nodeIntegration: false,
        contextIsolation: true,
        preload: path.join(__dirname, "preload.js"),
      },
    });
    await pdfWin.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(html || ""));
    const pdfBuffer = await pdfWin.webContents.printToPDF({
      printBackground: true,
      margin: { top: 20, bottom: 20, left: 18, right: 18 },
      pageSize: "Letter",
    });
    const chosen = await dialog.showSaveDialog(mainWindow, {
      defaultPath: suggestedName || "Blackbox Summary.pdf",
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (!chosen.canceled) {
      fs.writeFileSync(chosen.filePath, pdfBuffer);
      result.saved = true;
      result.path = chosen.filePath;
    }
  } catch (err) {
    result.error = err.message || String(err);
  } finally {
    if (pdfWin) pdfWin.destroy();
  }
  return result;
});

ipcMain.handle(CHANNELS.SAVE_FILE, async (_event, payload) => {
  const { suggestedName, content, mime } = payload || {};
  const result = { saved: false, path: undefined, error: undefined };
  try {
    const chosen = await dialog.showSaveDialog(mainWindow, {
      defaultPath: suggestedName || "Blackbox Export",
      filters: [{ name: mime || "Text", extensions: mime === "text/markdown" ? ["md"] : ["txt"] }],
    });
    if (!chosen.canceled) {
      fs.writeFileSync(chosen.filePath, content || "");
      result.saved = true;
      result.path = chosen.filePath;
    }
  } catch (err) {
    result.error = err.message || String(err);
  }
  return result;
});

ipcMain.handle(CHANNELS.COPY_TEXT, async (_event, text) => {
  try {
    clipboard.write({ text: String(text || "") });
    return true;
  } catch {
    return false;
  }
});

ipcMain.handle(CHANNELS.SAFE_ENCRYPT, async (_event, plaintext) => {
  try {
    if (!safeStorage.isEncryptionAvailable()) {
      return { ok: false, error: "encryption unavailable" };
    }
    const enc = safeStorage.encryptString(String(plaintext || ""));
    return { ok: true, value: Buffer.isBuffer(enc) ? enc.toString("base64") : String(enc) };
  } catch (err) {
    return { ok: false, error: err.message || String(err) };
  }
});

ipcMain.handle(CHANNELS.SAFE_DECRYPT, async (_event, ciphertextB64) => {
  try {
    if (!safeStorage.isEncryptionAvailable()) {
      return { ok: false, error: "encryption unavailable" };
    }
    const dec = safeStorage.decryptString(Buffer.from(String(ciphertextB64 || ""), "base64"));
    return { ok: true, value: dec };
  } catch (err) {
    return { ok: false, error: err.message || String(err) };
  }
});

ipcMain.handle(CHANNELS.OPEN_EXTERNAL, async (_event, url) => {
  try {
    await shell.openExternal(String(url));
    return true;
  } catch {
    return false;
  }
});

// ---------------------------------------------------------------------------
// Auto-updater stub
// ---------------------------------------------------------------------------

ipcMain.handle(CHANNELS.UPDATE_CHECK, async () => {
  // Stub: no auto-update server is wired in this build.
  return {
    state: "not-configured",
    version: app.getVersion(),
    message: "Auto-updater not configured in this build.",
  };
});
