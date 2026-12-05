import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { extname } from 'node:path';
const env = { ...process.env, VITE_DATA_MODE: 'live', VITE_MONITOR_URL: '/monitor/' };
execFileSync('npm', ['run', 'build'], { cwd: 'frontend', env, stdio: 'inherit' });
execFileSync('npx', ['vite', 'build', '--config', 'vite.monitor.config.ts', '--base', '/monitor/'], { cwd: 'frontend', env, stdio: 'inherit' });
const files = {};
const types = { '.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css', '.png': 'image/png', '.webp': 'image/webp', '.woff2': 'font/woff2' };
function collect(directory, prefix = '') {
 for (const entry of readdirSync(directory, { withFileTypes: true })) {
  const path = `${directory}/${entry.name}`, key = `${prefix}/${entry.name}`;
  if (entry.isDirectory()) collect(path, key);
  else files[key] = [types[extname(path)] || 'application/octet-stream', readFileSync(path).toString('base64')];
 }
}
collect('frontend/dist'); collect('frontend/monitor/dist', '/monitor');
mkdirSync('dist/server', { recursive: true });
writeFileSync('dist/server/index.js', `const files = ${JSON.stringify(files)};\n${readFileSync('worker.js', 'utf8')}`);
