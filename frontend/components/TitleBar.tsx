"use client";

import { useEffect, useState } from "react";
import { Icon, cx } from "./ui";

interface TitleBarProps {
  signedIn: boolean;
  backend: "checking" | "online" | "offline";
}

/**
 * Slim frameless title bar. In the Electron shell the whole strip is a drag region and the
 * right side hosts real window controls; in a browser it renders as a quiet status strip.
 */
export function TitleBar({ signedIn, backend }: TitleBarProps) {
  const [desktop, setDesktop] = useState(false);
  const [maximized, setMaximized] = useState(false);

  useEffect(() => {
    const w = window.blackbox?.window;
    setDesktop(Boolean(window.blackbox?.isDesktop && w));
    if (!w) return;
    let alive = true;
    w.isMaximized?.()
      .then((v) => {
        if (alive) setMaximized(Boolean(v));
      })
      .catch(() => {});
    const off = w.onMaximizeChange?.((v) => setMaximized(Boolean(v)));
    return () => {
      alive = false;
      off?.();
    };
  }, []);

  const statusLabel = backend === "online" ? "Backend connected" : backend === "offline" ? "Backend unreachable" : "Connecting…";

  return (
    <header className="drag relative z-50 flex h-9 shrink-0 items-center justify-between pl-3 pr-1 select-none">
      <div className="flex items-center gap-2">
        <span aria-hidden="true" className="flex h-[18px] w-[18px] items-center justify-center rounded-[28%] bg-primary text-onprimary">
          <svg width="11" height="11" viewBox="0 0 64 64" fill="none">
            <rect x="14" y="14" width="36" height="36" rx="11" stroke="currentColor" strokeWidth="6" />
            <circle cx="32" cy="32" r="7" fill="currentColor" />
          </svg>
        </span>
        <span className="text-[12px] font-semibold tracking-[-0.015em] text-ink">Blackbox</span>
        {!desktop ? (
          <span className="ml-1 hidden rounded-full border border-line bg-card px-2 py-[2px] text-[10.5px] font-medium text-muted sm:inline">
            Browser preview
          </span>
        ) : null}
      </div>

      <div className="no-drag flex items-center gap-3">
        {signedIn ? (
          <span
            className="hidden items-center gap-1.5 text-[11.5px] text-muted md:inline-flex"
            title={statusLabel}
          >
            <span
              className={cx(
                "h-1.5 w-1.5 rounded-full",
                backend === "online" ? "bg-ink" : backend === "offline" ? "bg-error" : "bg-muted/50 animate-pulse-dot",
              )}
            />
            {statusLabel}
          </span>
        ) : null}

        {desktop ? (
          <div className="flex items-center gap-0.5 pl-2">
            <WindowButton icon="remove" label="Minimize" onClick={() => window.blackbox?.window?.minimize()} />
            <WindowButton
              icon={maximized ? "filter_none" : "crop_square"}
              label={maximized ? "Restore" : "Maximize"}
              onClick={() => window.blackbox?.window?.toggleMaximize()}
              small={!maximized}
            />
            <WindowButton icon="close" label="Close" onClick={() => window.blackbox?.window?.close()} danger />
          </div>
        ) : (
          <span className="w-2" />
        )}
      </div>
    </header>
  );
}

function WindowButton({
  icon,
  label,
  onClick,
  danger = false,
  small = false,
}: {
  icon: string;
  label: string;
  onClick: () => void;
  danger?: boolean;
  small?: boolean;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className={cx(
        "flex h-8 w-10 items-center justify-center rounded-[9px] text-muted transition-colors",
        danger ? "hover:bg-error hover:text-white" : "hover:bg-panel hover:text-ink",
      )}
    >
      <Icon name={icon} size={small ? 12 : 15} />
    </button>
  );
}
