import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../auth";
import { humanize } from "../format";

const REPO_URL = "https://github.com/smartytinker/ClaimFlow";

export function Layout() {
  const { user, logout } = useAuth();
  if (!user) return null;

  const nav = [
    { to: "/", label: "Dashboard", end: true, show: true },
    { to: "/claims", label: user.role === "CUSTOMER" ? "My claims" : "Claims", end: true, show: true },
    { to: "/claims/new", label: "New claim", end: true, show: user.role !== "REVIEWER" },
    { to: "/audit", label: "Audit trail", end: true, show: user.role === "ADMIN" },
  ].filter((item) => item.show);

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-card focus:px-3 focus:py-1.5">
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-rule bg-card/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-2 px-5 py-3">
          <NavLink to="/" className="flex items-center gap-2.5" aria-label="ClaimFlow home">
            <img src="/favicon.svg" alt="" width={28} height={28} />
            <span className="text-[1.05rem] font-semibold tracking-tight">ClaimFlow</span>
          </NavLink>
          <nav aria-label="Main" className="order-3 -mx-1 flex w-full gap-1 overflow-x-auto md:order-none md:w-auto">
            {nav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-sm font-medium whitespace-nowrap transition ${
                    isActive ? "bg-brand/8 text-brand" : "text-ink-soft hover:bg-paper hover:text-ink"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <div className="hidden text-right leading-tight sm:block">
              <p className="text-sm font-medium">{user.full_name}</p>
              <p className="text-xs text-ink-faint">{humanize(user.role)}</p>
            </div>
            <button type="button" onClick={logout} className="btn py-1.5">
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-5 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-rule">
        <div className="mx-auto flex max-w-6xl flex-col gap-1 px-5 py-4 text-xs text-ink-faint sm:flex-row sm:justify-between">
          <p>Demo environment · synthetic data only · resets daily.</p>
          <p className="flex gap-4">
            <a className="hover:text-ink" href="/docs">API docs</a>
            <a className="hover:text-ink" href={REPO_URL} target="_blank" rel="noopener">Source</a>
            <a className="hover:text-ink" href="https://smartytinker.online">smartytinker.online</a>
          </p>
        </div>
      </footer>
    </div>
  );
}
