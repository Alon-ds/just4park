import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";

/** Profile page: shows the user's email and roles and a sign-out button. */
export function ProfilePage() {
  const { user, logout } = useAuth();

  if (!user) return null;

  return (
    <section className="card stack narrow">
      <h1>{he.profile.title}</h1>
      <dl>
        <dt>{he.profile.email}</dt>
        <dd dir="ltr">{user.email}</dd>
        <dt>{he.profile.roles}</dt>
        <dd>
          {user.roles.map((r) => (
            <span key={r} className="chip">
              {he.profile.roleValues[r] ?? r}
            </span>
          ))}
        </dd>
      </dl>
      <button type="button" className="secondary" onClick={logout}>
        {he.profile.logout}
      </button>
    </section>
  );
}
