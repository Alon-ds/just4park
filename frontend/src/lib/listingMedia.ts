import type { ListingImage, ListingMetadata } from "../types";

export interface ListingPhoto {
  url: string;
  alt: string;
  aiGeneratedDemoAsset?: boolean;
  requiresAuth?: boolean;
}

export function approvedDemoMedia(metadata: ListingMetadata | null | undefined) {
  return metadata?.approved_demo_media;
}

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

export function listingCover(images: ListingImage[]): ListingImage | undefined {
  return images.find((image) => image.is_cover) ?? images[0];
}
