import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App';

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

// Until 2026-10-03 the production build registered a service worker that cached the app shell.
// A browser that still has it drops it and its caches here. This block can go a few weeks after
// the cloud deploy that carries it.
if ('serviceWorker' in navigator && 'caches' in window) {
  void navigator.serviceWorker.getRegistrations().then(async (registrations) => {
    await Promise.all(registrations.map((registration) => registration.unregister()));
    await Promise.all((await caches.keys()).map((name) => caches.delete(name)));
  });
}
