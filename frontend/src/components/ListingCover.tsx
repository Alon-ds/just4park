import { ListingMediaImage } from "./ListingMediaImage";
import type { ListingImage, ListingMetadata } from "../types";
import { listingPhoto } from "../lib/listingMedia";

/** Props: the cover image (or a fallback URL) and how to describe it. */
interface Props {
  image?: ListingImage;
  metadata?: ListingMetadata | null;
  fallbackUrl?: string;
  title: string;
  requiresAuth?: boolean;
  className?: string;
}

/** Shows a listing's cover photo, with an "AI-generated" badge for approved demo images. Renders nothing when there is no photo. */
export function ListingCover({ image, metadata, fallbackUrl, title, requiresAuth = false, className }: Props) {
  const photo = image
    ? listingPhoto(image, metadata, requiresAuth)
    : fallbackUrl
      ? { url: fallbackUrl, alt: `${title} · תמונת המחשה` }
      : null;
  if (!photo) return null;
  return <figure className={`listing-cover-frame ${className ?? ""}`}>
    <ListingMediaImage className="listing-cover" src={photo.url} alt={photo.alt || title} requiresAuth={photo.requiresAuth} />
    {photo.aiGeneratedDemoAsset && <figcaption className="demo-ai-badge">נוצר ב־AI · להמחשה</figcaption>}
  </figure>;
}
