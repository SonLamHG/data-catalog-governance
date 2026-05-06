import fs from "fs";
import path from "path";
import type { NextConfig } from "next";

// Load root .env so frontend can read shared vars (e.g. GOOGLE_CLIENT_ID)
// without duplicating values into frontend/.env.local
function loadRootEnv() {
  const envPath = path.resolve(process.cwd(), "../.env");
  try {
    const content = fs.readFileSync(envPath, "utf-8");
    for (const line of content.split("\n")) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#")) continue;
      const eqIdx = trimmed.indexOf("=");
      if (eqIdx < 0) continue;
      const key = trimmed.slice(0, eqIdx).trim();
      const val = trimmed.slice(eqIdx + 1).trim().replace(/^["']|["']$/g, "");
      // Don't override values already set in the environment
      if (!(key in process.env)) process.env[key] = val;
    }
  } catch {
    // Root .env not found — that's fine in CI / production containers
  }
}

loadRootEnv();

const nextConfig: NextConfig = {
  output: "standalone",
  env: {
    // Expose GOOGLE_CLIENT_ID from root .env as the NEXT_PUBLIC_ variant
    // so @react-oauth/google can use it in the browser bundle
    NEXT_PUBLIC_GOOGLE_CLIENT_ID: process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID
      ?? process.env.GOOGLE_CLIENT_ID
      ?? "",
  },
};

export default nextConfig;
