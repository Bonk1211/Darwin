export function gamePageUrl(monitorHref: string, configuredBase?: string, development = false): string {
  const monitor = new URL(monitorHref);
  const game = new URL(configuredBase || '/', monitor);
  if (!configuredBase && development) game.port = monitor.port === '5176' ? '5175' : '5173';
  for (const key of ['session', 'original']) {
    const value = monitor.searchParams.get(key)?.trim();
    if (value) game.searchParams.set(key, value);
  }
  return game.href;
}
