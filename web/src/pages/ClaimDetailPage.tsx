import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import {
  ALLOWED_TRANSITIONS,
  api,
  type Claim,
  type ClaimHistory,
  type ClaimStatus,
  type DuplicateCheck,
  type Reviewer,
} from "../api";
import { useAuth } from "../auth";
import { ErrorNote, Skeleton, StatusBadge } from "../components/ui";
import { formatDate, formatDateTime, formatMoney, humanize, STATUS_LABEL } from "../format";

const NEEDS_REASON: ClaimStatus[] = ["REJECTED", "CANCELLED", "ADDITIONAL_INFORMATION_REQUIRED"];
const ACTION_LABEL: Partial<Record<ClaimStatus, string>> = {
  UNDER_REVIEW: "Start review",
  APPROVED: "Approve",
  REJECTED: "Reject",
  ADDITIONAL_INFORMATION_REQUIRED: "Request information",
  CANCELLED: "Cancel claim",
};

export function ClaimDetailPage() {
  const { id } = useParams();
  const claimId = Number(id);
  const { user } = useAuth();
  const [claim, setClaim] = useState<Claim | null>(null);
  const [history, setHistory] = useState<ClaimHistory[]>([]);
  const [duplicates, setDuplicates] = useState<DuplicateCheck | null>(null);
  const [reviewers, setReviewers] = useState<Reviewer[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [c, h] = await Promise.all([api.claim(claimId), api.history(claimId)]);
      setClaim(c);
      setHistory(h);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
    api.duplicates(claimId).then(setDuplicates).catch(() => setDuplicates(null));
  }, [claimId]);

  useEffect(() => {
    load();
    if (user?.role !== "CUSTOMER") api.reviewers().then((p) => setReviewers(p.items)).catch(() => undefined);
  }, [load, user?.role]);

  if (error && !claim) {
    return (
      <div className="py-16 text-center">
        <ErrorNote message={error} />
        <Link to="/claims" className="btn">Back to claims</Link>
      </div>
    );
  }
  if (!claim) return <Skeleton className="h-96" />;

  const reviewer = reviewers.find((r) => r.id === claim.assigned_reviewer_id);
  const targets = ALLOWED_TRANSITIONS[claim.status].filter((t) => (user?.role === "CUSTOMER" ? t === "CANCELLED" : true));

  return (
    <>
      <nav aria-label="Breadcrumb" className="mb-4 text-sm text-ink-faint">
        <Link to="/claims" className="hover:text-brand">Claims</Link> <span aria-hidden="true">/</span>{" "}
        <span className="font-mono">{claim.claim_reference}</span>
      </nav>

      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-mono text-2xl font-semibold tracking-tight">{claim.claim_reference}</h1>
            <StatusBadge status={claim.status} />
          </div>
          <p className="mt-1 text-sm text-ink-soft">
            {humanize(claim.claim_type)} claim · submitted {formatDateTime(claim.submitted_at)}
          </p>
        </div>
        <div className="text-right">
          <p className="text-xs font-semibold tracking-wide text-ink-faint uppercase">{claim.approved_amount ? "Approved" : "Claimed"}</p>
          <p className="font-mono text-2xl font-semibold tabular-nums">{formatMoney(claim.approved_amount ?? claim.claimed_amount)}</p>
          {claim.approved_amount && <p className="text-xs text-ink-faint">of {formatMoney(claim.claimed_amount)} claimed</p>}
        </div>
      </div>

      <Stepper status={claim.status} />
      <ErrorNote message={error} />

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <div className="space-y-6">
          <section className="card p-5" aria-labelledby="details">
            <h2 id="details" className="text-sm font-semibold">Details</h2>
            <p className="mt-3 text-sm leading-relaxed whitespace-pre-line text-ink-soft">{claim.description}</p>
            <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-rule pt-4 text-sm sm:grid-cols-4">
              <Field label="Incident date" value={formatDate(claim.incident_date)} />
              <Field label="Policy" value={`#${claim.policy_id}`} />
              <Field label="Customer" value={`#${claim.customer_id}`} />
              <Field label="Reviewer" value={reviewer?.full_name ?? (claim.assigned_reviewer_id ? `#${claim.assigned_reviewer_id}` : "Unassigned")} />
            </dl>
          </section>

          <section className="card p-5" aria-labelledby="history">
            <h2 id="history" className="text-sm font-semibold">Status history</h2>
            <ol className="mt-4 space-y-0">
              {history.map((h, i) => (
                <li key={h.id} className="relative grid grid-cols-[1.25rem_1fr] gap-3 pb-5 last:pb-0">
                  {i < history.length - 1 && <span className="absolute top-4 left-[0.55rem] h-full w-px bg-rule" aria-hidden="true" />}
                  <span className="mt-1 h-3 w-3 rounded-full border-2 border-brand bg-card" aria-hidden="true" />
                  <div>
                    <p className="text-sm">
                      {h.from_status ? (
                        <>
                          {STATUS_LABEL[h.from_status]} <span className="text-ink-faint">→</span> <strong className="font-semibold">{STATUS_LABEL[h.to_status]}</strong>
                        </>
                      ) : (
                        <strong className="font-semibold">{STATUS_LABEL[h.to_status]}</strong>
                      )}
                    </p>
                    <p className="text-xs text-ink-faint">{formatDateTime(h.changed_at)}</p>
                    {h.reason && <p className="mt-1 text-sm text-ink-soft">“{h.reason}”</p>}
                  </div>
                </li>
              ))}
            </ol>
          </section>
        </div>

        <aside className="space-y-6">
          {targets.length > 0 && <ActionPanel claim={claim} targets={targets} onDone={load} />}
          {user?.role === "ADMIN" && !["APPROVED", "REJECTED", "CANCELLED"].includes(claim.status) && (
            <AssignPanel claim={claim} reviewers={reviewers} onDone={load} />
          )}
          {duplicates && <DuplicatePanel check={duplicates} />}
          {targets.length === 0 && (
            <p className="card p-5 text-sm text-ink-soft">
              {["APPROVED", "REJECTED", "CANCELLED"].includes(claim.status)
                ? "This claim is closed. Its history and audit records are kept permanently."
                : "No actions available for your role at this stage."}
            </p>
          )}
        </aside>
      </div>
    </>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-ink-faint">{label}</dt>
      <dd className="mt-0.5 font-medium">{value}</dd>
    </div>
  );
}

