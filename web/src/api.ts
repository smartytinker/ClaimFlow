// Typed client for the ClaimFlow REST API (served from the same origin under /api/v1).

export type Role = "ADMIN" | "REVIEWER" | "CUSTOMER";
export type ClaimStatus =
  | "SUBMITTED"
  | "UNDER_REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "ADDITIONAL_INFORMATION_REQUIRED"
  | "CANCELLED";
export type ClaimType = "AUTO" | "HEALTH" | "HOME" | "LIFE" | "TRAVEL" | "OTHER";

export const CLAIM_STATUSES: ClaimStatus[] = [
  "SUBMITTED",
  "UNDER_REVIEW",
  "ADDITIONAL_INFORMATION_REQUIRED",
  "APPROVED",
  "REJECTED",
  "CANCELLED",
];
export const CLAIM_TYPES: ClaimType[] = ["AUTO", "HEALTH", "HOME", "LIFE", "TRAVEL", "OTHER"];

/** Mirrors app/services/state_machine.py so the UI only offers legal moves. */
export const ALLOWED_TRANSITIONS: Record<ClaimStatus, ClaimStatus[]> = {
  SUBMITTED: ["UNDER_REVIEW", "CANCELLED"],
  UNDER_REVIEW: ["APPROVED", "REJECTED", "ADDITIONAL_INFORMATION_REQUIRED", "CANCELLED"],
  ADDITIONAL_INFORMATION_REQUIRED: ["UNDER_REVIEW", "CANCELLED"],
  APPROVED: [],
  REJECTED: [],
  CANCELLED: [],
};

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Claim {
  id: number;
  customer_id: number;
  policy_id: number;
  claim_reference: string;
  claim_type: ClaimType;
  description: string;
  claimed_amount: string;
  incident_date: string;
  submitted_at: string;
  status: ClaimStatus;
  assigned_reviewer_id: number | null;
  approved_amount: string | null;
  duplicate_flag: boolean;
  duplicate_risk_score: number | null;
  duplicate_checked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ClaimHistory {
  id: number;
  from_status: ClaimStatus | null;
  to_status: ClaimStatus;
  changed_by_id: number | null;
  changed_at: string;
  reason: string | null;
}

export interface DuplicateCheck {
  claim_id: number;
  possible_duplicate: boolean;
  risk_score: number;
  matches: {
    claim_id: number;
    claim_reference: string;
    risk_score: number;
    matched_rules: string[];
    status: ClaimStatus;
    incident_date: string;
    claimed_amount: string;
  }[];
  checked_at: string;
}

export interface Policy {
  id: number;
  customer_id: number;
  policy_number: string;
  policy_type: ClaimType;
  coverage_amount: string;
  start_date: string;
  expiry_date: string;
  status: "ACTIVE" | "EXPIRED" | "CANCELLED";
}

export interface Customer {
  id: number;
  user_id: number | null;
  full_name: string;
  email: string;
  phone: string | null;
}

export interface Reviewer {
  id: number;
  user_id: number;
  full_name: string;
  email: string;
  specialization: string | null;
  is_active: boolean;
}

export interface Overview {
  total_claims: number;
  total_claimed_amount: string;
  total_approved_amount: string;
  pending_claims: number;
}

export interface AuditEntry {
  id: number;
  actor_id: number | null;
  action: string;
  entity_type: string;
  entity_id: number;
  old_values: Record<string, unknown> | null;
  new_values: Record<string, unknown> | null;
  reason: string | null;
  created_at: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly details?: { field: string; message: string }[],
  ) {
    super(message);
  }
}

const TOKEN_KEY = "claimflow:token";
export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

type Query = Record<string, string | number | boolean | undefined | null>;

function qs(params: Query = {}): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const s = search.toString();
  return s ? `?${s}` : "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = tokenStore.get();
  const response = await fetch(`/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });
  if (response.status === 401 && token) {
    tokenStore.clear();
    window.dispatchEvent(new Event("claimflow:logout"));
  }
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    let details;
    try {
      const body = await response.json();
      message = body?.error?.message ?? body?.detail ?? message;
      details = body?.error?.details;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, response.status, details);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const post = <T>(path: string, body: unknown) => request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  login: (email: string, password: string) =>
    post<{ access_token: string; expires_in: number }>("/auth/login", { email, password }),
  me: () => request<User>("/auth/me"),

  claims: (params: Query) => request<Page<Claim>>(`/claims${qs(params)}`),
  claim: (id: number) => request<Claim>(`/claims/${id}`),
  history: (id: number) => request<ClaimHistory[]>(`/claims/${id}/history`),
  duplicates: (id: number) => request<DuplicateCheck>(`/claims/${id}/duplicates`),
  createClaim: (body: {
    customer_id?: number;
    policy_id: number;
    claim_type: ClaimType;
    description: string;
    claimed_amount: string;
    incident_date: string;
  }) => post<Claim>("/claims", body),
  transition: (id: number, body: { to_status: ClaimStatus; reason?: string; approved_amount?: string }) =>
    post<Claim>(`/claims/${id}/transition`, body),
  assign: (id: number, body: { reviewer_id?: number; reason?: string }) => post<Claim>(`/claims/${id}/assign`, body),

  policies: (params: Query) => request<Page<Policy>>(`/policies${qs(params)}`),
  customers: (params: Query) => request<Page<Customer>>(`/customers${qs(params)}`),
  reviewers: () => request<Page<Reviewer>>(`/reviewers?limit=100`),

  overview: () => request<Overview>("/reports/overview"),
  byStatus: () => request<{ status: ClaimStatus; claims: number; claimed_amount: string }[]>("/reports/claims-by-status"),
  byType: () => request<{ claim_type: ClaimType; claims: number; claimed_amount: string }[]>("/reports/claims-by-type"),
  workload: () =>
    request<{ reviewer_id: number; full_name: string; email: string; is_active: boolean; active_claims: number }[]>(
      "/reports/reviewer-workload",
    ),

  audit: (params: Query) => request<Page<AuditEntry>>(`/audit-logs${qs(params)}`),
};
