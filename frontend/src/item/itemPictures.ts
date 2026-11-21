/**
 * The items' pictures, kept on the device in the browser's Cache Storage under the item and its
 * `photoVersion`, which changes with each photo, so that a picture downloads once per device
 * (ADR-0029). The server's answers forbid the HTTP cache, so this store is the only one, and
 * signing out empties it. Where the browser has none, outside a secure context such as a phone on
 * the local network, every picture downloads each time. `getItemPicture()` in `itemApi.ts` reads
 * through it.
 */

export type PictureKind = 'thumbnail' | 'photo';

const CACHE_NAME = 'loot-explorer-pictures';

// The store's keys are URLs of the app's own origin, which nothing ever requests.
const pictureKey = (kind: PictureKind, itemId: string, version: string): string =>
  `${window.location.origin}/pictures/${kind}/${encodeURIComponent(itemId)}/${version}`;

// The store fails rather than the picture: a full disk or a refused store downloads it again.
const openStore = async (): Promise<Cache | null> => {
  try {
    return 'caches' in window ? await window.caches.open(CACHE_NAME) : null;
  } catch {
    return null;
  }
};

/** The picture of this version kept on the device, or null. */
export const readPicture = async (
  kind: PictureKind,
  itemId: string,
  version: string,
): Promise<Blob | null> => {
  try {
    const kept = await (await openStore())?.match(pictureKey(kind, itemId, version));
    return kept ? await kept.blob() : null;
  } catch {
    return null;
  }
};

/** Keep a picture of this version, downloaded or just uploaded. */
export const keepPicture = async (
  kind: PictureKind,
  itemId: string,
  version: string,
  picture: Blob,
): Promise<void> => {
  try {
    await (await openStore())?.put(pictureKey(kind, itemId, version), new Response(picture));
  } catch {
    // Kept next time
  }
};

/** Delete every picture that is not of an item of `items` at its current version. */
export const prunePictures = async (
  items: { id: string; photoVersion: string | null }[],
): Promise<void> => {
  const store = await openStore();
  if (store === null) return;
  const current = new Set(
    items.flatMap(({ id, photoVersion }) =>
      photoVersion === null
        ? []
        : [pictureKey('thumbnail', id, photoVersion), pictureKey('photo', id, photoVersion)],
    ),
  );
  try {
    const stale = (await store.keys()).filter((request) => !current.has(request.url));
    await Promise.all(stale.map((request) => store.delete(request)));
  } catch {
    // Pruned next time
  }
};

/** Delete every picture on the device, when its catalog closes. */
export const clearPictures = async (): Promise<void> => {
  try {
    if ('caches' in window) await window.caches.delete(CACHE_NAME);
  } catch {
    // Nothing to delete
  }
};
