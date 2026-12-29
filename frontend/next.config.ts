import type { NextConfig } from "next";

// The demo is a plain static site that replays recorded runs, so it needs no server.
// Static export does not support cache components or partial prefetching yet.
const demo = process.env.NEXT_PUBLIC_DEMO === "1";

const nextConfig: NextConfig = {
  ...(demo ? { output: "export" as const } : {}),
  experimental: {
    agentFeedback: true,
  },
  cacheComponents: !demo,
  partialPrefetching: !demo,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
