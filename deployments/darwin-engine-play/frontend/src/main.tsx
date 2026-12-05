import { createRoot } from 'react-dom/client';
import { App } from './App';
import { RuntimeProvider } from './shared/runtime';
import './styles.css';

createRoot(document.getElementById('root')!).render(
  <RuntimeProvider sessionId={new URLSearchParams(window.location.search).get('session')?.trim() || undefined}><App /></RuntimeProvider>,
);
