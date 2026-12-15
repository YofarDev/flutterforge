// The sound edit: which stretch of which run's voice/foley plays where on the
// film's clock, and the designed hits. Font-free: scripts/edl.ts prints it
// for pipeline/mixfilm.py.
import { BAR } from "./lib/consts";
import { sections } from "./sections";
import { captured, hasSpeech } from "./data/events";
import { demoPlan } from "./plans";

export type Region = {
  tag: string;
  /** film frame the region starts at */
  at: number;
  /** the run's clock at that frame */
  atMs: number;
  frames: number;
  voice: number; // gain
  foley: number;
  /** ambient bed (file name in film.json bedsDir, without .wav) and level */
  bed?: string;
  bedLevel?: number;
  /** playback speed of the footage (typing sped up): ticks follow it */
  rate?: number;
};

export type Hit = { at: number; kind: "whoosh" | "boom" | "riser" | "shimmer"; gain: number };

export function regions(): Region[] {
  const s = Object.fromEntries(sections().map((x) => [x.id, x]));
  return demoPlan().segs.map((g) => ({
    tag: g.tag, at: s.demo.from + g.from, atMs: g.atMs, frames: g.dur, voice: captured(g.tag) && !hasSpeech(g.tag) ? 0 : 1, foley: 0.8, rate: g.rate,
  }));
}

export function hits(): Hit[] {
  const s = Object.fromEntries(sections().map((x) => [x.id, x]));
  return [
    { at: s.title.from - BAR, kind: "riser", gain: 0.5 }, // ends on the title's downbeat
    { at: s.title.from, kind: "boom", gain: 0.9 },
    { at: s.title.from, kind: "shimmer", gain: 0.5 },
    { at: s.demo.from, kind: "whoosh", gain: 0.4 },
    { at: s.finale.from, kind: "whoosh", gain: 0.35 },
  ];
}
