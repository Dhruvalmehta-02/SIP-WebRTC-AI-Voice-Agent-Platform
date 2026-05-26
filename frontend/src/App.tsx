import { CallPanel } from "./components/CallPanel";
import { CallHistory } from "./components/CallHistory";

export default function App() {
  return (
    <div className="app">
      <header className="app-header">
        <h1>SIP AI Voice Agent</h1>
        <p>Groq LLM + Whisper STT + Edge TTS — free stack</p>
      </header>
      <CallPanel />
      <CallHistory />
    </div>
  );
}
