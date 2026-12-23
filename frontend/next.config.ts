import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  reactStrictMode: true,
  // Static export served from app:// in Electron and from any static host in dev.
  assetPrefix: undefined,
  typescript: { ignoreBuildErrors: false },
};

export default nextConfig;
