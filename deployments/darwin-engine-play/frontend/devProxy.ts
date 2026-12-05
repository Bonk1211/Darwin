import { fileURLToPath } from 'node:url';
import { loadEnv } from 'vite';

// Both Vite servers read the same frontend/.env, including the monitor's separate root.
export function backendTarget(mode: string): string {
  const env = loadEnv(mode, fileURLToPath(new URL('./', import.meta.url)), 'DARWIN_');
  const target = env.DARWIN_BACKEND_URL?.trim() || 'http://127.0.0.1:8000';
  let url: URL;
  try { url = new URL(target); }
  catch { throw new Error('DARWIN_BACKEND_URL must be the backend HTTP origin.'); }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
      url.pathname !== '/' || url.search || url.hash) {
    throw new Error('DARWIN_BACKEND_URL must be an HTTP origin without credentials, path, query or fragment.');
  }
  return url.origin;
}
