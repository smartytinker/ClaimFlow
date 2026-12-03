import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api, CLAIM_STATUSES, CLAIM_TYPES, type Claim, type Page } from "../api";
import { useAuth } from "../auth";
import { ClaimTable } from "../components/ClaimTable";
import { ErrorNote, PageHeader, Skeleton } from "../components/ui";
import { humanize, STATUS_LABEL } from "../format";

const PAGE_SIZE = 15;
const SORTS = [
  { value: "created_at:desc", label: "Newest first" },
  { value: "created_at:asc", label: "Oldest first" },
  { value: "claimed_amount:desc", label: "Largest amount" },
  { value: "incident_date:desc", label: "Latest incident" },
];

export function ClaimsPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState<Page<Claim> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const status = params.get("status") ?? "";
  const claimType = params.get("type") ?? "";
  const sort = params.get("sort") ?? SORTS[0].value;
  const offset = Number(params.get("offset") ?? 0);

  useEffect(() => {
    const [sort_by, sort_order] = sort.split(":");
    setPage(null);
    api
      .claims({ status, claim_type: claimType, sort_by, sort_order, limit: PAGE_SIZE, offset })
      .then((p) => {
        setPage(p);
        setError(null);
      })
      .catch((e) => setError((e as Error).message));
  }, [status, claimType, sort, offset]);

  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "offset") next.delete("offset");
    setParams(next);
  }

  const from = page && page.total ? offset + 1 : 0;
  const to = page ? Math.min(offset + PAGE_SIZE, page.total) : 0;

  return (
    <>
      <PageHeader
        title={user?.role === "CUSTOMER" ? "My claims" : "Claims"}
        subtitle={page ? `${page.total} claim${page.total === 1 ? "" : "s"}` : " "}
        actions={user?.role !== "REVIEWER" && <Link to="/claims/new" className="btn btn-primary">New claim</Link>}
      />

      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        <Chip active={!status} onClick={() => update("status", "")}>All</Chip>
        {CLAIM_STATUSES.map((s) => (
          <Chip key={s} active={status === s} onClick={() => update("status", s)}>
            {STATUS_LABEL[s]}
          </Chip>
        ))}
      </div>

      <div className="card">
        <div className="flex flex-wrap items-center gap-3 border-b border-rule px-4 py-3">
          <label className="flex items-center gap-2 text-sm text-ink-soft">
            Type
            <select className="field w-auto py-1.5" value={claimType} onChange={(e) => update("type", e.target.value)}>
              <option value="">Any</option>
              {CLAIM_TYPES.map((t) => (
                <option key={t} value={t}>{humanize(t)}</option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm text-ink-soft">
            Sort
            <select className="field w-auto py-1.5" value={sort} onChange={(e) => update("sort", e.target.value)}>
              {SORTS.map((s) => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
          </label>
        </div>

        <ErrorNote message={error} />
        {page ? <ClaimTable claims={page.items} /> : <div className="space-y-2 p-4">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-10" />)}</div>}

        {page && page.total > PAGE_SIZE && (
          <div className="flex items-center justify-between border-t border-rule px-4 py-3 text-sm">
            <span className="text-ink-faint">
              {from}–{to} of {page.total}
            </span>
            <div className="flex gap-2">
              <button className="btn py-1.5" disabled={offset === 0} onClick={() => update("offset", String(Math.max(0, offset - PAGE_SIZE)))}>
                Previous
              </button>
              <button className="btn py-1.5" disabled={to >= page.total} onClick={() => update("offset", String(offset + PAGE_SIZE))}>
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`rounded-full border px-3 py-1 text-sm transition ${
        active ? "border-brand bg-brand text-white" : "border-rule bg-card text-ink-soft hover:border-ink-faint"
      }`}
    >
      {children}
    </button>
  );
}
