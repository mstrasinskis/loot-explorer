import type React from 'react';
import { useId } from 'react';
import { Link, useMatch } from 'react-router-dom';
import {
  BrushCleaning,
  Check,
  EllipsisVertical,
  Eraser,
  LayoutGrid,
  type LucideIcon,
  ShoppingCart,
  SlidersVertical,
} from 'lucide-react';
import { useClearConversation } from '../../features/assistant/assistantApi';
import { useBeforeYouBuyCamera } from '../../features/beforeYouBuy/useBeforeYouBuyCamera';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useHideOnScroll } from '../../hooks/useHideOnScroll';
import { cn } from '../../lib/utils';
import { routes } from '../../routes';
import { type Theme, useUserStore } from '../../store';
import { Button } from '../ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '../ui/dropdown-menu';
import BackLinkButton from './BackLinkButton';
import Logo from './Logo';

// The header's height, `h-16`, which the page scrolls past before the header hides.
const HEADER_HEIGHT = 64;

type AppHeaderProps = {
  /** The page's name, after the logo on the desktop. The home page has none. */
  title?: string;
  /**
   * Where an inner page goes back to, and the back button's test ID: the back button stands at
   * the header's left, before the logo on the desktop, and on the phone the title takes the
   * logo's place beside it. A page with a title and no way back is a flow with a Cancel of its
   * own, the capture review: on the phone, its title takes the menu's place.
   */
  back?: { to: string; testId: string };
  /**
   * On the phone, a title of two lines in place of `title` beside the back button: what is open,
   * such as the item of a decluttering session, over where it belongs.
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

/**
 * *Before you buy* in the menu, which opens the camera at once, and with a photo, the feature's
 * page on it. It is checked on the feature's pages, a session's included.
 */
const BeforeYouBuyItem: React.FC<{ onSelect: () => void }> = ({ onSelect }) => {
  const current = useMatch({ path: routes.beforeYouBuy, end: false }) !== null;
  return (
    <DropdownMenuItem
      onSelect={onSelect}
      data-test-id="before-you-buy-menu-item"
      aria-current={current ? 'page' : undefined}
      className={cn(current && 'bg-accent')}
    >
      <ShoppingCart aria-hidden="true" />
      Before you buy
      {current && <Check aria-hidden="true" className="ml-auto" />}
    </DropdownMenuItem>
  );
};

/** *Clear chat* in the menu: the conversation with the assistant goes, after a confirmation. */
const ClearChatItem: React.FC<{ onSelect: () => void }> = ({ onSelect }) => (
  <DropdownMenuItem onSelect={onSelect} data-test-id="clear-chat-menu-item">
    <Eraser aria-hidden="true" />
    Clear chat
  </DropdownMenuItem>
);

const THEMES: readonly { value: Theme; label: string }[] = [
  { value: 'auto', label: 'Auto' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
];

/**
 * The device's theme as a segmented control. Its segments are menu items with the radio role, which
 * is what Radix's radio items are, less their check mark, so the arrow keys reach them like the
 * menu's other items. A choice keeps the menu open, so that the person sees the theme change.
 */
const ThemeRow: React.FC = () => {
  const theme = useUserStore((state) => state.theme);
  const setTheme = useUserStore((state) => state.setTheme);
  const labelId = useId();

  return (
    <div className="flex h-11 items-center justify-between gap-3 pl-3">
      <span id={labelId}>Theme</span>
      <DropdownMenuGroup aria-labelledby={labelId} className="flex rounded-full bg-background p-1">
        {THEMES.map((option) => (
          <DropdownMenuItem
            key={option.value}
            role="menuitemradio"
            aria-checked={option.value === theme}
            onSelect={(event) => {
              event.preventDefault();
              setTheme(option.value);
            }}
            data-test-id={`theme-mode-${option.value}`}
            // The menu's items show their focus as a fill, which the checked segment has already,
            // so the focus outline that they hide comes back for the keyboard. Radix also focuses
            // the item under the pointer, which Chrome counts as visible, hence `not-hover`.
            className="h-9 rounded-full px-3 text-sm font-medium transition-colors duration-150 focus-visible:not-hover:outline-solid aria-checked:bg-primary aria-checked:text-primary-foreground"
          >
            {option.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuGroup>
    </div>
  );
};

/**
 * The header of every page but the start screen: the logo or the way back, and the menu. It sticks
 * to the top of the window, slides away while the person scrolls the page down, and comes back as
 * soon as they scroll up, or when the keyboard's focus reaches it. With reduced motion it fades.
 */
const AppHeader: React.FC<AppHeaderProps> = ({ title, back, phoneTitle }) => {
  const isFlow = title !== undefined && back === undefined;
  // Outside the menu, whose items go when it closes, so that its alert outlives the menu.
  const beforeYouBuyCamera = useBeforeYouBuyCamera();
  // Outside it too, so that the confirmation of the clearing outlives the menu.
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const clearConversation = useClearConversation();
  const hidden = useHideOnScroll(HEADER_HEIGHT);

  const clearChat = async () => {
    const confirmed = await showConfirm({
      title: 'Clear the chat?',
      message: 'The conversation with the assistant goes, on every device. Your things stay.',
      variant: 'danger',
      confirmLabel: 'Clear chat',
    });
    if (!confirmed) return;
    try {
      await clearConversation.mutateAsync();
    } catch (error) {
      void showAlert({
        title: 'Clearing failed',
        message: error instanceof Error ? error.message : 'The chat could not be cleared.',
      });
    }
  };

  return (
    <header
      data-test-id="app-header"
      className={cn(
        'sticky top-0 z-40 flex h-16 shrink-0 items-center justify-between gap-4 bg-background px-6 transition-opacity duration-200 has-focus-visible:translate-y-0 has-focus-visible:opacity-100 motion-safe:transition lg:px-8',
        hidden && '-translate-y-full opacity-0',
      )}
    >
      <div className="flex min-w-0 items-center gap-2">
        {back && (
          <>
            <BackLinkButton to={back.to} testId={back.testId} className="-ml-3" />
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
          <MenuLink to={routes.catalog} icon={LayoutGrid} testId="catalog-link">
            Your things
          </MenuLink>
          <MenuLink to={routes.decluttering} icon={BrushCleaning} testId="decluttering-link">
            Declutter
          </MenuLink>
          {/* The camera opens in the click itself, so that the mobile browser allows it. */}
          <BeforeYouBuyItem onSelect={() => void beforeYouBuyCamera.takePhoto()} />
          <ClearChatItem onSelect={() => void clearChat()} />
          <DropdownMenuSeparator />
          <ThemeRow />
          <MenuLink to={routes.settings} icon={SlidersVertical} testId="settings-link">
            Settings
          </MenuLink>
        </DropdownMenuContent>
      </DropdownMenu>
      {beforeYouBuyCamera.dialogNode}
      {dialogNode}
    </header>
  );
};

export default AppHeader;
