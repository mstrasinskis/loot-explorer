import { type Theme, useUserStore } from './store';

const darkScheme = window.matchMedia('(prefers-color-scheme: dark)');

/** Put the page in `theme` the way public/theme.js does before the first paint. */
const applyTheme = (theme: Theme) => {
  const scheme = theme === 'dark' || (theme !== 'light' && darkScheme.matches) ? 'dark' : 'light';
  document.documentElement.classList.toggle('dark', scheme === 'dark');
  document.documentElement.style.colorScheme = scheme;
  for (const meta of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) {
    meta.media = meta.dataset.scheme === scheme ? 'all' : 'not all';
  }
};

/** Keep the page in the chosen theme when the choice changes, and in Auto when the system's does. */
export const followTheme = () => {
  useUserStore.subscribe((state, previous) => {
    if (state.theme !== previous.theme) applyTheme(state.theme);
  });
  darkScheme.addEventListener('change', () => applyTheme(useUserStore.getState().theme));
};
