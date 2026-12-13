import type React from 'react';
import { useEffect, useMemo, useState } from 'react';
import { ArrowDownUp, type LucideIcon, Search } from 'lucide-react';
import { Link, Outlet, useMatch, useSearchParams } from 'react-router-dom';
import AppHeader from '../../components/app/AppHeader';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '../../components/ui/dropdown-menu';
import { Input } from '../../components/ui/input';
import { ITEM_CATEGORY_LABELS, type ItemCategory } from '../../item/itemCategory';
import { ITEM_MARK_WORDS, type ItemMark } from '../../item/itemMark';
import { itemPictureUrl } from '../../item/itemApi';
import { formatItemQuantity } from '../../item/itemQuantity';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { cn } from '../../lib/utils';
import { itemLocationState, routes } from '../../routes';
import CaptureButton from '../capture/CaptureButton';
import { CATEGORY_ICONS } from '../inventory/categoryIcons';
import {
  CATALOG_SORTS,
  type CatalogSort,
  type CatalogView,
  catalogViewParams,
  categoryCounts,
  markCounts,
  readCatalogView,
  viewItems,
} from './catalogView';

// Three columns on the phone, and more as the page widens, or narrows beside an open thing.
const GRID_CLASS =
  'grid grid-cols-3 gap-x-3 gap-y-4 @md:grid-cols-4 @xl:grid-cols-5 @3xl:grid-cols-6 @5xl:grid-cols-8 lg:gap-y-3';

const TILE_CLASS =
  'aspect-square w-full rounded-2xl transition duration-150 group-hover:brightness-95 group-aria-[current=true]:outline-2 group-aria-[current=true]:outline-offset-2 group-aria-[current=true]:outline-primary';

type CatalogTileProps = {
  item: Item;
  /** The things on the page, in order, for the arrows of the thing's card. */
  itemIds: string[];
  isOpen: boolean;
  /** With a thing open, a tile replaces it, so that closing the thing goes back to the page. */
  replace: boolean;
};

/**
 * A thing's photo, a link to its card, with its mark in the photo's corner. Its name stands under
 * the photo on the phone, and on the desktop over the photo's foot while the pointer or the
 * keyboard's focus is on it. A thing without a photo shows its category's icon, and on the desktop
 * its name, which nothing else tells, and so does one whose photo fails to load. The browser loads
 * the photo once the tile comes near the window, on a muted fill.
 */
const CatalogTile: React.FC<CatalogTileProps> = ({ item, itemIds, isOpen, replace }) => {
  const Icon = CATEGORY_ICONS[item.category];
  const photo =
    item.photoVersion === null ? null : itemPictureUrl('thumbnail', item.id, item.photoVersion);
  const [failed, setFailed] = useState<string | null>(null);
  const showsIcon = photo === null || photo === failed;
  const mark = item.mark === null ? null : ITEM_MARK_WORDS[item.mark];
  return (
    <li>
      <Link
        data-test-id="catalog-tile"
        to={routes.catalogItem(item.id)}
        state={itemLocationState(itemIds)}
        replace={replace}
        aria-current={isOpen ? 'true' : undefined}
        className="group relative flex flex-col gap-2 rounded-2xl"
      >
        {!showsIcon ? (
          <img
            src={photo}
            alt=""
            loading="lazy"
            decoding="async"
            onError={() => setFailed(photo)}
            className={cn(TILE_CLASS, 'bg-muted object-cover')}
          />
        ) : (
          <span
            aria-hidden="true"
            className={cn(
              TILE_CLASS,
              'flex flex-col items-center justify-center gap-2 bg-muted p-3 text-muted-foreground',
            )}
          >
            <Icon className="size-6" />
            <span className="line-clamp-2 text-center text-sm wrap-anywhere max-lg:hidden">
              {item.name}
            </span>
          </span>
        )}
        {item.quantity > 1 && (
          <span
            data-test-id="catalog-tile-quantity"
            className="absolute top-2 left-2 flex h-7 min-w-7 items-center justify-center rounded-full bg-background px-2 text-sm font-medium tabular-nums"
          >
            <span aria-hidden="true">{formatItemQuantity(item.quantity)}</span>
            <span className="sr-only">{`${item.quantity} of them`}</span>
          </span>
        )}
        {mark && (
          <span
            data-test-id="catalog-tile-mark"
            className="absolute top-2 right-2 flex size-7 items-center justify-center rounded-full bg-background"
          >
            <mark.icon aria-hidden="true" className="size-4" />
            <span className="sr-only">{mark.label}</span>
          </span>
        )}
        <span
          data-test-id="catalog-tile-name"
          className={cn(
            'line-clamp-2 text-sm font-medium wrap-anywhere lg:pointer-events-none lg:absolute lg:inset-x-2 lg:bottom-2 lg:rounded-lg lg:bg-background lg:px-2 lg:py-1 lg:opacity-0 lg:transition-opacity lg:duration-150 lg:group-hover:opacity-100 lg:group-focus-visible:opacity-100',
            showsIcon && 'lg:sr-only',
          )}
        >
          {item.name}
        </span>
      </Link>
    </li>
  );
};

