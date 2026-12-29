import { Link } from "react-router-dom";
import { useState } from "react";
import { he } from "../i18n/he";
import type { ListingSearchItem } from "../types";
import { ListingGallery } from "./ListingGallery";
import { listingPhoto } from "../lib/listingMedia";

/** Props of a private-listing result card. */
interface Props {
  listing: ListingSearchItem;
  /** UTC ISO range requested in the search, passed on to the booking page. */
  startAt: string;
  endAt: string;
  /** True when this listing is the one selected on the map. */
  selected?: boolean;
}

/** Search-result card for a private listing: photos, price, distance, details, and links to the detail and booking pages. */
export function ListingCard({ listing, startAt, endAt, selected }: Props) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const meta = listing.listing_metadata;
  const photos = listing.images.length
    ? listing.images.map((photo) => listingPhoto(photo, meta))
    : (meta?.gallery_image_urls ?? (meta?.image_url ? [meta.image_url] : [])).map((url) => ({ url, alt: `${meta?.title ?? he.listing.title} · המחשה` }));
  const qs = new URLSearchParams({ listing: listing.id, start: startAt, end: endAt });
  return (
    <article className={`card listing ${selected ? "selected" : ""}`} data-testid="listing-card">
      <ListingGallery photos={photos} title={meta?.title ?? he.listing.title} compact />
      <header className="card-head">
        <h3>{meta?.title ?? he.listing.title}</h3>
        <span className="badge private">{he.listing.package[listing.package_type]}</span>
      </header>
      {meta?.demo_label && <span className="badge demo-badge">{meta.demo_label}</span>}
      {meta?.area && <p className="muted">{meta.area}</p>}
      <dl className="facts">
        <dt>{he.listing.total}</dt>
        <dd className="price">
          {he.common.shekel}
          {Number(listing.total).toFixed(2)}
        </dd>
        <dt>{he.listing.distance}</dt>
        <dd>
          {Math.round(listing.distance_m)} {he.common.meters}
        </dd>
      </dl>
      <button className="secondary" type="button" aria-expanded={detailsOpen} onClick={() => setDetailsOpen((open) => !open)}>
        {detailsOpen ? "סגירת פרטים" : "פרטי החניה"}
      </button>
      {detailsOpen && <div className="listing-details" dir="rtl">
        {meta?.description && <p>{meta.description}</p>}
        {meta?.dimensions && <p>מידות: {meta.dimensions}</p>}
        {meta?.price_ils && <p>מחירים: {Object.entries(meta.price_ils).map(([pkg, price]) => `${he.listing.package[pkg as keyof typeof he.listing.package]} ₪${Number(price).toFixed(0)}`).join(" · ")}</p>}
        <small className="muted">זמינות חושבה לפי התאריכים והשעות שבחרת.</small>
      </div>}
      <Link className="btn secondary" to={`/parking/${listing.id}?${new URLSearchParams({ start: startAt, end: endAt })}`}>
        לכל פרטי החניה
      </Link>
      <Link className="btn" to={`/book?${qs.toString()}`}>
        {he.listing.book}
      </Link>
    </article>
  );
}
