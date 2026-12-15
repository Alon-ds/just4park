import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { errorMessage, errorStatus } from "../api/client";
import { marketplaceApi } from "../api/services";
import { BookingCalendar, type DateRangeValue } from "../components/BookingCalendar";
import { ListingGallery } from "../components/ListingGallery";
import { he } from "../i18n/he";
import { listingPhoto } from "../lib/listingMedia";
import { addIsoDays, daysBetween, rangeTotal } from "../lib/slotRange";
import { localInputToUtcIso, toLocalInput } from "../lib/time";
import type { Listing, ListingCalendar, ListingImage, Quote, Slot } from "../types";

const CALENDAR_DAYS = 365;

function countLabel(slot: Slot, count: number): string {
  if (slot === "day") return count === 1 ? "יום אחד" : `${count} ימים`;
  return count === 1 ? "לילה אחד" : `${count} לילות`;
}

function newIdempotencyKey(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function isWideScreen(): boolean {
  return typeof window.matchMedia === "function" ? window.matchMedia("(min-width: 768px)").matches : true;
}

function initialInterval(): [string, string] {
  const start = new Date(Date.now() + 60 * 60_000);
  start.setMinutes(0, 0, 0);
  return [toLocalInput(start), toLocalInput(new Date(start.getTime() + 2 * 60 * 60_000))];
}

export function ListingDetailPage() {
  const { listingId = "" } = useParams();
  const [params] = useSearchParams();
  const [listing, setListing] = useState<Listing | null>(null);
  const [images, setImages] = useState<ListingImage[]>([]);
  const [interval, setInterval] = useState<[string, string]>(() => {
    const defaults = initialInterval();
    const start = params.get("start");
    const end = params.get("end");
    return [start ? toLocalInput(new Date(start)) : defaults[0], end ? toLocalInput(new Date(end)) : defaults[1]];
  });
  const [quote, setQuote] = useState<Quote | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(true);
  const [quoting, setQuoting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [calendar, setCalendar] = useState<ListingCalendar | null>(null);
  const [slot, setSlot] = useState<Slot>("day");
  const [range, setRange] = useState<DateRangeValue>({ start: null, end: null });
  const [booking, setBooking] = useState(false);
  const [booked, setBooked] = useState<{ count: number; total: string } | null>(null);
  const [bookingError, setBookingError] = useState<string | null>(null);
  const [wide] = useState(isWideScreen);
  const today = toLocalInput(new Date()).slice(0, 10);
  const loadCalendar = useCallback(async () => {
    try { setCalendar(await marketplaceApi.listingCalendar(listingId, today, addIsoDays(today, CALENDAR_DAYS - 1))); }
    catch (reason) { setBookingError(errorMessage(reason)); }
  }, [listingId, today]);
  useEffect(() => { void loadCalendar(); }, [loadCalendar]);
  const rangeCount = range.start && range.end ? daysBetween(range.start, range.end) + 1 : 0;
  const rangeSum = calendar && range.start && range.end
    ? rangeTotal(calendar.days, slot, range.start, range.end, calendar.monthly_price === null ? null : Number(calendar.monthly_price))
    : 0;
  async function bookRange() {
    if (!range.start || !range.end) return;
    setBooking(true); setBookingError(null);
    try {
      const result = await marketplaceApi.bookSlotRange({ listing_id: listingId, slot, start_date: range.start, end_date: range.end, idempotency_key: newIdempotencyKey() });
      setBooked({ count: result.nights_or_days, total: result.total });
      setRange({ start: null, end: null });
      void loadCalendar();
    } catch (reason) {
      const status = errorStatus(reason);
      const message = (reason as { response?: { data?: { error?: { message?: string } } } }).response?.data?.error?.message ?? "";
      const date = message.match(/\d{4}-\d{2}-\d{2}/)?.[0];
      if (status === 409 && date) setBookingError(`התאריך ${date} נתפס בינתיים. בחר טווח אחר.`);
      else if (status === 409) setBookingError("חלק מהתאריכים נתפסו בינתיים. בחר טווח אחר.");
      else if (status === 422 && date) setBookingError(`התאריך ${date} סגור להזמנה. בחר טווח אחר.`);
      else setBookingError(errorMessage(reason));
      setRange({ start: null, end: null });
      void loadCalendar();
    } finally { setBooking(false); }
  }
  useEffect(() => {
    let active = true;
    setBusy(true);
    Promise.all([marketplaceApi.getListing(listingId), marketplaceApi.listingImages(listingId)])
      .then(([row, gallery]) => { if (active) { setListing(row); setImages(gallery); setError(null); } })
      .catch((reason: unknown) => { if (active) setError(errorMessage(reason)); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [listingId]);
  const meta = listing?.listing_metadata;
  const vehicleLimitNames: Record<string, string> = { max_length_m: "אורך מרבי", max_width_m: "רוחב מרבי", max_height_m: "גובה מרבי" };
  const liveRates = listing ? Object.fromEntries((Object.keys(he.listing.package) as Array<keyof typeof he.listing.package>).map((packageType) => {
    const prices = [...new Set(listing.availability_windows.filter((window) => window.package_type === packageType).map((window) => Number(window.price)))].sort((a, b) => a - b);
    return [packageType, prices];
  }).filter(([, prices]) => prices.length > 0)) as Partial<Record<keyof typeof he.listing.package, number[]>> : {};
  const photos = useMemo(() => images.length
    ? images.map((image) => listingPhoto(image, meta, listing?.state !== "active"))
    : (meta?.gallery_image_urls ?? (meta?.image_url ? [meta.image_url] : [])).map((url) => ({ url, alt: `${meta?.title ?? "חניה"} · המחשה` })), [images, listing?.state, meta]);
  async function requestQuote() {
    if (!listingId || !interval[0] || !interval[1]) return;
    setQuoting(true); setError(null); setQuote(null);
    try { setQuote(await marketplaceApi.createQuote(listingId, localInputToUtcIso(interval[0]), localInputToUtcIso(interval[1]))); }
    catch (reason) { setError(errorMessage(reason)); }
    finally { setQuoting(false); }
  }
  if (busy) return <main className="listing-detail" role="status">טוען פרטי חניה…</main>;
  if (error && !listing) return <main className="listing-detail"><p className="error" role="alert">{error}</p><Link to="/">חזרה לחיפוש</Link></main>;
  if (!listing) return <main className="listing-detail"><p>החניה לא נמצאה.</p><Link to="/">חזרה לחיפוש</Link></main>;
  const accessNames: Record<string, string> = { gate_code: "קוד לשער", remote_gate: "שער עם שלט", attendant: "כניסה בסיוע שומר", key_box: "תיבת מפתחות", open: "כניסה פתוחה", gate: "שער" };
  return <main className="listing-detail" dir="rtl">
    <Link to="/" className="detail-back">‹ חזרה לתוצאות</Link>
    <header className="detail-heading"><div><h1>{meta?.title ?? "חניה פרטית"}</h1><p className="muted">{meta?.area ?? "תל אביב"} · מיקום משוער</p></div><span className="badge private">{accessNames[listing.access_type] ?? listing.access_type}</span></header>
    <ListingGallery photos={photos} title={meta?.title ?? "חניה פרטית"} />
    {meta?.demo_label && <p className="caption">{meta.demo_label} · התמונות להמחשה בלבד</p>}
    <div className="detail-columns">
      <article className="detail-copy">
        <section className="detail-section"><h2>על החניה</h2><p>{expanded ? meta?.description ?? "פרטי החניה כפי שנמסרו על ידי המארח." : (meta?.description ?? "פרטי החניה כפי שנמסרו על ידי המארח.").slice(0, 150)}{(meta?.description?.length ?? 0) > 150 && <button className="link" type="button" onClick={() => setExpanded((value) => !value)}>{expanded ? "פחות" : "עוד"}</button>}</p></section>
        <section className="detail-section"><h2>מאפייני החניה</h2><ul className="amenity-list"><li>{accessNames[listing.access_type] ?? listing.access_type}</li>{meta?.dimensions && <li>מידות: {meta.dimensions}</li>}{listing.vehicle_limits && Object.entries(listing.vehicle_limits).filter(([name]) => name !== "covered").map(([name, value]) => <li key={name}>{vehicleLimitNames[name] ?? name.replaceAll("_", " ")}: {String(value)} מ׳</li>)}<li>{listing.vehicle_limits?.covered ? "חניה מקורה" : "חניה לא מקורה"}</li></ul></section>
        <section className="detail-section"><h2>אזור החניה</h2><p>{meta?.coordinates_approximate === false ? "מיקום מדויק יוצג לפי הרשאות ההזמנה." : "המפה מציגה אזור מקורב בלבד. כתובת מדויקת אינה מוצגת לפני הזמנה."}</p><p className="muted">{listing.city.replaceAll("_", " ")}</p></section>
        <section className="detail-section host-summary"><span className="host-avatar" aria-hidden="true">מ</span><div><strong>מארח החניה</strong><p className="muted">פרטי קשר יוצגו בהתאם לתהליך ההזמנה.</p></div></section>
        <section className="detail-section"><h2>מחירון</h2>{Object.keys(liveRates).length ? <ul className="plain">{(Object.entries(liveRates) as Array<[keyof typeof he.listing.package, number[]]>).map(([pkg, prices]) => <li key={pkg}>{he.listing.package[pkg]} · {prices.length === 1 ? `₪${prices[0]}` : `₪${prices[0]}–₪${prices.at(-1)}`}</li>)}</ul> : meta?.price_ils ? <ul className="plain">{Object.entries(meta.price_ils).map(([pkg, price]) => <li key={pkg}>{he.listing.package[pkg as keyof typeof he.listing.package]} · ₪{price}</li>)}</ul> : <p className="muted">המחיר נקבע לפי התאריכים שבחרת ומחושב בשרת.</p>}<p className="muted small">המחיר הסופי יחושב מחדש לפי התאריכים שבחרת.</p></section>
        <section className="detail-section" id="availability"><h2>זמינות</h2>
  {calendar ? <BookingCalendar calendar={calendar} slot={slot} onSlotChange={(next) => { setSlot(next); setRange({ start: null, end: null }); setBooked(null); }} value={range} onChange={(next) => { setRange(next); setBooked(null); setBookingError(null); }} months={wide ? 2 : 1} /> : !bookingError && <p className="muted" role="status">טוען יומן…</p>}
        </section>
      </article>
      <aside className="booking-panel card">
        <h2>{rangeCount > 0 ? "סיכום הזמנה" : "בחירת תאריכים"}</h2>
        {!range.start && !booked && <p className="muted">בחר ביומן יום או לילה ותאריך התחלה.</p>}
        {range.start && !range.end && <p className="muted">בחר תאריך סיום ביומן.</p>}
        {rangeCount > 0 && <div className="range-summary" role="status">
          <div className="row"><span>{countLabel(slot, rangeCount)}</span><strong>₪{rangeSum.toFixed(2)}</strong></div>
          <small className="muted">{range.start} – {range.end} · {slot === "day" ? "07:00–19:00" : "19:00–07:00"} · הסכום הסופי מחושב בשרת</small>
          <button type="button" disabled={booking} onClick={() => void bookRange()}>{booking ? "מזמין…" : "להזמנה"}</button>
        </div>}
        {bookingError && <p className="error" role="alert">{bookingError}</p>}
        {booked && <div className="quote-result" role="status"><strong>ההזמנה נקלטה · {countLabel(slot, booked.count)} · ₪{Number(booked.total).toFixed(2)}</strong><Link className="btn" to="/bookings">להזמנות שלי</Link></div>}
        {listing.availability_windows.some((window) => window.package_type === "hourly") && <details className="hourly-booking">
          <summary>הזמנה לפי שעות</summary>
        <label>כניסה<input type="datetime-local" value={interval[0]} onChange={(event) => { setInterval([event.target.value, interval[1]]); setQuote(null); }} /></label>
        <label>יציאה<input type="datetime-local" value={interval[1]} onChange={(event) => { setInterval([interval[0], event.target.value]); setQuote(null); }} /></label>
        <button type="button" disabled={quoting || !interval[0] || !interval[1]} onClick={() => void requestQuote()}>{quoting ? "בודק מחיר…" : "חישוב מחיר וזמינות"}</button>
        {error && <p className="error" role="alert">{error}</p>}
        {quote && <div className="quote-result" role="status"><strong>סה״כ ₪{Number(quote.total).toFixed(2)}</strong><p>הצעת מחיר מחושבת מהזמינות והתעריף שבשרת.</p><Link className="btn" to={`/book?quote=${quote.id}`}>המשך להזמנה</Link></div>}
        <small className="muted">שליחת בקשה אינה מאשרת הזמנה. האישור כפוף לזרימת ההזמנה הקיימת.</small>
        </details>}
      </aside>
    </div>
  </main>;
}
