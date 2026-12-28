import { useEffect, useRef, useState } from "react";
import { API, getToken } from "../api/client";

/** Props: the image URL, its alt text, and whether it needs the auth token. */
interface Props {
  src: string;
  alt: string;
  className?: string;
  requiresAuth?: boolean;
}

/**
 * Listing image. Public images load as normal; private ones are fetched with the auth token
 * (once they scroll near the screen) and shown from a temporary object URL.
 */
export function ListingMediaImage({ src, alt, className, requiresAuth = false }: Props) {
  const imageRef = useRef<HTMLImageElement>(null);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [loadError, setLoadError] = useState(false);
  const resolvedSrc = src.startsWith("/v1/") ? `${API.marketplace}${src}` : src;

  useEffect(() => {
    if (!requiresAuth) {
      setObjectUrl(null);
      setLoadError(false);
      return;
    }
    let active = true;
    let object: string | null = null;
    const abort = new AbortController();
    /** Fetches the image with the bearer token and keeps it as an object URL. */
    const load = async () => {
      const token = getToken();
      if (!token) {
        if (active) setLoadError(true);
        return;
      }
      try {
        const response = await fetch(resolvedSrc, {
          headers: { Authorization: `Bearer ${token}` },
          signal: abort.signal,
        });
        if (!response.ok) throw new Error(`Image request failed: ${response.status}`);
        object = URL.createObjectURL(await response.blob());
        if (active) setObjectUrl(object);
        else URL.revokeObjectURL(object);
      } catch {
        if (active && !abort.signal.aborted) setLoadError(true);
      }
    };
    const node = imageRef.current;
    if (!node || typeof IntersectionObserver === "undefined") {
      void load();
    } else {
      const observer = new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          observer.disconnect();
          void load();
        }
      }, { rootMargin: "200px" });
      observer.observe(node);
      return () => {
        active = false;
        abort.abort();
        observer.disconnect();
        if (object) URL.revokeObjectURL(object);
      };
    }
    return () => {
      active = false;
      abort.abort();
      if (object) URL.revokeObjectURL(object);
    };
  }, [requiresAuth, resolvedSrc]);

  return <img
    ref={imageRef}
    src={requiresAuth ? objectUrl ?? undefined : resolvedSrc}
    alt={alt}
    className={className}
    loading="lazy"
    decoding="async"
    data-load-error={loadError || undefined}
  />;
}
