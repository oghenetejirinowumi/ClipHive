"use client";

import { useEffect, useRef } from "react";

/**
 * Call `tick` every `ms` while the tab is on screen, and once straight away when it comes back.
 * A hidden tab makes no requests: polling a page left open in the background costs the user
 * data (and battery) for nothing. `enabled: false` stops it (e.g. once nothing is processing).
 */
export function useVisibleInterval(tick: () => unknown, ms: number, enabled = true): void {
  const latest = useRef(tick);
  useEffect(() => {
    latest.current = tick;
  }, [tick]);

  useEffect(() => {
    if (!enabled) return;
    let timer: ReturnType<typeof setInterval> | undefined;
    const start = () => {
      if (timer === undefined) timer = setInterval(() => void latest.current(), ms);
    };
    const stop = () => {
      clearInterval(timer);
      timer = undefined;
    };
    const onVisibility = () => {
      if (document.hidden) return stop();
      void latest.current(); // catch up on what changed while it was hidden
      start();
    };
    if (!document.hidden) start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [ms, enabled]);
}
