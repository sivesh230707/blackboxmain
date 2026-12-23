// Bridge to the Electron preload script (window.blackbox). Every call is optional so
// the same renderer runs in a plain browser during `next dev`.

export interface ExportResult {
  saved: boolean;
  path?: string;
  error?: string;
}

export interface BlackboxBridge {
  isDesktop?: boolean;
  apiBase?: string;
  version?: string;
  platform?: string;
  exportPdf?: (payload: { html: string; suggestedName: string }) => Promise<ExportResult>;
  saveFile?: (payload: { suggestedName: string; content: string; mime?: string }) => Promise<ExportResult>;
  openExternal?: (url: string) => Promise<boolean> | boolean;
  copyText?: (text: string) => Promise<boolean> | boolean;
  window?: {
    minimize: () => void;
    toggleMaximize: () => void;
    close: () => void;
    isMaximized?: () => Promise<boolean>;
    onMaximizeChange?: (cb: (maximized: boolean) => void) => () => void;
  };
  onMenuAction?: (cb: (action: string) => void) => () => void;
  onUpdateStatus?: (cb: (status: { state: string; version?: string; percent?: number; message?: string }) => void) => () => void;
  checkForUpdates?: () => Promise<unknown> | void;
}

declare global {
  interface Window {
    blackbox?: BlackboxBridge;
  }
}

export function bridge(): BlackboxBridge | undefined {
  return typeof window === "undefined" ? undefined : window.blackbox;
}

export function isDesktop(): boolean {
  return Boolean(bridge()?.isDesktop);
}
