import { useEffect, useState } from "react";
import { marketplaceApi } from "../api/services";
import type { Listing } from "../types";
import { AvailabilityCalendar } from "../components/AvailabilityCalendar";

/** Development-only page that lists the demo private-parking inventory with its photos. */
export function DemoListingsPage() {
  const [listings, setListings] = useState<Listing[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    void marketplaceApi.demoInventory().then(setListings).catch((e: unknown) => setError(e instanceof Error ? e.message : "לא ניתן לטעון את חניות ההדגמה"));
  }, []);
  if (!import.meta.env.DEV) return <section className="narrow"><h1>הדף זמין בסביבת פיתוח בלבד</h1></section>;
  return <section className="stack" dir="rtl"><h1>חניות הדגמה · {listings.length}/8</h1>{error && <p className="error" role="alert">{error}</p>}<div className="cards">{listings.map((listing) => {
    const meta = listing.listing_metadata;
    return <article className="card" key={listing.id}><img className="listing-cover" src={meta?.image_url} alt={meta?.title ?? "איור חניה סינתטי"}/><h2>{meta?.demo_listing_id} · {meta?.title}</h2><p>{meta?.demo_label}</p><p>{meta?.description}</p><p>מידות: {meta?.dimensions}</p><p>מחירים: {Object.entries(meta?.price_ils ?? {}).map(([key, value]) => `${key}: ₪${value}`).join(" · ")}</p><AvailabilityCalendar windows={listing.availability_windows}/><small className="muted">זמינות חסומה לתאריכים ללא חלון זמין. מיקום משוער, ניווט כבוי.</small></article>;
  })}</div></section>;
}
