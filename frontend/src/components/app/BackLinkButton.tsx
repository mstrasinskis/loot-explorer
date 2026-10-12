import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ChevronLeft } from 'lucide-react';
import { Button } from '../ui/button';

interface BackLinkButtonProps {
  to: string;
  testId?: string;
  className?: string;
}

/** The "back" link of a page. Escape follows it too, unless a field has the focus. */
const BackLinkButton: React.FC<BackLinkButtonProps> = ({ to, testId, className }) => {
  const navigate = useNavigate();

  React.useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      // A dialog or a menu that Escape closes prevents the default first.
      if (event.key !== 'Escape' || event.defaultPrevented) return;
      const active = document.activeElement;
      if (
        active instanceof HTMLInputElement ||
        active instanceof HTMLTextAreaElement ||
        active instanceof HTMLSelectElement
      ) {
        return;
      }
      event.preventDefault();
      navigate(to);
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [navigate, to]);

  return (
    <Button asChild variant="ghost" size="icon" className={className}>
      <Link to={to} data-test-id={testId} aria-label="Back">
        <ChevronLeft aria-hidden="true" className="size-6" />
      </Link>
    </Button>
  );
};

export default BackLinkButton;
