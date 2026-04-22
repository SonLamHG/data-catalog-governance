export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    return d.toLocaleString("vi-VN", {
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

export const SENSITIVITY_COLOR: Record<string, string> = {
  public: "bg-emerald-100 text-emerald-700 border-emerald-200",
  internal: "bg-amber-100 text-amber-700 border-amber-200",
  confidential: "bg-orange-100 text-orange-700 border-orange-200",
  restricted: "bg-red-100 text-red-700 border-red-200",
};

export const SENSITIVITY_LABEL_VI: Record<string, string> = {
  public: "Công khai",
  internal: "Nội bộ",
  confidential: "Tối mật",
  restricted: "Hạn chế",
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

export function readinessColor(score: number | null | undefined): string {
  if (score === null || score === undefined) return "text-slate-500";
  if (score >= 80) return "text-emerald-600";
  if (score >= 60) return "text-amber-600";
  return "text-red-600";
}
