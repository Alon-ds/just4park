import { useCallback, useEffect, useState } from "react";
import { errorMessage } from "../api/client";
import { marketplaceApi } from "../api/services";
import { ListingGallery } from "./ListingGallery";
import { he } from "../i18n/he";
import type { Listing, ListingImage, ListingMetadata } from "../types";
import { ListingMediaImage } from "./ListingMediaImage";
import { listingPhoto } from "../lib/listingMedia";

/** Props: the listing to edit, and callbacks for closing and for after a save. */
interface Props { listing: Listing; onClose: () => void; onSaved: () => Promise<void>; }

/** Host form to edit a listing: photos, title and description, location, access, prices and instructions. */
export function HostListingEditor({ listing, onClose, onSaved }: Props) {
  const [metadata, setMetadata] = useState<ListingMetadata>(listing.listing_metadata ?? {});
  const [lat, setLat] = useState(String(listing.lat));
  const [lon, setLon] = useState(String(listing.lon));
  const [access, setAccess] = useState(listing.access_type);
  const [vehicle, setVehicle] = useState<Record<string, string>>(Object.fromEntries(Object.entries(listing.vehicle_limits ?? {}).map(([k, v]) => [k, String(v)])));
  const [windows, setWindows] = useState(listing.availability_windows.map((w) => ({ start_at: w.start_at, end_at: w.end_at, package_type: w.package_type, price: String(w.price) })));
  const [images, setImages] = useState<ListingImage[]>([]);
  const [accessInstructions, setAccessInstructions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Reloads the listing's images from the server. */
  const refreshImages = useCallback(async () => setImages(await marketplaceApi.listingImages(listing.id)), [listing.id]);
  useEffect(() => { void Promise.all([refreshImages(), marketplaceApi.hostListingDetails(listing.id)]).then(([, details]) => setAccessInstructions(details.access_instructions ?? "")).catch((reason) => setError(errorMessage(reason))); }, [listing.id, refreshImages]);
  /** Updates one text field of the listing metadata. */
  function changeMetadata(key: keyof ListingMetadata, value: string) { setMetadata((old) => ({ ...old, [key]: value })); }
  /** Sends all edited fields to the server, then notifies the parent. */
  async function save() {
    setBusy(true); setError(null);
    try {
      await marketplaceApi.updateListing(listing.id, {
        lat: Number(lat), lon: Number(lon), access_type: access,
        listing_metadata: metadata,
        access_instructions: accessInstructions,
        vehicle_limits: Object.fromEntries(Object.entries(vehicle).filter(([, value]) => value !== "").map(([key, value]) => [key, Number(value)])),
        availability_windows: windows.map((w) => ({ start_at: w.start_at, end_at: w.end_at, package_type: w.package_type, price: Number(w.price) })),
      });
      await onSaved();
    } catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  }
  /** Uploads the chosen image files one by one, then reloads the images. */
  async function upload(files: FileList | null) {
    if (!files) return;
    setBusy(true); setError(null);
    try { for (const file of Array.from(files)) await marketplaceApi.uploadListingImage(listing.id, file); await refreshImages(); }
    catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  }
  /** Moves an image up or down in the order and saves the new order. */
  async function moveImage(index: number, delta: number) {
    const reordered = [...images];
    const target = index + delta;
    if (target < 0 || target >= reordered.length) return;
    [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
    try { setImages(await marketplaceApi.reorderListingImages(listing.id, reordered.map((image) => image.id))); }
    catch (reason) { setError(errorMessage(reason)); }
  }
  /** Makes the image the listing's cover. */
  async function cover(image: ListingImage) { try { await marketplaceApi.setCoverImage(listing.id, image.id); await refreshImages(); } catch (reason) { setError(errorMessage(reason)); } }
  /** Deletes the image from the listing. */
  async function remove(image: ListingImage) { try { await marketplaceApi.removeListingImage(listing.id, image.id); await refreshImages(); } catch (reason) { setError(errorMessage(reason)); } }
  const photos = images.length ? images.map((image) => listingPhoto(image, metadata, true)) : (metadata.gallery_image_urls ?? (metadata.image_url ? [metadata.image_url] : [])).map((url) => ({ url, alt: `${metadata.title ?? "חניה"} · המחשה` }));
  const visibleWindows = windows.slice(0, 4);
  return <section className="host-listing-editor" aria-labelledby="listing-editor-title" dir="rtl">
    <header className="detail-heading"><div><p className="caption">עריכת פרטי החניה</p><h2 id="listing-editor-title">{metadata.title ?? "חניה חדשה"}</h2></div><button type="button" className="secondary" onClick={onClose}>סגירה</button></header>
    <div className="editor-grid">
      <div className="editor-fields">
        <fieldset><legend>תמונות</legend><label>העלאת תמונות JPG, PNG או WebP<input type="file" accept="image/jpeg,image/png,image/webp" multiple disabled={busy} onChange={(event) => { void upload(event.target.files); event.currentTarget.value = ""; }} /></label>
          <ul className="host-image-list">{images.map((image, index) => { const photo = listingPhoto(image, metadata, true); return <li key={image.id}><ListingMediaImage src={image.url} alt={photo.alt} requiresAuth/><div><strong>{image.is_cover ? "תמונת כיסוי" : `תמונה ${index + 1}`}{photo.aiGeneratedDemoAsset && <small className="demo-ai-label">נוצרה בבינה מלאכותית · המחשה בלבד</small>}</strong><div className="row"><button type="button" className="secondary" disabled={!index} onClick={() => void moveImage(index, -1)}>הזזה למעלה</button><button type="button" className="secondary" disabled={index === images.length - 1} onClick={() => void moveImage(index, 1)}>הזזה למטה</button><button type="button" className="secondary" onClick={() => void cover(image)}>בחירת כיסוי</button><button type="button" className="danger" onClick={() => void remove(image)}>מחיקה</button></div></div></li>; })}</ul>
        </fieldset>
        <fieldset><legend>כותרת ותיאור</legend><label>שם החניה<input value={metadata.title ?? ""} onChange={(e) => changeMetadata("title", e.target.value)} /></label><label>אזור כללי<input value={metadata.area ?? ""} onChange={(e) => changeMetadata("area", e.target.value)} /></label><label>תיאור<textarea rows={4} value={metadata.description ?? ""} onChange={(e) => changeMetadata("description", e.target.value)} /></label><label>מאפיינים מופרדים בפסיקים<input value={(metadata.amenities ?? []).join(", ")} onChange={(e) => setMetadata((old) => ({ ...old, amenities: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) }))} /></label></fieldset>
        <fieldset><legend>מיקום מקורב בלבד</legend><div className="row"><label>קו רוחב<input type="number" step="any" value={lat} onChange={(e) => setLat(e.target.value)} /></label><label>קו אורך<input type="number" step="any" value={lon} onChange={(e) => setLon(e.target.value)} /></label></div><small className="muted">כתובת מדויקת אינה מוצגת בדף הציבורי.</small></fieldset>
        <fieldset><legend>מאפייני חניה ורכב</legend><label>גישה<select value={access} onChange={(e) => setAccess(e.target.value)}>{Object.entries(he.host.accessOptions).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select></label><label>מידות<input value={metadata.dimensions ?? ""} onChange={(e) => changeMetadata("dimensions", e.target.value)} /></label><div className="row">{[["max_length_m", "אורך מרבי (מ׳)"], ["max_width_m", "רוחב מרבי (מ׳)"], ["max_height_m", "גובה מרבי (מ׳)"]].map(([key, label]) => <label key={key}>{label}<input type="number" min="0" step="0.1" value={vehicle[key] ?? ""} onChange={(e) => setVehicle((old) => ({ ...old, [key]: e.target.value }))} /></label>)}</div></fieldset>
        <fieldset><legend>תמחור וזמינות</legend>{visibleWindows.map((window, index) => <div className="row" key={`${index}-${window.start_at}`}><span>{he.listing.package[window.package_type]}</span><span>{new Date(window.start_at).toLocaleString("he-IL")} – {new Date(window.end_at).toLocaleString("he-IL")}</span><label>מחיר ₪<input type="number" min="0" step="0.5" value={window.price} onChange={(e) => setWindows((old) => old.map((item, i) => i === index ? { ...item, price: e.target.value } : item))} /></label></div>)}{windows.length > visibleWindows.length && <p className="muted small">מוצגים {visibleWindows.length} מתוך {windows.length} חלונות. יתר החלונות נשמרים בעריכה זו ומנוהלים ביומן.</p>}</fieldset>
        <fieldset><legend>גישה ומידע למארח</legend><label>הנחיות גישה<textarea rows={3} value={accessInstructions} onChange={(e) => setAccessInstructions(e.target.value)} /><small className="muted">הנחיות אלה נשמרות בנפרד ואינן נחשפות בחיפוש או בפרטי נהג.</small></label></fieldset>
      </div>
      <aside className="editor-preview"><h3>תצוגה לנהג</h3><ListingGallery photos={photos} title={metadata.title ?? "חניה"}/><strong>{metadata.title || "שם החניה"}</strong><p>{metadata.area || "אזור כללי"}</p><p>{metadata.description || "תיאור החניה יופיע כאן."}</p><p>{windows[0] ? `₪${windows[0].price} · ${he.listing.package[windows[0].package_type]}` : "אין כרגע זמינות"}</p></aside>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    <footer className="row"><button type="button" disabled={busy} onClick={() => void save()}>{busy ? "שומר…" : "שמירת שינויים"}</button><span className="muted">מצב פרסום: {he.host.state[listing.state]} · פרסום עדיין כפוף לאימות</span></footer>
  </section>;
}
