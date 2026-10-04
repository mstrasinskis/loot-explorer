import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeftIcon } from '@heroicons/react/24/outline';
import { Button } from '../ui/button';

interface BackLinkButtonProps {
  to: string;
  testId?: string;
}

/** The "back" link of a page. Escape follows it too, unless a field has the focus. */
const BackLinkButton: React.FC<BackLinkButtonProps> = ({ to, testId }) => {
  const navigate = useNavigate();

  React.useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      // A dialog that Escape closes prevents the default first.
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
    <Button asChild variant="ghost">
      <Link to={to} data-test-id={testId}>
        <ArrowLeftIcon className="h-4 w-4 transition-transform duration-200 group-hover:-translate-x-1" />
        <span className="transition-transform duration-200 group-hover:translate-x-0.5">back</span>
      </Link>
    </Button>
  );
};

export default BackLinkButton;
