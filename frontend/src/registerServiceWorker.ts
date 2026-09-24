const CACHE_URLS_MESSAGE = 'CACHE_URLS';
const SKIP_WAITING_MESSAGE = 'SKIP_WAITING';

const getBaseUrl = (): URL => new URL(import.meta.env.BASE_URL, window.location.origin);
const getServiceWorkerUrl = (): string => new URL('service-worker.js', getBaseUrl()).toString();

const getCacheableResourceUrls = (): string[] => {
  const baseUrl = getBaseUrl();
  const urls = new Set<string>([
    baseUrl.toString(),
    new URL('favicon.svg', baseUrl).toString(),
    new URL('icons.svg', baseUrl).toString(),
    new URL('manifest.webmanifest', baseUrl).toString(),
  ]);

  for (const link of document.querySelectorAll<HTMLLinkElement>('link[href]')) {
    urls.add(new URL(link.href, window.location.origin).toString());
  }

  for (const script of document.querySelectorAll<HTMLScriptElement>('script[src]')) {
    urls.add(new URL(script.src, window.location.origin).toString());
  }

  for (const entry of performance.getEntriesByType('resource')) {
    try {
      const resourceUrl = new URL(entry.name, window.location.href);
      if (resourceUrl.origin === window.location.origin && /^https?:$/.test(resourceUrl.protocol)) {
        urls.add(resourceUrl.toString());
      }
    } catch {
      // Ignore invalid resource timing entries.
    }
  }

  return Array.from(urls);
};

const sendCacheUrlsMessage = async (): Promise<void> => {
  const registration = await navigator.serviceWorker.ready;
  const worker = registration.active ?? registration.waiting ?? registration.installing;

  worker?.postMessage({
    type: CACHE_URLS_MESSAGE,
    urls: getCacheableResourceUrls(),
  });
};

export const registerServiceWorker = async (): Promise<void> => {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) {
    return;
  }

  try {
    const registration = await navigator.serviceWorker.register(getServiceWorkerUrl(), {
      scope: import.meta.env.BASE_URL,
      type: 'module',
    });

    registration.waiting?.postMessage({ type: SKIP_WAITING_MESSAGE });

    const syncCaches = () => {
      void sendCacheUrlsMessage();
    };

    if (document.readyState === 'complete') {
      syncCaches();
    } else {
      window.addEventListener('load', syncCaches, { once: true });
    }

    registration.addEventListener('updatefound', () => {
      const installingWorker = registration.installing;
      if (!installingWorker) {
        return;
      }

      installingWorker.addEventListener('statechange', () => {
        if (installingWorker.state === 'installed') {
          syncCaches();
        }
      });
    });
  } catch (error) {
    console.error('Failed to register the offline service worker:', error);
  }
};
