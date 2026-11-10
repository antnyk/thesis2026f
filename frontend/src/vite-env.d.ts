/// <reference types="vite/client" />

// The environment variables the app reads, so TypeScript knows their names and types
interface ImportMetaEnv {
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
