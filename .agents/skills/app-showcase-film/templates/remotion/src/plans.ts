// Every cut hangs on a harness event (src/data/events.ts), never on
// hand-typed seconds: the fallbacks only apply until the run is captured.
import { FPS } from "./lib/consts";
import { ev, runDuration } from "./data/events";
import type { Seg } from "./lib/segtypes";

export const DEMO_TAG = "demo";

/** The demo run: from 600 ms before the first send to the end of the reply. */
export function demoPlan(): { segs: Seg[]; dur: number } {
  const start = Math.max(0, ev(DEMO_TAG, "send", 0, 2000) - 600);
  const end = Math.min(runDuration(DEMO_TAG, 12000) - 1300, ev(DEMO_TAG, "stop", -1, 10000) + 800);
  const dur = Math.round(((end - start) / 1000) * FPS);
  return { segs: [{ from: 0, dur, tag: DEMO_TAG, atMs: start }], dur };
}
