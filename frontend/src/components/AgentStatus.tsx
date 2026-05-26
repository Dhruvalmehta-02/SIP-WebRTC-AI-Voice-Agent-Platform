interface Props {
  thinking: boolean;
  speaking?: boolean;
  connected: boolean;
  wsConnected?: boolean;
  micLevel?: number;
}

export function AgentStatus({ thinking, speaking, connected, wsConnected, micLevel = 0 }: Props) {
  return (
    <div className="agent-status">
      <span
        className={`status-dot ${connected ? "connected" : "disconnected"}`}
      />
      <span>{speaking ? "Agent speaking…" : connected ? "Mic active" : "Idle"}</span>
      {connected && micLevel > 0 && (
        <>
          <span style={{ margin: "0 0.25rem" }}>·</span>
          <span title="Mic input level">🎤 {micLevel}%</span>
        </>
      )}
      {wsConnected !== undefined && (
        <>
          <span style={{ margin: "0 0.25rem" }}>·</span>
          <span>{wsConnected ? "WS connected" : "WS disconnected"}</span>
        </>
      )}
      {thinking && !speaking && (
        <>
          <span style={{ margin: "0 0.25rem" }}>·</span>
          <span className="status-dot thinking" />
          <span>Agent thinking…</span>
        </>
      )}
      {speaking && (
        <>
          <span style={{ margin: "0 0.25rem" }}>·</span>
          <span className="status-dot thinking" />
          <span>Agent speaking…</span>
        </>
      )}
    </div>
  );
}
