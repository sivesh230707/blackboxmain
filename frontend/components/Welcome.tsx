"use client";

import { useState, type FormEvent } from "react";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { Role, User } from "@/lib/types";
import { Button, Field, Icon, IconButton, Segmented, cx, inputClass } from "./ui";
import { Tex } from "@/lib/katex";

const DEMO_ACCOUNTS: Array<{
  role: Role;
  label: string;
  name: string;
  email: string;
  password: string;
  blurb: string;
}> = [
  {
    role: "student",
    label: "Student",
    name: "Alex Rivera",
    email: "student@blackbox.local",
    password: "student123",
    blurb: "Notes, formulas and lecture questions",
  },
  {
    role: "teacher",
    label: "Teacher",
    name: "Prof. Maya Chen",
    email: "teacher@blackbox.local",
    password: "teacher123",
    blurb: "Live recording, analytics and sharing",
  },
];

export function Welcome({ onAuthed }: { onAuthed: (token: string, user: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("student");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const signInDemo = async (account: (typeof DEMO_ACCOUNTS)[number]) => {
    setError(null);
    setBusy(`demo-${account.role}`);
    try {
      const res = await api.login(account.email, account.password);
      onAuthed(res.token, res.user);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (mode === "login") {
      if (!email.trim() || !password) {
        setError("Enter your email and password.");
        return;
      }
      setBusy("form");
      try {
        const res = await api.login(email.trim(), password);
        onAuthed(res.token, res.user);
      } catch (err) {
        setError(err instanceof ApiError && err.status === 401 ? "Email or password is incorrect." : errorMessage(err));
        setBusy(null);
      }
      return;
    }
    if (!name.trim()) return setError("Enter your name.");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return setError("Enter a valid email address.");
    if (password.length < 6) return setError("Password needs at least 6 characters.");
    setBusy("form");
    try {
      const res = await api.register({ name: name.trim(), email: email.trim(), password, role });
      onAuthed(res.token, res.user);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? "An account with that email already exists. Sign in instead." : errorMessage(err));
      setBusy(null);
    }
  };

  const switchMode = (next: "login" | "register") => {
    setMode(next);
    setError(null);
  };

  return (
    <div className="relative flex h-full min-h-0 flex-1 flex-col overflow-y-auto overflow-x-hidden bg-bg">
      {/* Ambient blobs drift only on the welcome screen. */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="blob animate-blob-a" style={{ width: 540, height: 540, top: "-18%", left: "-10%" }} />
        <div className="blob blob-b animate-blob-b" style={{ width: 480, height: 480, bottom: "-22%", right: "14%" }} />
        <div className="blob blob-c animate-blob-c" style={{ width: 380, height: 380, top: "26%", right: "-8%" }} />
        <div className="blob blob-b animate-blob-a" style={{ width: 300, height: 300, bottom: "4%", left: "36%", opacity: 0.7 }} />
      </div>

      <div className="relative z-10 mx-auto flex min-h-full w-full max-w-[1200px] flex-1 flex-col px-8 pb-10 pt-8 lg:px-14">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <BrandMark />
            <span className="text-[15px] font-semibold tracking-[-0.02em] text-ink">Blackbox</span>
          </div>
          <span className="hidden items-center gap-1.5 text-[12.5px] text-muted sm:inline-flex">
            <Icon name="lock" size={14} />
            Runs locally on this computer
          </span>
        </div>

        <div className="grid flex-1 items-center gap-12 py-10 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,430px)] lg:gap-16 lg:py-6">
          {/* Hero */}
          <section className="max-w-[600px]">
            <p className="mb-5 inline-flex items-center gap-2 rounded-full border border-ink/10 bg-card/70 px-3 py-1.5 text-[12.5px] font-medium text-ink backdrop-blur">
              <span className="h-1.5 w-1.5 rounded-full bg-ink" />
              Classroom intelligence for the way you actually study
            </p>
            <h1 className="text-[52px] font-semibold leading-[0.98] tracking-[-0.055em] text-ink sm:text-[68px]">
              Every lecture,
              <br />
              remembered.
            </h1>
            <p className="mt-6 max-w-[460px] text-[16px] leading-[1.65] text-muted">
              Blackbox listens from the back of the room, reads the board, and turns each class into timestamped
              notes you can ask questions about.
            </p>

            {/* A specimen note, so the product explains itself at a glance. */}
            <div className="mt-9 max-w-[470px] rounded-[26px] border border-line bg-card/85 p-4 shadow-soft backdrop-blur-sm">
              <div className="flex items-center justify-between px-1.5 pb-3">
                <span className="text-[12.5px] font-medium text-muted">Operating Systems · Today</span>
                <span className="inline-flex items-center gap-1 rounded-full border border-line bg-panel px-2.5 py-1 text-[11.5px] font-medium text-ink">
                  <Icon name="schedule" size={13} />
                  With timestamps
                </span>
              </div>
              <div className="rounded-[18px] border border-line bg-panel/70 px-4 py-3.5">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-[12px] font-medium text-ink">Effective Access Time (EAT)</span>
                  <span className="font-mono text-[11.5px] text-muted">[15:10]</span>
                </div>
                <div className="rounded-[13px] border border-line/80 bg-card px-3 py-2.5">
                  <Tex
                    latex={String.raw`\mathrm{EAT} = (1-p)\left(t_{\mathrm{TLB}} + t_{\mathrm{mem}}\right) + p\left(t_{\mathrm{TLB}} + t_{\mathrm{fault}}\right)`}
                    className="text-[13.5px]"
                  />
                </div>
              </div>
              <div className="mt-3 flex items-start gap-2.5 px-1.5">
                <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary text-onprimary">
                  <Icon name="arrow_upward" size={13} />
                </div>
                <p className="text-[12.5px] leading-relaxed text-muted">
                  <span className="font-medium text-ink">Why does a 0.1% fault rate hurt so much?</span>
                  <br />
                  Answered from the lecture, with the exact moment to rewind to.
                </p>
              </div>
            </div>
          </section>

          {/* Auth card */}
          <section className="w-full">
            <div className="rounded-[30px] border border-line bg-card/95 p-7 shadow-lift backdrop-blur-sm sm:p-8">
              <div className="mb-7 flex items-start justify-between gap-4">
                <div>
                  <h2 className="text-[24px] font-semibold leading-tight tracking-[-0.035em] text-ink">
                    {mode === "login" ? "Welcome back" : "Create your account"}
                  </h2>
                  <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">
                    {mode === "login"
                      ? "Sign in to pick up where your last lecture left off."
                      : "Local accounts live only on this computer."}
                  </p>
                </div>
                <BrandMark size={40} />
              </div>

              {mode === "login" ? (
                <>
                  <div className="space-y-2.5">
                    {DEMO_ACCOUNTS.map((account) => (
                      <button
                        key={account.role}
                        type="button"
                        disabled={busy !== null}
                        onClick={() => signInDemo(account)}
                        className="group flex w-full items-center gap-3.5 rounded-[18px] border border-line bg-card px-4 py-3 text-left transition-colors hover:border-[#CBCAC5] hover:bg-white disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary text-[13px] font-semibold tracking-[0.02em] text-onprimary">
                          {account.name
                            .split(" ")
                            .map((p) => p[0])
                            .slice(0, 2)
                            .join("")}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center gap-2 text-[14px] font-medium text-ink">
                            {account.name}
                            <span className="rounded-full bg-panel px-2 py-0.5 text-[11px] font-medium text-muted">
                              {account.label}
                            </span>
                          </span>
                          <span className="mt-0.5 block truncate text-[12.5px] text-muted">{account.blurb}</span>
                        </span>
                        {busy === `demo-${account.role}` ? (
                          <Icon name="progress_activity" size={18} spin className="text-muted" />
                        ) : (
                          <Icon name="arrow_forward" size={18} className="text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-ink" />
                        )}
                      </button>
                    ))}
                  </div>
                  <p className="mt-2.5 px-1 text-[11.5px] leading-relaxed text-muted">
                    Demo accounts are pre-filled on this computer — one click signs you in as a student or a teacher.
                  </p>

                  <div className="my-6 flex items-center gap-3">
                    <span className="h-px flex-1 bg-line" />
                    <span className="text-[12px] text-muted">or sign in with email</span>
                    <span className="h-px flex-1 bg-line" />
                  </div>
                </>
              ) : null}

              <form onSubmit={submit} className="space-y-4" noValidate>
                {mode === "register" ? (
                  <>
                    <Field label="Full name" htmlFor="su-name">
                      <input
                        id="su-name"
                        className={inputClass}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Jordan Lee"
                        autoComplete="name"
                        maxLength={80}
                      />
                    </Field>
                    <div>
                      <span className="mb-1.5 block text-[12.5px] font-medium text-ink">I am joining as</span>
                      <Segmented
                        options={[
                          { value: "student", label: "Student", icon: "school" },
                          { value: "teacher", label: "Teacher", icon: "co_present" },
                        ]}
                        value={role}
                        onChange={(v) => setRole(v as Role)}
                        ariaLabel="Account role"
                      />
                    </div>
                  </>
                ) : null}

                <Field label="Email" htmlFor="auth-email">
                  <input
                    id="auth-email"
                    className={inputClass}
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@university.edu"
                    autoComplete="email"
                    spellCheck={false}
                  />
                </Field>

                <Field label="Password" htmlFor="auth-password" hint={mode === "register" ? "At least 6 characters" : undefined}>
                  <div className="relative">
                    <input
                      id="auth-password"
                      className={cx(inputClass, "pr-11")}
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder={mode === "register" ? "Choose a password" : "Your password"}
                      autoComplete={mode === "register" ? "new-password" : "current-password"}
                    />
                    <IconButton
                      icon={showPassword ? "visibility_off" : "visibility"}
                      label={showPassword ? "Hide password" : "Show password"}
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-1 top-1"
                      tabIndex={-1}
                      type="button"
                    />
                  </div>
                </Field>

                {error ? (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-[14px] border border-error/15 bg-errorbg px-3.5 py-2.5 text-[12.5px] leading-relaxed text-error"
                  >
                    <Icon name="error" size={15} className="mt-0.5" />
                    <span>{error}</span>
                  </div>
                ) : null}

                <Button type="submit" variant="primary" size="lg" block loading={busy === "form"} className="!rounded-full">
                  {mode === "login" ? "Sign in" : "Create account"}
                </Button>
              </form>

              <p className="mt-5 text-center text-[13px] text-muted">
                {mode === "login" ? "New to Blackbox? " : "Already have an account? "}
                <button
                  type="button"
                  onClick={() => switchMode(mode === "login" ? "register" : "login")}
                  className="font-medium text-ink underline decoration-line underline-offset-4 transition-colors hover:decoration-ink"
                >
                  {mode === "login" ? "Create an account" : "Sign in instead"}
                </button>
              </p>
            </div>
            <p className="mt-4 text-center text-[11.5px] text-muted">
              Transcripts, board notes and API keys stay in your local Blackbox data folder.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}

export function BrandMark({ size = 32 }: { size?: number }) {
  return (
    <span
      aria-hidden="true"
      className="inline-flex shrink-0 items-center justify-center rounded-[28%] bg-primary text-onprimary"
      style={{ width: size, height: size }}
    >
      <svg width={size * 0.62} height={size * 0.62} viewBox="0 0 64 64" fill="none">
        <rect x="14" y="14" width="36" height="36" rx="11" stroke="currentColor" strokeWidth="5.5" />
        <circle cx="32" cy="32" r="7" fill="currentColor" />
      </svg>
    </span>
  );
}
