import { useEffect, useRef, useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter as Router, Routes, Route, Link, useNavigate } from 'react-router-dom'
import { ArrowUpIcon, CameraIcon, ComputerDesktopIcon, MoonIcon, PencilSquareIcon, SunIcon, WrenchScrewdriverIcon } from '@heroicons/react/24/outline'
import Settings from './components/Settings'
import AddItemForm from './components/AddItemForm'
import CapturePreview from './components/CapturePreview'
import ItemDetail from './components/ItemDetail'
import EditItem from './components/EditItem'
import HomeItemList from './components/HomeItemList'
import BackLinkButton from './components/BackLinkButton'
import { useCamera } from './hooks/useCamera'
import { useBackOnEscape } from './hooks/useBackOnEscape'
import { useNetworkStatus } from './hooks/useNetworkStatus'
import { useThemeController } from './hooks/useThemeController'
import { useUserStore } from './store'
import type { ThemeMode } from './themeMode'
import { fileToDataUrl, resizeImage } from './utils/imageUtils'

const queryClient = new QueryClient()
const TOP_OFFSET_TO_SHOW_CONTROLS = 24
const SCROLL_TOP_BUTTON_THRESHOLD = 320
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
  const isOnline = useNetworkStatus()
  const themeMode = useUserStore((state) => state.themeMode)
  const setThemeMode = useUserStore((state) => state.setThemeMode)
  const [isBottomBarVisible, setIsBottomBarVisible] = useState(true)
  const [isScrollTopButtonVisible, setIsScrollTopButtonVisible] = useState(false)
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

  const handleStartCapture = async () => {
    try {
      // Keep capture in direct click path for mobile browser camera permissions.
      const file = await capturePhoto()
      if (!file) return

      const sourcePhoto = await fileToDataUrl(file)
      const photoPreview = await resizeImage(sourcePhoto)
      navigate('/capture', { state: { photoPreview, sourcePhoto } })
    } catch (err) {
      console.error('Capture start error:', err)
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

  return (
    <div data-test-id="home-main-block" className="theme-page min-h-screen p-4 pb-24 md:p-8 md:pb-24">
      <div className="max-w-6xl mx-auto space-y-8">
        <div className="flex justify-end">
          <button
            type="button"
            onClick={handleCycleThemeMode}
            data-test-id="home-theme-switcher"
            aria-label={`Theme: ${HOME_THEME_MODE_LABEL_BY_VALUE[themeMode]}. Click to switch theme.`}
            title={`Theme: ${HOME_THEME_MODE_LABEL_BY_VALUE[themeMode]}`}
            className="theme-button-secondary inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold shadow-sm transition-all active:scale-95"
          >
            <ThemeModeIcon themeMode={themeMode} />
            <span>{HOME_THEME_MODE_LABEL_BY_VALUE[themeMode]}</span>
          </button>
        </div>
        <main className="space-y-8">
          <HomeItemList />
        </main>
      </div>

      <div
        className={`fixed bottom-4 left-1/2 z-40 -translate-x-1/2 transition-opacity duration-200 ${
          isBottomBarVisible
            ? 'translate-y-0 opacity-100 pointer-events-auto'
            : 'translate-y-[220%] opacity-0 pointer-events-none'
        }`}
      >
        <div className="rounded-full border border-slate-200 bg-white/95 backdrop-blur-sm shadow-lg p-1.5 flex items-center gap-1.5 dark:border-slate-700 dark:bg-slate-900/95">
          <button
            onClick={handleStartCapture}
            disabled={!isOnline}
            title="Add by Photo"
            aria-label="Add by Photo"
            className="h-10 w-10 bg-blue-600 hover:bg-blue-700 text-white rounded-full transition-all active:scale-95 disabled:bg-slate-200 disabled:text-slate-400 disabled:cursor-not-allowed disabled:hover:bg-slate-200 disabled:active:scale-100 flex items-center justify-center"
          >
            <CameraIcon className="h-5 w-5" aria-hidden="true" />
          </button>
          <Link
            to="/add-item"
            data-test-id="add-manually-link"
            title="Add Manually"
            aria-label="Add Manually"
            className="theme-button-secondary h-10 w-10 rounded-full transition-all active:scale-95 flex items-center justify-center"
          >
            <PencilSquareIcon className="h-5 w-5" aria-hidden="true" />
          </Link>
          <Link
            data-test-id="settings-link"
            to="/settings"
            title="Settings"
            aria-label="Settings"
            className="theme-button-secondary h-10 w-10 rounded-full transition-all active:scale-95 flex items-center justify-center"
          >
            <WrenchScrewdriverIcon className="h-5 w-5" aria-hidden="true" />
          </Link>
        </div>
      </div>

      <div
        className={`fixed bottom-4 right-4 z-40 transition-all duration-200 ${
          isScrollTopButtonVisible
            ? 'translate-y-0 opacity-100 pointer-events-auto'
            : 'translate-y-3 opacity-0 pointer-events-none'
        }`}
      >
        <button
          type="button"
          onClick={handleScrollToTop}
          data-test-id="home-scroll-top-button"
          aria-label="Scroll to top"
          title="Scroll to top"
          className="h-10 w-10 rounded-full border border-slate-200 bg-white/95 text-slate-600 shadow-lg backdrop-blur-sm transition-all hover:-translate-y-0.5 hover:bg-white hover:text-slate-900 active:scale-95 flex items-center justify-center dark:border-slate-700 dark:bg-slate-900/95 dark:text-slate-300 dark:hover:bg-slate-900 dark:hover:text-slate-100"
        >
          <ArrowUpIcon className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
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

const AddItemWrapper = () => {
  useBackOnEscape()

  return (
    <div className="theme-page min-h-screen p-4 md:p-8">
      <div className="max-w-4xl mx-auto">
        <Link to="/" className="mb-6 inline-flex items-center gap-2 font-semibold text-blue-600 hover:underline dark:text-blue-400">
          <span>←</span> Back Home
        </Link>
        <AddItemForm />
      </div>
    </div>
  )
}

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

export default App
