import type { NextConfig } from "next";

// Where the FastAPI backend lives. The browser never talks to it directly:
// every /api/* request is forwarded by Next.js, so the session cookie stays first-party.
const API_URL = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Sign-in cookies belong to one address, and GitHub sends people back to the API's WEB_URL.
  // Visitors on the other production address are moved there, or sign-in fails.
  // Keep this in step with WEB_URL on Render. Webhooks are left alone.
  async redirects() {
    return [
      {
        source: "/:path((?!api/webhooks).*)",
        has: [{ type: "host", value: "veylith-eta.vercel.app" }],
        destination: "https://veylith-jxshua-kevin.vercel.app/:path",
        permanent: false,
      },
    ];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
