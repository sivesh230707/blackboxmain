"use strict";

const {
  contextBridge,
  ipcRenderer,
  nativeImage,
  safeStorage,
} = require("electron");

const {
  CHANNELS,
} = require("./shared/ipc");

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function isPromise(value) {
  return value != null && typeof value.then === "function";
}

// Wrap an ipcRenderer.invoke call so it resolves/rejects like a normal promise.
function invoke(channel, ...args) {
  return ipcRenderer.invoke(channel, ...args);
}

// ---------------------------------------------------------------------------
// Window controls
// ---------------------------------------------------------------------------

let maximizeListeners = [];

function windowControls() {
  const isMaximized = () => invoke(CHANNELS.WIN_IS_MAXIMIZED);

  const onMaximizeChange = (cb) => {
    const unsubscribe = ipcRenderer.on(CHANNELS.WIN_ON_MAXIMIZE_CHANGE, (_event, maximized) => {
      cb(maximized === true || maximized === 1);
    });
    maximizeListeners.push(unsubscribe);
    return () => {
      unsubscribe();
      maximizeListeners = maximizeListeners.filter((l) => l !== unsubscribe);
    };
  };

  return {
    minimize: () => ipcRenderer.send(CHANNELS.WIN_MINIMIZE),
    toggleMaximize: () => ipcRenderer.send(CHANNELS.WIN_TOGGLE_MAXIMIZE),
    close: () => ipcRenderer.send(CHANNELS.WIN_CLOSE),
    isMaximized,
    onMaximizeChange,
  };
}

// ---------------------------------------------------------------------------
// App info
// ---------------------------------------------------------------------------

function appInfo() {
  return invoke(CHANNELS.APP_INFO);
}

// ---------------------------------------------------------------------------
// Exports
// ---------------------------------------------------------------------------

function exportPdf(payload) {
  return invoke(CHANNELS.EXPORT_PDF, payload);
}

function saveFile(payload) {
  return invoke(CHANNELS.SAVE_FILE, payload);
}

// ---------------------------------------------------------------------------
// Clipboard
// ---------------------------------------------------------------------------

function copyText(text) {
  return invoke(CHANNELS.COPY_TEXT, text);
}

// ---------------------------------------------------------------------------
// Safe storage (DPAPI-backed, in-memory keys are encrypted at rest in Electron)
// ---------------------------------------------------------------------------

function safeEncrypt(plaintext) {
  return invoke(CHANNELS.SAFE_ENCRYPT, plaintext);
}

function safeDecrypt(ciphertext) {
  return invoke(CHANNELS.SAFE_DECRYPT, ciphertext);
}

// ---------------------------------------------------------------------------
// Shell / external links
// ---------------------------------------------------------------------------

function openExternal(url) {
  return invoke(CHANNELS.OPEN_EXTERNAL, url);
}

// ---------------------------------------------------------------------------
// Auto-updater stub
// ---------------------------------------------------------------------------

function checkForUpdates() {
  return invoke(CHANNELS.UPDATE_CHECK);
}

function onUpdateStatus(cb) {
  const sub = ipcRenderer.on(CHANNELS.UPDATE_ON_STATUS, (_event, status) => cb(status));
  return () => sub.remove();
}

// ---------------------------------------------------------------------------
// Expose the bridge to the renderer.
// Every method is optional so the same renderer works in a plain browser.
// ---------------------------------------------------------------------------

contextBridge.exposeInMainWorld("blackbox", {
  isDesktop: true,
  version: process.versions.electron || null,
  platform: process.platform,
  apiBase: null, // populated by the main process after the backend is reachable
  window: windowControls(),
  onMenuAction: (cb) => {
    const sub = ipcRenderer.on("bb:menu:action", (_event, action) => cb(action));
    return () => sub.remove();
  },
  exportPdf,
  saveFile,
  copyText,
  openExternal,
  safeStorage: {
    encrypt: safeEncrypt,
    decrypt: safeDecrypt,
  },
  onUpdateStatus,
  checkForUpdates,
  appInfo,
});

// Cleanup listeners when the page navigates away.
window.addEventListener("beforeunload", () => {
  maximizeListeners.forEach((unsub) => unsub());
  maximizeListeners = [];
});
