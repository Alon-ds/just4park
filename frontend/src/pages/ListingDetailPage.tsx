import { useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { errorMessage } from "../api/client";
import { marketplaceApi } from "../api/services";
import { ListingGallery } from "../components/ListingGallery";
import { he } from "../i18n/he";
import { listingPhoto } from "../lib/listingMedia";
import { localInputToUtcIso, toLocalInput } from "../lib/time";
import type { Listing, ListingImage, Quote } from "../types";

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
      </article>
      <aside className="booking-panel card">
        <h2>בחירת זמן</h2>
        <label>כניסה<input type="datetime-local" value={interval[0]} onChange={(event) => { setInterval([event.target.value, interval[1]]); setQuote(null); }} /></label>
        <label>יציאה<input type="datetime-local" value={interval[1]} onChange={(event) => { setInterval([interval[0], event.target.value]); setQuote(null); }} /></label>
        <button type="button" disabled={quoting || !interval[0] || !interval[1]} onClick={() => void requestQuote()}>{quoting ? "בודק מחיר…" : "חישוב מחיר וזמינות"}</button>
        {error && <p className="error" role="alert">{error}</p>}
        {quote && <div className="quote-result" role="status"><strong>סה״כ ₪{Number(quote.total).toFixed(2)}</strong><p>הצעת מחיר מחושבת מהזמינות והתעריף שבשרת.</p><Link className="btn" to={`/book?quote=${quote.id}`}>המשך להזמנה</Link></div>}
        <small className="muted">שליחת בקשה אינה מאשרת הזמנה. האישור כפוף לזרימת ההזמנה הקיימת.</small>
      </aside>
    </div>
  </main>;
}
