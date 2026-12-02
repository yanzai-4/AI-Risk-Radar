/// <reference types="vite/client" />
// Build-time globals and env typing.

/** Web app version from package.json, injected by Vite `define`. */
declare const __APP_VERSION__: string;

interface ImportMetaEnv {
  /** API origin, e.g. http://127.0.0.1:8000 (no /api/v1 suffix). */
  readonly VITE_API_BASE_URL?: string;
}
