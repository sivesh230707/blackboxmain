// Shared IPC channel names between the main process and the renderer preload bridge.
// Keep these in sync with the preload `window.blackbox` API surface.

export const CHANNELS = {
  // window controls
  WIN_MINIMIZE: "bb:window:minimize",
  WIN_TOGGLE_MAXIMIZE: "bb:window:toggle-maximize",
  WIN_CLOSE: "bb:window:close",
  WIN_IS_MAXIMIZED: "bb:window:is-maximized",
  WIN_ON_MAXIMIZE_CHANGE: "bb:window:on-maximize-change",

  // app info
  APP_INFO: "bb:app:info",

  // exports
  EXPORT_PDF: "bb:export:pdf",
  SAVE_FILE: "bb:save:file",

  // clipboard
  COPY_TEXT: "bb:clipboard:copy",

  // safe storage (DPAPI-backed) for provider API keys
  SAFE_ENCRYPT: "bb:safe:encrypt",
  SAFE_DECRYPT: "bb:safe:decrypt",

  // external links / shell
  OPEN_EXTERNAL: "bb:shell:open-external",

  // auto-updater stub
  UPDATE_CHECK: "bb:update:check",
  UPDATE_ON_STATUS: "bb:update:on-status",

  // backend lifecycle
  BACKEND_READY: "bb:backend:ready",
};
