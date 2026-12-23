"use client";

import dynamic from "next/dynamic";

// The whole workspace is client-side; the static export ships a single HTML shell.
const App = dynamic(
  () => import("@/components/App").then((mod) => mod.App),
  {
    ssr: false,
  loading: () => (
    <div className="flex h-screen items-center justify-center bg-bg text-muted">
      <div className="flex items-center gap-3 text-[14px]">
        <span className="material-symbols-outlined animate-spin" style={{ fontSize: 20 }}>
          progress_activity
        </span>
        Starting Blackbox…
      </div>
    </div>
  ),
});

export default function Page() {
  return <App />;
}
