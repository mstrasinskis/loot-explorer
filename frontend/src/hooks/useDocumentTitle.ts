import { useEffect } from 'react';

const APP_NAME = 'Loot Explorer';

/**
 * The browser tab's title while the component shows: the page's name, then the app's. Undefined
 * leaves the title as it is, such as on the home page, whose title is the app's name alone. The
 * previous title comes back once the component goes, such as that of the page under an item that
 * closes.
 */
export const useDocumentTitle = (name: string | undefined): void => {
  useEffect(() => {
    if (name === undefined) return;
    const previous = document.title;
    document.title = `${name} · ${APP_NAME}`;
    return () => {
      document.title = previous;
    };
  }, [name]);
};
