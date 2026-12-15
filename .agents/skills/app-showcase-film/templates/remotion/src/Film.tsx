import React from "react";
import { AbsoluteFill, interpolateColors, Sequence, useCurrentFrame } from "remotion";
import { Backdrop, Grain } from "./lib/Backdrop";
import { ReadClock } from "./lib/readable";
import { ACCENT } from "./lib/theme";
import { Transition, TRANSITION, type TransitionKind } from "./lib/transitions";
import { Cold, Demo, Finale, Title } from "./scenes/Example";
import { sections, total } from "./sections";

/** One scene component per section id. */
const SCENES: Record<string, React.FC<{ dur: number }>> = {
  cold: Cold,
  title: Title,
  demo: Demo,
  finale: Finale,
};

/** How each section arrives ("push" when absent): vary it, e.g.
 * { demo: "wipe", finale: "iris" }. */
const TRANSITIONS: Record<string, TransitionKind> = {};

/** The backdrop's accent per section (cross-faded). */
const ACCENTS: Record<string, string> = {
  cold: ACCENT.main,
  title: ACCENT.main,
  demo: ACCENT.second,
  finale: ACCENT.main,
};

const AccentBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const s = sections();
  const stops = s.map((x) => x.from + 20);
  const colors = s.map((x) => ACCENTS[x.id] ?? ACCENT.main);
  const accent = s.length > 1 ? interpolateColors(frame, stops, colors) : colors[0];
  return <Backdrop accent={accent} />;
};

export const Film: React.FC = () => {
  const s = sections();
  return (
    <ReadClock>
      <AbsoluteFill>
        <AccentBackdrop />
        {s.map((x, i) => {
          const C = SCENES[x.id];
          const next = s[i + 1];
          const enter = i === 0 ? undefined : (TRANSITIONS[x.id] ?? "push");
          const exit = next ? (TRANSITIONS[next.id] ?? "push") : undefined;
          // a two-scene transition needs the outgoing scene a little longer
          const tail = exit && exit !== "push" ? TRANSITION : 0;
          return (
            <Sequence key={x.id} from={x.from} durationInFrames={x.dur + tail} name={x.id}>
              <Transition dur={x.dur} enter={enter} exit={exit}>
                <C dur={x.dur} />
              </Transition>
            </Sequence>
          );
        })}
        <Grain opacity={0.06} />
      </AbsoluteFill>
    </ReadClock>
  );
};

export const FILM_FRAMES = total();
