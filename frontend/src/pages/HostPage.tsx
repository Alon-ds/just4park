import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { errorMessage } from "../api/client";
import { marketplaceApi, usersApi } from "../api/services";
import { useAuth } from "../auth/AuthProvider";
import { Map } from "../components/Map";
import { he } from "../i18n/he";
import { TEL_AVIV_CENTER } from "../lib/places";
import { formatDateTime, localInputToUtcIso, toLocalInput } from "../lib/time";
import { HostAvailabilityCalendar } from "../components/HostAvailabilityCalendar";
import { HostListingEditor } from "../components/HostListingEditor";
import { ListingCover } from "../components/ListingCover";
import { listingCover } from "../lib/listingMedia";
import { bookingCreatedAtLabel, compareBookingActivity } from "../lib/bookingActivity";
import type { Booking, Listing, ListingImage, PackageType } from "../types";

/** An availability window being typed in the new-listing form. */
interface WindowDraft {
  start: string;
  end: string;
  package_type: PackageType;
  price: string;
}

/** A starting window: begins in an hour, lasts 8 hours, hourly at 10. */
function defaultWindow(): WindowDraft {
  const start = new Date(Date.now() + 3600_000);
  return {
    start: toLocalInput(start),
    end: toLocalInput(new Date(start.getTime() + 8 * 3600_000)),
    package_type: "hourly",
    price: "10",
  };
}