type FilterChipProps = {
  label: string;
  icon?: LucideIcon;
  count: number;
  pressed: boolean;
  onPress: () => void;
  testId: string;
};

/** A mark or a category with how many things it holds, pressed while the page shows it alone. */
const FilterChip: React.FC<FilterChipProps> = ({
  label,
  icon: Icon,
  count,
  pressed,
  onPress,
  testId,
}) => (
  <Button
    type="button"
    size="sm"
    variant={pressed ? 'default' : 'secondary'}
    aria-pressed={pressed}
    onClick={onPress}
    data-test-id={testId}
  >
    {Icon && <Icon aria-hidden="true" className="size-4" />}
    {label}
    <span className={cn('tabular-nums', !pressed && 'text-muted-foreground')}>{count}</span>
  </Button>
);

/** The order of the things, a menu: an icon on the phone, a pill with the order on the desktop. */
const SortMenu: React.FC<{ sort: CatalogSort; onChange: (sort: CatalogSort) => void }> = ({
  sort,
  onChange,
}) => {
  const label = CATALOG_SORTS.find((option) => option.value === sort)?.label;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="lg"
          aria-label={`Sort: ${label}`}
          data-test-id="catalog-sort-button"
          className="w-12 px-0 lg:w-auto lg:px-6"
        >
          <ArrowDownUp aria-hidden="true" />
          <span className="max-lg:sr-only">{label}</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuRadioGroup
          value={sort}
          // The group only offers the sorts, so what comes back is one of their values.
          onValueChange={(value) => onChange(value as CatalogSort)}
        >
          {CATALOG_SORTS.map((option) => (
            <DropdownMenuRadioItem
              key={option.value}
              value={option.value}
              data-test-id={`catalog-sort-${option.value}`}
            >
              {option.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
};

/** How many things the page shows: "140 things", or with a search or a filter "12 of 140 things". */
const CountLine: React.FC<{ shown: number; total: number; isFiltered: boolean }> = ({
  shown,
  total,
  isFiltered,
}) => (
  <p data-test-id="catalog-count" className="text-muted-foreground">
    {isFiltered && (
      <>
        <span className="text-foreground tabular-nums">{shown}</span> of{' '}
      </>
    )}
    <span className={cn('tabular-nums', !isFiltered && 'text-foreground')}>{total}</span>{' '}
    {total === 1 ? 'thing' : 'things'}
  </p>
);

/**
 * The catalog page, the layout of `/things` and of a thing's card under it: every thing as a photo,
 * with a search over the names, the functions and the notes, the marks and the categories as chips,
 * the order,
 * and beside the grid on the desktop the open thing, a sheet over it on the phone. The catalog is
 * the one that `GET /api/items` returns whole, so the page filters and sorts it itself.
 */
const Catalog: React.FC = () => {
  const openItemId = useMatch(routes.catalogItem(':id'))?.params.id;
  const [searchParams, setSearchParams] = useSearchParams();
  // The view lives in this layout, which stays mounted under an open thing, and the page's address
  // mirrors it, so that a reload keeps it. A thing's address leaves it out: closing the thing goes
  // back to the page's entry, and the mirror then brings that entry up to date.
  const [view, setView] = useState(() => readCatalogView(searchParams));
  const { data: items, isError, error, refetch } = useAllItems();

  useEffect(() => {
    const params = catalogViewParams(view);
    if (openItemId === undefined && params.toString() !== searchParams.toString()) {
      setSearchParams(params, { replace: true });
    }
  }, [view, openItemId, searchParams, setSearchParams]);

  const shownItems = useMemo(() => viewItems(items ?? [], view), [items, view]);
  const shownIds = useMemo(() => shownItems.map(({ id }) => id), [shownItems]);
  const counts = useMemo(() => categoryCounts(items ?? []), [items]);
  // The chosen category stays a chip after its last thing went, so that it can be let go.
  const chips: [ItemCategory, number][] =
    view.category !== null && !counts.some(([category]) => category === view.category)
      ? [...counts, [view.category, 0]]
      : counts;
  // And so does the chosen mark.
  const marks = useMemo(() => markCounts(items ?? []), [items]);
  const markChips: [ItemMark, number][] =
    view.mark !== null && !marks.some(([mark]) => mark === view.mark)
      ? [...marks, [view.mark, 0]]
      : marks;
  const isFiltered = view.query.trim() !== '' || view.category !== null || view.mark !== null;
  const changeView = (change: Partial<CatalogView>) =>
    setView((current) => ({ ...current, ...change }));

  const content = () => {
    if (items === undefined) {
      return isError ? (
        <LoadError
          error={error}
          message="Couldn't load your things."
          onRetry={() => void refetch()}
          testId="catalog-load-error"
        />
      ) : (
        <ul aria-hidden="true" className={GRID_CLASS}>
          {[...Array(12).keys()].map((key) => (
            <li key={key} className="aspect-square animate-pulse rounded-2xl bg-muted" />
          ))}
        </ul>
      );
    }
    if (items.length === 0) {
      return (
        <p data-test-id="catalog-empty" className="max-w-prose">
          Your things show here once you add them from a photo.
        </p>
      );
    }
    return (
      <>
        <div className="flex gap-3">
          <div className="relative min-w-0 flex-1">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-muted-foreground"
            />
            <Input
              type="search"
              name="q"
              enterKeyHint="search"
              value={view.query}
              onChange={(event) => changeView({ query: event.target.value })}
              placeholder="Search your things"
              aria-label="Search your things"
              data-test-id="catalog-search-input"
              className="pl-12"
            />
          </div>
          <SortMenu sort={view.sort} onChange={(sort) => changeView({ sort })} />
        </div>
        {(chips.length > 1 || view.category !== null || markChips.length > 0) && (
          // A row that scrolls on the phone, from edge to edge, and lines that wrap on the desktop.
          // A fieldset is as wide as its content, unless `min-w-0` lets the row scroll.
          <fieldset className="-mx-6 flex min-w-0 gap-2 overflow-x-auto px-6 lg:mx-0 lg:flex-wrap lg:px-0">
            <legend className="sr-only">Mark and category</legend>
            <FilterChip
              label="All"
              count={items.length}
              pressed={view.category === null && view.mark === null}
              onPress={() => changeView({ category: null, mark: null })}
              testId="catalog-category-all"
            />
            {markChips.map(([mark, count]) => (
              <FilterChip
                key={mark}
                label={ITEM_MARK_WORDS[mark].filterLabel}
                icon={ITEM_MARK_WORDS[mark].icon}
                count={count}
                pressed={view.mark === mark}
                // The pressed chip lets its mark go.
                onPress={() => changeView({ mark: view.mark === mark ? null : mark })}
                testId={`catalog-mark-${mark === 'loved' ? 'loved' : 'rethink'}`}
              />
            ))}
            {chips.map(([category, count]) => (
              <FilterChip
                key={category}
                label={ITEM_CATEGORY_LABELS[category]}
                count={count}
                pressed={view.category === category}
                // The pressed chip lets its category go.
                onPress={() =>
                  changeView({ category: view.category === category ? null : category })
                }
                testId={`catalog-category-${category}`}
              />
            ))}
          </fieldset>
        )}
        {shownItems.length === 0 ? (
          <div data-test-id="catalog-no-match" className="flex flex-col items-start gap-3">
            <p>No things match.</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => changeView({ query: '', category: null, mark: null })}
              data-test-id="catalog-show-all-button"
            >
              Show all things
            </Button>
          </div>
        ) : (
          <div className="@container">
            <ul data-test-id="catalog-grid" aria-label="Your things" className={GRID_CLASS}>
              {shownItems.map((item) => (
                <CatalogTile
                  key={item.id}
                  item={item}
                  itemIds={shownIds}
                  isOpen={item.id === openItemId}
                  replace={openItemId !== undefined}
                />
              ))}
            </ul>
          </div>
        )}
      </>
    );
  };

  return (
    <div className="flex min-h-dvh">
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader
          title="Your things"
          back={{ to: routes.home, testId: 'catalog-back-home-link' }}
        />
        <main className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-6 pt-2 pb-12 lg:px-8">
          <div className="flex items-end justify-between gap-4">
            <div className="flex min-w-0 flex-col gap-1">
              <h1 className="font-heading text-2xl font-medium max-lg:sr-only">Your things</h1>
              {items !== undefined && (
                <CountLine shown={shownItems.length} total={items.length} isFiltered={isFiltered} />
              )}
            </div>
            {/* The page's main action only while there is nothing to look at */}
            <CaptureButton
              variant={items?.length === 0 ? 'heather' : 'outline'}
              testId="catalog-add-button"
            />
          </div>
          {content()}
        </main>
      </div>
      <Outlet />
    </div>
  );
};

export default Catalog;
