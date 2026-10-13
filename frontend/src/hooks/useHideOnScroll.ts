import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';

// What the person scrolls with. A scroll that follows none of them within INPUT_WINDOW_MS is the
// page's own, such as a chat's to its latest turn.
const SCROLL_INPUTS = ['wheel', 'touchmove', 'keydown', 'pointerdown'] as const;
// Long enough for the scroll that a key or a flick sets going.
const INPUT_WINDOW_MS = 1000;

/**
 * Whether the header is hidden: the person scrolled the window down past `offset`, the header's
 * height, and has not scrolled up since. Back within `offset` of the top, or on a new page, it
 * shows again, and the page's own scrolls, such as a chat's to its latest turn, change nothing.
 */
export const useHideOnScroll = (offset: number): boolean => {
  const { key } = useLocation();
  const [hidden, setHidden] = useState(false);

  // biome-ignore lint/correctness/useExhaustiveDependencies: a new page starts with the header shown
  useEffect(() => {
    setHidden(false);
    let lastY = window.scrollY;
    let lastInput = Number.NEGATIVE_INFINITY;
    const onInput = () => {
      lastInput = performance.now();
    };
    const onScroll = () => {
      const y = window.scrollY;
      // Safari's bounce past either end says nothing about the direction.
      if (y < 0 || y > document.documentElement.scrollHeight - window.innerHeight) return;
      if (y <= offset) {
        setHidden(false);
      } else if (performance.now() - lastInput < INPUT_WINDOW_MS && y !== lastY) {
        setHidden(y > lastY);
      }
      lastY = y;
    };
    for (const type of SCROLL_INPUTS) window.addEventListener(type, onInput, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      for (const type of SCROLL_INPUTS) window.removeEventListener(type, onInput);
      window.removeEventListener('scroll', onScroll);
    };
  }, [key, offset]);

  return hidden;
};
