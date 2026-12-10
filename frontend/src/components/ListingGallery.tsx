import { useEffect, useRef, useState } from "react";

export interface ListingPhoto {
  url: string;
  alt: string;
}

interface Props {
  photos: ListingPhoto[];
  title: string;
  compact?: boolean;
}

export function ListingGallery({ photos, title, compact = false }: Props) {
  const [index, setIndex] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const photoKey = photos.map((photo) => photo.url).join("|");
  useEffect(() => setIndex(0), [photoKey]);
  if (!photos.length) return <div className="listing-gallery-empty" role="img" aria-label="אין עדיין תמונות לחניה">תמונות החניה יתווספו בקרוב</div>;
  const step = (delta: number) => setIndex((current) => (current + delta + photos.length) % photos.length);
  return <div className={`listing-gallery ${compact ? "compact" : ""}`}>
    <div className="listing-gallery-main">
      <img src={photos[index].url} alt={photos[index].alt || title} />
      {photos.length > 1 && <>
        <button className="gallery-arrow gallery-prev" type="button" aria-label="התמונה הקודמת" onClick={() => step(-1)}>‹</button>
        <button className="gallery-arrow gallery-next" type="button" aria-label="התמונה הבאה" onClick={() => step(1)}>›</button>
        <span className="gallery-count" aria-live="polite">{index + 1} / {photos.length}</span>
      </>}
      {!compact && <button className="gallery-expand" type="button" onClick={() => dialog.current?.showModal()}>הצגת כל התמונות</button>}
    </div>
    {!compact && photos.length > 1 && <div className="listing-gallery-thumbs" aria-label="תמונות נוספות">
      {photos.map((photo, idx) => <button type="button" key={`${photo.url}-${idx}`} aria-label={`תמונה ${idx + 1}`} aria-pressed={index === idx} onClick={() => setIndex(idx)}><img src={photo.url} alt="" /></button>)}
    </div>}
    <dialog ref={dialog} className="gallery-dialog" aria-label={`גלריית ${title}`} onClick={(event) => { if (event.target === dialog.current) dialog.current?.close(); }}>
      <button className="gallery-close" type="button" aria-label="סגירת גלריה" onClick={() => dialog.current?.close()}>×</button>
      {photos.length > 1 && <button type="button" className="gallery-arrow gallery-prev" aria-label="התמונה הקודמת" onClick={() => step(-1)}>‹</button>}
      <img src={photos[index].url} alt={photos[index].alt || title} />
      {photos.length > 1 && <button type="button" className="gallery-arrow gallery-next" aria-label="התמונה הבאה" onClick={() => step(1)}>›</button>}
      <span className="gallery-count">{index + 1} / {photos.length}</span>
    </dialog>
  </div>;
}
