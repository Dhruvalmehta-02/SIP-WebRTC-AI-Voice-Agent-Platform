import { useRef, useState, useCallback } from "react";

export interface TranscriptEntry {
  speaker: "user" | "agent";
  text: string;
  timestamp: Date;
}

/** Block mic upload while agent is thinking/speaking (prevents speaker echo killing TTS) */
export const agentBusyRef = { current: false };

let activeAudio: HTMLAudioElement | null = null;

/** Call on user click (Start Call) to unlock browser audio */
export async function initAgentAudio(): Promise<void> {
  // Play silent buffer to satisfy autoplay policy
  const ctx = new AudioContext();
  const buffer = ctx.createBuffer(1, 1, 22050);
  const source = ctx.createBufferSource();
  source.buffer = buffer;
  source.connect(ctx.destination);
  source.start(0);
  if (ctx.state === "suspended") {
    await ctx.resume();
  }
  await ctx.close();
}

export function stopAgentAudio() {
  if (activeAudio) {
    activeAudio.pause();
    activeAudio.src = "";
    activeAudio = null;
  }
  agentBusyRef.current = false;
}

/** Wrap raw PCM-16 mono in a WAV container for reliable browser playback */
function pcmToWav(pcm: Int16Array, sampleRate: number): ArrayBuffer {
  const dataSize = pcm.length * 2;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);

  const writeStr = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + dataSize, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, dataSize, true);

  const pcmBytes = new Int16Array(buffer, 44);
  pcmBytes.set(pcm);
  return buffer;
}

async function playPcmAudio(data: ArrayBuffer): Promise<void> {
  if (!data.byteLength) return;

  stopAgentAudio();
  agentBusyRef.current = true;

  const samples = new Int16Array(data);
  const wav = pcmToWav(samples, 8000);
  const blob = new Blob([wav], { type: "audio/wav" });
  const url = URL.createObjectURL(blob);

  return new Promise((resolve) => {
    const audio = new Audio(url);
    activeAudio = audio;
    audio.volume = 1.0;

    const cleanup = () => {
      URL.revokeObjectURL(url);
      if (activeAudio === audio) activeAudio = null;
      resolve();
    };

    audio.onended = cleanup;
    audio.onerror = () => {
      console.error("[Audio] Playback error");
      cleanup();
    };

    audio.play().catch((err) => {
      console.error("[Audio] play() blocked:", err);
      cleanup();
    });
  });
}

export function useWebSocket(sessionId: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [agentThinking, setAgentThinking] = useState(false);
  const [agentSpeaking, setAgentSpeaking] = useState(false);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const setBusy = (busy: boolean) => {
    agentBusyRef.current = busy;
    setAgentSpeaking(busy);
  };

  const connect = useCallback(
    (overrideId?: string): Promise<void> => {
      const id = overrideId ?? sessionId;
      if (!id) return Promise.resolve();

      return new Promise((resolve, reject) => {
        wsRef.current?.close();

        const wsUrl = import.meta.env.VITE_WS_URL || "ws://localhost:8000";
        const ws = new WebSocket(`${wsUrl}/ws/audio/${id}`);
        ws.binaryType = "arraybuffer";

        ws.onopen = () => {
          setConnected(true);
          setError(null);
          resolve();
        };

        ws.onclose = () => {
          setConnected(false);
          setBusy(false);
          setAgentThinking(false);
        };

        ws.onerror = () => {
          setError("WebSocket connection failed");
          setConnected(false);
          reject(new Error("WebSocket connection failed"));
        };

        ws.onmessage = async (e) => {
          if (typeof e.data === "string") {
            const msg = JSON.parse(e.data);
            if (msg.type === "transcript") {
              setTranscript((prev) => [
                ...prev,
                { speaker: "user", text: msg.text, timestamp: new Date() },
              ]);
              setAgentThinking(true);
              agentBusyRef.current = true;
            } else if (msg.type === "agent_response") {
              setTranscript((prev) => [
                ...prev,
                { speaker: "agent", text: msg.text, timestamp: new Date() },
              ]);
              setAgentThinking(false);
            } else if (msg.type === "agent_speaking") {
              setBusy(true);
            } else if (msg.type === "agent_done") {
              // Keep mic muted until TTS playback actually finishes
              if (activeAudio && !activeAudio.paused) {
                activeAudio.onended = () => {
                  stopAgentAudio();
                  setBusy(false);
                  setAgentThinking(false);
                };
              } else {
                stopAgentAudio();
                setBusy(false);
                setAgentThinking(false);
              }
            }
          } else {
            setBusy(true);
            await playPcmAudio(e.data as ArrayBuffer);
          }
        };

        wsRef.current = ws;
      });
    },
    [sessionId]
  );

  const disconnect = useCallback(() => {
    stopAgentAudio();
    wsRef.current?.close();
    wsRef.current = null;
    setConnected(false);
    setBusy(false);
    setAgentThinking(false);
  }, []);

  const sendAudio = useCallback((pcmChunk: ArrayBuffer) => {
    // Don't send mic while agent is busy — prevents speaker echo cutting off TTS
    if (agentBusyRef.current) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(pcmChunk);
    }
  }, []);

  return {
    transcript,
    agentThinking,
    agentSpeaking,
    connected,
    error,
    connect,
    disconnect,
    sendAudio,
    clearTranscript: () => setTranscript([]),
  };
}
