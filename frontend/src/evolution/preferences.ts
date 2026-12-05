import { useEffect, useRef } from 'react';

// UI preferences only: never persist or reconstruct authoritative evidence here.
export function useDisclosurePreferences(session: string | undefined) {
  const root = useRef<HTMLElement>(null);
  useEffect(() => {
    const node = root.current;
    if (!node || !session) return;
    const storageKey = `darwin.monitor.details.${session}`;
    let choices: Record<string, boolean> = {};
    const identity = (detail: HTMLDetailsElement) => detail.dataset.disclosureKey ?? detail.querySelector('summary')?.textContent ?? '';
    try {
      const saved: unknown = JSON.parse(sessionStorage.getItem(storageKey) ?? '{}');
      if (Array.isArray(saved)) choices = Object.fromEntries(saved.filter(v => typeof v === 'string').map(v => [v, true]));
      else if (saved && typeof saved === 'object') choices = Object.fromEntries(Object.entries(saved).filter(([,v]) => typeof v === 'boolean'));
    } catch { /* Preferences are optional. */ }
    const initialized = new WeakSet<HTMLDetailsElement>();
    const restore = () => node.querySelectorAll('details').forEach(detail => {
      if (initialized.has(detail)) return;
      initialized.add(detail);
      detail.open = choices[identity(detail)] === true;
    });
    const save = (event: Event) => {
      if (!(event.target instanceof HTMLDetailsElement)) return;
      choices[identity(event.target)] = event.target.open;
      try { sessionStorage.setItem(storageKey, JSON.stringify(choices)); } catch { /* Storage unavailable. */ }
    };
    restore();
    node.addEventListener('toggle', save, true);
    // Generation records arrive after snapshots and can mount additional disclosures.
    const observer = new MutationObserver(restore);
    observer.observe(node, { childList: true, subtree: true });
    return () => { observer.disconnect(); node.removeEventListener('toggle', save, true); };
  }, [session]);
  return root;
}
