import { useState, useCallback } from "react";
import { useWebRTC } from "../hooks/useWebRTC";
import { useWebSocket } from "../hooks/useWebSocket";
import { TranscriptFeed } from "./TranscriptFeed";
import { AgentStatus } from "./AgentStatus";
import { apiClient } from "../services/apiClient";
import { initAgentAudio } from "../hooks/useWebSocket";

export function CallPanel() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [calling, setCalling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const {
    transcript,
    agentThinking,
    agentSpeaking,
    connected: wsConnected,
    error: wsError,
    connect,
    disconnect,
    sendAudio,
    clearTranscript,
  } = useWebSocket(sessionId);

  const { connected: micActive, error: webrtcError, micLevel, startCall: startMic, endCall: stopMic } =
    useWebRTC(sendAudio);

  const inCall = micActive && wsConnected;

  const startCall = useCallback(async () => {
    setCalling(true);
    setError(null);
    clearTranscript();
    try {
      await initAgentAudio();

      // Open mic during user-gesture window (before network awaits)
      await startMic();

      const { session_id } = await apiClient.startWebSession();
      setSessionId(session_id);
      await connect(session_id);
    } catch (e) {
      setError(String(e));
      disconnect();
      stopMic();
      setSessionId(null);
    } finally {
      setCalling(false);
    }
  }, [connect, startMic, disconnect, stopMic, clearTranscript]);

  const hangUp = useCallback(() => {
    disconnect();
    stopMic();
    setSessionId(null);
  }, [disconnect, stopMic]);

  const displayError = error || wsError || webrtcError;

  return (
    <div className="call-panel">
      <div className="call-header">
        <h2>Live Call</h2>
        <AgentStatus
          thinking={agentThinking}
          speaking={agentSpeaking}
          connected={micActive}
          wsConnected={wsConnected}
          micLevel={micLevel}
        />
      </div>

      {displayError && <div className="error-banner">{displayError}</div>}

      <TranscriptFeed entries={transcript} />

      <div className="call-controls">
        {!inCall ? (
          <button onClick={startCall} disabled={calling} className="btn-call">
            {calling ? "Connecting…" : "Start Call"}
          </button>
        ) : (
          <button onClick={hangUp} className="btn-hangup">
            End Call
          </button>
        )}
      </div>
    </div>
  );
}
