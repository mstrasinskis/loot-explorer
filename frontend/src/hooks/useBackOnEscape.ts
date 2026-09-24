import { useEffect, useEffectEvent } from 'react';
import { useNavigate } from 'react-router-dom';

interface UseBackOnEscapeOptions {
  enabled?: boolean;
  onBack?: () => void;
  to?: string;
}

const isEditableElement = (element: Element | null): boolean => {
  if (!element) return false;

  if (
    element instanceof HTMLInputElement ||
    element instanceof HTMLTextAreaElement ||
    element instanceof HTMLSelectElement
  ) {
    return true;
  }

  if (element instanceof HTMLElement && element.isContentEditable) {
    return true;
  }

  return element.closest('[contenteditable]:not([contenteditable="false"])') !== null;
};

export const useBackOnEscape = ({
  enabled = true,
  onBack,
  to = '/',
}: UseBackOnEscapeOptions = {}) => {
  const navigate = useNavigate();

  const handleBack = useEffectEvent(() => {
    if (onBack) {
      onBack();
      return;
    }

    navigate(to);
  });

  useEffect(() => {
    if (!enabled) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (
        event.key !== 'Escape' ||
        event.defaultPrevented ||
        event.repeat ||
        event.isComposing ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey ||
        event.shiftKey
      ) {
        return;
      }

      if (isEditableElement(document.activeElement)) {
        return;
      }

      event.preventDefault();
      handleBack();
    };

    window.addEventListener('keydown', handleKeyDown);

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [enabled]);
};
