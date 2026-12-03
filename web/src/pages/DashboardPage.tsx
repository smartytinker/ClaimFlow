import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api, CLAIM_STATUSES, type Claim, type ClaimStatus, type Overview } from "../api";
import { useAuth } from "../auth";
import { ClaimTable } from "../components/ClaimTable";
import { ErrorNote, PageHeader, Skeleton } from "../components/ui";
import { formatMoney, humanize, STATUS_LABEL } from "../format";

type Workload = Awaited<ReturnType<typeof api.workload>>;
type ByType = Awaited<ReturnType<typeof api.byType>>;

export function DashboardPage() {
  const { user } = useAuth();
  const staff = user?.role !== "CUSTOMER";
  const [overview, setOverview] = useState<Overview | null>(null);
  const [statusCounts, setStatusCounts] = useState<Partial<Record<ClaimStatus, number>> | null>(null);
  const [byType, setByType] = useState<ByType>([]);
  const [workload, setWorkload] = useState<Workload>([]);
  const [recent, setRecent] = useState<Claim[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        if (staff) {
          const [o, s, t, w, r] = await Promise.all([
            api.overview(),
            api.byStatus(),
            api.byType(),
            api.workload(),
            api.claims({ limit: 6 }),
          ]);
          setOverview(o);
          setStatusCounts(Object.fromEntries(s.map((row) => [row.status, row.claims])));
          setByType(t);
          setWorkload(w);
          setRecent(r.items);
        } else {
          const all = await api.claims({ limit: 100 });
          const counts: Partial<Record<ClaimStatus, number>> = {};
          for (const c of all.items) counts[c.status] = (counts[c.status] ?? 0) + 1;
          setStatusCounts(counts);
          setOverview({
            total_claims: all.total,
            total_claimed_amount: String(all.items.reduce((sum, c) => sum + Number(c.claimed_amount), 0)),
            total_approved_amount: String(all.items.reduce((sum, c) => sum + Number(c.approved_amount ?? 0), 0)),
            pending_claims: all.items.filter((c) => ["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"].includes(c.status)).length,
          });
          setRecent(all.items.slice(0, 6));
        }
      } catch (e) {
        setError((e as Error).message);
      }
    };
    load();
  }, [staff]);

  const firstName = user?.full_name.split(" ")[0];
  const total = overview?.total_claims ?? 0;

  return (
    <>
      <PageHeader
        title={`Good to see you, ${firstName}.`}
        subtitle={
          user?.role === "ADMIN"
            ? "Portfolio-wide view of every claim in the system."
            : user?.role === "REVIEWER"
              ? "Claims assigned to you and the team's workload."
              : "Your claims and where each one stands."
        }
        actions={user?.role !== "REVIEWER" && <Link to="/claims/new" className="btn btn-primary">New claim</Link>}
      />
      <ErrorNote message={error} />

      <section aria-label="Totals" className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {overview ? (
          <>
            <Stat label="Total claims" value={overview.total_claims.toLocaleString()} />
            <Stat label="Open" value={overview.pending_claims.toLocaleString()} hint="Submitted, in review or awaiting info" />
            <Stat label="Claimed" value={formatMoney(overview.total_claimed_amount)} mono />
            <Stat label="Approved" value={formatMoney(overview.total_approved_amount)} mono />
          </>
        ) : (
          [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[104px]" />)
        )}
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <section className="card p-5" aria-labelledby="pipeline">
          <h2 id="pipeline" className="text-sm font-semibold">Claims by status</h2>
          <p className="text-xs text-ink-faint">Count of claims in each workflow state</p>
          <ul className="mt-5 space-y-3">
            {CLAIM_STATUSES.map((status) => {
              const count = statusCounts?.[status] ?? 0;
              const share = total ? (count / total) * 100 : 0;
              return (
                <li key={status} className="grid grid-cols-[8.5rem_1fr_2rem] items-center gap-3 text-sm">
                  <Link to={`/claims?status=${status}`} className="text-ink-soft hover:text-brand">
                    {STATUS_LABEL[status]}
                  </Link>
                  <span className="h-2 overflow-hidden rounded-full bg-paper" aria-hidden="true">
                    <span className="block h-full rounded-full bg-brand transition-[width] duration-500" style={{ width: `${share}%` }} />
                  </span>
                  <span className="text-right font-mono tabular-nums">{statusCounts ? count : "–"}</span>
                </li>
              );
            })}
          </ul>
        </section>

        {staff ? (
          <section className="card p-5" aria-labelledby="workload">
            <h2 id="workload" className="text-sm font-semibold">Reviewer workload</h2>
            <p className="text-xs text-ink-faint">Active claims per reviewer — assignment favours the least loaded</p>
            <ul className="mt-4 divide-y divide-rule">
              {workload.map((r) => (
                <li key={r.reviewer_id} className="flex items-center justify-between py-2.5 text-sm">
                  <span>
                    {r.full_name}
                    {!r.is_active && <span className="ml-2 text-xs text-ink-faint">(inactive)</span>}
                  </span>
                  <span className="font-mono tabular-nums">{r.active_claims}</span>
                </li>
              ))}
            </ul>
            {byType.length > 0 && (
              <>
                <h3 className="mt-6 text-sm font-semibold">By claim type</h3>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {byType.map((t) => (
                    <li key={t.claim_type} className="rounded-lg border border-rule px-2.5 py-1 text-xs">
                      {humanize(t.claim_type)} <span className="ml-1 font-mono text-ink-faint">{t.claims}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
        ) : (
          <section className="card flex flex-col justify-between bg-brand p-6 text-white" aria-label="How it works">
            <div>
              <h2 className="text-sm font-semibold text-mint">How your claim moves</h2>
              <p className="mt-3 text-sm leading-relaxed text-white/85">
                Every claim is checked against your policy's coverage window, scored for possible duplicates and assigned to the
                least-busy reviewer. You can cancel a claim any time before a decision.
              </p>
            </div>
            <Link to="/claims/new" className="btn mt-6 self-start border-white/20 bg-white/10 text-white hover:border-white/50">
              Start a claim →
            </Link>
          </section>
        )}
      </div>

      <section className="card mt-6" aria-labelledby="recent">
        <div className="flex items-center justify-between border-b border-rule px-5 py-3.5">
          <h2 id="recent" className="text-sm font-semibold">Recent claims</h2>
          <Link to="/claims" className="text-sm text-brand hover:underline">View all →</Link>
        </div>
        {recent ? <ClaimTable claims={recent} emptyText="No claims yet." /> : <Skeleton className="m-5 h-40" />}
      </section>
    </>
  );
}

function Stat({ label, value, hint, mono }: { label: string; value: string; hint?: string; mono?: boolean }) {
  return (
    <div className="card p-5">
      <p className="text-xs font-semibold tracking-wide text-ink-faint uppercase">{label}</p>
      <p className={`mt-2 text-2xl font-semibold tracking-tight ${mono ? "font-mono tabular-nums text-xl sm:text-2xl" : ""}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-ink-faint">{hint}</p>}
    </div>
  );
}
