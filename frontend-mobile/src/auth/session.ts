import type { ApiError, AuthUser } from "@/api/types";

export interface SessionDeps {
  getToken: () => Promise<string | null>;
  setToken: (value: string | null) => Promise<void>;
  devLogin: (email: string) => Promise<{ access_token: string }>;
  me: () => Promise<AuthUser>;
}

export type RestoreResult =
  | { kind: "signed_out" }
  | { kind: "signed_in"; user: AuthUser }
  | { kind: "offline" };

/** Signs in with the dev endpoint. The token is kept only if the profile can be loaded with it. */
export async function signIn(deps: SessionDeps, email: string): Promise<AuthUser> {
  const { access_token } = await deps.devLogin(email.trim().toLowerCase());
  await deps.setToken(access_token);
  try {
    return await deps.me();
  } catch (error) {
    await deps.setToken(null);
    throw error;
  }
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
