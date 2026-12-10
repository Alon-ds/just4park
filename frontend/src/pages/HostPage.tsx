import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { errorMessage } from "../api/client";
import { marketplaceApi, usersApi } from "../api/services";
import { useAuth } from "../auth/AuthProvider";
import { Map } from "../components/Map";
import { he } from "../i18n/he";
import { TEL_AVIV_CENTER } from "../lib/places";
import { formatDateTime, localInputToUtcIso, toLocalInput } from "../lib/time";
import { AvailabilityCalendar } from "../components/AvailabilityCalendar";
import type { Booking, Listing, PackageType } from "../types";

interface WindowDraft {
  start: string;
  end: string;
  package_type: PackageType;
  price: string;
}

function defaultWindow(): WindowDraft {
  const start = new Date(Date.now() + 3600_000);
  return {
    start: toLocalInput(start),
    end: toLocalInput(new Date(start.getTime() + 8 * 3600_000)),
    package_type: "hourly",
    price: "10",
  };
}

export function HostPage() {
  const { user, hasRole, refresh } = useAuth();
  const [tab, setTab] = useState<"messages" | "calendar" | "listings" | "profile">("messages");
  const [bookings, setBookings] = useState<Record<string, Booking[]>>({});
  const [becoming, setBecoming] = useState(false);
  const [becomeError, setBecomeError] = useState<string | null>(null);
  const [listings, setListings] = useState<Listing[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [pin, setPin] = useState<{ lat: number; lon: number } | null>(null);
  const [access, setAccess] = useState("gate");
  const [windows, setWindows] = useState<WindowDraft[]>(() => [defaultWindow()]);
  const [right, setRight] = useState("owned");
  const [eligible, setEligible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState(false);
  const [confirmPauseId, setConfirmPauseId] = useState<string | null>(null);

  const isHost = hasRole("host");

  const pendingRequests = Object.values(bookings)
    .flat()
    .filter((b) => b.status === "pending");

  async function resolveRequest(action: () => Promise<unknown>) {
    setBusy(true);
    let failure: string | null = null;
    try {
      await action();
    } catch (err) {
      failure = errorMessage(err);
    }
    // Reload either way: a failed call can still change server state (an expired request
    // is declined), and load() clears the error, so the failure is shown afterwards.
    await load();
    if (failure !== null) setLoadError(failure);
    setBusy(false);
  }

  const load = useCallback(async () => {
    try {
      const mine = await marketplaceApi.myListings();
      setListings(mine);
      setLoadError(null);
      const entries = await Promise.all(
        mine.map(async (l) => [l.id, await marketplaceApi.listingBookings(l.id).catch(() => [])] as const),
      );
      setBookings(Object.fromEntries(entries));
    } catch (e) {
      setLoadError(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    if (isHost) void load();
  }, [isHost, load]);

  async function becomeHost() {
    setBecoming(true);
    setBecomeError(null);
    try {
      await usersApi.becomeHost();
      await refresh(); // roles come from the DB; the current token keeps working
      setTab("listings");
    } catch (e) {
      setBecomeError(`${he.host.becomeHostFailed} ${errorMessage(e)}`);
    } finally {
      setBecoming(false);
    }
  }

  if (!isHost) {
    return (
      <section className="card stack narrow">
        <p>{he.host.needHost}</p>
        <p className="muted">{he.host.becomeHostHint}</p>
        {becomeError && (
          <p className="error" role="alert">
            {becomeError}
          </p>
        )}
        <button type="button" disabled={becoming} onClick={() => void becomeHost()}>
          {he.host.becomeHost}
        </button>
      </section>
    );
  }

  function updateWindow(i: number, patch: Partial<WindowDraft>) {
    setWindows((ws) => ws.map((w, idx) => (idx === i ? { ...w, ...patch } : w)));
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setOk(false);
    if (!pin) {
      setError(he.host.pinMissing);
      return;
    }
    const payload = windows.map((w) => ({
      start_at: localInputToUtcIso(w.start),
      end_at: localInputToUtcIso(w.end),
      package_type: w.package_type,
      price: Number(w.price),
    }));
    if (payload.some((w) => new Date(w.end_at) <= new Date(w.start_at))) {
      setError(he.host.invalidWindow);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await marketplaceApi.createListing({
        lat: pin.lat,
        lon: pin.lon,
        access_type: access,
        parking_right_type: right,
        rental_eligibility: eligible ? "permitted" : "unknown",
        availability_windows: payload,
      });
      setOk(true);
      setPin(null);
      setWindows([defaultWindow()]);
      setEligible(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function requestToggle(l: Listing) {
    const hasActiveBookings = (bookings[l.id] ?? []).some(
      (b) => b.status === "confirmed" || b.status === "in_use" || b.status === "pending",
    );
    if (l.state === "active" && hasActiveBookings) {
      setConfirmPauseId(l.id);
      return;
    }
    void doToggle(l);
  }

  async function doToggle(l: Listing) {
    setConfirmPauseId(null);
    try {
      await marketplaceApi.setListingState(l.id, l.state === "active" ? "paused" : "active");
      await load();
    } catch (err) {
      setLoadError(errorMessage(err));
    }
  }

  async function deleteWindow(listing: Listing, windowId: string) {
    const remaining = listing.availability_windows.filter((w) => w.id !== windowId);
    if (remaining.length === 0) {
      setLoadError(he.host.cannotDeleteLastWindow);
      return;
    }
    try {
      await marketplaceApi.updateListingWindows(
        listing.id,
        remaining.map((w) => ({
          start_at: w.start_at,
          end_at: w.end_at,
          package_type: w.package_type,
          price: Number(w.price),
        })),
      );
      await load();
    } catch (err) {
      setLoadError(errorMessage(err));
    }
  }

  return (
    <div className="stack host-page" dir="rtl">
      <h1>מרחב המארח</h1>
      <nav className="host-nav" aria-label="ניווט מארח">
        {([["messages", "שיחות"], ["calendar", "יומן"], ["listings", "החניות שלי"], ["profile", "פרופיל"]] as const).map(([id, label]) =>
          <button key={id} type="button" aria-current={tab === id ? "page" : undefined} onClick={() => setTab(id)}>{label}</button>
        )}
      </nav>
      {tab === "messages" && <section className="card stack" aria-labelledby="host-messages-heading">
        <h2 id="host-messages-heading">שיחות</h2>
        <p className="muted">אין עדיין שיחות. פניות חדשות יופיעו כאן לאחר פתיחת האפשרות להזמנת בקשות.</p>
      </section>}
      {tab === "calendar" && <section className="stack"><h2>יומן זמינות</h2>
        {listings.length === 0 ? <p className="muted">אין חניות להצגה ביומן.</p> : listings.map((listing) => <article className="card" key={listing.id}><h3>{listing.listing_metadata?.title ?? "חניה"}</h3><AvailabilityCalendar windows={listing.availability_windows} /></article>)}
      </section>}
      {tab === "profile" && <section className="card stack"><h2>פרופיל</h2><p>{user?.email}</p><p className="muted">סוג חשבון: מארח</p></section>}
      {tab === "listings" && <div className="stack">
      <form className="card stack" onSubmit={onSubmit}>
        <h1>{he.host.createHeading}</h1>

        <div>
          <p className="label">{he.host.pin}</p>
          <Map
            height={280}
            center={pin ? [pin.lat, pin.lon] : TEL_AVIV_CENTER}
            pin={pin}
            onMapClick={(lat, lon) => setPin({ lat, lon })}
          />
          {pin && (
            <p className="muted small" dir="ltr">
              {pin.lat.toFixed(5)}, {pin.lon.toFixed(5)}
            </p>
          )}
        </div>

        <label>
          {he.host.access}
          <select value={access} onChange={(e) => setAccess(e.target.value)}>
            {Object.entries(he.host.accessOptions).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>

        <fieldset>
          <legend>{he.host.windows}</legend>
          {windows.map((w, i) => (
            <div className="window-row" key={i}>
              <label>
                {he.host.start}
                <input type="datetime-local" required value={w.start} onChange={(e) => updateWindow(i, { start: e.target.value })} />
              </label>
              <label>
                {he.host.end}
                <input type="datetime-local" required value={w.end} onChange={(e) => updateWindow(i, { end: e.target.value })} />
              </label>
              <label>
                {he.host.package}
                <select value={w.package_type} onChange={(e) => updateWindow(i, { package_type: e.target.value as PackageType })}>
                  {(Object.keys(he.listing.package) as PackageType[]).map((p) => (
                    <option key={p} value={p}>
                      {he.listing.package[p]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {he.host.price}
                <input type="number" min="0" step="0.5" required value={w.price} onChange={(e) => updateWindow(i, { price: e.target.value })} />
              </label>
              {windows.length > 1 && (
                <button type="button" className="secondary" onClick={() => setWindows((ws) => ws.filter((_, idx) => idx !== i))}>
                  {he.host.removeWindow}
                </button>
              )}
            </div>
          ))}
          <button type="button" className="secondary" onClick={() => setWindows((ws) => [...ws, defaultWindow()])}>
            {he.host.addWindow}
          </button>
        </fieldset>

        <label>
          {he.host.right}
          <select value={right} onChange={(e) => setRight(e.target.value)}>
            {Object.entries(he.host.rightOptions).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="inline">
          <input type="checkbox" checked={eligible} onChange={(e) => setEligible(e.target.checked)} />
          {he.host.eligibility}
        </label>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {ok && <p className="success" role="status">{he.host.created}</p>}
        <button type="submit" disabled={busy}>
          {he.host.submit}
        </button>
      </form>

      <section>
        <h2>{he.host.requests}</h2>
        {pendingRequests.length === 0 && (
          <p className="muted small">{he.host.noRequests}</p>
        )}
        {pendingRequests.map((req) => (
          <article key={req.id} className="card" data-testid="booking-request">
            <header className="card-head">
              <span className="badge status-UNKNOWN">{he.host.requestPending}</span>
            </header>
            <p className="muted small">
              {he.host.requestInterval}: {formatDateTime(req.start_at)} – {formatDateTime(req.end_at)}
              {" · "}{he.common.shekel}{Number(req.total).toFixed(2)}
            </p>
            <div className="booking-actions">
              <button
                type="button"
                disabled={busy}
                onClick={() => void resolveRequest(() => marketplaceApi.approveBooking(req.id))}
              >
                {he.host.requestApprove}
              </button>
              <button
                type="button"
                className="secondary"
                disabled={busy}
                onClick={() => void resolveRequest(() => marketplaceApi.declineBooking(req.id))}
              >
                {he.host.requestReject}
              </button>
            </div>
          </article>
        ))}
      </section>

      <section>
        <h2>{he.host.mine}</h2>
        {loadError && (
          <p className="error" role="alert">
            {loadError}
          </p>
        )}
        {listings.length === 0 && !loadError && <p className="muted">{he.host.none}</p>}
        <div className="cards">
          {listings.map((l) => (
            <article className="card" key={l.id} data-testid="my-listing">
              <header className="card-head">
                <h3>{he.host.accessOptions[l.access_type] ?? l.access_type}</h3>
                <span className={`badge ${l.state === "active" ? "status-AVAILABLE" : "status-UNKNOWN"}`}>
                  {he.host.state[l.state]}
                </span>
              </header>
              <p className="muted small" dir="ltr">
                {l.lat.toFixed(5)}, {l.lon.toFixed(5)}
              </p>
              {(["daily", "nightly", "hourly"] as const).map((pkg) => {
                const ws = l.availability_windows.filter((w) => w.package_type === pkg);
                if (ws.length === 0) return null;
                return (
                  <div key={pkg} className="window-group">
                    <h5 className="muted small" style={{ margin: "0.5rem 0 0.25rem" }}>
                      {he.listing.package[pkg]}
                    </h5>
                    <ul className="plain">
                      {ws.map((w) => (
                        <li key={w.id} className="window-row-compact">
                          <span>
                            {formatDateTime(w.start_at)} – {formatDateTime(w.end_at)} ·{" "}
                            {he.common.shekel}{Number(w.price).toFixed(2)}
                          </span>
                          {l.availability_windows.length > 1 && (
                            <button
                              type="button"
                              className="link small"
                              aria-label={he.host.removeWindow}
                              onClick={() => void deleteWindow(l, w.id)}
                            >
                              {he.host.removeWindow}
                            </button>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
              {l.availability_windows.length > 0 && (
                <AvailabilityCalendar windows={l.availability_windows} />
              )}
              <h4>{he.host.bookings}</h4>
              {(bookings[l.id] ?? []).length === 0 ? (
                <p className="muted small">{he.host.noBookings}</p>
              ) : (
                <ul className="plain">
                  {(bookings[l.id] ?? []).map((b) => (
                    <li key={b.id} data-testid="listing-booking">
                      {formatDateTime(b.start_at)} - {formatDateTime(b.end_at)} ·{" "}
                      {he.booking.statusValues[b.status] ?? b.status} · {he.common.shekel}
                      {Number(b.total).toFixed(2)}
                    </li>
                  ))}
                </ul>
              )}
              {l.state !== "draft" && (confirmPauseId === l.id ? (
                <div className="warning row" role="alertdialog" aria-label={he.host.pauseConfirm}>
                  <span>{he.host.pauseConfirm}</span>
                  <button type="button" className="danger" onClick={() => void doToggle(l)}>
                    {he.common.yes}
                  </button>
                  <button type="button" className="secondary" onClick={() => setConfirmPauseId(null)}>
                    {he.common.no}
                  </button>
                </div>
              ) : (
                <button type="button" className="secondary" onClick={() => requestToggle(l)}>
                  {l.state === "active" ? he.host.pause : he.host.resume}
                </button>
              ))}
            </article>
          ))}
        </div>
      </section>
      </div>}
    </div>
  );
}
