import React from "react";
import { AbsoluteFill, Sequence } from "remotion";
import { captured } from "../data/events";
import { Segments } from "../lib/Clip";
import { Phone } from "../lib/Phone";
import { Wordmark } from "../lib/Cards";
import { RiseWords } from "../lib/Type";
import { ACCENT, CLIP_ASPECT, MUTED, END_LINE, HOOK } from "../lib/theme";
import { DEMO_TAG, demoPlan } from "../plans";

/** Replace these with the film's own scenes (one per section). */
export const Cold: React.FC<{ dur: number }> = () => (
  <AbsoluteFill style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 120 }}>
    <RiseWords text={HOOK || "One line that says what this app is."} size={84} maxWidth={770} align="left" accent={ACCENT.main} />
    {captured(DEMO_TAG) && (
      <div style={{position: "relative", width: 580, height: 860}}>
        <Phone height={Math.min(820, 540 * CLIP_ASPECT[1] / CLIP_ASPECT[0])} accent={ACCENT.main} float={0}>
          <Segments segs={demoPlan().segs} />
        </Phone>
      </div>
    )}
  </AbsoluteFill>
);

export const Title: React.FC<{ dur: number }> = () => (
  <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
    <Wordmark accent={ACCENT.main} />
  </AbsoluteFill>
);

export const Demo: React.FC<{ dur: number }> = () => {
  const h = Math.min(860, 1660 * CLIP_ASPECT[1] / CLIP_ASPECT[0]);
  const w = (h * CLIP_ASPECT[0]) / CLIP_ASPECT[1];
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <Phone height={h} accent={ACCENT.main} float={0}>
        {captured(DEMO_TAG) ? (
          <Segments segs={demoPlan().segs} />
        ) : (
          <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", color: MUTED, width: w }}>
            not captured yet: {DEMO_TAG}
          </AbsoluteFill>
        )}
      </Phone>
    </AbsoluteFill>
  );
};

export const Finale: React.FC<{ dur: number }> = () => (
  <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
    <Sequence from={20} layout="none">
      <Wordmark accent={ACCENT.main} sub={END_LINE} />
    </Sequence>
  </AbsoluteFill>
);
