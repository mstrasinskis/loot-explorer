import React from 'react'
import { Link, useMatch } from 'react-router-dom'
import { AdjustmentsHorizontalIcon, Cog6ToothIcon, ComputerDesktopIcon, MagnifyingGlassIcon, MoonIcon, SunIcon } from '@heroicons/react/24/outline'
import { useHomeFiltersStore, useUserStore } from '../../store'
import type { ThemeMode } from '../../themeMode'
import { Button } from '../ui/button'
import AppSearchSheet from './AppSearchSheet'

const THEME_MODE_ORDER: ThemeMode[] = ['system', 'light', 'dark']
const THEME_MODE_LABEL: Record<ThemeMode, string> = {
  system: 'System',
  light: 'Light',
  dark: 'Dark',
}

const ThemeModeIcon = ({ themeMode }: { themeMode: ThemeMode }) => {
  if (themeMode === 'light') return <SunIcon className="h-4 w-4" aria-hidden="true" />
  if (themeMode === 'dark') return <MoonIcon className="h-4 w-4" aria-hidden="true" />
  return <ComputerDesktopIcon className="h-4 w-4" aria-hidden="true" />
}

const AppHeader: React.FC = () => {
  const themeMode = useUserStore((state) => state.themeMode)
  const setThemeMode = useUserStore((state) => state.setThemeMode)
  const [isSearchOpen, setIsSearchOpen] = React.useState(false)
  const isHome = useMatch('/')
  const {
    isFiltersCollapsed,
    setFiltersCollapsed,
    deselectedTags,
    deselectedMaterials,
    deselectedColors,
    deselectedSizes,
  } = useHomeFiltersStore()
  const hasActiveFilters =
    deselectedTags.length > 0 ||
    deselectedMaterials.length > 0 ||
    deselectedColors.length > 0 ||
    deselectedSizes.length > 0

  const handleCycleThemeMode = () => {
    const currentIdx = THEME_MODE_ORDER.indexOf(themeMode)
    setThemeMode(THEME_MODE_ORDER[(currentIdx + 1) % THEME_MODE_ORDER.length])
  }

  return (
    <>
      <nav
        data-test-id="app-header"
        className="w-full border-b border-border bg-card"
      >
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 md:px-8">
          <Link to="/" className="theme-heading text-2xl font-black tracking-tight md:text-3xl">
            Saccus
          </Link>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="icon"
              onClick={() => setIsSearchOpen(true)}
              aria-label="Search"
              title="Search"
            >
              <MagnifyingGlassIcon className="h-5 w-5" aria-hidden="true" />
            </Button>
            {isHome && (
              <Button
                type="button"
                variant="outline"
                size="icon"
                onClick={() => setFiltersCollapsed(!isFiltersCollapsed)}
                data-test-id="home-filters-toggle"
                data-filters-active={hasActiveFilters ? 'true' : 'false'}
                aria-expanded={!isFiltersCollapsed}
                aria-haspopup="dialog"
                aria-controls="home-filters-drawer"
                aria-label={isFiltersCollapsed ? 'Open filters' : 'Close filters'}
                title="Filters"
              >
                <AdjustmentsHorizontalIcon className="h-5 w-5" aria-hidden="true" />
              </Button>
            )}
            <Button type="button"
              onClick={handleCycleThemeMode}
              data-test-id="home-theme-switcher"
              aria-label={`Theme: ${THEME_MODE_LABEL[themeMode]}. Click to switch theme.`}
              title={`Theme: ${THEME_MODE_LABEL[themeMode]}`}
              variant="outline">
              <ThemeModeIcon themeMode={themeMode} />
            </Button>
            <Button asChild variant="outline" size="icon">
              <Link
                data-test-id="settings-link"
                to="/settings"
                title="Settings"
                aria-label="Settings"
              >
                <Cog6ToothIcon className="h-5 w-5" aria-hidden="true" />
              </Link>
            </Button>
          </div>
        </div>
      </nav>
      <AppSearchSheet open={isSearchOpen} onClose={() => setIsSearchOpen(false)} />
    </>
  )
}

export default AppHeader
