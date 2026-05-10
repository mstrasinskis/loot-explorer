import { useEffect } from 'react';
import { useUserStore } from '../store';
import { resolveThemeMode } from '../themeMode';

const SYSTEM_DARK_MEDIA_QUERY = '(prefers-color-scheme: dark)';

const applyResolvedTheme = (resolvedTheme: 'light' | 'dark') => {
  const root = document.documentElement;
  const isDark = resolvedTheme === 'dark';

  root.classList.toggle('dark', isDark);
  root.style.colorScheme = resolvedTheme;
};

export const useThemeController = (): void => {
  const themeMode = useUserStore((state) => state.themeMode);

  useEffect(() => {
    const mediaQuery = window.matchMedia(SYSTEM_DARK_MEDIA_QUERY);

    const syncTheme = () => {
      applyResolvedTheme(resolveThemeMode(themeMode, mediaQuery.matches));
    };

    syncTheme();

    if (themeMode !== 'system') {
      return undefined;
    }

    const handleChange = () => syncTheme();

    if (typeof mediaQuery.addEventListener === 'function') {
      mediaQuery.addEventListener('change', handleChange);
      return () => mediaQuery.removeEventListener('change', handleChange);
    }

    mediaQuery.addListener(handleChange);
    return () => mediaQuery.removeListener(handleChange);
  }, [themeMode]);
};
