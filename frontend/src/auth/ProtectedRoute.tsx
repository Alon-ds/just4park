import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { he } from "../i18n/he";
import { useAuth } from "./AuthProvider";

/**
 * Route guard: shows the children for a signed-in user, waits while the profile loads,
 * and otherwise redirects to /login (remembering the page, and flagging an expired session).
 */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, loading, sessionExpired } = useAuth();
  const location = useLocation();
  if (loading) return <p className="center muted">{he.common.loading}</p>;
  if (!user) {
    const target = sessionExpired ? "/login?error=session_expired" : "/login";
    return <Navigate to={target} replace state={{ from: location.pathname + location.search }} />;
  }
  return <>{children}</>;
}
