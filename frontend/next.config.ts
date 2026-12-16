import type { NextConfig } from "next";

const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Allow the dev server to be opened through preview/tunnel hosts.
  allowedDevOrigins: ["*.e2b.app", "*.e2b.dev", "localhost", "127.0.0.1"],
  // The browser only ever talks to this Next.js origin; /api/* is proxied to FastAPI.
  // This keeps the session cookie first-party and avoids CORS in production.
  async redirects() {
    return [
      // v1 paths
      { source: "/my-numbers", destination: "/my-services?tab=numbers", permanent: true },
      { source: "/my-numbers/:id", destination: "/my-services/numbers/:id", permanent: true },
      { source: "/checkout/:id(\\d+)", destination: "/checkout/number/:id", permanent: true },
      // v8.1: the Paystack return page became the payment status page (query string is kept)
      { source: "/wallet/callback", destination: "/wallet/payment", permanent: true },
    ];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
};

export default nextConfig;
