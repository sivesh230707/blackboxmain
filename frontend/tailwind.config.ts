import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#F7F7F5",
        ink: "#111111",
        muted: "#6B6B6B",
        panel: "#F3F2EF",
        card: "#FCFCFB",
        line: "#E7E7E4",
        primary: "#000000",
        onprimary: "#FFFFFF",
        error: "#BA1A1A",
        errorbg: "#FBEFEF",
      },
      fontFamily: {
        sans: ["var(--font-geist-sans)", "Geist", "Segoe UI", "system-ui", "sans-serif"],
        mono: ["var(--font-geist-mono)", "Geist Mono", "ui-monospace", "monospace"],
      },
      borderRadius: {
        card: "26px",
        panel: "20px",
        control: "11px",
      },
      boxShadow: {
        soft: "0 1px 2px rgba(17,17,17,.04), 0 14px 34px -18px rgba(17,17,17,.14)",
        lift: "0 2px 4px rgba(17,17,17,.05), 0 22px 48px -22px rgba(17,17,17,.22)",
        chip: "0 1px 2px rgba(17,17,17,.06)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "fade-in": {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        "pulse-dot": {
          "0%, 100%": { opacity: "1", transform: "scale(1)" },
          "50%": { opacity: ".35", transform: "scale(.82)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-320px 0" },
          "100%": { backgroundPosition: "320px 0" },
        },
        "blob-a": {
          "0%": { transform: "translate(0, 0) scale(1)" },
          "50%": { transform: "translate(70px, -40px) scale(1.08)" },
          "100%": { transform: "translate(-30px, 30px) scale(.96)" },
        },
        "blob-b": {
          "0%": { transform: "translate(0, 0) scale(1)" },
          "50%": { transform: "translate(-80px, 50px) scale(1.1)" },
          "100%": { transform: "translate(40px, -30px) scale(.94)" },
        },
        "blob-c": {
          "0%": { transform: "translate(0, 0) scale(1)" },
          "50%": { transform: "translate(40px, 60px) scale(.92)" },
          "100%": { transform: "translate(-50px, -20px) scale(1.05)" },
        },
        "dot-bounce": {
          "0%, 80%, 100%": { opacity: ".25", transform: "translateY(0)" },
          "40%": { opacity: "1", transform: "translateY(-3px)" },
        },
      },
      animation: {
        "fade-up": "fade-up .28s cubic-bezier(.22,.8,.3,1) both",
        "fade-in": "fade-in .2s ease-out both",
        "pulse-dot": "pulse-dot 1.6s ease-in-out infinite",
        shimmer: "shimmer 1.5s linear infinite",
        "blob-a": "blob-a 24s ease-in-out infinite alternate",
        "blob-b": "blob-b 30s ease-in-out infinite alternate",
        "blob-c": "blob-c 27s ease-in-out infinite alternate",
      },
    },
  },
  plugins: [],
};

export default config;
