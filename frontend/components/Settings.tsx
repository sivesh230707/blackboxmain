"use client";

import { useEffect, useState } from "react";
import { api, errorMessage, mediaUrl } from "@/lib/api";
import { copyText } from "@/lib/clipboard";
import { bridge } from "@/lib/desktop";
import { formatDay, providerLabel } from "@/lib/format";
import type { DeviceOut, SettingsOut, User } from "@/lib/types";
import {
  Button,
  EmptyState,
  ErrorState,
  Field,
  Icon,
  Modal,
  Pill,
  Skeleton,
  cx,
  inputClass,
  useToast,
} from "./ui";

interface SettingsProps {
  user: User;
}

export function Settings({ user }: SettingsProps) {
  const isTeacher = user.role === "teacher";
  const toast = useToast();

  const [settings, setSettings] = useState<SettingsOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Keys
  const [newKeys, setNewKeys] = useState<{ gemini: string; openai: string; anthropic: string }>({
    gemini: "",
    openai: "",
    anthropic: "",
  });
  const [keyBusy, setKeyBusy] = useState<{ [k: string]: boolean }>({});

  // Test provider
  const [testProvider, setTestProvider] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [testing, setTesting] = useState(false);

  // Device dialog
  const [newDeviceName, setNewDeviceName] = useState("");
  const [newDeviceLecture, setNewDeviceLecture] = useState("");
  const [deviceBusy, setDeviceBusy] = useState(false);
  const [deviceError, setDeviceError] = useState<string | null>(null);
  const [showNewDevice, setShowNewDevice] = useState(false);
  const [editDevice, setEditDevice] = useState<DeviceOut | null>(null);
  const [editKey, setEditKey] = useState("");

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setSettings(await api.settings());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const saveSettings = async () => {
    setSaving(true);
    try {
      const next = await api.updateSettings({
        vision_provider: settings?.vision_provider ?? undefined,
        llm_provider: settings?.llm_provider ?? undefined,
        gemini_model: settings?.gemini_model ?? undefined,
        openai_model: settings?.openai_model ?? undefined,
        anthropic_model: settings?.anthropic_model ?? undefined,
        allow_demo_fallback: settings?.allow_demo_fallback,
      });
      setSettings(next);
      toast("Settings saved");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const setProvider = async (field: "vision_provider" | "llm_provider", value: string) => {
    if (!settings) return;
    setSettings({ ...settings, [field]: value });
    await saveSettings();
  };

  const setModel = async (field: "gemini_model" | "openai_model" | "anthropic_model", value: string) => {
    if (!settings) return;
    setSettings({ ...settings, [field]: value });
    await saveSettings();
  };

  const toggleDemoFallback = async () => {
    if (!settings) return;
    setSettings({ ...settings, allow_demo_fallback: !settings.allow_demo_fallback });
    await saveSettings();
  };

  const setKey = async (provider: "gemini" | "openai" | "anthropic") => {
    const key = newKeys[provider].trim();
    if (!key) {
      setKeyBusy({ ...keyBusy, [provider]: false });
      toast("Enter an API key", "error");
      return;
    }
    setKeyBusy({ ...keyBusy, [provider]: true });
    try {
      const next = await api.setKey(provider, key);
      setSettings(next);
      setNewKeys((cur) => ({ ...cur, [provider]: "" }));
      toast(`${provider.charAt(0).toUpperCase() + provider.slice(1)} key saved (session only)`);
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setKeyBusy({ ...keyBusy, [provider]: false });
    }
  };

  const removeKey = async (provider: "gemini" | "openai" | "anthropic") => {
    if (!window.confirm(`Remove the ${provider} API key? It lives only in this session.`)) return;
    try {
      const next = await api.removeKey(provider);
      setSettings(next);
      toast(`${provider} key removed`);
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const runTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testProvider(testProvider ?? undefined);
      setTestResult({ ok: res.ok, message: res.message });
    } catch (err) {
      setTestResult({ ok: false, message: errorMessage(err) });
    } finally {
      setTesting(false);
    }
  };

  // ---------------- devices ----------------
  const [devices, setDevices] = useState<DeviceOut[]>([]);
  const [devicesLoading, setDevicesLoading] = useState(true);
  const [devicesError, setDevicesError] = useState<string | null>(null);

  const loadDevices = async () => {
    if (!isTeacher) return;
    setDevicesLoading(true);
    try {
      setDevices(await api.devices());
    } catch (err) {
      setDevicesError(errorMessage(err));
    } finally {
      setDevicesLoading(false);
    }
  };

  useEffect(() => {
    void loadDevices();
  }, []);

  const createDevice = async () => {
    const name = newDeviceName.trim();
    const lectureId = newDeviceLecture.trim() || undefined;
    if (!name) return setDeviceError("Give the device a name.");
    setDeviceBusy(true);
    setDeviceError(null);
    try {
      const created = await api.createDevice({ name, lecture_id: lectureId });
      setDevices((cur) => [created, ...cur]);
      setNewDeviceName("");
      setNewDeviceLecture("");
      setShowNewDevice(false);
      toast("Device created — copy its API key now, it's shown only once.");
    } catch (err) {
      setDeviceError(errorMessage(err));
    } finally {
      setDeviceBusy(false);
    }
  };

  const rotateDevice = async (device: DeviceOut) => {
    if (!window.confirm(`Rotate the API key for “${device.name}”? Devices using the old key will stop syncing.`)) return;
    setDeviceBusy(true);
    try {
      const created = await api.rotateDevice(device.id);
      setDevices((cur) => cur.map((d) => (d.id === device.id ? created : d)));
      toast("Key rotated — copy the new key now.");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeviceBusy(false);
    }
  };

  const revokeDevice = async (device: DeviceOut) => {
    if (!window.confirm(`Revoke “${device.name}”? It won't be able to send captures anymore.`)) return;
    setDeviceBusy(true);
    try {
      await api.revokeDevice(device.id);
      setDevices((cur) => cur.filter((d) => d.id !== device.id));
      toast("Device revoked");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeviceBusy(false);
    }
  };

  const lanHost = settings?.lan_host || "127.0.0.1";
  const port = settings?.port ?? 8765;
  const isLan = lanHost !== "127.0.0.1" && lanHost !== "localhost";

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Header */}
      <div className="shrink-0 border-b border-line/80 px-6 pb-5 pt-6 sm:px-8">
        <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.04em] text-ink">Settings</h1>
        <p className="mt-1.5 max-w-[640px] text-[13.5px] leading-relaxed text-muted">
          API keys live only in this computer's memory while Blackbox is running. Nothing is written to disk unless
          you add one, and there are no keys configured right now.
        </p>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5 sm:px-8">
        <div className="mx-auto max-w-[860px] pb-8">

          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-4 w-40" />
              <Skeleton className="h-11 w-full rounded-[12px]" />
              <Skeleton className="h-9 w-full rounded-full" />
              <Skeleton className="h-9 w-full rounded-full" />
            </div>
          ) : error ? (
            <ErrorState title="Couldn't load settings" message={error} onRetry={() => void load()} />
          ) : settings ? (
            <>
              {/* LLM provider */}
              <section className="rounded-[26px] border border-line bg-card p-5 shadow-soft sm:p-6">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Language model</h2>
                    <p className="mt-1 max-w-[520px] text-[12.5px] leading-relaxed text-muted">
                      Generates summaries and answers. Google Gemini is the default; add an OpenAI or Anthropic key
                      in Settings to switch.
                    </p>
                  </div>
                  <Pill tone="outline">{providerLabel(settings.llm_provider)}</Pill>
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  {["gemini", "openai", "anthropic", "demo"].map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => void setProvider("llm_provider", p)}
                      className={cx(
                        "flex h-9 items-center gap-2 rounded-[12px] border px-3 text-[13px] font-medium transition-colors",
                        settings.llm_provider === p
                          ? "border-primary bg-primary text-onprimary"
                          : "border-line bg-card text-ink hover:border-[#CFCEC9] hover:bg-white",
                      )}
                    >
                      <Icon name={p === "demo" ? "auto_awesome" : p === "gemini" ? "sms" : p === "openai" ? "open_in_browser" : "anthropic"} size={15} />
                      {providerLabel(p)}
                    </button>
                  ))}
                </div>

                <div className="mt-5 flex flex-wrap items-center gap-3">
                  <label className="text-[12.5px] font-medium text-muted">Models</label>
                  {(["gemini", "openai", "anthropic"] as const).map((p) => (
                    <div key={p} className="flex items-center gap-2.5 min-w-[150px]">
                      <span className="w-[90px] shrink-0 text-[12px] font-medium text-muted">{providerLabel(p)} model</span>
                      <input
                        value={settings[`${p}_model`]}
                        onChange={(e) => void setModel(`${p}_model`, e.target.value)}
                        className="h-10 flex-1 rounded-[11px] border border-line bg-card pl-3.5 text-[12.5px] text-ink focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10"
                        placeholder={p === "gemini" ? "gemini-2.5-flash" : p === "openai" ? "gpt-5o-mini" : "claude-3-7-sonnet-20250219"}
                      />
                    </div>
                  ))}
                </div>

                <div className="mt-4 flex items-center gap-2">
                  <input
                    id="demo-fallback"
                    type="checkbox"
                    checked={settings.allow_demo_fallback}
                    onChange={() => void toggleDemoFallback()}
                    className="rounded-[5px] border border-line text-primary focus:ring-ink"
                  />
                  <label htmlFor="demo-fallback" className="text-[13px] leading-relaxed text-muted">
                    Allow demo fallback when no key is set
                  </label>
                  <span className="ml-auto shrink-0 text-[12px] font-medium text-muted">
                    {settings.allow_demo_fallback ? "Demo answers anything" : "Real provider required"}
                  </span>
                </div>
              </section>

              {/* Provider keys */}
              <section className="mt-6 rounded-[26px] border border-line bg-card p-5 shadow-soft sm:p-6">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Provider API keys</h2>
                    <p className="mt-1 max-w-[520px] text-[12.5px] leading-relaxed text-muted">
                      Entered keys live only in this process's memory — they are never written to disk. Remove them
                        any time, or keep demo fallback on and skip keys entirely.
                    </p>
                  </div>
                </div>

                <div className="mt-4 space-y-3">
                  {(["gemini", "openai", "anthropic"] as const).map((provider) => {
                    const status = settings.keys[provider];
                    const configured = Boolean(status?.configured);
                    const source = status?.source ?? "none";
                    const masked = status?.masked ?? null;
                    return (
                      <div
                        key={provider}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-line bg-panel/70 px-4 py-3.5 sm:flex-nowrap"
                      >
                        <div className="flex items-center gap-3">
                          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line bg-card text-ink">
                            <Icon name={provider === "gemini" ? "sms" : provider === "openai" ? "open_in_browser" : "anthropic"} size={16} />
                          </div>
                          <div className="min-w-0">
                            <p className="text-[13px] font-medium text-ink">{providerLabel(provider)} key</p>
                            <span className="text-[12px] text-muted">
                              Source: {source === "settings" ? "This session" : source === "env" ? "Environment variable" : "Not configured"}
                            </span>
                          </div>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          {configured ? (
                            <>
                              <span className="flex h-8 items-center gap-1.5 rounded-full border border-line bg-card px-2.5 py-[1px] font-mono text-[11px] font-medium text-muted">
                                {masked ?? "••••"}
                              </span>
                              <Button size="sm" pill variant="danger" icon="delete" onClick={() => void removeKey(provider)}>
                                Remove
                              </Button>
                            </>
                          ) : (
                            <div className="flex items-end gap-2">
                              <input
                                value={newKeys[provider as keyof typeof newKeys]}
                                onChange={(e) => setNewKeys((cur) => ({ ...cur, [provider]: e.target.value }))}
                                placeholder="Enter API key (min 8 chars)"
                                className="h-10 w-[260px] rounded-[11px] border border-line bg-card pl-3 pr-9 text-[12.5px] text-ink focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10"
                              />
                              <Button
                                size="sm"
                                pill
                                variant="primary"
                                icon="arrow_upward"
                                loading={keyBusy[provider]}
                                disabled={!newKeys[provider].trim()}
                                onClick={() => void setKey(provider)}
                              >
                                Save
                              </Button>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* Provider test */}
              <section className="mt-6 rounded-[26px] border border-line bg-card p-5 shadow-soft sm:p-6">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Test a provider</h2>
                    <p className="mt-1 text-[12.5px] leading-relaxed text-muted">
                      Send a small JSON request to confirm the key works before you rely on it for a real lecture.
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex items-center gap-2">
                  <select
                    value={testProvider ?? ""}
                    onChange={(e) => setTestProvider(e.target.value || null)}
                    className="h-10 min-w-[150px] rounded-[11px] border border-line bg-card pl-3.5 text-[12.5px] text-ink focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10"
                    aria-label="Provider to test"
                  >
                    <option value="">Choose a provider</option>
                    <option value="demo">Demo AI</option>
                    <option value="gemini">Google Gemini</option>
                    <option value="openai">OpenAI</option>
                    <option value="anthropic">Anthropic</option>
                  </select>
                  <Button size="sm" pill variant="secondary" icon="check" loading={testing} disabled={!testProvider || testing} onClick={() => void runTest()}>
                    Test
                  </Button>
                </div>

                {testResult ? (
                  <div className="mt-3 flex items-center gap-2.5 rounded-[14px] border px-3 py-2.5">
                    <Icon name={testResult.ok ? "check_circle" : "error"} size={17} className={testResult.ok ? "text-[#166534]" : "text-error"} />
                    <span className="text-[13px] leading-relaxed">{testResult.ok ? "Connected OK — " : "Connection failed — "}{testResult.message}</span>
                  </div>
                ) : null}
              </section>

              {/* Local capture device (teacher only) */}
              {isTeacher ? (
                <section className="mt-6 rounded-[26px] border border-line bg-card p-5 shadow-soft sm:p-6">
                  <div className="flex items-start justify-between gap-3 mb-4">
                    <div>
                      <h2 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Capture devices</h2>
                      <p className="mt-1 max-w-[520px] text-[12.5px] leading-relaxed text-muted">
                        Each Pi Zero W (or any capture client) gets its own per-device API key. Keys rotate and revoke
                        instantly — nothing hardcoded.
                      </p>
                    </div>
                    <Button size="sm" pill icon="add" onClick={() => setShowNewDevice(true)}>
                      Add device
                    </Button>
                  </div>

                  {devicesLoading ? (
                    <div className="space-y-2">
                      {[0, 1, 2].map((i) => (
                        <Skeleton key={i} className="h-10 w-full rounded-[16px]" />
                      ))}
                    </div>
                  ) : devicesError ? (
                    <ErrorState title="Couldn't load devices" message={devicesError} onRetry={() => void loadDevices()} compact />
                  ) : devices.length === 0 ? (
                    <EmptyState icon="sensors" title="No capture devices" body="Add a Pi Zero W or other capture client so it can stream audio and board photos into a lecture." compact />
                  ) : (
                    <ul className="divide-y divide-line/70">
                      {devices.map((device) => (
                        <li key={device.id} className="flex flex-wrap items-center gap-x-3 gap-y-3 py-4 first:pt-0 last:pb-0">
                          <div className="flex items-center gap-2.5 min-w-[180px]">
                            <span
                              className={cx(
                                "h-1.5 w-1.5 shrink-0 rounded-full",
                                device.online ? "bg-ink" : "bg-line",
                              )}
                            />
                            <span className="text-[13px] font-medium text-ink">{device.name}</span>
                            {device.revoked ? (
                              <Pill tone="error">Revoked</Pill>
                            ) : null}
                          </div>
                          <div className="shrink-0 text-right">
                            <p className="text-[11px] font-mono text-muted">
                              {device.key_prefix ?? "—"}
                            </p>
                            <p className="mt-1 text-[11px] text-muted">
                              {device.last_seen_at ? formatDay(device.last_seen_at) : "Never"}
                            </p>
                          </div>
                          <div className="ml-auto shrink-0 flex items-center gap-1.5">
                            <Button size="sm" pill variant="ghost" icon="refresh" onClick={() => void rotateDevice(device)}>
                              Rotate key
                            </Button>
                            <Button size="sm" pill variant="danger" icon="delete" onClick={() => void revokeDevice(device)}>
                              Revoke
                            </Button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              ) : null}

              {/* LAN / data dir */}
              <section className={`mt-6 rounded-[26px] border border-line bg-card p-5 shadow-soft sm:p-6 ${isLan ? "bg-[#FFF9F9]" : ""}`}>
                <div className="flex items-start justify-between gap-3 mb-4">
                  <div>
                    <h2 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Local network &amp; data</h2>
                    <p className="mt-1 max-w-[520px] text-[12.5px] leading-relaxed text-muted">
                      Blackbox stores lectures, transcripts and embeddings in a local data folder. A Pi Zero W on the
                      same Wi-Fi posts captures here — it must be able to reach this address.
                    </p>
                  </div>
                </div>

                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-[12px] font-medium text-muted">Backend address</p>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[12px] text-ink">
                          {window.location.protocol}//{lanHost}:{port}
                        </span>
                        {isLan ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-error/20 bg-errorbg px-2.5 py-[1px] text-[11px] text-error">
                            <Icon name="wifi" size={13} />
                            LAN mode
                          </span>
                        ) : null}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-[12px] font-medium text-muted">Data folder</p>
                      <p className="mt-0.5 font-mono text-[12px] text-ink truncate" title={settings.data_dir}>
                        {settings.data_dir}
                      </p>
                    </div>
                    <Button size="sm" pill variant="secondary" icon="folder_open" disabled={!bridge()?.isDesktop} title="Open data folder">
                      Open folder
                    </Button>
                  </div>

                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-[12px] font-medium text-muted">Desktop</p>
                      <p className="mt-0.5 text-[12px] text-ink">
                        {bridge()?.isDesktop ? "Electron desktop app" : "Browser preview"}
                      </p>
                    </div>
                    <span className="text-[12px] text-muted">builds to <code className="bg-panel px-1">Blackbox-Setup.exe</code></span>
                  </div>
                </div>
              </section>

            </>
          ) : null}
        </div>
      </div>

      {/* New device dialog */}
      <Modal open={showNewDevice} onClose={() => setShowNewDevice(false)} title="Add capture device" width={460}>
        <div className="space-y-4">
          <Field label="Device name" hint="e.g. Pi Zero W · Lab 204">
            <input
              value={newDeviceName}
              onChange={(e) => setNewDeviceName(e.target.value)}
              placeholder="Pi Zero W · Lab 204"
              className={inputClass}
              autoComplete="off"
            />
          </Field>
          <Field label="Link to lecture (optional)" hint="Starts streaming into this lecture when it's live.">
            <select
              value={newDeviceLecture}
              onChange={(e) => setNewDeviceLecture(e.target.value)}
              className={inputClass}
            >
              <option value="">None — assign later</option>
            </select>
          </Field>
          <p className="text-[12px] leading-relaxed text-muted">
            A per-device API key is created once and shown only here. Copy it to the Pi client config before closing.
          </p>
        </div>
        <div className="mt-6 flex items-center justify-between gap-2">
          <Button size="sm" pill variant="ghost" onClick={() => setShowNewDevice(false)}>
            Cancel
          </Button>
          <Button size="sm" pill variant="primary" loading={deviceBusy} disabled={!newDeviceName.trim()} onClick={() => void createDevice()}>
            Add device
          </Button>
        </div>
      </Modal>

    </div>
  );
}
