"use client";

import katex from "katex";
import { useMemo } from "react";

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function renderTex(latex: string, display = true): string {
  try {
    return katex.renderToString(latex, {
      displayMode: display,
      throwOnError: false,
      strict: "ignore",
      output: "html",
    });
  } catch {
    return `<code>${escapeHtml(latex)}</code>`;
  }
}

interface TexProps {
  latex: string;
  display?: boolean;
  className?: string;
}

/** Renders a LaTeX string with KaTeX. Display math scrolls horizontally instead of overflowing cards. */
export function Tex({ latex, display = true, className = "" }: TexProps) {
  const html = useMemo(() => renderTex(latex, display), [latex, display]);
  if (display) {
    return (
      <div
        className={`text-ink ${className}`}
        // KaTeX output is generated locally from lecture content with trust disabled.
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  }
  return <span className={className} dangerouslySetInnerHTML={{ __html: html }} />;
}
