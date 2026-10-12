import type React from 'react';
import { Link, useMatch } from 'react-router-dom';
import {
  BrushCleaning,
  Check,
  EllipsisVertical,
  type LucideIcon,
  SlidersVertical,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { routes } from '../../routes';
import { Button } from '../ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '../ui/dropdown-menu';
import BackLinkButton from './BackLinkButton';
import Logo from './Logo';

type AppHeaderProps = {
  /** The page's name, after the logo on the desktop. The home page has none. */
  title?: string;
  /**
   * Where an inner page goes back to, and the back button's test ID: on the phone, the back
   * button and the title take the logo's place. A page with a title and no way back is a flow
   * with a Cancel of its own, the capture review: on the phone, its title takes the menu's place.
   */
  back?: { to: string; testId: string };
  /**
   * On the phone, a title of two lines in place of `title` beside the back button: what is open,
   * such as a decluttering group, over where it belongs.
   */
  phoneTitle?: { title: string; detail: string };
};

type MenuLinkProps = {
  to: string;
  icon: LucideIcon;
  testId: string;
  children: string;
};

/** A page in the menu. The current one, a decluttering session's page included, is checked. */
const MenuLink: React.FC<MenuLinkProps> = ({ to, icon: Icon, testId, children }) => {
  const current = useMatch({ path: to, end: false }) !== null;
  return (
    <DropdownMenuItem asChild className={cn(current && 'bg-accent')}>
      <Link to={to} data-test-id={testId} aria-current={current ? 'page' : undefined}>
        <Icon aria-hidden="true" />
        {children}
        {current && <Check aria-hidden="true" className="ml-auto" />}
      </Link>
    </DropdownMenuItem>
  );
};

/** The header of every page but the start screen: the logo or the way back, and the menu. */
const AppHeader: React.FC<AppHeaderProps> = ({ title, back, phoneTitle }) => {
  const isFlow = title !== undefined && back === undefined;

  return (
    <header
      data-test-id="app-header"
      className="flex h-16 shrink-0 items-center justify-between gap-4 px-6 lg:px-8"
    >
      <div className="flex min-w-0 items-center gap-2">
        {back && (
          <>
            <BackLinkButton to={back.to} testId={back.testId} className="-ml-3 lg:hidden" />
            {phoneTitle ? (
              <div className="min-w-0 lg:hidden">
                <p className="truncate font-heading text-xl font-medium">{phoneTitle.title}</p>
                <p className="truncate text-sm text-muted-foreground">{phoneTitle.detail}</p>
              </div>
            ) : (
              <p className="truncate font-heading text-2xl font-medium lg:hidden">{title}</p>
            )}
          </>
        )}
        <Link
          to={routes.home}
          data-test-id="app-logo-link"
          className={cn('flex min-w-0', back && 'max-lg:hidden')}
        >
          <Logo tagline={title === undefined} />
        </Link>
        {title !== undefined && (
          <p className="flex shrink-0 items-center gap-2 text-muted-foreground max-lg:hidden">
            <span aria-hidden="true">/</span>
            {title}
          </p>
        )}
      </div>
      {isFlow && <p className="shrink-0 text-muted-foreground lg:hidden">{title}</p>}
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Menu"
            data-test-id="app-menu-button"
            className={cn('-mr-3', isFlow && 'max-lg:hidden')}
          >
            <EllipsisVertical aria-hidden="true" className="size-6" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <MenuLink to={routes.decluttering} icon={BrushCleaning} testId="decluttering-link">
            Declutter
          </MenuLink>
          <DropdownMenuSeparator />
          <MenuLink to={routes.settings} icon={SlidersVertical} testId="settings-link">
            Settings
          </MenuLink>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
};

export default AppHeader;
