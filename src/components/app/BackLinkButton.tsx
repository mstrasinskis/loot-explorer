import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeftIcon } from '@heroicons/react/24/outline';
import { useBackOnEscape } from '../../hooks/useBackOnEscape';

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
      <button
        type="button"
        onClick={onClick}
        data-test-id={testId}
        className="group inline-flex h-10 items-center gap-2 rounded-xl px-4 font-bold text-slate-600 transition-all duration-200 hover:bg-slate-100 hover:text-slate-900 hover:shadow-sm dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
      >
        {content}
      </button>
    );
  }

  return (
    <Link
      to={to || '/'}
      data-test-id={testId}
      className="group inline-flex h-10 items-center gap-2 rounded-xl px-4 font-bold text-slate-600 transition-all duration-200 hover:bg-slate-100 hover:text-slate-900 hover:shadow-sm dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
    >
      {content}
    </Link>
  );
};

export default BackLinkButton;
