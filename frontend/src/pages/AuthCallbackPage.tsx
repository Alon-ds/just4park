import axios from "axios";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { errorMessage } from "../api/client";
import { usersApi } from "../api/services";
import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";

/**
 * Google redirects here (GOOGLE_REDIRECT_URI=<origin>/auth/callback). Exchanges the code and state
 * for a token, signs the user in and opens the home page; on failure shows the error and a link back to login.
 */
export function AuthCallbackPage() {
  const [params] = useSearchParams();
  const { login } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const googleError = params.get("error");
    if (googleError) {
      setError(he.login.failed);
      return;
    }

    const code = params.get("code");
    const state = params.get("state");
    if (!code || !state) {
      setError(he.login.callbackMissingParams);
      return;
    }
    usersApi
      .googleCallback(code, state)
      .then((t) => login(t.access_token))
      .then(() => navigate("/", { replace: true }))
      .catch((e) => {
        if (axios.isAxiosError(e) && !e.response) {
          setError(he.login.networkError);
        } else {
          setError(errorMessage(e));
        }
      });
  }, [params, login, navigate]);

  if (error) {
    return (
      <section className="narrow">
        <p className="error" role="alert">
          {error}
        </p>
        <Link to="/login">{he.login.tryAgain}</Link>
      </section>
    );
  }
  return <p className="center muted">{he.login.callbackWorking}</p>;
}
