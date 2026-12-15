// Font-free constants (importable from Node scripts: scripts/sections.ts,
// scripts/edl.ts).
import settings from "../data/settings.json";
export const ACCENT = {
  main: "#F4B860",
  second: "#7CB8FF",
} as const;
export type SceneId = keyof typeof ACCENT;

export const FPS = settings.fps;
export const BPM = settings.bpm;
export const [WIDTH, HEIGHT] = settings.size;
export const BAR_EXACT = (240 / BPM) * FPS;
/** One bar in frames (96 BPM at 60 fps: 2.5 s = 150 frames). */
export const BAR = Math.round(BAR_EXACT);
export const BEAT = BAR_EXACT / 4;
/** Frame at a 1-indexed bar (+ beats). */
export const bar = (b: number, beats = 0) => Math.round((b - 1) * BAR_EXACT + beats * BEAT);
