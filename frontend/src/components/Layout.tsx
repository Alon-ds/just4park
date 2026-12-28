import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";

export function Layout() {
  const { user, logout, hasRole } = useAuth();
  return (
    <>
      <a
        href="#main-content"
        className="sr-only"
        style={{
          position: "absolute",
          top: 0,
          right: 0,
          zIndex: 200,
          background: "var(--primary)",
          color: "#16120A",
          padding: "0.5rem 1rem",
          borderRadius: "0 0 0 10px",
          fontWeight: 600,
        }}
        onFocus={(e) => {
          (e.target as HTMLElement).classList.remove("sr-only");
        }}
        onBlur={(e) => {
          (e.target as HTMLElement).classList.add("sr-only");
        }}
      >
        {he.a11y.skipToMain}
      </a>
      <header className="topbar">
        <NavLink to="/" className="brand" aria-label={he.appName} dir="ltr">
          just<span className="brand-4">4</span>park
        </NavLink>
        <nav aria-label={"ראשי"}>
          <NavLink to="/">{he.nav.search}</NavLink>
          <NavLink to="/bookings">{he.nav.bookings}</NavLink>
          <NavLink to="/saved-lots">{he.nav.savedLots}</NavLink>
          <NavLink to="/lot-demo">{he.nav.spots}</NavLink>
          {hasRole("host") && (
            <NavLink to="/host" end>
              {he.nav.host}
            </NavLink>
          )}
          {hasRole("host") && <NavLink to="/host/camera">{he.nav.camera}</NavLink>}
          <NavLink to="/appeals">{he.nav.appeals}</NavLink>
        </nav>
        {user && (
          <span className="userbox">
            <NavLink to="/profile" className="muted small" dir="ltr" aria-label="פרופיל">
              {user.email}
            </NavLink>
            <button type="button" className="link" onClick={logout}>
              {he.nav.logout}
            </button>
          </span>
        )}
        {user && <ProfileMenu email={user.email} onLogout={logout} />}
      </header>
      <nav className="mobile-bottom-nav" aria-label="ניווט מהיר">
        <NavLink to="/" end>
          {he.nav.search}
        </NavLink>
        <NavLink to="/lot-demo">{he.nav.spotsShort}</NavLink>
        <NavLink to="/appeals">{he.nav.appeals}</NavLink>
        <NavLink to="/profile">פרופיל</NavLink>
      </nav>
      <main id="main-content" className="page">
        <Outlet />
      </main>
    </>
  );
}

/** Desktop profile menu: avatar trigger, email, profile link and logout. */
function ProfileMenu({ email, onLogout }: { email: string; onLogout: () => void }) {
  const ref = useRef<HTMLDetailsElement>(null);
  const location = useLocation();
  useEffect(() => { if (ref.current) ref.current.open = false; }, [location.pathname]);
  useEffect(() => {
    function close(e: MouseEvent | KeyboardEvent) {
      const el = ref.current;
      if (!el?.open) return;
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !el.contains(e.target as Node)) el.open = false;
    }
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, []);
  return (
    <details className="profile-menu" ref={ref}>
      <summary aria-label="תפריט פרופיל">
        <span className="profile-avatar" aria-hidden="true">
          <svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4" /><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" /></svg>
        </span>
        <svg className="profile-caret" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
      </summary>
      <div className="profile-pop" role="menu">
        <span className="profile-email" dir="ltr">{email}</span>
        <NavLink to="/profile" role="menuitem">פרופיל</NavLink>
        <NavLink to="/saved-lots" role="menuitem">{he.nav.savedLots}</NavLink>
        <button type="button" role="menuitem" className="profile-logout" onClick={onLogout}>
          {he.nav.logout}
        </button>
      </div>
    </details>
  );
}
