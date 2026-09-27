import type React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeftIcon } from '@heroicons/react/24/outline';
import { useBackOnEscape } from '../../hooks/useBackOnEscape';
import { Button } from '../ui/button';

interface BackLinkButtonProps {
  to?: string;
  testId?: string;
}

const BackLinkButton: React.FC<BackLinkButtonProps> = ({ to, testId }) => {
  useBackOnEscape({ to });

  return (
    <Button asChild variant="ghost">
      <Link to={to || '/'} data-test-id={testId}>
        <ArrowLeftIcon className="h-4 w-4 transition-transform duration-200 group-hover:-translate-x-1" />
        <span className="transition-transform duration-200 group-hover:translate-x-0.5">back</span>
      </Link>
    </Button>
  );
};

export default BackLinkButton;
