// Applies the theme before the first paint, so that a reload never shows the other one for a
// moment. It is a file because the Content Security Policy admits no inline script. The choice is
// the `theme` field of the JSON that useUserStore persists under `user-storage` (src/store.ts),
// and src/theme.ts applies a later change the same way.
{
  let theme = 'auto';
  try {
    theme = JSON.parse(localStorage.getItem('user-storage'))?.state?.theme ?? 'auto';
  } catch {
    // Storage that cannot be read leaves Auto.
  }
  const scheme =
    theme === 'dark' || (theme !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches)
      ? 'dark'
      : 'light';
  document.documentElement.classList.toggle('dark', scheme === 'dark');
  document.documentElement.style.colorScheme = scheme;
  // The browser's colour comes from the first theme-color meta whose media matches, so only the
  // theme's own matches, also where it differs from the system's.
  for (const meta of document.querySelectorAll('meta[name="theme-color"]')) {
    meta.media = meta.dataset.scheme === scheme ? 'all' : 'not all';
  }
}
