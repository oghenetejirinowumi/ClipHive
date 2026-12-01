"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ClipDialog, ClipDialogActions, ClipShelves, ClipTile, ClipToolbar, matchesQuery, shelvesBy } from "@/components/clips";
import { Bee, BeeLoader, BeeSwarm, HoneycombLattice } from "@/components/hive";
import { Badge, Button, buttonClass, Checkbox, Em, Icon, Notice, Panel, Segmented, Select, SkyHeader } from "@/components/ui";
import { api, ApiError, friendly } from "@/lib/api";
import { formatSlot, PLATFORM_LABEL, tzOffsetMinutes, type ClipContext, type InboxClip, type PostPlatform, type ScheduledPost } from "@/lib/agents";
import { applyFacets, facetsFor, finishOf, hookLabel, momentLabel, moodLabel, type Facet } from "@/lib/clipContext";
import { cn } from "@/lib/cn";
import { formatTime, type Layout } from "@/lib/imports";
import { usePersistentState } from "@/lib/usePersistentState";
import { useVisibleInterval } from "@/lib/useVisibleInterval";

const QUICK_REASONS = ["Not funny", "Needs context", "Too long", "Boring", "Wrong moment"];
const PLATFORMS: PostPlatform[] = ["tiktok", "youtube", "instagram"];
const POLL_MS = 10_000;
const FINISHING_POLL_MS = 4_000; // while clips are being captioned, so each shows up as it's done

type StyleOption = { id: number; name: string; category?: string | null };

/** Arrived plain: no hooks or burned captions yet (made before clips were finished automatically). */
const isPlain = (c: InboxClip) => !c.context_json?.text_hook && c.status !== "captioning";
const CHIP = "inline-flex min-h-11 items-center gap-1.5 rounded-full border px-4 text-base font-medium transition-colors duration-(--motion-fast)";

type GroupBy = "source" | "topic" | "all";
const GROUP_OPTIONS = [
  { value: "source" as const, label: "Video" },
  { value: "topic" as const, label: "Topic" },
  { value: "all" as const, label: "All" },
];

type Done = { kind: "approved" | "rejected"; clip: InboxClip; posts?: ScheduledPost[] };

/**
 * Every clip's video in one grid; tap one to open it in a popup (a bottom sheet on phones)
 * with its details, the Blur / Fill switch and the approve / reject actions.
 * The open clip is tracked by id, so clips arriving from the poll never change what's open.
 */
