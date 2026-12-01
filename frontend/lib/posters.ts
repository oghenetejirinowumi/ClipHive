import { API_URL } from "./api";

/**
 * A small JPEG of a stored video's first moments, for tiles and pickers. A tile that uses a
 * <video> to show one frame downloads megabytes per tile; a poster is about 20 KB.
 *
 * Takes a public "storage/..." path or a full URL into the API's /storage. Returns null for
 * anything else (an outside URL): show the video there instead.
 */
export function posterUrl(video: string | null | undefined): string | null {
  if (!video) return null;
  const base = `${API_URL}/storage/`;
  const path = video.startsWith("storage/") ? video : video.startsWith(base) ? `storage/${video.slice(base.length)}` : null;
  if (!path) return null;
  return `${API_URL}/api/posters/${path.split("#")[0].split("?")[0]}`;
}
