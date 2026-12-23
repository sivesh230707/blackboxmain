"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { copyText } from "@/lib/clipboard";

export function cx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(" ");
}

// ---------------------------------------------------------------------------
// Icons (Material Symbols Outlined, bundled locally)
// ---------------------------------------------------------------------------
export function Icon({
  name,
  size = 18,
  fill = false,
  className = "",
  spin = false,
}: {
  name: string;
  size?: number;
  fill?: boolean;
  className?: string;
  spin?: boolean;
}) {
  return (
    <span
      aria-hidden="true"
      className={cx("material-symbols-outlined", fill && "ms-fill", spin && "animate-spin", className)}
      style={{ fontSize: `${size}px`, width: `${size}px`, height: `${size}px`, lineHeight: `${size}px` }}
    >
      {name}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Buttons
// ---------------------------------------------------------------------------
type Variant = "primary" | "secondary" | "ghost" | "danger" | "soft";

const variantClasses: Record<Variant, string> = {
  primary:
    "bg-primary text-onprimary hover:bg-[#242424] active:bg-[#333] disabled:bg-[#C9C8C4] disabled:text-white",
  secondary:
    "bg-card text-ink border border-line hover:border-[#CFCEC9] hover:bg-white disabled:text-muted/60 disabled:hover:border-line disabled:hover:bg-card",
  ghost: "text-muted hover:text-ink hover:bg-panel disabled:text-muted/40 disabled:hover:bg-transparent",
  danger: "text-error border border-transparent hover:border-error/25 hover:bg-errorbg disabled:opacity-40",
  soft: "bg-panel text-ink hover:bg-[#EAE9E5] disabled:text-muted/50",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: "sm" | "md" | "lg";
  pill?: boolean;
  loading?: boolean;
  icon?: string;
  iconRight?: string;
  block?: boolean;
}

export function Button({
  variant = "secondary",
  size = "md",
  pill = false,
  loading = false,
  icon,
  iconRight,
  block = false,
  className = "",
  children,
  disabled,
  ...rest
}: ButtonProps) {
  const sizes = {
    sm: "h-8 px-3 text-[12.5px] gap-1.5",
    md: "h-9 px-3.5 text-[13px] gap-2",
    lg: "h-11 px-5 text-[14px] gap-2",
  } as const;
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || loading}
      className={cx(
        "inline-flex shrink-0 items-center justify-center whitespace-nowrap font-medium tracking-[-0.005em] transition-colors duration-150 disabled:cursor-not-allowed",
        pill ? "rounded-full" : sizes[size] === sizes.lg ? "rounded-[12px]" : "rounded-[10px]",
        sizes[size],
        variantClasses[variant],
        block && "w-full",
        className,
      )}
    >
      {loading ? (
        <Icon name="progress_activity" size={size === "sm" ? 14 : 16} spin />
      ) : icon ? (
        <Icon name={icon} size={size === "sm" ? 15 : 17} />
      ) : null}
      {children}
      {iconRight && !loading ? <Icon name={iconRight} size={size === "sm" ? 15 : 17} /> : null}
    </button>
  );
}

export function IconButton({
  icon,
  label,
  size = 16,
  className = "",
  tone = "ghost",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  icon: string;
  label: string;
  size?: number;
  tone?: "ghost" | "outline" | "solid";
}) {
  const tones = {
    ghost: "text-muted hover:text-ink hover:bg-panel",
    outline: "border border-line bg-card text-ink hover:border-[#CFCEC9] hover:bg-white",
    solid: "bg-primary text-onprimary hover:bg-[#242424]",
  } as const;
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      {...rest}
      className={cx(
        "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-40",
        tones[tone],
        className,
      )}
    >
      <Icon name={icon} size={size} />
    </button>
  );
}

// ---------------------------------------------------------------------------
// Pills / chips
// ---------------------------------------------------------------------------
export function Pill({
  children,
  tone = "neutral",
  className = "",
  icon,
}: {
  children: ReactNode;
  tone?: "neutral" | "ink" | "outline" | "error" | "success";
  className?: string;
  icon?: string;
}) {
  const tones = {
    neutral: "bg-panel text-muted border-transparent",
    outline: "bg-card text-ink border-line",
    ink: "bg-primary text-onprimary border-transparent",
    error: "bg-errorbg text-error border-transparent",
    success: "bg-panel text-ink border-line",
  } as const;
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-[3px] text-[11.5px] font-medium leading-4 tracking-[0.005em]",
        tones[tone],
        className,
      )}
    >
      {icon ? <Icon name={icon} size={13} /> : null}
      {children}
    </span>
  );
}

export function LiveDot({ className = "" }: { className?: string }) {
  return <span className={cx("inline-block h-[7px] w-[7px] shrink-0 rounded-full bg-ink", className)} />;
}