export default function InboxPage() {
  const [clips, setClips] = useState<InboxClip[] | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [platforms, setPlatforms] = usePersistentState<PostPlatform[]>("ch_inbox_platforms", ["tiktok", "youtube"]);
  const [last, setLast] = useState<Done | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [groupBy, setGroupBy] = usePersistentState<GroupBy>("ch_inbox_group", "source");
  const [chosen, setChosen] = useState<Record<string, string[]>>({});
  const [styles, setStyles] = useState<StyleOption[] | null>(null);
  const [finishMsg, setFinishMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setClips(await api<InboxClip[]>("/api/inbox"));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load the inbox.");
      setClips((prev) => prev ?? []);
    }
  }, []);

  // New clips arrive while the agents work; faster while some are being captioned.
  useEffect(() => {
    load();
  }, [load]);
  const finishing = (clips ?? []).some((c) => c.status === "captioning");
  useVisibleInterval(load, finishing ? FINISHING_POLL_MS : POLL_MS);

  // Caption styles, for the popup's style picker (once, when a clip is first opened).
  useEffect(() => {
    if (openId == null || styles) return;
    api<StyleOption[]>("/api/styles")
      .then(setStyles)
      .catch(() => setStyles([]));
  }, [openId, styles]);

  // Search and filters, then split into shelves; the popup's prev / next follow the order shown.
  const facets = useMemo(() => facetsFor(clips ?? []), [clips]);
  const shelves = useMemo(() => {
    const found = applyFacets((clips ?? []).filter((c) => matchesQuery(c, query)), chosen);
    if (groupBy === "all") return found.length ? [{ key: "all", label: "All clips", items: found }] : [];
    if (groupBy === "topic") return shelvesBy(found, (c) => c.context_json?.game_or_topic, "Other topics");
    return shelvesBy(found, (c) => c.source_title, "Other clips");
  }, [clips, query, groupBy, chosen]);
  const plain = (clips ?? []).filter(isPlain).length;

  async function finishPlain() {
    setFinishMsg(null);
    try {
      const { queued } = await api<{ queued: number }>("/api/inbox/finish", { method: "POST" });
      setFinishMsg(
        queued
          ? `Adding context, hooks and captions to ${queued} clip${queued === 1 ? "" : "s"}, one at a time. Each one updates here when it's done.`
          : "Every clip is already finished.",
      );
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't start that.");
    }
  }
  const ordered = useMemo(() => shelves.flatMap((s) => s.items), [shelves]);

  const openIndex = ordered.findIndex((c) => c.id === openId);
  const open = openIndex >= 0 ? ordered[openIndex] : (clips?.find((c) => c.id === openId) ?? null);

  /** Take a reviewed clip out; the popup moves on to the next clip, or closes after the last. */
  function done(result: Done) {
    const i = ordered.findIndex((c) => c.id === result.clip.id);
    const rest = ordered.filter((c) => c.id !== result.clip.id);
    setClips((prev) => prev?.filter((c) => c.id !== result.clip.id) ?? prev);
    setOpenId(rest[Math.min(Math.max(i, 0), rest.length - 1)]?.id ?? null);
    setLast(result);
  }

  async function undo() {
    if (!last) return;
    const id = last.clip.id;
    setLast(null);
    await api(`/api/inbox/${id}/restore`, { method: "POST" }).catch(() => undefined);
    await load();
  }

  const replace = (clip: InboxClip) => setClips((prev) => prev?.map((c) => (c.id === clip.id ? clip : c)) ?? prev);
  const count = clips?.length;

  const feedback = last && (
    <div
      role="status"
      className={cn(
        "flex items-center justify-between gap-3 rounded-md px-4 py-2 text-base font-medium",
        last.kind === "approved" ? "bg-success-subtle text-success" : "bg-brand-subtle text-brand-strong",
      )}
    >
      <span className="min-w-0">
        {last.kind === "approved"
          ? `Approved. ${(last.posts ?? []).map((p) => `${PLATFORM_LABEL[p.platform]} ${formatSlot(p.scheduled_for)}`).join(" · ")}`
          : "Rejected. The bees will learn from it."}
      </span>
      <button type="button" onClick={undo} className="inline-flex min-h-11 shrink-0 items-center font-semibold underline underline-offset-4">
        Undo
      </button>
    </div>
  );

  return (
    <div className="space-y-8 lg:space-y-10">
      <SkyHeader
        eyebrow="Approval inbox"
        title={
          <>
            <Em>{count ?? "…"}</Em> clip{count === 1 ? "" : "s"} to review
          </>
        }
        description="Tap a clip to watch it, then approve or reject."
        decoration={
          <>
            <HoneycombLattice tone="inverse" fade="right" />
            <BeeSwarm count={5} tone="inverse" interactive pollen className="-z-10" />
          </>
        }
      />

      {error && (
        <Notice tone="danger" onDismiss={() => setError(null)}>
          {error}
        </Notice>
      )}
      {!open && feedback}

      {clips === null ? (
        <BeeLoader label="Loading clips…" />
      ) : clips.length === 0 ? (
        <Panel tone="sunken" padding="lg" className="flex flex-col items-center py-14 text-center">
          <Bee variant="honey" size={64} className="bee-hover" />
          <p className="mt-6 font-display text-3xl font-semibold tracking-tight text-ink">Inbox zero</p>
          <p className="mt-2 text-lg text-ink-muted">New clips show up here when the bees finish.</p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link href="/create" className={buttonClass()}>
              <Icon name="plus" className="size-5" /> Start a project
            </Link>
            <Link href="/hub" className={buttonClass({ variant: "secondary" })}>
              See the schedule
            </Link>
          </div>
        </Panel>
      ) : (
        <div className="space-y-6">
          {plain > 0 && !finishMsg && (
            <Panel tone="sunken" padding="md" className="flex flex-wrap items-center justify-between gap-4">
              <p className="min-w-0 text-base text-ink">
                <span className="font-semibold">{plain} clip{plain === 1 ? "" : "s"} arrived plain:</span> no context, hooks or captions yet.
              </p>
              <Button size="sm" onClick={finishPlain}>
                <Icon name="sparkles" className="size-5" /> Finish {plain === 1 ? "it" : "them"}
              </Button>
            </Panel>
          )}
          {finishMsg && (
            <Notice tone="brand" onDismiss={() => setFinishMsg(null)}>
              {finishMsg}
            </Notice>
          )}
          <ClipToolbar query={query} onQuery={setQuery} groupBy={groupBy} onGroupBy={setGroupBy} groupOptions={GROUP_OPTIONS} />
          <FacetFilters facets={facets} chosen={chosen} onChange={setChosen} />
          <ClipShelves
            shelves={shelves}
            query={query}
            onClearQuery={() => setQuery("")}
            renderTile={(clip) => (
              <ClipTile
                title={clip.title}
                filePath={clip.file_path}
                durationS={clip.duration_s}
                label={clip.status === "captioning" ? "Finishing…" : clip.layout}
                subtitle={tileLine(clip.context_json)}
                onOpen={() => setOpenId(clip.id)}
              />
            )}
          />
          {Object.values(chosen).some((v) => v.length) && !shelves.length && (
            <p className="text-base text-ink-muted">No clips match these filters.</p>
          )}
        </div>
      )}

      {open && clips && (
        <InboxClipDialog
          clip={open}
          position={Math.max(openIndex, 0) + 1}
          total={ordered.length || clips.length}
          platforms={platforms}
          onTogglePlatform={(p) => setPlatforms((prev) => (prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p]))}
          onPrev={openIndex > 0 ? () => setOpenId(ordered[openIndex - 1].id) : undefined}
          onNext={openIndex >= 0 && openIndex < ordered.length - 1 ? () => setOpenId(ordered[openIndex + 1].id) : undefined}
          onClose={() => setOpenId(null)}
          onDone={done}
          onReplace={replace}
          feedback={feedback}
          styles={styles}
        />
      )}
    </div>
  );
}

