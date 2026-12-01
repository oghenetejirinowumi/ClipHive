"use client";

import { useState } from "react";
import { posterUrl } from "@/lib/posters";

/**
 * A still of a video for pickers and lists: its poster image (about 20 KB) instead of a
 * <video preload="metadata">, which pulls megabytes just to paint one frame. Falls back to the
 * video when there's no poster (an outside URL, or one that couldn't be made).
 */
export function VideoThumb({ src, className }: { src: string; className?: string }) {
  const [failed, setFailed] = useState(false);
  const poster = failed ? null : posterUrl(src);
  if (poster) {
    // eslint-disable-next-line @next/next/no-img-element -- media comes from the API host
    return <img src={poster} alt="" loading="lazy" decoding="async" draggable={false} onError={() => setFailed(true)} className={className} />;
  }
  const at = src.includes("#") ? src : `${src}#t=0.5`; // #t= makes phones paint a frame, not a black box
  return <video src={at} muted playsInline preload="metadata" className={className} />;
}
