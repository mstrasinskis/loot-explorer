import { useEffect, useState } from 'react';

/**
 * A ref for an element, and whether the element has come within `rootMargin` of the window. It
 * stays true once it is, so that what it loads stays. Without IntersectionObserver it is true at
 * once.
 */
export const useInView = <T extends Element>(rootMargin = '200px') => {
  const [element, setElement] = useState<T | null>(null);
  const [inView, setInView] = useState(false);

  useEffect(() => {
    if (element === null || inView) return;
    if (!('IntersectionObserver' in window)) {
      setInView(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) setInView(true);
      },
      { rootMargin },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [element, inView, rootMargin]);

  return [setElement, inView] as const;
};
