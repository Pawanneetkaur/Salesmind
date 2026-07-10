import React, { useRef, useState } from "react";
import { EngagementDial, Utterance, SummaryReport } from "./Shared.jsx";

const TARGET_RATE = 16000;

/** Downsample Float32 audio from the mic's native rate to 16 kHz PCM16. */
function toPCM16k(float32, inputRate) {
  const ratio = inputRate / TARGET_RATE;
  const outLen = Math.floor(float32.length / ratio);
  const out = new Int16Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const s = Math.max(-1, Math.min(1, float32[Math.floor(i * ratio)]));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out.buffer;
}

export default function LiveSession() {
  const [running, setRunning] = useState(false);
  const [role, setRole] = useState("sales");
  const [partial, setPartial] = useState("");
  const [utterances, setUtterances] = useState([]);
  const [tips, setTips] = useState([]);
  const [engagement, setEngagement] = useState(null);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const wsRef = useRef(null);
  const audioRef = useRef(null);
  const feedRef = useRef(null);

  async function start() {
    setError(""); setSummary(null); setUtterances([]); setTips([]);
    setEngagement(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${location.host}/ws/live`);
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      ws.onmessage = (e) => {
        const m = JSON.parse(e.data);
        if (m.type === "partial") setPartial(m.text);
        if (m.type === "utterance") {
          setPartial("");
          setUtterances((u) => [...u, m]);
          feedRef.current?.scrollTo(0, feedRef.current.scrollHeight);
        }
        if (m.type === "engagement") setEngagement(m);
        if (m.type === "tip") setTips((t) => [m, ...t].slice(0, 5));
        if (m.type === "summary") {
          setSummary(m.summary);
          setEngagement(m.engagement);
          stopAudio();
          setRunning(false);
        }
      };
      ws.onerror = () => setError("WebSocket error — is the backend running on :8000?");

      await new Promise((res, rej) => { ws.onopen = res; ws.onclose = rej; });

      const ctx = new AudioContext();
      const source = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);
      proc.onaudioprocess = (ev) => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(toPCM16k(ev.inputBuffer.getChannelData(0), ctx.sampleRate));
        }
      };
      source.connect(proc);
      proc.connect(ctx.destination);
      audioRef.current = { ctx, stream, proc };
      setRunning(true);
    } catch (err) {
      setError("Could not start: " + err.message);
    }
  }

  function stopAudio() {
    const a = audioRef.current;
    if (!a) return;
    a.proc.disconnect();
    a.stream.getTracks().forEach((t) => t.stop());
    a.ctx.close();
    audioRef.current = null;
  }

  function endSession() {
    wsRef.current?.send(JSON.stringify({ event: "end" }));
  }

  function switchRole(r) {
    setRole(r);
    wsRef.current?.send(JSON.stringify({ event: "speaker", role: r }));
  }

  return (
    <div>
      <div className="card">
        <h2>Live coaching session</h2>
        <p className="muted">
          Put the call on speakerphone near your mic. Toggle who's speaking so
          SalesMind attributes each line correctly.
        </p>
        {!running ? (
          <button className="primary" onClick={start}>Start session</button>
        ) : (
          <>
            <div className="speaker-toggle" role="group" aria-label="Who is speaking">
              <button className={role === "sales" ? "on-sales" : ""} onClick={() => switchRole("sales")}>
                I'm speaking (sales)
              </button>
              <button className={role === "client" ? "on-client" : ""} onClick={() => switchRole("client")}>
                Client is speaking
              </button>
            </div>
            <button className="primary danger" onClick={endSession}>End session & get debrief</button>
          </>
        )}
        {error && <p style={{ color: "var(--cold)" }}>{error}</p>}
      </div>

      {engagement && (
        <div className="card"><EngagementDial engagement={engagement} /></div>
      )}

      <div className="grid2">
        <div className="card">
          <h2>Transcript</h2>
          <div className="feed" ref={feedRef}>
            {utterances.map((u, i) => <Utterance key={i} u={u} />)}
            {partial && <div className="partial">{partial}…</div>}
            {!utterances.length && !partial && (
              <p className="muted">Speech will appear here as it's recognized.</p>
            )}
          </div>
        </div>
        <div className="card">
          <h2>Coach</h2>
          {tips.length === 0 && <p className="muted">In-the-moment tips will appear here.</p>}
          {tips.map((t, i) => (
            <div key={i} className={`tip ${t.mode}`}>
              <div className="tip-mode">{t.mode.replace(/_/g, " ")}</div>
              {t.text}
            </div>
          ))}
        </div>
      </div>

      <SummaryReport summary={summary} engagement={summary ? engagement : null} />
    </div>
  );
}