// ---------------------------------------------------------------------------
// Segmented controls
// ---------------------------------------------------------------------------
export interface SegOption<T extends string> {
  value: T;
  label: string;
  icon?: string;
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  tone = "soft",
  size = "md",
  className = "",
  ariaLabel,
}: {
  options: SegOption<T>[];
  value: T;
  onChange: (value: T) => void;
  tone?: "soft" | "tabs";
  size?: "sm" | "md";
  className?: string;
  ariaLabel?: string;
}) {
  const isTabs = tone === "tabs";
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cx(
        "inline-flex items-center",
        isTabs ? "gap-1" : "rounded-full border border-line bg-panel p-1",
        className,
      )}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            role="tab"
            aria-selected={active}
            type="button"
            onClick={() => onChange(opt.value)}
            className={cx(
              "inline-flex items-center justify-center gap-1.5 rounded-full font-medium tracking-[-0.005em] transition-colors duration-150",
              size === "sm" ? "h-7 px-3 text-[12px]" : isTabs ? "h-9 px-4 text-[13.5px]" : "h-8 px-3.5 text-[12.5px]",
              active
                ? isTabs
                  ? "bg-primary text-onprimary"
                  : "seg-active text-ink"
                : "text-muted hover:text-ink",
            )}
          >
            {opt.icon ? <Icon name={opt.icon} size={size === "sm" ? 14 : 16} /> : null}
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Loading / empty / error states
// ---------------------------------------------------------------------------
export function Spinner({ size = 18, className = "" }: { size?: number; className?: string }) {
  return <Icon name="progress_activity" size={size} spin className={cx("text-muted", className)} />;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={cx("skeleton", className)} />;
}

