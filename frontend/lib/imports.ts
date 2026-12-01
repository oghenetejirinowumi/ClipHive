/** Shared types + helpers for import projects (backend app/schemas/import_job.py). */

export type Layout = "fill" | "blur";

/**
 * Clip length choices, as clip_seconds (backend services/clip/lengths.py). Auto (0) makes each
 * clip as long as its moment needs, 15-60s, so it never stops before the payoff.
 */
export const CLIP_LENGTHS = [
  { value: "0", label: "Auto", short: "Auto" },
  { value: "30", label: "Up to 30s", short: "30s" },
  { value: "60", label: "30s–1min", short: "1min" },
  { value: "180", label: "2–3min", short: "3min" },
] as const;
export type ClipLength = (typeof CLIP_LENGTHS)[number]["value"];

/** The choice matching a project's clip_seconds (older projects used 15/30/60 as "about"). */
export function clipLengthChoice(seconds: number | null | undefined): ClipLength {
  if (!seconds) return "0";
  return seconds <= 30 ? "30" : seconds <= 90 ? "60" : "180";
}

export function clipLengthLabel(seconds: number | null | undefined): string {
  if (!seconds) return "auto length";
  if (seconds <= 30) return `up to ${seconds}s`;
  if (seconds === 60) return "30s–1min";
  if (seconds === 180) return "2–3min";
  return `up to ${seconds}s`;
}

export type ImportJob = {
  id: number;
  source: "twitch" | "kick" | "youtube" | "upload";
  url: string | null;
  original_filename: string | null;
  title: string | null;
  duration_s: number | null;
  thumbnail_path: string | null;
  clip_count: number;
  clip_seconds: number;
  clip_ids: number[];
  layout: Layout;
  status: "queued" | "downloading" | "analyzing" | "cutting" | "done" | "failed";
  progress: number;
  detail: string | null; // current step, e.g. "Fetching 5 clips in HD · 42%"
  error: string | null;
  created_at: string;
};

export type StudioClip = {
  id: number;
  title: string | null;
  start_s: number;
  end_s: number;
  status: string;
  file_path: string | null;
  clean_path: string | null;
  captioned: boolean;
  caption_style_id: number | null;
  layout: Layout;
  speed?: number;
  volume?: number;
  color_filter?: string;
  caption_position_y?: number | null;
  highlight_score: number | null;
  starred: boolean;
  transcript_json?: Array<{ word: string; start: number; end: number; confidence?: number }> | null;
  error: string | null; // e.g. why burning captions failed (the clean clip is still ready)
};

export const SPEED_OPTIONS = [0.5, 0.75, 1, 1.25, 1.5, 2] as const;

export const FILTER_OPTIONS = [
  { value: "none", label: "Natural" },
  { value: "vibrant", label: "Vibrant" },
  { value: "warm", label: "Warm" },
  { value: "cool", label: "Cool" },
  { value: "dramatic", label: "Dramatic B&W" },
] as const;

export type Moment = { start_s: number; end_s: number; score: number; reason?: string | null };

export type PreviewState = { status: "none" | "fetching" | "ready" | "failed"; progress: number; error: string | null };

export type StudioProject = {
  job: ImportJob;
  /** Video to scrub: the upload, or a link's low-res preview once fetched (null until then). */
  source_path: string | null;
  preview: PreviewState;
  energy: number[];
  moments: Moment[];
  clips: StudioClip[];
};

export const SOURCE_LABEL: Record<ImportJob["source"], string> = { twitch: "Twitch", kick: "Kick", youtube: "YouTube", upload: "Upload" };

export const STEP_LABEL: Record<ImportJob["status"], string> = {
  queued: "Waiting for a worker",
  downloading: "Downloading",
  analyzing: "Agent is reviewing the moments",
  cutting: "Cutting and packaging clips",
  done: "Done",
  failed: "Failed",
};

export const LAYOUT_LABEL: Record<Layout, string> = { fill: "Fill", blur: "Blur" };

export const ACTIVE_STATUSES = new Set<ImportJob["status"]>(["queued", "downloading", "analyzing", "cutting"]);

export const projectTitle = (job: ImportJob) => job.title || job.original_filename || job.url || "Untitled project";

/** 83 → "1:23", 3723 → "1:02:03". */
export function formatTime(s: number | null | undefined, withTenths = false): string {
  if (s == null || Number.isNaN(s)) return "--:--";
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const secStr = withTenths ? sec.toFixed(1).padStart(4, "0") : String(Math.floor(sec)).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${secStr}` : `${m}:${secStr}`;
}
