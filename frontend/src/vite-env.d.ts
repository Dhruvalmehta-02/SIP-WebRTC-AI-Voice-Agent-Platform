/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string;
  readonly VITE_WS_URL: string;
  readonly VITE_TURN_SERVER: string;
  readonly VITE_STUN_SERVER: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
