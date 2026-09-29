const CACHE_VERSION = '2026-04-17-2';
const APP_CACHE_PREFIX = 'loot-explorer-app';
const APP_SHELL_CACHE = `${APP_CACHE_PREFIX}-shell-${CACHE_VERSION}`;
const APP_ASSET_CACHE = `${APP_CACHE_PREFIX}-assets-${CACHE_VERSION}`;
const RUNTIME_CACHE = `${APP_CACHE_PREFIX}-runtime-${CACHE_VERSION}`;
const CACHEABLE_DESTINATIONS = new Set([
  'document',
  'script',
  'style',
  'font',
  'image',
  'manifest',
]);
const CACHEABLE_FILE_PATTERN =
  /\.(?:css|gif|ico|jpe?g|js|json|mjs|png|svg|ttf|webmanifest|webp|woff2?)$/i;
const PUBLIC_ASSET_PATHS = ['favicon.svg', 'icons.svg', 'manifest.webmanifest'];
const currentCacheNames = new Set([APP_SHELL_CACHE, APP_ASSET_CACHE, RUNTIME_CACHE]);

const scopeUrl = new URL(self.registration.scope);
const appShellPath = scopeUrl.pathname.endsWith('/') ? scopeUrl.pathname : `${scopeUrl.pathname}/`;
const publicAssetUrls = PUBLIC_ASSET_PATHS.map((assetPath) =>
  new URL(assetPath, scopeUrl).toString(),
);

const isSameOriginRequest = (request) => new URL(request.url).origin === self.location.origin;

const isApiRequest = (request) => new URL(request.url).pathname.startsWith('/api/');

const isCacheableStaticRequest = (request) => {
  const url = new URL(request.url);
  return (
    CACHEABLE_DESTINATIONS.has(request.destination) || CACHEABLE_FILE_PATTERN.test(url.pathname)
  );
};

const cacheResponse = async (cacheName, request, response) => {
  if (!response.ok) {
    return;
  }

  const cache = await caches.open(cacheName);
  await cache.put(request, response.clone());
};

const precacheAppShell = async () => {
  const cache = await caches.open(APP_SHELL_CACHE);
  const requests = [
    new Request(appShellPath, { cache: 'reload' }),
    ...publicAssetUrls.map((url) => new Request(url, { cache: 'reload' })),
  ];

  await Promise.allSettled(
    requests.map(async (request) => {
      const response = await fetch(request);
      if (response.ok) {
        await cache.put(request, response);
      }
    }),
  );
};

const cleanupOldCaches = async () => {
  const cacheNames = await caches.keys();

  await Promise.all(
    cacheNames.map(async (cacheName) => {
      if (cacheName.startsWith(APP_CACHE_PREFIX) && !currentCacheNames.has(cacheName)) {
        await caches.delete(cacheName);
      }
    }),
  );
};

const cacheUrls = async (urls) => {
  const cache = await caches.open(APP_ASSET_CACHE);
  const uniqueUrls = Array.from(new Set(urls));

  await Promise.allSettled(
    uniqueUrls.map(async (url) => {
      const candidateUrl = new URL(url, self.location.origin);
      if (
        candidateUrl.origin !== self.location.origin ||
        !/^https?:$/.test(candidateUrl.protocol)
      ) {
        return;
      }

      const request = new Request(candidateUrl.toString(), { cache: 'reload' });
      const response = await fetch(request);
      if (response.ok) {
        await cache.put(request, response);
      }
    }),
  );
};

const handleNavigationRequest = async (request) => {
  const appShellCache = await caches.open(APP_SHELL_CACHE);

  try {
    const networkResponse = await fetch(request);
    const contentType = networkResponse.headers.get('content-type') || '';

    if (networkResponse.ok && contentType.includes('text/html')) {
      await appShellCache.put(appShellPath, networkResponse.clone());
    }

    return networkResponse;
  } catch {
    const cachedAppShell = await appShellCache.match(appShellPath);
    if (cachedAppShell) {
      return cachedAppShell;
    }

    const cachedResponse = await caches.match(request);
    if (cachedResponse) {
      return cachedResponse;
    }

    throw new Error(`No offline document fallback available for ${request.url}`);
  }
};

const handleStaticRequest = async (request) => {
  const cachedResponse = await caches.match(request);
  if (cachedResponse) {
    return cachedResponse;
  }

  const networkResponse = await fetch(request);
  const cacheName = request.destination === 'image' ? RUNTIME_CACHE : APP_ASSET_CACHE;
  await cacheResponse(cacheName, request, networkResponse);
  return networkResponse;
};

self.addEventListener('install', (event) => {
  event.waitUntil(precacheAppShell());
  void self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      await cleanupOldCaches();
      await self.clients.claim();
    })(),
  );
});

self.addEventListener('message', (event) => {
  const message = event.data;
  if (!message?.type) {
    return;
  }

  if (message.type === 'CACHE_URLS' && Array.isArray(message.urls)) {
    event.waitUntil(cacheUrls(message.urls));
    return;
  }

  if (message.type === 'SKIP_WAITING') {
    void self.skipWaiting();
  }
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET' || !isSameOriginRequest(request) || isApiRequest(request)) {
    return;
  }

  if (request.mode === 'navigate') {
    event.respondWith(handleNavigationRequest(request));
    return;
  }

  if (isCacheableStaticRequest(request)) {
    event.respondWith(handleStaticRequest(request));
  }
});