function Stepper({ status }: { status: ClaimStatus }) {
  const closed = ["APPROVED", "REJECTED", "CANCELLED"].includes(status);
  const steps = [
    { label: "Submitted", done: true },
    { label: status === "ADDITIONAL_INFORMATION_REQUIRED" ? "Info required" : "Under review", done: status !== "SUBMITTED" && status !== "CANCELLED" },
    { label: closed ? STATUS_LABEL[status] : "Decision", done: closed },
  ];
  return (
    <ol className="card flex items-center gap-2 p-4" aria-label="Workflow progress">
      {steps.map((step, i) => (
        <li key={step.label} className="flex flex-1 items-center gap-2 text-sm">
          <span
            className={`grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs font-semibold ${
              step.done ? "bg-brand text-white" : "bg-paper text-ink-faint ring-1 ring-rule"
            }`}
          >
            {step.done ? "✓" : i + 1}
          </span>
          <span className={step.done ? "font-medium" : "text-ink-faint"}>{step.label}</span>
          {i < steps.length - 1 && <span className={`mx-2 h-px flex-1 ${step.done ? "bg-brand/40" : "bg-rule"}`} aria-hidden="true" />}
        </li>
      ))}
    </ol>
  );
}

function ActionPanel({ claim, targets, onDone }: { claim: Claim; targets: ClaimStatus[]; onDone: () => void }) {
  const [target, setTarget] = useState<ClaimStatus>(targets[0]);
  const [reason, setReason] = useState("");
  const [amount, setAmount] = useState(claim.claimed_amount);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => setTarget(targets[0]), [targets]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.transition(claim.id, {
        to_status: target,
        reason: reason.trim() || undefined,
        approved_amount: target === "APPROVED" ? amount : undefined,
      });
      setReason("");
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="card p-5" aria-labelledby="actions">
      <h2 id="actions" className="text-sm font-semibold">Next step</h2>
      <div className="mt-3 flex flex-wrap gap-2" role="radiogroup" aria-label="Action">
        {targets.map((t) => (
          <button
            key={t}
            type="button"
            role="radio"
            aria-checked={target === t}
            onClick={() => setTarget(t)}
            className={`rounded-lg border px-3 py-1.5 text-sm transition ${
              target === t ? "border-brand bg-brand/8 font-medium text-brand" : "border-rule text-ink-soft hover:border-ink-faint"
            }`}
          >
            {ACTION_LABEL[t] ?? STATUS_LABEL[t]}
          </button>
        ))}
      </div>
      {target === "APPROVED" && (
        <div className="mt-4">
          <label className="label" htmlFor="amount">Approved amount</label>
          <input id="amount" type="number" min="0" step="0.01" max={claim.claimed_amount} className="field font-mono" value={amount} onChange={(e) => setAmount(e.target.value)} />
          <p className="mt-1 text-xs text-ink-faint">Cannot exceed the claimed {formatMoney(claim.claimed_amount)}.</p>
        </div>
      )}
      <div className="mt-4">
        <label className="label" htmlFor="reason">
          Reason {NEEDS_REASON.includes(target) ? "(required)" : "(optional)"}
        </label>
        <textarea id="reason" rows={3} className="field" value={reason} required={NEEDS_REASON.includes(target)} onChange={(e) => setReason(e.target.value)} />
      </div>
      <ErrorNote message={error} />
      <button type="submit" disabled={busy} className={`btn mt-4 w-full ${target === "REJECTED" || target === "CANCELLED" ? "" : "btn-primary"}`}>
        {busy ? "Saving…" : ACTION_LABEL[target] ?? "Apply"}
      </button>
    </form>
  );
}

