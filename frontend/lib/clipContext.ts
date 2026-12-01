import type { ClipContext } from "./agents";

/** Kinds of moment (context engine event_type) as people say them. */
const MOMENT_LABEL: Record<string, string> = {
  clutch: "Clutch plays",
  ace: "Clutch plays",
  win: "Wins",
  fail: "Fails",
  funny_fail: "Fails",
  rage_quit: "Rage",
  reaction: "Reactions",
  rant: "Rants",
  discussion: "Talk",
  chill_story: "Stories",
  tip: "Tips",
  tutorial_tip: "Tips",
};

const MOOD_LABEL: Record<string, string> = {
  funny: "Funny",
  hype: "Hype",
  suspense: "Suspense",
  chill: "Chill",
  educational: "Educational",
  chaotic: "Chaotic",
};

/** Hook formats; ids and labels from backend services/ai/hooks.py (HOOK_TYPES). */
export const HOOK_LABEL: Record<string, string> = {
  story: "Story setup",
  wait_for_it: "Wait for it",
  reaction: "Reaction",
  pov: "POV",
  quote: "Quote",
  disbelief: "Disbelief",
  fail: "Fail",
  hot_take: "Hot take",
  question: "Question",
  relatable: "Relatable",
  stakes: "Stakes",
  callout: "Callout",
};

const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const momentLabel = (ctx: ClipContext | null | undefined) =>
  ctx?.event_type ? (MOMENT_LABEL[ctx.event_type] ?? titleCase(ctx.event_type)) : null;
export const moodLabel = (ctx: ClipContext | null | undefined) => (ctx?.mood ? (MOOD_LABEL[ctx.mood] ?? titleCase(ctx.mood)) : null);
export const hookLabel = (ctx: ClipContext | null | undefined) => (ctx?.hook_type ? (HOOK_LABEL[ctx.hook_type] ?? titleCase(ctx.hook_type)) : null);

export function lengthLabel(seconds: number): string {
  if (seconds < 30) return "Under 30s";
  if (seconds <= 60) return "30s–1min";
  return "Over 1min";
}

/** A clip's finishing switches, defaults filled in (everything on). */
export function finishOf(ctx: ClipContext | null | undefined) {
  const f = ctx?.finish ?? {};
  return { censor: f.censor ?? true, hook: f.hook ?? true, sfx: f.sfx ?? true };
}

type Filterable = { duration_s: number; context_json: ClipContext | null };

export type Facet = { key: string; label: string; values: { value: string; count: number }[] };

const FACETS: { key: string; label: string; of: (c: Filterable) => string | null }[] = [
  { key: "moment", label: "Moment", of: (c) => momentLabel(c.context_json) },
  { key: "mood", label: "Mood", of: (c) => moodLabel(c.context_json) },
  { key: "length", label: "Length", of: (c) => lengthLabel(c.duration_s) },
  { key: "hook", label: "Hook", of: (c) => hookLabel(c.context_json) },
];

/** The filters worth offering for these clips: facets with at least two different values. */
export function facetsFor(clips: Filterable[]): Facet[] {
  return FACETS.map(({ key, label, of }) => {
    const counts = new Map<string, number>();
    for (const c of clips) {
      const v = of(c);
      if (v) counts.set(v, (counts.get(v) ?? 0) + 1);
    }
    return { key, label, values: [...counts].map(([value, count]) => ({ value, count })).sort((a, b) => b.count - a.count) };
  }).filter((f) => f.values.length > 1);
}

/** Clips matching every chosen facet (any of the values chosen within one facet). */
export function applyFacets<T extends Filterable>(clips: T[], chosen: Record<string, string[]>): T[] {
  const active = FACETS.filter((f) => chosen[f.key]?.length);
  if (!active.length) return clips;
  return clips.filter((c) => active.every((f) => chosen[f.key].includes(f.of(c) ?? "")));
}
