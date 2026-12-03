import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import type { Role } from "./api";
import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { AuditPage } from "./pages/AuditPage";
import { ClaimDetailPage } from "./pages/ClaimDetailPage";
import { ClaimsPage } from "./pages/ClaimsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { NewClaimPage } from "./pages/NewClaimPage";
import { NotFoundPage } from "./pages/NotFoundPage";

function RequireAuth({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <p className="p-8 text-sm text-ink-faint">Loading…</p>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="claims" element={<ClaimsPage />} />
        <Route
          path="claims/new"
          element={
            <RequireAuth roles={["CUSTOMER", "ADMIN"]}>
              <NewClaimPage />
            </RequireAuth>
          }
        />
        <Route path="claims/:id" element={<ClaimDetailPage />} />
        <Route
          path="audit"
          element={
            <RequireAuth roles={["ADMIN"]}>
              <AuditPage />
            </RequireAuth>
          }
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
