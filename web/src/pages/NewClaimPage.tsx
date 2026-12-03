import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiError, api, CLAIM_TYPES, type ClaimType, type Customer, type Policy } from "../api";
import { useAuth } from "../auth";
import { ErrorNote, PageHeader } from "../components/ui";
import { formatDate, formatMoney, humanize } from "../format";

export function NewClaimPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user?.role === "ADMIN";
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [policyId, setPolicyId] = useState("");
  const [claimType, setClaimType] = useState<ClaimType>("AUTO");
  const [amount, setAmount] = useState("");
  const [incidentDate, setIncidentDate] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (isAdmin) api.customers({ limit: 100 }).then((p) => setCustomers(p.items)).catch((e) => setError(e.message));
  }, [isAdmin]);

  useEffect(() => {
    if (isAdmin && !customerId) return setPolicies([]);
    api
      .policies({ customer_id: isAdmin ? customerId : undefined, status: "ACTIVE", limit: 100 })
      .then((p) => {
        setPolicies(p.items);
        setPolicyId(p.items[0] ? String(p.items[0].id) : "");
        if (p.items[0]) setClaimType(p.items[0].policy_type);
      })
      .catch((e) => setError(e.message));
  }, [isAdmin, customerId]);

  const policy = useMemo(() => policies.find((p) => String(p.id) === policyId), [policies, policyId]);
  const today = new Date().toISOString().slice(0, 10);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setFieldErrors({});
    try {
      const claim = await api.createClaim({
        customer_id: isAdmin ? Number(customerId) : undefined,
        policy_id: Number(policyId),
        claim_type: claimType,
        claimed_amount: amount,
        incident_date: incidentDate,
        description,
      });
      navigate(`/claims/${claim.id}`);
    } catch (e) {
      const err = e as ApiError;
      setError(err.message);
      if (err.details) setFieldErrors(Object.fromEntries(err.details.map((d) => [d.field.split(".").pop() ?? d.field, d.message])));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="New claim" subtitle="Claims are validated against the policy's coverage and dates, then scored for possible duplicates." />
      <form onSubmit={submit} className="card grid gap-5 p-6 md:grid-cols-2">
        {isAdmin && (
          <div className="md:col-span-2">
            <label className="label" htmlFor="customer">Customer</label>
            <select id="customer" className="field" required value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
              <option value="">Select a customer…</option>
              {customers.map((c) => (
                <option key={c.id} value={c.id}>{c.full_name} · {c.email}</option>
              ))}
            </select>
          </div>
        )}

        <div className="md:col-span-2">
          <label className="label" htmlFor="policy">Policy</label>
          <select id="policy" className="field" required value={policyId} onChange={(e) => setPolicyId(e.target.value)} disabled={!policies.length}>
            {!policies.length && <option value="">{isAdmin && !customerId ? "Choose a customer first" : "No active policies"}</option>}
            {policies.map((p) => (
              <option key={p.id} value={p.id}>
                {p.policy_number} · {humanize(p.policy_type)} · cover {formatMoney(p.coverage_amount)}
              </option>
            ))}
          </select>
          {policy && (
            <p className="mt-1.5 text-xs text-ink-faint">
              Covered from {formatDate(policy.start_date)} to {formatDate(policy.expiry_date)} — the incident must fall in this window.
            </p>
          )}
        </div>

        <div>
          <label className="label" htmlFor="type">Claim type</label>
          <select id="type" className="field" value={claimType} onChange={(e) => setClaimType(e.target.value as ClaimType)}>
            {CLAIM_TYPES.map((t) => (
              <option key={t} value={t}>{humanize(t)}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="label" htmlFor="amount">Amount claimed</label>
          <input id="amount" type="number" inputMode="decimal" min="0.01" step="0.01" required className="field font-mono" value={amount} onChange={(e) => setAmount(e.target.value)} />
          {fieldErrors.claimed_amount && <p className="mt-1 text-xs text-rose-700">{fieldErrors.claimed_amount}</p>}
        </div>

        <div>
          <label className="label" htmlFor="incident">Incident date</label>
          <input id="incident" type="date" required max={today} min={policy?.start_date} className="field" value={incidentDate} onChange={(e) => setIncidentDate(e.target.value)} />
          {fieldErrors.incident_date && <p className="mt-1 text-xs text-rose-700">{fieldErrors.incident_date}</p>}
        </div>

        <div className="md:col-span-2">
          <label className="label" htmlFor="description">What happened?</label>
          <textarea id="description" rows={5} minLength={10} maxLength={5000} required className="field" value={description} onChange={(e) => setDescription(e.target.value)} />
          <p className="mt-1 text-xs text-ink-faint">{description.trim().length}/5000 · at least 10 characters</p>
        </div>

        <div className="md:col-span-2">
          <ErrorNote message={error} />
          <div className="flex gap-3">
            <button type="submit" className="btn btn-primary" disabled={busy || !policyId}>{busy ? "Submitting…" : "Submit claim"}</button>
            <Link to="/claims" className="btn">Cancel</Link>
          </div>
        </div>
      </form>
    </>
  );
}
