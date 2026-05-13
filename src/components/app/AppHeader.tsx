import type React from 'react';
import { Link } from 'react-router-dom';
import {
  Cog6ToothIcon,
  ComputerDesktopIcon,
  MagnifyingGlassIcon,
  MoonIcon,
  SunIcon,
} from '@heroicons/react/24/outline';
import { Shovel } from 'lucide-react';
import { useHomeFiltersStore, useUserStore } from '../../store';
import type { ThemeMode } from '../../themeMode';
import { routes } from '../../routes';
import { Button } from '../ui/button';
import { Toggle } from '../ui/toggle';
import AppSearchSheet from './AppSearchSheet';

const GRAVEYARD_BG_SHOVEL_KEYS = Array.from({ length: 14 }, (_, i) => i);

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
  const { isSearchOpen, setSearchOpen, isGraveyardMode, setGraveyardMode } = useHomeFiltersStore();

  const handleCycleThemeMode = () => {
    const currentIdx = THEME_MODE_ORDER.indexOf(themeMode);
    setThemeMode(THEME_MODE_ORDER[(currentIdx + 1) % THEME_MODE_ORDER.length]);
  };

  return (
    <>
      <nav
        data-test-id="app-header"
        className={
          isGraveyardMode
            ? 'relative w-full overflow-hidden border-b border-[#5C3A1E] bg-[#2C1A0E] transition-colors'
            : 'relative w-full overflow-hidden border-b border-border bg-card transition-colors'
        }
      >
        {isGraveyardMode && (
          <div
            className="pointer-events-none absolute inset-0 flex items-center justify-around opacity-[0.07]"
            aria-hidden="true"
          >
            {GRAVEYARD_BG_SHOVEL_KEYS.map((n) => (
              <Shovel key={n} className="-rotate-45 h-8 w-8 text-amber-100" />
            ))}
          </div>
        )}
        <div className="relative mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 md:px-8">
          <Link
            to={routes.home}
            className={
              isGraveyardMode
                ? 'text-2xl font-black tracking-tight text-[#D4A574] md:text-3xl'
                : 'theme-heading text-2xl font-black tracking-tight md:text-3xl'
            }
          >
            Saccus
          </Link>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="icon"
              onClick={() => setSearchOpen(true)}
              aria-label="Search"
              title="Search"
            >
              <MagnifyingGlassIcon className="h-5 w-5" aria-hidden="true" />
            </Button>
            <Toggle
              pressed={isGraveyardMode}
              onPressedChange={setGraveyardMode}
              variant="outline"
              size="icon"
              aria-label={isGraveyardMode ? 'Leave the Graveyard!' : 'To the Graveyard!'}
              title={isGraveyardMode ? 'Leave the Graveyard!' : 'To the Graveyard!'}
              data-test-id="graveyard-mode-toggle"
            >
              <Shovel className="h-4 w-4" aria-hidden="true" />
            </Toggle>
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
      <AppSearchSheet open={isSearchOpen} onClose={() => setSearchOpen(false)} />
    </>
  );
};

export default AppHeader;
