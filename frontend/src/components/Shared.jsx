import React from "react";

const LEVEL_COLORS = {
  hot: "var(--hot)",
  warm: "var(--warm)",
  cool: "var(--cool)",
  cold: "var(--cold)",
};

const MODE_LABEL = {
  close: "CLOSE — client is interested, propose next steps",
  nurture: "NURTURE — build value, keep discovering",
  qualify_or_exit: "QUALIFY / EXIT — client isn't interested, don't push",
};

/** The signature element: a half-gauge that recolors the whole console's
 * coaching mode as the client heats up or goes cold. */
export function EngagementDial({ engagement }) {
  const score = engagement?.score ?? 50;
  const level = engagement?.level ?? "warm";
  const mode = engagement?.mode ?? "nurture";
  const angle = Math.PI * (1 - score / 100);
  const r = 60, cx = 75, cy = 80;
  const x = cx + r * Math.cos(angle);
  const y = cy - r * Math.sin(angle);
  const large = score > 50 ? 1 : 0;
  return (
    <div className="dial-wrap">
      <div className="dial" role="img" aria-label={`Client engagement ${score} out of 100, ${level}`}>
        <svg viewBox="0 0 150 90">
          <path d="M 15 80 A 60 60 0 0 1 135 80" fill="none" stroke="var(--line)" strokeWidth="12" strokeLinecap="round" />
          <path d={`M 15 80 A 60 60 0 ${large} 1 ${x} ${y}`} fill="none" stroke={LEVEL_COLORS[level]} strokeWidth="12" strokeLinecap="round" />
        </svg>
        <div className="score" style={{ color: LEVEL_COLORS[level] }}>{Math.round(score)}</div>
      </div>
      <div>
        <div style={{ fontFamily: "var(--font-display)", fontWeight: 700 }}>
          Client engagement: {level.toUpperCase()}
        </div>
        <div className={`mode-banner mode-${mode}`}>{MODE_LABEL[mode]}</div>
        <div className="muted" style={{ marginTop: 6 }}>
          {(engagement?.reasons || []).join(" · ")}
        </div>
      </div>
    </div>
  );
}

export function Utterance({ u }) {
  return (
    <div className={`utt ${u.role}`}>
      <span className="who">{u.role === "sales" ? "SALES" : "CLIENT"}</span>
      <span>
        {u.text}
        {u.tone?.label && u.tone.label !== "neutral" && (
          <span className="tone-chip">{u.tone.label}</span>
        )}
      </span>
    </div>
  );
}

export function SummaryReport({ summary, engagement }) {
  if (!summary) return null;
  return (
    <div className="card">
      <h2>Post-call debrief</h2>
      {engagement && <EngagementDial engagement={engagement} />}
      <p style={{ marginTop: 14 }}>{summary.summary}</p>
      <p><strong>Where this lead stands:</strong> {summary.outcome}</p>
      <div className="grid2">
        <div>
          <h2>What went well</h2>
          <ul className="points">{summary.what_went_well?.map((s, i) => <li key={i}>{s}</li>)}</ul>
          <h2>For next time</h2>
          <ul className="points">{summary.improvements?.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </div>
        <div>
          <h2>Next steps</h2>
          <ul className="points">{summary.next_steps?.map((s, i) => <li key={i}>{s}</li>)}</ul>
          <div className="muted">coaching engine: {summary.engine}</div>
        </div>
      </div>
    </div>
  );
}
