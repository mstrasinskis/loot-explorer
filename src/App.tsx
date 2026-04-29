import { useEffect, useRef, useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter as Router, Routes, Route, Link, useNavigate } from 'react-router-dom'
import { ArrowUpIcon, CameraIcon, Cog6ToothIcon, ComputerDesktopIcon, MoonIcon, PencilSquareIcon, PlusIcon, SunIcon } from '@heroicons/react/24/outline'
import Settings from './components/settings/Settings'
import AddItemForm from './components/item/AddItemForm'
import CapturePreview from './components/capture/CapturePreview'
import ItemDetail from './components/item/ItemDetail'
import EditItem from './components/item/EditItem'
import HomeItemList from './components/home/HomeItemList'
import ItemStatistics from './components/statistics/ItemStatistics'
import BackLinkButton from './components/app/BackLinkButton'
import { useAppDialog } from './hooks/useAppDialog'
import { useCamera } from './hooks/useCamera'
import { useNetworkStatus } from './hooks/useNetworkStatus'
import { useThemeController } from './hooks/useThemeController'
import { useUserStore } from './store'
import type { ThemeMode } from './themeMode'
import { fileToDataUrl, resizeImage } from './utils/imageUtils'
import { Button } from './components/ui/button'

const queryClient = new QueryClient()
const TOP_OFFSET_TO_SHOW_CONTROLS = 24
const SCROLL_TOP_BUTTON_THRESHOLD = 320
const ADD_MENU_AUTO_COLLAPSE_MS = 10_000
const HOME_THEME_MODE_ORDER: ThemeMode[] = ['system', 'light', 'dark']
const HOME_THEME_MODE_LABEL_BY_VALUE: Record<ThemeMode, string> = {
  system: 'System',
  light: 'Light',
  dark: 'Dark',
}

const ThemeModeIcon = ({ themeMode }: { themeMode: ThemeMode }) => {
  if (themeMode === 'light') {
    return <SunIcon className="h-4 w-4" aria-hidden="true" />
  }

  if (themeMode === 'dark') {
    return <MoonIcon className="h-4 w-4" aria-hidden="true" />
  }

  return <ComputerDesktopIcon className="h-4 w-4" aria-hidden="true" />
}

