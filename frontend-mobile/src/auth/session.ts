import type { ApiError, AuthUser } from "@/api/types";

export interface SessionDeps {
  getToken: () => Promise<string | null>;
  setToken: (value: string | null) => Promise<void>;
  devLogin: (email: string) => Promise<{ access_token: string }>;
  googleLogin: (idToken: string, nonce: string) => Promise<{ access_token: string }>;
  me: () => Promise<AuthUser>;
}

export type RestoreResult =
  | { kind: "signed_out" }
  | { kind: "signed_in"; user: AuthUser }
  | { kind: "offline" };

async function establish(deps: SessionDeps, login: () => Promise<{ access_token: string }>): Promise<AuthUser> {
  const { access_token } = await login();
  await deps.setToken(access_token);
  try {
    return await deps.me();
  } catch (error) {
    await deps.setToken(null);
    throw error;
  }
}

/** Signs in with the dev endpoint. The token is kept only if the profile can be loaded with it. */
export function signIn(deps: SessionDeps, email: string): Promise<AuthUser> {
  return establish(deps, () => deps.devLogin(email.trim().toLowerCase()));
}

/** Signs in with a Google ID token that the backend verifies; same rule for keeping the token. */
export function signInWithGoogle(deps: SessionDeps, idToken: string, nonce: string): Promise<AuthUser> {
  return establish(deps, () => deps.googleLogin(idToken, nonce));
}

/** Reopens a saved session. An expired token is removed; a network failure keeps it for the next start. */
export async function restoreSession(deps: SessionDeps): Promise<RestoreResult> {
  if (!(await deps.getToken())) return { kind: "signed_out" };
  try {
    return { kind: "signed_in", user: await deps.me() };
  } catch (error) {
    const status = (error as Partial<ApiError> | null)?.status;
    if (status === 401 || status === 403) {
      await deps.setToken(null);
      return { kind: "signed_out" };
    }
    return { kind: "offline" };
  }
}
