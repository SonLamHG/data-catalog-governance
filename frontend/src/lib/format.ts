export function formatDate(iso: string | null | undefined, locale: "vi" | "en" = "vi"): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    return d.toLocaleString(locale === "en" ? "en-US" : "vi-VN", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function relativeTime(
  iso: string | null | undefined,
  locale: "vi" | "en" = "vi",
): string {
  if (!iso) return "—";
  const ms = Date.now() - new Date(iso).getTime();
  if (Number.isNaN(ms)) return "—";
  const sec = Math.floor(Math.abs(ms) / 1000);
  const min = Math.floor(sec / 60);
  const hr = Math.floor(min / 60);
  const day = Math.floor(hr / 24);
  const future = ms < 0;

  if (locale === "en") {
    const unit = day > 0
      ? `${day} day${day !== 1 ? "s" : ""}`
      : hr > 0
        ? `${hr} hour${hr !== 1 ? "s" : ""}`
        : min > 0
          ? `${min} minute${min !== 1 ? "s" : ""}`
          : null;
    if (!unit) return "just now";
    return future ? `in ${unit}` : `${unit} ago`;
  }

  const unit =
    day > 0 ? `${day} ngày` : hr > 0 ? `${hr} giờ` : min > 0 ? `${min} phút` : null;
  if (!unit) return "vừa xong";
  return future ? `trong ${unit}` : `${unit} trước`;
}

export const SENSITIVITY_COLOR: Record<string, string> = {
  public: "bg-emerald-100 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  internal: "bg-amber-100 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
  confidential: "bg-orange-100 text-orange-700 border-orange-200 dark:bg-orange-500/15 dark:text-orange-300 dark:border-orange-500/30",
  restricted: "bg-red-100 text-red-700 border-red-200 dark:bg-red-500/15 dark:text-red-300 dark:border-red-500/30",
};

export const SENSITIVITY_LABEL_VI: Record<string, string> = {
  public: "Public",
  internal: "Internal",
  confidential: "Confidential",
  restricted: "Restricted",
};

export const READINESS_LABEL_VI: Record<string, string> = {
  not_assessed: "Chưa đánh giá",
  findable: "Tìm được",
  understandable: "Hiểu được",
  accessible: "Tiếp cận được",
  trustworthy: "Đáng tin cậy",
  safe: "An toàn",
};

export const READINESS_ORDER = [
  "not_assessed",
  "findable",
  "understandable",
  "accessible",
  "trustworthy",
  "safe",
] as const;

export const DIMENSION_LABEL_VI: Record<string, string> = {
  findable: "Findable — Tìm được",
  understandable: "Understandable — Hiểu được",
  accessible: "Accessible — Tiếp cận được",
  trustworthy: "Trustworthy — Đáng tin cậy",
  safe: "Safe — An toàn",
};

export const REVIEW_STATUS_LABEL_VI: Record<string, string> = {
  pending: "Chờ duyệt",
  approved: "Đã duyệt",
  rejected: "Từ chối",
};

// Locale-aware label getters — pass the t() function from useTranslations()
type TFunc = (key: import("@/lib/i18n").TranslationKey) => string;

export function getSensitivityLabel(key: string, t: TFunc): string {
  try {
    return t(`sensitivity.${key}` as import("@/lib/i18n").TranslationKey);
  } catch {
    return SENSITIVITY_LABEL_VI[key] ?? key;
  }
}

export function getReadinessLabel(key: string, t: TFunc): string {
  try {
    return t(`readiness.${key}` as import("@/lib/i18n").TranslationKey);
  } catch {
    return READINESS_LABEL_VI[key] ?? key;
  }
}

export function getDimensionLabel(key: string, t: TFunc): string {
  try {
    return t(`dimension.${key}` as import("@/lib/i18n").TranslationKey);
  } catch {
    return DIMENSION_LABEL_VI[key] ?? key;
  }
}

export function getReviewStatusLabel(key: string, t: TFunc): string {
  try {
    return t(`review_status.${key}` as import("@/lib/i18n").TranslationKey);
  } catch {
    return REVIEW_STATUS_LABEL_VI[key] ?? key;
  }
}

export function readinessColor(score: number | null | undefined): string {
  if (score === null || score === undefined) return "text-muted-foreground";
  if (score >= 80) return "text-emerald-600 dark:text-emerald-400";
  if (score >= 60) return "text-amber-600 dark:text-amber-400";
  return "text-red-600 dark:text-red-400";
}

// Hex palettes for chart libraries (recharts) — single source of truth.
export const READINESS_BAR_COLORS: Record<string, string> = {
  not_assessed: "#94a3b8",
  findable: "#f59e0b",
  understandable: "#f97316",
  accessible: "#3b82f6",
  trustworthy: "#8b5cf6",
  safe: "#10b981",
};

export const SENSITIVITY_BAR_COLORS: Record<string, string> = {
  public: "#10b981",
  internal: "#f59e0b",
  confidential: "#f97316",
  restricted: "#ef4444",
};

export const SEVERITY_COLOR: Record<string, string> = {
  critical: "border-red-400 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/15 dark:text-red-300",
  high: "border-red-300 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300",
  medium: "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300",
  low: "border-border bg-muted text-muted-foreground",
};

export const VIOLATION_STATUS_COLOR: Record<string, string> = {
  open: "border-red-300 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300",
  resolved:
    "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300",
};