const Home = () => {
  const navigate = useNavigate()
  const { capturePhoto } = useCamera()
  const { dialogNode, showAlert } = useAppDialog()
  const isOnline = useNetworkStatus()
  const themeMode = useUserStore((state) => state.themeMode)
  const setThemeMode = useUserStore((state) => state.setThemeMode)
  const [isBottomBarVisible, setIsBottomBarVisible] = useState(true)
  const [isScrollTopButtonVisible, setIsScrollTopButtonVisible] = useState(false)
  const [isAddMenuExpanded, setIsAddMenuExpanded] = useState(false)
  const lastScrollYRef = useRef(0)

  useEffect(() => {
    const handleScroll = () => {
      const currentScrollY = window.scrollY || 0
      const previousScrollY = lastScrollYRef.current

      setIsScrollTopButtonVisible(currentScrollY > SCROLL_TOP_BUTTON_THRESHOLD)

      if (currentScrollY <= TOP_OFFSET_TO_SHOW_CONTROLS) {
        setIsBottomBarVisible(true)
      } else if (currentScrollY < previousScrollY) {
        setIsBottomBarVisible(true)
      } else if (currentScrollY > previousScrollY) {
        setIsBottomBarVisible(false)
      }

      lastScrollYRef.current = currentScrollY
    }

    lastScrollYRef.current = window.scrollY || 0
    setIsScrollTopButtonVisible(lastScrollYRef.current > SCROLL_TOP_BUTTON_THRESHOLD)
    window.addEventListener('scroll', handleScroll, { passive: true })
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  useEffect(() => {
    if (!isAddMenuExpanded) {
      return
    }

    const timeoutId = window.setTimeout(() => {
      setIsAddMenuExpanded(false)
    }, ADD_MENU_AUTO_COLLAPSE_MS)

    return () => window.clearTimeout(timeoutId)
  }, [isAddMenuExpanded])

  const handleStartCapture = async () => {
    try {
      // Keep capture in direct click path for mobile browser camera permissions.
      const file = await capturePhoto()
      if (!file) return

      const sourcePhoto = await fileToDataUrl(file)
      const photoPreview = await resizeImage(sourcePhoto)
      setIsAddMenuExpanded(false)
      navigate('/capture', { state: { photoPreview, sourcePhoto } })
    } catch (err) {
      console.error('Capture start error:', err)
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      })
    }
  }

  const handleScrollToTop = () => {
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleCycleThemeMode = () => {
    const currentThemeModeIndex = HOME_THEME_MODE_ORDER.indexOf(themeMode)
    const nextThemeModeIndex = (currentThemeModeIndex + 1) % HOME_THEME_MODE_ORDER.length
    setThemeMode(HOME_THEME_MODE_ORDER[nextThemeModeIndex])
  }

  const headerActions = (
    <div className="flex items-center gap-2">
      <Button
        type="button"
        variant="secondary"
        onClick={handleCycleThemeMode}
        data-test-id="home-theme-switcher"
        aria-label={`Theme: ${HOME_THEME_MODE_LABEL_BY_VALUE[themeMode]}. Click to switch theme.`}
        title={`Theme: ${HOME_THEME_MODE_LABEL_BY_VALUE[themeMode]}`}
        className="theme-button-secondary inline-flex h-10 items-center gap-2 rounded-full border border-slate-200/70 px-3 text-sm font-semibold shadow-sm transition-all active:scale-95 dark:border-slate-700/70"
      >
        <ThemeModeIcon themeMode={themeMode} />
      </Button>
      <Button
        asChild
        variant="secondary"
        className="theme-button-secondary h-10 w-10 rounded-full border border-slate-200/70 shadow-sm transition-all active:scale-95 flex items-center justify-center dark:border-slate-700/70"
      >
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
  )

  return (
    <div data-test-id="home-main-block" className="theme-page min-h-screen pb-24">
      <main>
        <HomeItemList headerActions={headerActions} />
      </main>

      <div
        className={`fixed bottom-4 left-1/2 z-40 -translate-x-1/2 transition-opacity duration-200 ${
          isBottomBarVisible
            ? 'translate-y-0 opacity-100 pointer-events-auto'
            : 'translate-y-[220%] opacity-0 pointer-events-none'
        }`}
      >
        <div
          data-test-id="home-add-action-bar"
          data-expanded={isAddMenuExpanded}
          className={`rounded-full border border-white/60 bg-white/55 p-1.5 shadow-xl shadow-slate-900/10 backdrop-blur-xl flex items-center gap-1.5 dark:border-slate-700/70 dark:bg-slate-950/55 dark:shadow-black/30 transition-all duration-300 ease-out ${
            isAddMenuExpanded ? 'min-w-[7rem]' : 'min-w-[3.875rem]'
          }`}
        >
          {isAddMenuExpanded ? (
            <div className="flex items-center gap-1.5 motion-safe:animate-[add-actions-in_180ms_ease-out]">
              <Button
                onClick={handleStartCapture}
                disabled={!isOnline}
                title="Add by Photo"
                aria-label="Add by Photo"
                data-test-id="add-by-photo-button"
                className="h-[50px] w-[50px] bg-blue-600 hover:bg-blue-700 text-white rounded-full transition-all active:scale-95 disabled:bg-slate-200 disabled:text-slate-400 disabled:cursor-not-allowed disabled:hover:bg-slate-200 disabled:active:scale-100 flex items-center justify-center"
              >
                <CameraIcon className="h-6 w-6" aria-hidden="true" />
              </Button>
              <Button
                asChild
                variant="secondary"
                className="theme-button-secondary h-[50px] w-[50px] rounded-full transition-all active:scale-95 flex items-center justify-center"
              >
                <Link
                  to="/add-item"
                  data-test-id="add-manually-link"
                  title="Add Manually"
                  aria-label="Add Manually"
                  onClick={() => setIsAddMenuExpanded(false)}
                >
                  <PencilSquareIcon className="h-6 w-6" aria-hidden="true" />
                </Link>
              </Button>
            </div>
          ) : (
            <Button
              type="button"
              onClick={() => setIsAddMenuExpanded(true)}
              data-test-id="home-add-menu-button"
              title="Add Item"
              aria-label="Add Item"
              aria-expanded={isAddMenuExpanded}
              className="h-[50px] w-[50px] bg-blue-600 hover:bg-blue-700 text-white rounded-full transition-all duration-200 active:scale-95 flex items-center justify-center shadow-sm shadow-blue-200 dark:shadow-none"
            >
              <PlusIcon className="h-6 w-6 transition-transform duration-300" aria-hidden="true" />
            </Button>
          )}
        </div>
      </div>

      <div
        className={`fixed bottom-4 right-4 z-40 transition-all duration-200 ${
          isScrollTopButtonVisible
            ? 'translate-y-0 opacity-100 pointer-events-auto'
            : 'translate-y-3 opacity-0 pointer-events-none'
        }`}
      >
        <Button
          type="button"
          variant="outline"
          onClick={handleScrollToTop}
          data-test-id="home-scroll-top-button"
          aria-label="Scroll to top"
          title="Scroll to top"
          className="h-10 w-10 rounded-full border border-slate-200 bg-white/95 text-slate-600 shadow-lg backdrop-blur-sm transition-all hover:-translate-y-0.5 hover:bg-white hover:text-slate-900 active:scale-95 flex items-center justify-center dark:border-slate-700 dark:bg-slate-900/95 dark:text-slate-300 dark:hover:bg-slate-900 dark:hover:text-slate-100"
        >
          <ArrowUpIcon className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>
      {dialogNode}
    </div>
  )
}

function App() {
  useThemeController()

  return (
    <QueryClientProvider client={queryClient}>
      <Router>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/settings" element={<SettingsWrapper />} />
          <Route path="/add-item" element={<AddItemWrapper />} />
          <Route path="/capture" element={<CapturePreview />} />
          <Route path="/item/:id" element={<ItemDetailWrapper />} />
          <Route path="/edit/:id" element={<EditItemWrapper />} />
          <Route path="/statistics" element={<ItemStatisticsWrapper />} />
        </Routes>
      </Router>
    </QueryClientProvider>
  )
}

const SettingsWrapper = () => (
  <div className="theme-page min-h-screen p-4 md:p-8">
    <div className="max-w-4xl mx-auto space-y-8">
      <BackLinkButton to="/" testId="settings-back-home-link" />
      <Settings />
    </div>
  </div>
)

const AddItemWrapper = () => (
  <div className="theme-page min-h-screen p-4 md:p-8">
    <div className="max-w-4xl mx-auto">
      <AddItemForm />
    </div>
  </div>
)

const ItemDetailWrapper = () => (
  <div className="theme-page min-h-screen p-4 md:p-8">
    <ItemDetail />
  </div>
)

const EditItemWrapper = () => (
  <div className="theme-page min-h-screen p-4 md:p-8">
    <EditItem />
  </div>
)

const ItemStatisticsWrapper = () => (
  <div className="theme-page min-h-screen">
    <ItemStatistics />
  </div>
)

export default App
