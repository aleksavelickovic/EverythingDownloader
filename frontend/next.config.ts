import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Thumbnails come from CDN domains unknown at build time (Instagram
  // rotates across scontent-*.cdninstagram.com and fbcdn-*.fbcdn.net
  // regions), so <Image> can't enumerate them in remotePatterns. Use
  // plain <img> on this project — simpler and correct.
};

export default nextConfig;
