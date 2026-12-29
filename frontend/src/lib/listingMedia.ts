import type { ListingImage, ListingMetadata } from "../types";

/** A listing image prepared for display. */
export interface ListingPhoto {
  url: string;
  /** Alt text; for approved demo images it also says the image is AI-generated. */
  alt: string;
  /** True for an approved AI-generated demo image. */
  aiGeneratedDemoAsset?: boolean;
  /** True when the image must be fetched with the auth token. */
  requiresAuth?: boolean;
}

/** Returns the listing's approved demo-media record, if it has one. */
export function approvedDemoMedia(metadata: ListingMetadata | null | undefined) {
  return metadata?.approved_demo_media;
}

/** Builds the display data for an image, marking approved AI-generated demo images. */
export function listingPhoto(
  image: ListingImage,
  metadata: ListingMetadata | null | undefined,
  requiresAuth = false,
): ListingPhoto {
  const approved = approvedDemoMedia(metadata);
  const isApprovedAsset = approved?.image_id === image.id && approved.ai_generated;
  return {
    url: image.url,
    alt: isApprovedAsset
      ? `${approved.alt_he} · תמונת הדגמה שנוצרה בבינה מלאכותית`
      : metadata?.title ?? "תמונת חניה",
    aiGeneratedDemoAsset: isApprovedAsset,
    requiresAuth,
  };
}

/** Returns the cover image, or the first image when none is marked as the cover. */
export function listingCover(images: ListingImage[]): ListingImage | undefined {
  return images.find((image) => image.is_cover) ?? images[0];
}
