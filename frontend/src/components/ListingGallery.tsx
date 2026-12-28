import { useEffect, useRef, useState } from "react";
import { ListingMediaImage } from "./ListingMediaImage";
import type { ListingPhoto } from "../lib/listingMedia";

/** Props: the photos and the listing title; `compact` shows only the main photo. */
interface Props {
  photos: ListingPhoto[];
  title: string;
  compact?: boolean;
}

/** Photo gallery for a listing: main image with arrows, thumbnails, and a full-screen dialog. */
export function ListingGallery({ photos, title, compact = false }: Props) {
  const [index, setIndex] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const photoKey = photos.map((photo) => photo.url).join("|");
  useEffect(() => setIndex(0), [photoKey]);
  if (!photos.length) return <div className="listing-gallery-empty" role="img" aria-label="אין עדיין תמונות לחניה">תמונות החניה יתווספו בקרוב</div>;
  /** Moves to the next or previous photo, wrapping around. */
  const step = (delta: number) => setIndex((current) => (current + delta + photos.length) % photos.length);
  /** Opens the full-screen dialog. */
  const openGallery = () => {
    const element = dialog.current;
    if (!element) return;
    if (typeof element.showModal === "function") element.showModal();
    else element.setAttribute("open", "");
  };
  /** Closes the full-screen dialog. */
  const closeGallery = () => {
    const element = dialog.current;
    if (!element) return;
    if (typeof element.close === "function") element.close();
    else element.removeAttribute("open");
  };
  return <div className={`listing-gallery ${compact ? "compact" : ""}`}>
    <div className="listing-gallery-main">
      <ListingMediaImage className="listing-gallery-image" src={photos[index].url} alt={photos[index].alt || title} requiresAuth={photos[index].requiresAuth} />
      {photos.length > 1 && <>
        <button className="gallery-arrow gallery-prev" type="button" aria-label="התמונה הקודמת" onClick={() => step(-1)}>‹</button>
        <button className="gallery-arrow gallery-next" type="button" aria-label="התמונה הבאה" onClick={() => step(1)}>›</button>
        <span className="gallery-count" aria-live="polite">{index + 1} / {photos.length}</span>
      </>}
      {photos[index].aiGeneratedDemoAsset && <span className="demo-ai-badge">נוצר ב־AI · להמחשה</span>}
      {!compact && <button className="gallery-expand" type="button" onClick={openGallery}>הצגת כל התמונות</button>}
    </div>
    {!compact && photos.length > 1 && <div className="listing-gallery-thumbs" aria-label="תמונות נוספות">
      {photos.map((photo, idx) => <button type="button" key={`${photo.url}-${idx}`} aria-label={`תמונה ${idx + 1}`} aria-pressed={index === idx} onClick={() => setIndex(idx)}><ListingMediaImage className="listing-gallery-thumb-image" src={photo.url} alt="" requiresAuth={photo.requiresAuth} /></button>)}
    </div>}
    <dialog ref={dialog} className="gallery-dialog" aria-label={`גלריית ${title}`} onClick={(event) => { if (event.target === dialog.current) closeGallery(); }}>
      <button className="gallery-close" type="button" aria-label="סגירת גלריה" onClick={closeGallery}>×</button>
      {photos.length > 1 && <button type="button" className="gallery-arrow gallery-prev" aria-label="התמונה הקודמת" onClick={() => step(-1)}>‹</button>}
      <ListingMediaImage className="listing-gallery-fullscreen-image" src={photos[index].url} alt={photos[index].alt || title} requiresAuth={photos[index].requiresAuth} />
      {photos.length > 1 && <button type="button" className="gallery-arrow gallery-next" aria-label="התמונה הבאה" onClick={() => step(1)}>›</button>}
      {photos[index].aiGeneratedDemoAsset && <span className="demo-ai-badge">נוצר ב־AI · להמחשה</span>}
      <span className="gallery-count">{index + 1} / {photos.length}</span>
    </dialog>
  </div>;
}
