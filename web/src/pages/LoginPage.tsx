import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../auth";
import { ErrorNote } from "../components/ui";

// Synthetic accounts created by scripts/seed_data.py (documented in the README).
const DEMO_PASSWORD = "DemoPass123!";
const DEMO_ACCOUNTS = [
  { role: "Admin", email: "admin@claimflow.dev", note: "Assign reviewers, see reports and the audit trail" },
  { role: "Reviewer", email: "riley.reviewer@claimflow.dev", note: "Work the claims assigned to you" },
  { role: "Customer", email: "aarav@claimflow.dev", note: "Submit and track your own claims" },
];

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function signIn(e: string, p: string) {
    setBusy(true);
    setError(null);
    try {
      await login(e, p);
      navigate((location.state as { from?: string } | null)?.from ?? "/", { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    signIn(email, password);
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <section className="relative hidden overflow-hidden bg-brand p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="flex items-center gap-2.5">
          <img src="/favicon.svg" alt="" width={32} height={32} className="rounded-md ring-1 ring-white/20" />
          <span className="text-lg font-semibold">ClaimFlow</span>
        </div>
        <div>
          <h1 className="max-w-md text-4xl leading-tight font-semibold tracking-tight">
            Every claim, from submission to decision — validated, assigned and audited.
          </h1>
          <ol className="mt-10 space-y-3 text-sm text-white/80">
            {["Submitted", "Under review", "Approved · Rejected · Info required"].map((step, i) => (
              <li key={step} className="flex items-center gap-3">
                <span className="grid h-6 w-6 place-items-center rounded-full bg-white/10 font-mono text-xs text-mint">{i + 1}</span>
                {step}
              </li>
            ))}
          </ol>
        </div>
        <p className="text-xs text-white/60">FastAPI · PostgreSQL · SQLAlchemy 2 · Alembic · JWT + Argon2id</p>
        <div className="pointer-events-none absolute -right-24 -bottom-24 h-80 w-80 rounded-full border-[40px] border-white/5" aria-hidden="true" />
      </section>

      <section className="flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-sm">
          <h2 className="text-2xl font-semibold tracking-tight">Sign in</h2>
          <p className="mt-1 text-sm text-ink-soft">This is a demo with synthetic data. Pick a role to explore.</p>

          <ul className="mt-6 space-y-2">
            {DEMO_ACCOUNTS.map((account) => (
              <li key={account.email}>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => signIn(account.email, DEMO_PASSWORD)}
                  className="group flex w-full items-center justify-between rounded-xl border border-rule bg-card px-4 py-3 text-left transition hover:border-brand disabled:opacity-60"
                >
                  <span>
                    <span className="block text-sm font-semibold">Continue as {account.role}</span>
                    <span className="block text-xs text-ink-faint">{account.note}</span>
                  </span>
                  <span className="text-ink-faint transition group-hover:translate-x-0.5 group-hover:text-brand" aria-hidden="true">→</span>
                </button>
              </li>
            ))}
          </ul>

          <div className="my-6 flex items-center gap-3 text-xs text-ink-faint">
            <span className="h-px flex-1 bg-rule" /> or use credentials <span className="h-px flex-1 bg-rule" />
          </div>

          <ErrorNote message={error} />
          <form onSubmit={onSubmit} className="space-y-4">
            <div>
              <label className="label" htmlFor="email">Email</label>
              <input id="email" type="email" autoComplete="email" required className="field" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label className="label" htmlFor="password">Password</label>
              <input id="password" type="password" autoComplete="current-password" required className="field" value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button type="submit" disabled={busy} className="btn btn-primary w-full py-2.5">
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>
          <p className="mt-6 text-xs text-ink-faint">
            Demo password for every seeded account: <code className="font-mono">{DEMO_PASSWORD}</code>
          </p>
        </div>
      </section>
    </div>
  );
}
