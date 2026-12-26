import type { NextConfig } from "next";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8010";

// The browser only talks to this app. These paths are answered by the API.
const API_PATHS = [
  "/api/:path*",
  "/mcp",
  // Where assistants sign in.
  "/authorize",
  "/register",
  "/token",
  "/.well-known/:path*",
];

const nextConfig: NextConfig = {
  output: "standalone",
  // Stop `next dev` from writing instruction files for coding agents.
  agentRules: false,
  experimental: {
    agentUpgrade: false,
    // A slow model can be silent for longer than the default 30 seconds.
    proxyTimeout: 120_000,
  },
  turbopack: {
    // Otherwise Next.js goes looking for lockfiles in the folders above.
    root: __dirname,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  rewrites() {
    return API_PATHS.map((path) => ({
      source: path,
      destination: API_URL + path,
    }));
  },
  headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
          { key: "X-Content-Type-Options", value: "nosniff" },
        ],
      },
      {
        // The link itself is the key to a group order, so other sites never see it.
        source: "/g/:path*",
        headers: [{ key: "Referrer-Policy", value: "no-referrer" }],
      },
    ];
  },
};

export default nextConfig;
