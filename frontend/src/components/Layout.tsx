import { NavLink, Outlet } from "react-router-dom";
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
        <span className="brand" aria-label={he.appName}>
          {he.appName}
        </span>
        <nav aria-label={"ראשי"}>
          <NavLink to="/">{he.nav.search}</NavLink>
          <NavLink to="/bookings">{he.nav.bookings}</NavLink>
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
      </header>
      <nav className="mobile-bottom-nav" aria-label="ניווט מהיר">
        <NavLink to="/" end>
          {he.nav.search}
        </NavLink>
        <NavLink to="/appeals">{he.nav.appeals}</NavLink>
        <NavLink to="/profile">פרופיל</NavLink>
      </nav>
      <main id="main-content" className="page">
        <Outlet />
      </main>
    </>
  );
}