/** Host dashboard: create and edit listings, manage booking requests, and set availability. A non-host can become a host here. */
export function HostPage() {
  const { user, hasRole, refresh } = useAuth();
  const [tab, setTab] = useState<"messages" | "calendar" | "listings" | "reservations" | "earnings" | "profile">("messages");
  const [bookings, setBookings] = useState<Record<string, Booking[]>>({});
  const [becoming, setBecoming] = useState(false);
  const [becomeError, setBecomeError] = useState<string | null>(null);
  const [listings, setListings] = useState<Listing[]>([]);
  const [listingImagesById, setListingImagesById] = useState<Record<string, ListingImage[]>>({});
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
  const [editingListingId, setEditingListingId] = useState<string | null>(null);
  const [showCreateListing, setShowCreateListing] = useState(false);
  const [calendarListingId, setCalendarListingId] = useState("");
  const allBookings = Object.values(bookings).flat();
  const requests = allBookings
    .filter((booking) => booking.status === "pending")
    .sort((a, b) => compareBookingActivity(a, b, true));
  const fifoRequests = [...requests].sort((a, b) => compareBookingActivity(a, b, false));
  const [selectedRequestId, setSelectedRequestId] = useState<string | null>(null);

  const isHost = hasRole("host");
  const coverFor = (listing: Listing) => listingCover(listingImagesById[listing.id] ?? []);
  const fallbackFor = (listing: Listing) => listing.listing_metadata?.gallery_image_urls?.[0] ?? listing.listing_metadata?.image_url;

  /** Runs an approve or decline action, then always reloads, because a failed call can still change the server state. */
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

  /** Loads the host's listings with their bookings and images. */
  const load = useCallback(async () => {
    try {
      const mine = await marketplaceApi.myListings();
      setListings(mine);
      setCalendarListingId((current) => mine.some((l) => l.id === current) ? current : mine[0]?.id ?? "");
      setLoadError(null);
      const [bookingEntries, imageEntries] = await Promise.all([
        Promise.all(mine.map(async (l) => [l.id, await marketplaceApi.listingBookings(l.id).catch(() => [])] as const)),
        Promise.all(mine.map(async (l) => [l.id, await marketplaceApi.listingImages(l.id).catch(() => [])] as const)),
      ]);
      setBookings(Object.fromEntries(bookingEntries));
      setListingImagesById(Object.fromEntries(imageEntries));
    } catch (e) {
      setLoadError(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    if (isHost) void load();
  }, [isHost, load]);

  /** Adds the host role to the user and opens the listings tab. */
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

  /** Changes some fields of the availability window at index `i` in the form. */
  function updateWindow(i: number, patch: Partial<WindowDraft>) {
    setWindows((ws) => ws.map((w, idx) => (idx === i ? { ...w, ...patch } : w)));
  }

  /** Creates a draft listing from the form (needs a location pin on the map). */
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
      setShowCreateListing(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Pauses or activates a listing; asks for confirmation before pausing one that has active bookings. */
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

  /** Switches the listing between active and paused, then reloads. */
  async function doToggle(l: Listing) {
    setConfirmPauseId(null);
    try {
      await marketplaceApi.setListingState(l.id, l.state === "active" ? "paused" : "active");
      await load();
    } catch (err) {
      setLoadError(errorMessage(err));
    }
  }

  return (
    <div className="stack host-page" dir="rtl">
      <h1>מרחב המארח</h1>
      <nav className="host-nav" aria-label="ניווט מארח">
        {([["messages", "שיחות"], ["calendar", "יומן"], ["listings", "החניות שלי"], ["reservations", "הזמנות"], ["earnings", "הכנסות"], ["profile", "פרופיל"]] as const).map(([id, label]) =>
          <button key={id} type="button" aria-current={tab === id ? "page" : undefined} onClick={() => setTab(id)}>{label}</button>
        )}
      </nav>
      {tab === "messages" && <section className="card stack" aria-labelledby="host-messages-heading">
        <h2 id="host-messages-heading">שיחות</h2>
        {loadError && <p className="error" role="alert">{loadError}</p>}
        <p className="muted">כאן מוצגות בקשות הזמנה אמיתיות. שיחות צ׳אט אינן זמינות עדיין.</p>
        <div className="host-inbox-layout">
          <section className="host-inbox-list" aria-label="בקשות, מהחדשה לישנה">
            <h3>בקשות אחרונות</h3>
            {requests.length === 0 && <p className="muted">אין בקשות הזמנה פתוחות.</p>}
            {requests.map((req) => { const listing = listings.find((item) => item.id === req.listing_id); return <button className="host-inbox-item" data-testid="booking-request" type="button" key={req.id} aria-pressed={selectedRequestId === req.id} onClick={() => setSelectedRequestId(req.id)}><ListingCover image={listing ? coverFor(listing) : undefined} metadata={listing?.listing_metadata} fallbackUrl={listing ? fallbackFor(listing) : undefined} title={listing?.listing_metadata?.title ?? "חניה"} requiresAuth className="booking-thumbnail"/><strong>בקשת חניה</strong><span>{bookingCreatedAtLabel(req, formatDateTime)}</span><span>{formatDateTime(req.start_at)} – {formatDateTime(req.end_at)}</span><b>₪{Number(req.total).toFixed(2)}</b></button>; })}
          </section>
          <section className="host-inbox-detail" aria-label="פרטי הבקשה שנבחרה">
            <h3>פרטי בקשה</h3>
            {(() => { const req = requests.find((request) => request.id === selectedRequestId) ?? fifoRequests[0]; const listing = req ? listings.find((item) => item.id === req.listing_id) : undefined; return req ? <><ListingCover image={listing ? coverFor(listing) : undefined} metadata={listing?.listing_metadata} fallbackUrl={listing ? fallbackFor(listing) : undefined} title={listing?.listing_metadata?.title ?? "חניה"} requiresAuth/><p><strong>{listing?.listing_metadata?.title ?? "חניה"}</strong></p><p>{formatDateTime(req.start_at)} – {formatDateTime(req.end_at)}</p><p>נשלחה: {bookingCreatedAtLabel(req, formatDateTime)}</p><p>סכום ההזמנה: ₪{Number(req.total).toFixed(2)}</p><div className="booking-actions"><button type="button" disabled={busy} onClick={() => void resolveRequest(() => marketplaceApi.approveBooking(req.id))}>{he.host.requestApprove}</button><button type="button" className="secondary" disabled={busy} onClick={() => void resolveRequest(() => marketplaceApi.declineBooking(req.id))}>{he.host.requestReject}</button></div></> : <p className="muted">בחירת בקשה תציג כאן את הפרטים.</p>; })()}
          </section>
        </div>
        <section className="host-fifo-queue" aria-label="תור טיפול לפי סדר הגעה"><h3>תור טיפול · הישנה תחילה</h3>{fifoRequests.length === 0 ? <p className="muted">אין בקשות שממתינות לטיפול.</p> : <ol>{fifoRequests.map((request) => <li key={request.id}>{listings.find((listing) => listing.id === request.listing_id)?.listing_metadata?.title ?? "חניה"} · {bookingCreatedAtLabel(request, formatDateTime)}</li>)}</ol>}</section>
      </section>}
      {tab === "calendar" && <section className="stack"><h2>יומן זמינות</h2>
        {listings.length === 0 ? <p className="muted">אין חניות להצגה ביומן.</p> : <><label>בחירת חניה<select value={calendarListingId} onChange={(e) => setCalendarListingId(e.target.value)}>{listings.map((listing) => <option key={listing.id} value={listing.id}>{listing.listing_metadata?.title ?? `חניה · ${listing.id.slice(0,8)}`}</option>)}</select></label>{listings.filter((listing) => listing.id === calendarListingId).map((listing) => <HostAvailabilityCalendar key={listing.id} listing={listing} bookings={bookings[listing.id] ?? []} onChanged={load}/>)}</>}
      </section>}
      {tab === "profile" && <section className="card stack"><h2>פרופיל</h2><p>{user?.email}</p><p className="muted">סוג חשבון: מארח</p></section>}
      {tab === "reservations" && <section className="stack"><h2>הזמנות</h2>{allBookings.length ? allBookings.sort((a,b) => a.start_at.localeCompare(b.start_at)).map((booking) => { const listing = listings.find((item) => item.id === booking.listing_id); return <article className="card booking-request-row" key={booking.id}><ListingCover image={listing ? coverFor(listing) : undefined} metadata={listing?.listing_metadata} fallbackUrl={listing ? fallbackFor(listing) : undefined} title={listing?.listing_metadata?.title ?? "חניה"} requiresAuth className="booking-thumbnail"/><div><strong>{listing?.listing_metadata?.title ?? "חניה"}</strong><p>{formatDateTime(booking.start_at)} – {formatDateTime(booking.end_at)}</p></div><span>{he.booking.statusValues[booking.status] ?? booking.status}</span><strong>₪{Number(booking.total).toFixed(2)}</strong></article>; }) : <p className="muted">אין הזמנות להצגה.</p>}</section>}
      {tab === "earnings" && <section className="card stack"><h2>הכנסות</h2><p className="muted">הסכום כולל תשלומים שמסומנים כשולמו במערכת.</p><strong className="host-earnings">₪{allBookings.filter((booking) => booking.payment_status === "paid").reduce((sum, booking) => sum + Number(booking.total), 0).toFixed(2)}</strong><p>{allBookings.filter((booking) => booking.payment_status === "paid").length} תשלומים שהושלמו</p>{allBookings.filter((booking) => booking.payment_status === "pending").length > 0 && <p className="muted">{allBookings.filter((booking) => booking.payment_status === "pending").length} תשלומים ממתינים</p>}</section>}
      {tab === "listings" && <div className="stack">
      {editingListingId && listings.find((l) => l.id === editingListingId) && <HostListingEditor listing={listings.find((l) => l.id === editingListingId)!} onClose={() => setEditingListingId(null)} onSaved={async () => { await load(); setEditingListingId(null); }} />}
      <button type="button" className="secondary host-create-toggle" aria-expanded={showCreateListing} onClick={() => setShowCreateListing((open) => !open)}>{showCreateListing ? "סגירת טופס פרסום" : "הוספת חניה חדשה"}</button>
      {showCreateListing && <form className="card stack" onSubmit={onSubmit}>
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
      </form>}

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
              <ListingCover image={coverFor(l)} metadata={l.listing_metadata} fallbackUrl={fallbackFor(l)} title={l.listing_metadata?.title ?? "חניה"} requiresAuth/>
              <header className="card-head">
                <h3>{l.listing_metadata?.title ?? he.host.accessOptions[l.access_type] ?? l.access_type}</h3>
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
                const prices = [...new Set(ws.map((window) => Number(window.price)))].sort((a, b) => a - b);
                return (
                  <div key={pkg} className="window-group">
                    <p className="muted small">{he.listing.package[pkg]} · {ws.length} חלונות · ₪{prices[0]}{prices.length > 1 ? `–₪${prices.at(-1)}` : ""}</p>
                  </div>
                );
              })}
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
              <button type="button" className="secondary" onClick={() => setEditingListingId(l.id)}>עריכת החניה</button>
              <button type="button" className="secondary" onClick={() => { setCalendarListingId(l.id); setTab("calendar"); }}>ניהול זמינות ביומן</button>
            </article>
          ))}
        </div>
      </section>
      </div>}
    </div>
  );
}
