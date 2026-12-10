/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE?: string;
  readonly VITE_STATIC_DATA?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