export function EmptyState({
  icon,
  title,
  body,
  action,
  compact = false,
}: {
  icon: string;
  title: string;
  body?: ReactNode;
  action?: ReactNode;
  compact?: boolean;
}) {
  return (
    <div className={cx("flex flex-col items-center justify-center text-center", compact ? "py-8" : "py-14")}>
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-line bg-panel text-ink">
        <Icon name={icon} size={22} />
      </div>
      <h3 className="text-[15px] font-semibold tracking-[-0.015em] text-ink">{title}</h3>
      {body ? <div className="mt-1.5 max-w-[340px] text-[13px] leading-relaxed text-muted">{body}</div> : null}
      {action ? <div className="mt-5 flex flex-wrap items-center justify-center gap-2">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  message,
  onRetry,
  retryLabel = "Try again",
  compact = false,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  compact?: boolean;
}) {
  return (
    <div className={cx("flex flex-col items-center justify-center text-center", compact ? "py-8" : "py-12")}>
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-error/15 bg-errorbg text-error">
        <Icon name="error" size={22} />
      </div>
      <h3 className="text-[15px] font-semibold tracking-[-0.015em] text-ink">{title}</h3>
      <p className="mt-1.5 max-w-[360px] text-[13px] leading-relaxed text-muted">{message}</p>
      {onRetry ? (
        <Button className="mt-5" icon="refresh" onClick={onRetry}>
          {retryLabel}
        </Button>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Modal
// ---------------------------------------------------------------------------
export function Modal({
  open,
  onClose,
  title,
  subtitle,
  children,
  width = 460,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: ReactNode;
  width?: number;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center bg-black/25 p-6 animate-fade-in"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      role="presentation"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="max-h-[88vh] w-full overflow-y-auto rounded-[26px] border border-line bg-card p-7 shadow-lift animate-fade-up"
        style={{ maxWidth: width }}
      >
        <div className="mb-5 flex items-start justify-between gap-4">
          <div>
            <h2 className="text-[20px] font-semibold leading-tight tracking-[-0.03em] text-ink">{title}</h2>
            {subtitle ? <p className="mt-1.5 text-[13px] leading-relaxed text-muted">{subtitle}</p> : null}
          </div>
          <IconButton icon="close" label="Close" onClick={onClose} className="-mr-1 -mt-1" />
        </div>
        {children}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Copy button
// ---------------------------------------------------------------------------
export function CopyButton({
  text,
  label = "Copy LaTeX",
  compact = false,
  className = "",
  onResult,
}: {
  text: string;
  label?: string;
  compact?: boolean;
  className?: string;
  onResult?: (ok: boolean) => void;
}) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | null>(null);
  useEffect(
    () => () => {
      if (timer.current) window.clearTimeout(timer.current);
    },
    [],
  );
  const onClick = async () => {
    const ok = await copyText(text);
    onResult?.(ok);
    if (ok) {
      setCopied(true);
      if (timer.current) window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 1700);
    }
  };
  if (compact) {
    return (
      <button
        type="button"
        onClick={onClick}
        title={copied ? "Copied" : label}
        aria-label={copied ? "Copied" : label}
        className={cx(
          "inline-flex h-8 w-8 items-center justify-center rounded-full border border-line bg-card text-muted transition-colors hover:border-[#CFCEC9] hover:text-ink",
          copied && "text-ink",
          className,
        )}
      >
        <Icon name={copied ? "check" : "content_copy"} size={15} />
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={onClick}
      className={cx(
        "inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[12.5px] font-medium text-muted transition-colors hover:bg-white hover:text-ink",
        copied && "text-ink",
        className,
      )}
    >
      <Icon name={copied ? "check" : "content_copy"} size={15} />
      {copied ? "Copied" : label}
    </button>
  );
}

// ---------------------------------------------------------------------------
// Toasts
// ---------------------------------------------------------------------------
type ToastTone = "default" | "error";
interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

const ToastContext = createContext<(message: string, tone?: ToastTone) => void>(() => {});

export function useToast() {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const counter = useRef(0);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const push = useCallback(
    (message: string, tone: ToastTone = "default") => {
      counter.current += 1;
      const id = counter.current;
      setToasts((prev) => [...prev.slice(-2), { id, message, tone }]);
      window.setTimeout(() => dismiss(id), 3600);
    },
    [dismiss],
  );

  const value = useMemo(() => push, [push]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-6 z-[120] flex flex-col items-center gap-2 px-6"
      >
        {toasts.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => dismiss(t.id)}
            className={cx(
              "pointer-events-auto flex max-w-[520px] items-center gap-2 rounded-full px-4 py-2.5 text-left text-[13px] font-medium shadow-lift animate-fade-up",
              t.tone === "error" ? "bg-error text-white" : "bg-primary text-onprimary",
            )}
          >
            <Icon name={t.tone === "error" ? "error" : "check_circle"} size={16} fill />
            <span className="leading-snug">{t.message}</span>
          </button>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// ---------------------------------------------------------------------------
// Field primitives
// ---------------------------------------------------------------------------
export const inputClass =
  "h-10 w-full rounded-[11px] border border-line bg-card px-3.5 text-[13.5px] text-ink placeholder:text-muted/60 transition-colors focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10 disabled:opacity-60";

export function Field({
  label,
  hint,
  error,
  children,
  htmlFor,
}: {
  label: string;
  hint?: string;
  error?: string | null;
  children: ReactNode;
  htmlFor?: string;
}) {
  return (
    <label htmlFor={htmlFor} className="block">
      <span className="mb-1.5 flex items-baseline justify-between gap-3">
        <span className="text-[12.5px] font-medium text-ink">{label}</span>
        {hint ? <span className="text-[11.5px] text-muted">{hint}</span> : null}
      </span>
      {children}
      {error ? (
        <span className="mt-1.5 flex items-center gap-1 text-[12px] text-error">
          <Icon name="error" size={13} />
          {error}
        </span>
      ) : null}
    </label>
  );
}

// ---------------------------------------------------------------------------
// Inline Markdown-ish rendering for answers (paragraphs, bullet lists, **bold**)
// ---------------------------------------------------------------------------
function renderInline(text: string, keyPrefix: string): ReactNode[] {
  // Split on **bold** and `code` markers; KaTeX-like $...$ is left untouched as plain text.
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={`${keyPrefix}-${i}`} className="font-semibold text-ink">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={`${keyPrefix}-${i}`} className="rounded bg-panel px-1 py-0.5 font-mono text-[0.9em]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={`${keyPrefix}-${i}`}>{part}</span>;
  });
}

export function RichText({ text, className = "" }: { text: string; className?: string }) {
  const blocks = text
    .replace(/\r\n/g, "\n")
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  return (
    <div className={cx("space-y-2.5", className)}>
      {blocks.map((block, bi) => {
        const lines = block.split("\n");
        const isBullet = lines.every((l) => /^[-*•]\s+/.test(l.trim()));
        const isNumbered = lines.every((l) => /^\d+[.)]\s+/.test(l.trim()));
        if (isBullet || isNumbered) {
          const ListTag = isNumbered ? "ol" : "ul";
          return (
            <ListTag
              key={bi}
              className={cx("space-y-1.5 pl-5", isNumbered ? "list-decimal" : "list-disc", "marker:text-muted")}
            >
              {lines.map((l, li) => (
                <li key={li}>{renderInline(l.trim().replace(/^([-*•]|\d+[.)])\s+/, ""), `${bi}-${li}`)}</li>
              ))}
            </ListTag>
          );
        }
        return (
          <p key={bi} className="leading-[1.65]">
            {lines.map((l, li) => (
              <span key={li}>
                {li > 0 ? <br /> : null}
                {renderInline(l, `${bi}-${li}`)}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}
