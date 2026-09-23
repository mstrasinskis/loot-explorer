import type React from 'react';
import { Link } from 'react-router-dom';
import { Cog6ToothIcon, ComputerDesktopIcon, MoonIcon, SunIcon } from '@heroicons/react/24/outline';
import { useUserStore } from '../../store';
import type { ThemeMode } from '../../themeMode';
import { routes } from '../../routes';
import { Button } from '../ui/button';

const THEME_MODE_ORDER: ThemeMode[] = ['system', 'light', 'dark'];
const THEME_MODE_LABEL: Record<ThemeMode, string> = {
  system: 'System',
  light: 'Light',
  dark: 'Dark',
};

const ThemeModeIcon = ({ themeMode }: { themeMode: ThemeMode }) => {
  if (themeMode === 'light') return <SunIcon className="h-4 w-4" aria-hidden="true" />;
  if (themeMode === 'dark') return <MoonIcon className="h-4 w-4" aria-hidden="true" />;
  return <ComputerDesktopIcon className="h-4 w-4" aria-hidden="true" />;
};

const AppHeader: React.FC = () => {
  const themeMode = useUserStore((state) => state.themeMode);
  const setThemeMode = useUserStore((state) => state.setThemeMode);

  const handleCycleThemeMode = () => {
    const currentIdx = THEME_MODE_ORDER.indexOf(themeMode);
    setThemeMode(THEME_MODE_ORDER[(currentIdx + 1) % THEME_MODE_ORDER.length]);
  };

  return (
    <nav
      data-test-id="app-header"
      className="w-full border-b border-border bg-card transition-colors"
    >
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 md:px-8">
        <Link
          to={routes.home}
          className="theme-heading text-2xl font-black tracking-tight md:text-3xl"
        >
          Saccus
        </Link>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            onClick={handleCycleThemeMode}
            data-test-id="home-theme-switcher"
            aria-label={`Theme: ${THEME_MODE_LABEL[themeMode]}. Click to switch theme.`}
            title={`Theme: ${THEME_MODE_LABEL[themeMode]}`}
            variant="outline"
          >
            <ThemeModeIcon themeMode={themeMode} />
          </Button>
          <Button asChild variant="outline" size="icon">
            <Link
              data-test-id="settings-link"
              to={routes.settings}
              title="Settings"
              aria-label="Settings"
            >
              <Cog6ToothIcon className="h-5 w-5" aria-hidden="true" />
            </Link>
          </Button>
        </div>
      </div>
    </nav>
  );
};

export default AppHeader;
