/**
 * Feature flags — read from NEXT_PUBLIC_* env vars at build time.
 *
 * Add a flag here when shipping a major behind-the-flag feature so we can
 * roll out / roll back without reverting code. Defaults are conservative
 * (off) — set the env var to "true" to enable.
 *
 * Usage:
 *   import { flags } from "@/lib/feature-flags";
 *   if (flags.READINESS_V2) { ... }
 */

function readBool(value: string | undefined, fallback: boolean): boolean {
  if (value === undefined) return fallback;
  return value === "true" || value === "1";
}

export const flags = {
  /** AI-Readiness v2 (ISO/IEC 5259-aligned). Off by default in Phase 0. */
  READINESS_V2: readBool(process.env.NEXT_PUBLIC_READINESS_V2, false),
} as const;

export type FeatureFlag = keyof typeof flags;
