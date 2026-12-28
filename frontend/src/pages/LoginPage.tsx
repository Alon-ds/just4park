import axios from "axios";
import { useState } from "react";
import type { FormEvent } from "react";
import { Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { errorMessage } from "../api/client";
import { usersApi } from "../api/services";
import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";

/** Sign-in page: redirects when already signed in, and offers the dev-only email login in the development environment. */
export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(
    searchParams.get("error") === "session_expired" ? he.common.unauthorized : null,
  );
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={from} replace />;

  /** Dev login: signs in with the typed email as a driver, then returns to the page the user came from. */
  async function devLogin(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { access_token } = await usersApi.devLogin(email, ["driver"]);
      await login(access_token);
      navigate(from, { replace: true });
    } catch (err) {
      if (axios.isAxiosError(err) && !err.response) {
        setError(he.login.networkError);
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="narrow">
      <h1>{he.login.title}</h1>
      <p className="muted">{he.login.subtitle}</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {import.meta.env.DEV && (
        <form className="card stack" onSubmit={devLogin} aria-label={he.login.devTitle}>
          <h2>{he.login.devTitle}</h2>
          <label>
            {he.login.devEmail}
            <input type="email" dir="ltr" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <button type="submit" disabled={busy}>
            {he.login.devSubmit}
          </button>
          <small className="muted">הכניסה המקומית זמינה רק בסביבת פיתוח. חשבונות קיימים נשמרים ללא שינוי.</small>
        </form>
      )}
    </section>
  );
}
