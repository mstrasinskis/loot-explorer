import type React from 'react';
import { Link } from 'react-router-dom';
import { Cog6ToothIcon, ScaleIcon } from '@heroicons/react/24/outline';
import { routes } from '../../routes';
import { Button } from '../ui/button';

const AppHeader: React.FC = () => {
  return (
    <nav
      data-test-id="app-header"
      className="w-full border-b border-border bg-card transition-colors"
    >
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 md:px-8">
        <Link
          to={routes.home}
          className="theme-heading text-2xl font-black tracking-tight md:text-3xl"
        >
          Loot Explorer
        </Link>
        <div className="flex items-center gap-2">
          <Button asChild variant="outline" size="icon">
            <Link
              data-test-id="decluttering-link"
              to={routes.decluttering}
              title="Decluttering"
              aria-label="Decluttering"
            >
              <ScaleIcon className="h-5 w-5" aria-hidden="true" />
            </Link>
          </Button>
          <Button asChild variant="outline" size="icon">
            <Link
              data-test-id="settings-link"
              to={routes.settings}
              title="Settings"
              aria-label="Settings"
            >
              <Cog6ToothIcon className="h-5 w-5" aria-hidden="true" />
            </Link>
          </Button>
        </div>
      </div>
    </nav>
  );
};

export default AppHeader;