/** A tile's line under the title: its on-screen hook, else what kind of moment it is. */
function tileLine(ctx: ClipContext | null) {
  if (ctx?.text_hook) return `“${ctx.text_hook}”`;
  return [momentLabel(ctx), moodLabel(ctx)].filter(Boolean).join(" · ") || undefined;
}

/** Filter chips: kind of moment, mood, length and hook format. Any chip within a row, every row. */
function FacetFilters({ facets, chosen, onChange }: { facets: Facet[]; chosen: Record<string, string[]>; onChange: (next: Record<string, string[]>) => void }) {
  if (!facets.length) return null;
  const toggle = (key: string, value: string) => {
    const now = chosen[key] ?? [];
    onChange({ ...chosen, [key]: now.includes(value) ? now.filter((v) => v !== value) : [...now, value] });
  };
  const any = Object.values(chosen).some((v) => v.length);
  return (
    <div className="space-y-3" role="group" aria-label="Filter clips">
      {facets.map((f) => (
        <div key={f.key} className="flex flex-wrap items-center gap-2">
          <span className="w-24 shrink-0 text-meta font-semibold tracking-wide text-ink-muted uppercase">{f.label}</span>
          {f.values.map(({ value, count }) => {
            const on = chosen[f.key]?.includes(value) ?? false;
            return (
              <button
                key={value}
                type="button"
                aria-pressed={on}
                onClick={() => toggle(f.key, value)}
                className={cn(CHIP, on ? "border-brand bg-brand-subtle text-brand-strong" : "border-line-strong text-ink-muted hover:text-ink")}
              >
                {value}
                <span className="text-meta tabular-nums opacity-70">{count}</span>
              </button>
            );
          })}
        </div>
      ))}
      {any && (
        <button type="button" onClick={() => onChange({})} className="inline-flex min-h-11 items-center text-base font-medium text-brand-strong underline underline-offset-4">
          Clear filters
        </button>
      )}
    </div>
  );
}

