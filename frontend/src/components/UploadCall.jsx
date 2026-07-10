import React, { useEffect, useState } from "react";
import { Utterance, SummaryReport } from "./Shared.jsx";

export default function UploadCall() {
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [past, setPast] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => { refreshPast(); }, []);

  async function refreshPast() {
    try {
      const r = await fetch("/api/calls");
      setPast(await r.json());
    } catch { /* backend may be off */ }
  }

  async function analyze() {
    if (!file) return;
    setBusy(true); setError(""); setResult(null);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await fetch("/api/calls/upload", { method: "POST", body: fd });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Analysis failed");
      setResult(data);
      refreshPast();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function openPast(id) {
    const r = await fetch(`/api/calls/${id}`);
    setResult(await r.json());
  }

  return (
    <div>
      <div className="card">
        <h2>Analyze a recorded call</h2>
        <p className="muted">
          Upload an MP3/WAV/M4A of a sales call. SalesMind transcribes it,
          separates the two speakers, reads both tones, scores client interest,
          and writes the debrief.
        </p>
        <input
          type="file"
          accept="audio/*"
          aria-label="Call recording"
          onChange={(e) => setFile(e.target.files[0])}
        />
        <div style={{ marginTop: 12 }}>
          <button className="primary" disabled={!file || busy} onClick={analyze}>
            {busy ? "Analyzing… (local STT takes a moment)" : "Analyze call"}
          </button>
        </div>
        {error && <p style={{ color: "var(--cold)" }}>{error}</p>}
      </div>

      {past.length > 0 && !result && (
        <div className="card">
          <h2>Previous calls</h2>
          <ul className="doclist">
            {past.map((c) => (
              <li key={c.id}>
                <a href="#" onClick={(e) => { e.preventDefault(); openPast(c.id); }}>
                  {c.filename || c.id}
                </a>{" "}
                <span className="muted">— {c.level} ({c.score})</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {result && (
        <>
          <SummaryReport summary={result.summary} engagement={result.engagement} />
          <div className="card">
            <h2>Transcript</h2>
            <div className="feed" style={{ maxHeight: 500 }}>
              {result.utterances?.map((u, i) => <Utterance key={i} u={u} />)}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
