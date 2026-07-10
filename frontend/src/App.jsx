import React, { useState } from "react";
import LiveSession from "./components/LiveSession.jsx";
import UploadCall from "./components/UploadCall.jsx";
import Knowledge from "./components/Knowledge.jsx";

const TABS = [
  { id: "live", label: "Live session" },
  { id: "upload", label: "Analyze a recording" },
  { id: "knowledge", label: "Knowledge base" },
];

export default function App() {
  const [tab, setTab] = useState("live");
  return (
    <div className="app">
      <header className="masthead">
        <h1>
          Sales<span>Mind</span>
        </h1>
        <div className="tag">listen · coach · close honestly</div>
      </header>
      <nav className="tabs" aria-label="Sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            className={tab === t.id ? "active" : ""}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>
      {tab === "live" && <LiveSession />}
      {tab === "upload" && <UploadCall />}
      {tab === "knowledge" && <Knowledge />}
    </div>
  );
}
