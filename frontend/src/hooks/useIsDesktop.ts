import { useSyncExternalStore } from 'react';

/** Tailwind's `lg`, where the layout becomes the desktop's. */
const DESKTOP_QUERY = '(min-width: 64rem)';

const subscribe = (onChange: () => void) => {
  const query = window.matchMedia(DESKTOP_QUERY);
  query.addEventListener('change', onChange);
  return () => query.removeEventListener('change', onChange);
};

/**
 * Whether the window is as wide as Tailwind's `lg`. For what changes behaviour and not only
 * looks, such as the item, a modal sheet on the phone and a panel beside the chat on the desktop.
 */
export const useIsDesktop = (): boolean =>
  useSyncExternalStore(subscribe, () => window.matchMedia(DESKTOP_QUERY).matches);