function AssignPanel({ claim, reviewers, onDone }: { claim: Claim; reviewers: Reviewer[]; onDone: () => void }) {
  const [reviewerId, setReviewerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function assign() {
    setBusy(true);
    setError(null);
    try {
      await api.assign(claim.id, reviewerId ? { reviewer_id: Number(reviewerId) } : {});
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card p-5" aria-labelledby="assign">
      <h2 id="assign" className="text-sm font-semibold">{claim.assigned_reviewer_id ? "Reassign" : "Assign"} reviewer</h2>
      <select className="field mt-3" value={reviewerId} onChange={(e) => setReviewerId(e.target.value)} aria-label="Reviewer">
        <option value="">Automatic — least active claims</option>
        {reviewers.filter((r) => r.is_active).map((r) => (
          <option key={r.id} value={r.id}>
            {r.full_name}{r.specialization ? ` · ${humanize(r.specialization)}` : ""}
          </option>
        ))}
      </select>
      <ErrorNote message={error} />
      <button type="button" disabled={busy} onClick={assign} className="btn mt-3 w-full">
        {busy ? "Assigning…" : "Assign"}
      </button>
    </section>
  );
}

function DuplicatePanel({ check }: { check: DuplicateCheck }) {
  return (
    <section className={`card p-5 ${check.possible_duplicate ? "border-orange-200" : ""}`} aria-labelledby="dupes">
      <div className="flex items-center justify-between">
        <h2 id="dupes" className="text-sm font-semibold">Duplicate check</h2>
        <span className={`font-mono text-sm ${check.possible_duplicate ? "text-orange-700" : "text-ink-faint"}`}>score {check.risk_score}</span>
      </div>
      {check.matches.length === 0 ? (
        <p className="mt-2 text-sm text-ink-soft">No similar claims found.</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {check.matches.map((m) => (
            <li key={m.claim_id} className="rounded-lg border border-rule p-3 text-sm">
              <div className="flex items-center justify-between">
                <Link to={`/claims/${m.claim_id}`} className="font-mono font-medium text-brand hover:underline">{m.claim_reference}</Link>
                <span className="font-mono text-xs">{m.risk_score}</span>
              </div>
              <p className="mt-1 text-xs text-ink-faint">{m.matched_rules.map(humanize).join(" · ")}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
