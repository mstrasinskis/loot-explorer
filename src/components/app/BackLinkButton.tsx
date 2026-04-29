import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeftIcon } from '@heroicons/react/24/outline';
import { useBackOnEscape } from '../../hooks/useBackOnEscape';
import { Button } from '../ui/button';

interface BackLinkButtonProps {
  to?: string;
  onClick?: () => void;
  testId?: string;
}

const BackLinkButton: React.FC<BackLinkButtonProps> = ({ to, onClick, testId }) => {
  useBackOnEscape({ onBack: onClick, to });

  const content = (
    <>
      <ArrowLeftIcon className="h-4 w-4 transition-transform duration-200 group-hover:-translate-x-1" />
      <span className="transition-transform duration-200 group-hover:translate-x-0.5">back</span>
    </>
  );

  if (onClick) {
    return (
      <Button type="button"
        onClick={onClick}
        data-test-id={testId}
        variant="ghost">
        {content}
      </Button>
    );
  }

  return (
    <Button asChild
      variant="ghost">
      <Link
        to={to || '/'}
        data-test-id={testId}
      >
        {content}
      </Link>
    </Button>
  );
};

export default BackLinkButton;
