import React, { useEffect, useState } from "react";

export default function Knowledge() {
  const [docs, setDocs] = useState([]);
  const [chunks, setChunks] = useState(0);
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState("");

  useEffect(() => { refresh(); }, []);

  async function refresh() {
    try {
      const r = await fetch("/api/knowledge");
      const d = await r.json();
      setDocs(d.documents);
      setChunks(d.chunks);
    } catch { /* backend off */ }
  }

  async function upload() {
    if (!file) return;
    setStatus("Indexing…");
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch("/api/knowledge", { method: "POST", body: fd });
    const d = await r.json();
    setStatus(r.ok ? `Indexed ${d.chunks_indexed} chunks from ${d.filename}` : d.detail);
    refresh();
  }

  return (
    <div>
      <div className="card">
        <h2>Knowledge transfer documents</h2>
        <p className="muted">
          Upload your industry's playbooks, product sheets, or objection guides
          (.md .txt .pdf .docx). Coaching suggestions are grounded in these
          documents, so SalesMind only recommends what your material supports —
          for any industry.
        </p>
        <input
          type="file"
          accept=".md,.txt,.pdf,.docx"
          aria-label="Knowledge document"
          onChange={(e) => setFile(e.target.files[0])}
        />
        <div style={{ marginTop: 12 }}>
          <button className="primary" disabled={!file} onClick={upload}>
            Upload & index
          </button>
        </div>
        {status && <p className="muted">{status}</p>}
      </div>
      <div className="card">
        <h2>Indexed documents</h2>
        <p className="muted">{chunks} searchable chunks</p>
        <ul className="doclist">
          {docs.map((d) => <li key={d}>{d}</li>)}
        </ul>
      </div>
    </div>
  );
}
