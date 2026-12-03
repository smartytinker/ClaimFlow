import type { ClaimStatus } from "./api";

// The API stores amounts without a currency, so none is shown.
const money = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const formatMoney = (value: string | number | null | undefined) =>
  value === null || value === undefined ? "—" : money.format(Number(value));

export const formatDate = (value: string) =>
  new Date(value.length === 10 ? `${value}T00:00:00Z` : value).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

export const formatDateTime = (value: string) =>
  new Date(value).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export const humanize = (value: string) => value.charAt(0) + value.slice(1).toLowerCase().replaceAll("_", " ");

export const STATUS_STYLE: Record<ClaimStatus, string> = {
  SUBMITTED: "bg-sky-50 text-sky-800 ring-sky-200",
  UNDER_REVIEW: "bg-amber-50 text-amber-800 ring-amber-200",
  ADDITIONAL_INFORMATION_REQUIRED: "bg-violet-50 text-violet-800 ring-violet-200",
  APPROVED: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  REJECTED: "bg-rose-50 text-rose-800 ring-rose-200",
  CANCELLED: "bg-stone-100 text-stone-700 ring-stone-200",
};

export const STATUS_LABEL: Record<ClaimStatus, string> = {
  SUBMITTED: "Submitted",
  UNDER_REVIEW: "Under review",
  ADDITIONAL_INFORMATION_REQUIRED: "Info required",
  APPROVED: "Approved",
  REJECTED: "Rejected",
  CANCELLED: "Cancelled",
};
