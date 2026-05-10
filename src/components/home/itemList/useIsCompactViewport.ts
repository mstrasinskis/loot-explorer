import React from 'react';

const HOME_ITEM_COMPACT_MEDIA_QUERY = '(max-width: 767px)';

export const useIsCompactViewport = (): boolean => {
  const getMatches = () => {
    if (typeof window === 'undefined') {
      return false;
    }

    return window.matchMedia(HOME_ITEM_COMPACT_MEDIA_QUERY).matches;
  };

  const [isCompactViewport, setIsCompactViewport] = React.useState(getMatches);

  React.useEffect(() => {
    if (typeof window === 'undefined') {
      return undefined;
    }

    const mediaQuery = window.matchMedia(HOME_ITEM_COMPACT_MEDIA_QUERY);
    const handleChange = (event: MediaQueryListEvent) => {
      setIsCompactViewport(event.matches);
    };

    setIsCompactViewport(mediaQuery.matches);

    if (typeof mediaQuery.addEventListener === 'function') {
      mediaQuery.addEventListener('change', handleChange);
      return () => mediaQuery.removeEventListener('change', handleChange);
    }

    mediaQuery.addListener(handleChange);
    return () => mediaQuery.removeListener(handleChange);
  }, []);

  return isCompactViewport;
};
