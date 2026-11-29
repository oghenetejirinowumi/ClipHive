"use client";

import { useEffect, useRef, useState } from "react";
import { pausedAttr, useInView, useMotionBudget } from "@/components/effects/useMotion";
import { Badge, Icon } from "@/components/ui";
import { cn, cssVars } from "@/lib/cn";

type Source = "Twitch" | "Kick" | "YouTube" | "Upload";

const ARRIVALS: { from: Source; label: string; kind: string; length: string; moments: number }[] = [
  { from: "Twitch", label: "Twitch", kind: "Live now", length: "6h 12m", moments: 31 },
  { from: "Kick", label: "Kick", kind: "Past stream", length: "10h 42m", moments: 48 },
  { from: "YouTube", label: "YouTube", kind: "Past stream", length: "3h 05m", moments: 17 },
  { from: "Upload", label: "Your upload", kind: "Video file", length: "48m", moments: 9 },
];

type Clip = { title: string; length: string; from: Source; to: string; captions: string; layout: "crop" | "blur" };

// The pool the board cycles through. Every destination appears, Download included.
const CLIPS: Clip[] = [
  { title: "Chat lost it here", length: "0:41", from: "Twitch", to: "TikTok", captions: "Punch", layout: "crop" },
  { title: "The 1-in-100 clutch", length: "0:28", from: "Kick", to: "YouTube Shorts", captions: "Neon", layout: "blur" },
  { title: "He actually said it", length: "0:19", from: "Twitch", to: "Instagram Reels", captions: "Clean", layout: "crop" },
  { title: "Rage quit, then the comeback", length: "0:55", from: "YouTube", to: "X", captions: "", layout: "blur" },
  { title: "Best reaction tonight", length: "0:33", from: "Kick", to: "Download", captions: "Punch", layout: "crop" },
  { title: "Nobody saw that coming", length: "0:24", from: "Upload", to: "TikTok", captions: "Clean", layout: "blur" },
  { title: "The 2am hot take", length: "0:47", from: "Twitch", to: "YouTube Shorts", captions: "Neon", layout: "crop" },
  { title: "Three-hour boss, one clip", length: "0:59", from: "YouTube", to: "Instagram Reels", captions: "Punch", layout: "blur" },
  { title: "That donation sound", length: "0:16", from: "Kick", to: "X", captions: "Clean", layout: "crop" },
  { title: "World-record pace", length: "0:38", from: "Twitch", to: "Download", captions: "", layout: "crop" },
];

// Board rows, top to bottom. Every tick moves each clip up a row, so a clip enters at the bottom,
// walks through the pipeline and leaves from the top.
const STAGES = [
  { label: "Departed", tone: "success" },
  { label: "Boarding", tone: "brand" },
  { label: "Captioning", tone: "neutral" },
  { label: "Cutting", tone: "neutral" },
  { label: "Scheduled", tone: "neutral" },
] as const;

const TICK_MS = 3400;
const sourceName = (s: Source) => ARRIVALS.find((a) => a.from === s)?.label ?? s;

/** A source's moment count: its starting figure plus one for each of its clips that has joined the board. */
function momentsFound(source: Source, base: number, tick: number) {
  const perCycle = CLIPS.filter((c) => c.from === source).length;
  let found = base + Math.floor(tick / CLIPS.length) * perCycle;
  for (let j = 0; j < tick % CLIPS.length; j++) if (CLIPS[(j + STAGES.length) % CLIPS.length].from === source) found++;
  return found;
}

