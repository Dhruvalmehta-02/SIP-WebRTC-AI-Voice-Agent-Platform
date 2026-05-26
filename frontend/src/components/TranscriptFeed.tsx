interface Props {
  entries: { speaker: "user" | "agent"; text: string; timestamp: Date }[];
}

export function TranscriptFeed({ entries }: Props) {
  if (entries.length === 0) {
    return (
      <div className="transcript-feed">
        <p style={{ color: "#64748b", textAlign: "center", paddingTop: "4rem" }}>
          Start a call and speak — your conversation will appear here.
        </p>
      </div>
    );
  }

  return (
    <div className="transcript-feed">
      {entries.map((e, i) => (
        <div key={i} className={`transcript-entry ${e.speaker}`}>
          <div className="transcript-meta">
            {e.speaker === "user" ? "You" : "AI Agent"} ·{" "}
            {e.timestamp.toLocaleTimeString()}
          </div>
          <div>{e.text}</div>
        </div>
      ))}
    </div>
  );
}
