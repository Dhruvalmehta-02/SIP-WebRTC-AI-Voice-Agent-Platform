import { useRef, useState, useCallback, useEffect } from "react";

const TARGET_SAMPLE_RATE = 16000;

function downsample(input: Float32Array, fromRate: number, toRate: number): Int16Array {
  if (fromRate === toRate) {
    const pcm = new Int16Array(input.length);
    for (let i = 0; i < input.length; i++) {
      pcm[i] = Math.max(-32768, Math.min(32767, input[i] * 32768));
    }
    return pcm;
  }
  const ratio = fromRate / toRate;
  const outLength = Math.floor(input.length / ratio);
  const pcm = new Int16Array(outLength);
  for (let i = 0; i < outLength; i++) {
    const idx = Math.floor(i * ratio);
    pcm[i] = Math.max(-32768, Math.min(32767, input[idx] * 32768));
  }
  return pcm;
}

export function useWebRTC(onAudioChunk?: (chunk: ArrayBuffer) => void) {
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [micLevel, setMicLevel] = useState(0);

  const startCall = useCallback(async () => {
    try {
      setError(null);
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      streamRef.current = stream;

      if (onAudioChunk) {
        const audioCtx = new AudioContext();
        audioCtxRef.current = audioCtx;

        // Must resume — async gap after button click leaves context suspended
        if (audioCtx.state === "suspended") {
          await audioCtx.resume();
        }

        const source = audioCtx.createMediaStreamSource(stream);
        const processor = audioCtx.createScriptProcessor(4096, 1, 1);
        const sampleRate = audioCtx.sampleRate;

        // Silent sink — ScriptProcessor must connect to something to run,
        // but we must NOT play mic to speakers (causes echo / kills agent TTS)
        const silent = audioCtx.createGain();
        silent.gain.value = 0;

        processor.onaudioprocess = (e) => {
          const input = e.inputBuffer.getChannelData(0);
          const pcm = downsample(input, sampleRate, TARGET_SAMPLE_RATE);

          // RMS level for UI feedback (0–100)
          let sum = 0;
          for (let i = 0; i < pcm.length; i++) sum += pcm[i] * pcm[i];
          const rms = Math.sqrt(sum / pcm.length);
          setMicLevel(Math.min(100, Math.round((rms / 3000) * 100)));

          // Send only the bytes belonging to this Int16Array view
          onAudioChunk(
            pcm.buffer.slice(pcm.byteOffset, pcm.byteOffset + pcm.byteLength)
          );
        };

        source.connect(processor);
        processor.connect(silent);
        silent.connect(audioCtx.destination);
        processorRef.current = processor;
      }

      setConnected(true);
    } catch (e) {
      setError(String(e));
      setConnected(false);
    }
  }, [onAudioChunk]);

  const endCall = useCallback(() => {
    processorRef.current?.disconnect();
    processorRef.current = null;
    audioCtxRef.current?.close();
    audioCtxRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setConnected(false);
  }, []);

  useEffect(() => () => endCall(), [endCall]);

  return { connected, error, micLevel, startCall, endCall };
}