/** The viewer's own clock, set after mount so the server render never disagrees with it. */
function BoardClock() {
  const [now, setNow] = useState<string | null>(null);
  useEffect(() => {
    const read = () => setNow(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
    read();
    const id = window.setInterval(read, 15_000);
    return () => window.clearInterval(id);
  }, []);
  return <span className="tabular-nums">{now ?? "--:--"}</span>;
}

const TH = "px-4 py-3 font-mono text-meta font-normal tracking-[0.14em] text-ink-faint uppercase lg:px-6";
const TD = "px-4 py-3 align-top lg:px-6";
// A split-flap tile: whatever is keyed on new text drops in from the top (see .flap-in in globals.css).
const TILE = "flap-in flap-tile inline-block rounded-sm border border-line bg-surface-sunken px-2.5 py-1";

/**
 * "One hub", taken literally: an airport-style board for the hive. Streams arrive on the left;
 * clips depart on the right to every platform (or as a download). The rows shift every few
 * seconds and each changed tile flips in. Stops offscreen; holds still under reduced motion.
 */
export function FlightBoard() {
  const ref = useRef<HTMLDivElement>(null);
  const budget = useMotionBudget();
  const inView = useInView(ref, { rootMargin: "80px" });
  const [tick, setTick] = useState(0);
  const running = inView && budget !== "off";

  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => {
      if (!document.hidden) setTick((t) => t + 1);
    }, TICK_MS);
    return () => window.clearInterval(id);
  }, [running]);

  const departures = STAGES.map((stage, row) => ({ stage, clip: CLIPS[(tick + row) % CLIPS.length] }));
  const departedToday = 214 + tick;

  return (
    <div ref={ref} data-fx-paused={pausedAttr(inView, budget)} className="overflow-hidden rounded-xl border border-line bg-surface shadow-glow">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line px-5 py-5 lg:px-8">
        <p className="flex items-center gap-3 font-mono text-meta tracking-[0.14em] text-ink uppercase">
          <Icon name="hive" className="size-6 text-brand" />
          ClipHive hub
        </p>
        <p className="flex items-center gap-3 font-mono text-meta tracking-[0.14em] text-ink-muted uppercase">
          <span aria-hidden className="size-2.5 animate-pulse rounded-full bg-success motion-reduce:animate-none" />
          Live
          <BoardClock />
        </p>
      </div>

      <div className="grid divide-y divide-line lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:divide-x lg:divide-y-0">
        {/* Arrivals: every stream you follow comes into the hive. */}
        <section aria-labelledby="board-arrivals">
          <BoardTitle id="board-arrivals" icon="download" title="Arrivals" note="Streams in" />
          <table className="w-full text-left">
            <thead>
              <tr>
                <th scope="col" className={TH}>
                  Stream
                </th>
                <th scope="col" className={cn(TH, "text-right")}>
                  Moments found
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {ARRIVALS.map((a) => {
                const found = momentsFound(a.from, a.moments, tick);
                return (
                  <tr key={a.from}>
                    <td className={TD}>
                      <span className="block font-display text-xl font-semibold tracking-tight text-ink">{a.label}</span>
                      <span className="mt-1 block text-meta text-ink-muted">
                        {a.kind} · {a.length}
                      </span>
                    </td>
                    <td className={cn(TD, "text-right")}>
                      <span key={found} className={cn(TILE, "font-mono text-2xl text-ink tabular-nums")}>
                        {found}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="flex items-center justify-between gap-4 border-t border-line px-4 py-6 lg:px-6">
            <p className="font-mono text-meta tracking-[0.14em] text-ink-faint uppercase">Clips departed today</p>
            <span key={departedToday} className={cn(TILE, "font-mono text-4xl text-ink tabular-nums")}>
              {departedToday}
            </span>
          </div>
        </section>

        {/* Departures: each moment leaves as its own clip, to any platform. */}
        <section aria-labelledby="board-departures">
          <BoardTitle id="board-departures" icon="send" title="Departures" note="Clips out" />
          <table className="w-full text-left">
            <thead>
              <tr>
                <th scope="col" className={TH}>
                  Clip
                </th>
                <th scope="col" className={cn(TH, "hidden sm:table-cell")}>
                  To
                </th>
                <th scope="col" className={cn(TH, "text-right")}>
                  Status
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {departures.map(({ stage, clip }, row) => {
                // Cascade the flips down the board, left to right, like a real one. Kept short: a tile
                // is blank until its turn, so the whole board settles in under a second.
                const delay = (col: number) => cssVars({ "--flap-delay": `${(row * 2 + col) * 40}ms` });
                const details = [clip.length, `from ${sourceName(clip.from)}`, clip.captions ? `${clip.captions} captions` : "No captions", clip.layout === "crop" ? "9:16 crop" : "9:16 blur"];
                return (
                  // Rows are keyed by position, not clip, so a row's tiles flip instead of the row sliding.
                  <tr key={row}>
                    <td className={TD}>
                      <span key={clip.title} className="flap-in block" style={delay(0)}>
                        <span className="flap-tile inline-block rounded-sm border border-line bg-surface-sunken px-2.5 py-1 font-display text-lg font-semibold tracking-tight text-ink">{clip.title}</span>
                        <span className="mt-2 block text-meta text-ink-muted">
                          <span className="sm:hidden">to {clip.to} · </span>
                          {details.join(" · ")}
                        </span>
                      </span>
                    </td>
                    <td className={cn(TD, "hidden sm:table-cell")}>
                      <span key={clip.title} className={cn(TILE, "font-mono text-base tracking-wide whitespace-nowrap text-ink uppercase")} style={delay(1)}>
                        {clip.to}
                      </span>
                    </td>
                    <td className={cn(TD, "text-right")}>
                      <span key={`${clip.title}-${stage.label}`} className="flap-in inline-block" style={delay(2)}>
                        <Badge tone={stage.tone} className="whitespace-nowrap">
                          {stage.label === "Departed" ? (
                            <Icon name="bee" className="size-5" />
                          ) : (
                            <span aria-hidden className={cn("size-2.5 rounded-full bg-current", stage.label === "Boarding" && "animate-pulse motion-reduce:animate-none")} />
                          )}
                          {stage.label}
                        </Badge>
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      </div>

      <p className="flex items-center gap-3 border-t border-line px-5 py-4 text-meta text-ink-muted lg:px-8">
        <Icon name="download" className="size-5 shrink-0 text-brand" />
        Every clip can also leave as a plain download, whenever you want it.
      </p>
    </div>
  );
}

function BoardTitle({ id, icon, title, note }: { id: string; icon: "download" | "send"; title: string; note: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 px-4 pt-6 pb-2 lg:px-6">
      <h3 id={id} className="flex items-center gap-3 font-display text-3xl font-semibold tracking-tight text-ink">
        <Icon name={icon} className="size-6 text-brand" />
        {title}
      </h3>
      <span className="font-mono text-meta tracking-[0.14em] text-ink-faint uppercase">{note}</span>
    </div>
  );
}