/** One clip's popup: details, the Blur / Fill switch and the approve / reject actions. */
function InboxClipDialog({
  clip,
  position,
  total,
  platforms,
  onTogglePlatform,
  onPrev,
  onNext,
  onClose,
  onDone,
  onReplace,
  feedback,
  styles,
}: {
  clip: InboxClip;
  position: number;
  total: number;
  platforms: PostPlatform[];
  onTogglePlatform: (p: PostPlatform) => void;
  onPrev?: () => void;
  onNext?: () => void;
  onClose: () => void;
  onDone: (result: Done) => void;
  onReplace: (clip: InboxClip) => void;
  feedback: React.ReactNode;
  styles: StyleOption[] | null;
}) {
  const router = useRouter();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [recutting, setRecutting] = useState<Layout | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const showing = useRef(clip.id); // the clip on screen, so a finished re-burn for another clip doesn't touch this popup's state

  // Moving to another clip resets the per-clip state.
  useEffect(() => {
    showing.current = clip.id;
    setRejecting(false);
    setReason("");
    setError(null);
    setCopied(false);
  }, [clip.id]);

  const ctx = clip.context_json ?? {};
  const finish = finishOf(ctx);
  const updating = clip.status === "captioning";

  /** Re-finish the clip from its clean cut with new choices (style, hook, sound, masking). Runs in
   * the background; the popup waits for it so the new video plays when it's ready. */
  async function refinish(change: { style_id?: number; censor?: boolean; hook?: boolean; sfx?: boolean }) {
    const styleId = change.style_id ?? clip.caption_style_id ?? styles?.[0]?.id;
    if (!styleId || updating) return;
    setError(null);
    // Only the switches that changed; the rest keep the clip's current choice.
    const switches = Object.fromEntries(Object.entries({ censor: change.censor, hook: change.hook, sfx: change.sfx }).filter(([, v]) => v !== undefined));
    const id = clip.id;
    onReplace({ ...clip, status: "captioning", caption_style_id: styleId, context_json: { ...ctx, finish: { ...ctx.finish, ...switches } } });
    try {
      await api(`/api/clips/${id}/caption?async_burn=true`, { method: "POST", body: { style_id: styleId, caption_mode: "burned", ...switches } });
      for (let i = 0; i < 150; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        const c = await api<Pick<InboxClip, "status" | "file_path" | "context_json" | "caption_style_id" | "title" | "hashtags"> & { error: string | null }>(`/api/clips/${id}`);
        if (c.status === "captioning") continue;
        onReplace({ ...clip, status: c.status, file_path: c.file_path, context_json: c.context_json, caption_style_id: c.caption_style_id, title: c.title, hashtags: c.hashtags });
        if (c.error && showing.current === id) setError(friendly(c.error));
        return;
      }
    } catch (err) {
      onReplace({ ...clip, status: "ready" });
      if (showing.current === id) setError(err instanceof ApiError ? err.message : "Couldn't update the captions.");
    }
  }

  async function copyCaption() {
    const text = [ctx.caption_hook || clip.title || "", clip.hashtags.join(" ")].filter(Boolean).join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Couldn't copy. Select the caption and copy it instead.");
    }
  }

  async function approve() {
    if (!platforms.length || busy) return;
    setBusy(true);
    setError(null);
    try {
      const posts = await api<ScheduledPost[]>(`/api/inbox/${clip.id}/approve`, {
        method: "POST",
        body: { platforms, tz_offset_minutes: tzOffsetMinutes() },
      });
      onDone({ kind: "approved", clip, posts });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't approve that clip.");
    } finally {
      setBusy(false);
    }
  }

  async function reject(why: string) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/api/inbox/${clip.id}/reject`, { method: "POST", body: { reason: why.trim() || null } });
      onDone({ kind: "rejected", clip });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't reject that clip.");
    } finally {
      setBusy(false);
    }
  }

  /** Re-cut the clip in the other layout (takes a few seconds; the old cut plays until then). */
  async function switchLayout(layout: Layout) {
    if (layout === clip.layout || recutting) return;
    setRecutting(layout);
    setError(null);
    try {
      const updated = await api<{ file_path: string | null; layout: Layout }>(`/api/studio/clips/${clip.id}/layout`, { method: "POST", body: { layout } });
      onReplace({ ...clip, file_path: updated.file_path, layout: updated.layout });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't change the layout.");
    } finally {
      setRecutting(null);
    }
  }

  // Keyboard inside the popup: A approve · R reject · E edit. (ClipDialog handles J/K.)
  const keys = useRef({ approve });
  keys.current = { approve };
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement;
      if (target.closest("input, textarea, select, video, [contenteditable]") || e.metaKey || e.ctrlKey || e.altKey) return;
      const key = e.key.toLowerCase();
      if (key === "a") keys.current.approve();
      else if (key === "r") setRejecting(true);
      else if (key === "e") router.push(`/editor?clip=${clip.id}`);
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, clip.id]);

  return (
    <ClipDialog
      title={clip.title}
      filePath={clip.file_path}
      position={position}
      total={total}
      onPrev={onPrev}
      onNext={onNext}
      onClose={onClose}
      videoOverlay={
        (recutting || updating) && (
          <div className="absolute inset-0 grid place-items-center bg-brand-deep/70 text-center text-base font-medium text-on-brand">
            <span className="flex flex-col items-center gap-3">
              <Bee tone="inverse" size={40} className="bee-hover" />
              {recutting ? `Re-cutting as ${recutting}…` : "Adding captions, hook and sound…"}
            </span>
          </div>
        )
      }
    >
            <div>
              <h2 className="line-clamp-3 font-display text-2xl leading-snug font-semibold tracking-tight text-ink [overflow-wrap:anywhere]">{clip.title || "Untitled clip"}</h2>
              <p className="mt-1 truncate text-base text-ink-muted tabular-nums">
                {Math.round(clip.duration_s)}s at {formatTime(clip.start_s)}
                {clip.source_title && ` · ${clip.source_title}`}
              </p>
            </div>

            {clip.layout && (
              <div className="space-y-2">
                <Segmented
                  label="Layout"
                  value={recutting ?? clip.layout}
                  onChange={switchLayout}
                  options={[
                    { value: "blur", label: "Blur" },
                    { value: "fill", label: "Fill" },
                  ]}
                />
                <p className="text-meta text-ink-muted">{(recutting ?? clip.layout) === "blur" ? "Whole frame, blurred backdrop." : "Cropped to fill the screen."}</p>
              </div>
            )}

            {clip.reason && (
              <p className="flex gap-2 rounded-md bg-brand-subtle px-4 py-3 text-base text-brand-strong">
                <Icon name="bee" className="mt-0.5 size-5 shrink-0" />
                <span>
                  <span className="font-semibold">Why: </span>
                  {clip.reason}
                </span>
              </p>
            )}

            {(momentLabel(ctx) || moodLabel(ctx) || ctx.game_or_topic) && (
              <div className="flex flex-wrap gap-2">
                {momentLabel(ctx) && <Badge size="sm">{momentLabel(ctx)}</Badge>}
                {moodLabel(ctx) && <Badge size="sm">{moodLabel(ctx)}</Badge>}
                {ctx.game_or_topic && <Badge size="sm">{ctx.game_or_topic}</Badge>}
              </div>
            )}

            {(ctx.text_hook || ctx.caption_hook) && (
              <div className="space-y-4 rounded-lg border border-line bg-surface-sunken p-4">
                {ctx.text_hook && (
                  <div className="space-y-1">
                    <p className="text-meta font-semibold tracking-wide text-ink-muted uppercase">
                      Hook on screen{hookLabel(ctx) && ` · ${hookLabel(ctx)}`}
                    </p>
                    <p className="text-lg font-semibold text-ink [overflow-wrap:anywhere]">“{ctx.text_hook}”</p>
                  </div>
                )}
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-meta font-semibold tracking-wide text-ink-muted uppercase">Post caption</p>
                    <Button size="xs" variant="ghost" onClick={copyCaption}>
                      <Icon name={copied ? "check" : "copy"} className="size-5" /> {copied ? "Copied" : "Copy"}
                    </Button>
                  </div>
                  <p className="text-base text-ink [overflow-wrap:anywhere]">{ctx.caption_hook || clip.title}</p>
                  {clip.hashtags.length > 0 && <p className="text-base text-brand-strong [overflow-wrap:anywhere]">{clip.hashtags.join(" ")}</p>}
                </div>
              </div>
            )}

            <fieldset className="space-y-2">
              <legend className="text-base font-medium text-ink">Captions</legend>
              {styles && styles.length > 0 && (
                <Select
                  compact
                  aria-label="Caption style"
                  value={clip.caption_style_id ?? ""}
                  disabled={updating}
                  onChange={(e) => refinish({ style_id: Number(e.target.value) })}
                >
                  {clip.caption_style_id == null && <option value="">Pick a style</option>}
                  {styles.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </Select>
              )}
              <div className="flex flex-col">
                <Checkbox compact label="Hook on screen for the first seconds" checked={finish.hook} disabled={updating} onChange={(e) => refinish({ hook: e.target.checked })} />
                <Checkbox compact label="Sound effects" checked={finish.sfx} disabled={updating} onChange={(e) => refinish({ sfx: e.target.checked })} />
                {clip.swearing && (
                  <Checkbox compact label="Hide swear words (f**k)" checked={finish.censor} disabled={updating} onChange={(e) => refinish({ censor: e.target.checked })} />
                )}
              </div>
            </fieldset>

            <fieldset className="space-y-2">
              <legend className="text-base font-medium text-ink">Post to</legend>
              <div className="flex flex-wrap gap-2">
                {PLATFORMS.map((p) => {
                  const on = platforms.includes(p);
                  return (
                    <button
                      key={p}
                      type="button"
                      aria-pressed={on}
                      onClick={() => onTogglePlatform(p)}
                      className={cn(
                        "inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-base font-medium transition-colors duration-(--motion-fast)",
                        on ? "border-brand bg-brand-subtle text-brand-strong" : "border-line-strong text-ink-muted hover:text-ink",
                      )}
                    >
                      {on && <Icon name="check" className="size-5" />}
                      {PLATFORM_LABEL[p]}
                    </button>
                  );
                })}
              </div>
            </fieldset>

            {error && <p className="rounded-md bg-danger-subtle px-4 py-2 text-base font-medium text-danger">{error}</p>}
            {feedback}

            {rejecting ? (
              <form
                className="mt-auto space-y-3 border-t border-line pt-4 pb-4 sm:pb-0"
                onSubmit={(e) => {
                  e.preventDefault();
                  reject(reason);
                }}
              >
                <label htmlFor="reject-reason" className="block text-base font-medium text-ink">
                  Why not? (optional)
                </label>
                <div className="flex flex-wrap gap-2">
                  {QUICK_REASONS.map((r) => (
                    <button
                      key={r}
                      type="button"
                      disabled={busy}
                      onClick={() => reject(r)}
                      className="inline-flex min-h-11 items-center rounded-full border border-line-strong px-4 text-base text-ink hover:border-brand disabled:opacity-50"
                    >
                      {r}
                    </button>
                  ))}
                </div>
                <input
                  id="reject-reason"
                  autoFocus
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") {
                      e.preventDefault(); // close the reason box, not the popup
                      setRejecting(false);
                    }
                  }}
                  placeholder="Or type a reason and press Enter"
                  className="block h-12 w-full rounded-md border border-line-strong bg-surface px-4 text-lg text-ink focus:border-brand focus:shadow-ring focus-visible:outline-none"
                />
                <div className="flex gap-2">
                  <Button type="submit" size="sm" variant="secondary" loading={busy}>
                    Reject
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setRejecting(false)}>
                    Cancel
                  </Button>
                </div>
              </form>
            ) : (
              <ClipDialogActions>
                <div className="grid grid-cols-[minmax(0,1fr)_auto_auto] gap-2">
                  <Button size="sm" loading={busy} disabled={!platforms.length || !!recutting} onClick={approve}>
                    <Icon name="check" className="size-5" /> Approve
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => setRejecting(true)}>
                    <Icon name="x" className="size-5" /> Reject
                  </Button>
                  <Link href={`/editor?clip=${clip.id}`} className={buttonClass({ variant: "ghost", size: "sm" })}>
                    <Icon name="film" className="size-5" /> Edit
                  </Link>
                </div>
                {!platforms.length && <p className="mt-2 text-meta text-ink-muted">Pick a platform to approve.</p>}
                <p className="mt-3 hidden text-meta text-ink-faint lg:block">
                  <kbd className="font-mono font-semibold text-ink-muted">A</kbd> approve · <kbd className="font-mono font-semibold text-ink-muted">R</kbd> reject ·{" "}
                  <kbd className="font-mono font-semibold text-ink-muted">E</kbd> edit · <kbd className="font-mono font-semibold text-ink-muted">J</kbd>/
                  <kbd className="font-mono font-semibold text-ink-muted">K</kbd> move · <kbd className="font-mono font-semibold text-ink-muted">Esc</kbd> close
                </p>
              </ClipDialogActions>
            )}
    </ClipDialog>
  );
}
