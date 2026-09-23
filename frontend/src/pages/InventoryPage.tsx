import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowUpIcon, PlusIcon } from '@heroicons/react/24/outline';
import AppHeader from '../components/app/AppHeader';
import HomeItemList from '../features/home';
import { useAppDialog } from '../hooks/useAppDialog';
import { useCamera } from '../hooks/useCamera';
import { useNetworkStatus } from '../hooks/useNetworkStatus';
import { fileToDataUrl, resizeImage } from '../utils/imageUtils';
import { Button } from '../components/ui/button';
import { routes } from '../routes';

const TOP_OFFSET_TO_SHOW_CONTROLS = 24;
const SCROLL_TOP_BUTTON_THRESHOLD = 320;

export default function InventoryPage() {
  const navigate = useNavigate();
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert } = useAppDialog();
  const isOnline = useNetworkStatus();
  const [isBottomBarVisible, setIsBottomBarVisible] = useState(true);
  const [isScrollTopButtonVisible, setIsScrollTopButtonVisible] = useState(false);
  const lastScrollYRef = useRef(0);

  useEffect(() => {
    const handleScroll = () => {
      const currentScrollY = window.scrollY || 0;
      const previousScrollY = lastScrollYRef.current;

      setIsScrollTopButtonVisible(currentScrollY > SCROLL_TOP_BUTTON_THRESHOLD);

      if (currentScrollY <= TOP_OFFSET_TO_SHOW_CONTROLS) {
        setIsBottomBarVisible(true);
      } else if (currentScrollY < previousScrollY) {
        setIsBottomBarVisible(true);
      } else if (currentScrollY > previousScrollY) {
        setIsBottomBarVisible(false);
      }

      lastScrollYRef.current = currentScrollY;
    };

    lastScrollYRef.current = window.scrollY || 0;
    setIsScrollTopButtonVisible(lastScrollYRef.current > SCROLL_TOP_BUTTON_THRESHOLD);
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  const handleStartCapture = async () => {
    try {
      // Keep capture in direct click path for mobile browser camera permissions.
      const file = await capturePhoto();
      if (!file) return;

      const sourcePhoto = await fileToDataUrl(file);
      const photoPreview = await resizeImage(sourcePhoto);
      navigate(routes.inventoryCapture, { state: { photoPreview, sourcePhoto } });
    } catch (err) {
      console.error('Capture start error:', err);
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      });
    }
  };

  const handleScrollToTop = () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div data-test-id="home-main-block" className="theme-page min-h-screen pb-24">
      <AppHeader />
      <main>
        <HomeItemList />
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
          className="rounded-full border border-white/60 bg-white/55 p-1.5 shadow-xl shadow-slate-900/10 backdrop-blur-xl flex items-center gap-1.5 dark:border-slate-700/70 dark:bg-slate-950/55 dark:shadow-black/30"
        >
          <Button
            type="button"
            onClick={handleStartCapture}
            disabled={!isOnline}
            data-test-id="home-add-menu-button"
            title="Add Item"
            aria-label="Add Item"
            className="h-[50px] w-[50px] bg-blue-600 hover:bg-blue-700 text-white rounded-full transition-all duration-200 active:scale-95 flex items-center justify-center shadow-sm shadow-blue-200 dark:shadow-none"
          >
            <PlusIcon className="h-6 w-6" aria-hidden="true" />
          </Button>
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
          onClick={handleScrollToTop}
          data-test-id="home-scroll-top-button"
          aria-label="Scroll to top"
          title="Scroll to top"
          variant="outline"
          size="icon"
        >
          <ArrowUpIcon className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>
      {dialogNode}
    </div>
  );
}
