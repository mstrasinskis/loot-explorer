import React from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { useNavigate } from 'react-router-dom';
import { MagnifyingGlassIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { getAllItems } from '../../itemStore';
import { routes } from '../../routes';
import { useHomeFiltersStore } from '../../store';
import ColorSwatch from '../../features/inventory/ColorSwatch';
import ItemCategoryChip from '../../features/inventory/ItemCategoryChip';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { Drawer, DrawerContent, DrawerHeader, DrawerTitle } from '../ui/drawer';
import {
  buildSearchSuggestions,
  getPrimarySearchSuggestion,
  replaceLastSearchTerm,
  type SearchActionSuggestion,
  type SearchChip,
  type SearchSuggestion,
} from './appSearchSuggestions';

type AppSearchSheetProps = {
  open: boolean;
  onClose: () => void;
};

const SearchChipContent = ({ chip }: { chip: SearchChip }) => {
  switch (chip.kind) {
    case 'category':
      return <ItemCategoryChip category={chip.value} />;
    case 'color':
      return (
        <span className="flex items-center gap-1 rounded-full border border-border bg-secondary px-2 py-0.5 text-xs font-medium">
          <ColorSwatch color={chip.value} className="size-3 shrink-0" />
          <span className="capitalize">{chip.value}</span>
        </span>
      );
    case 'size':
      return <Badge variant="secondary">{chip.value}</Badge>;
    case 'material':
      return (
        <Badge variant="secondary" className="capitalize">
          {chip.value}
        </Badge>
      );
  }
};

const SearchResultContent = ({ suggestion }: { suggestion: SearchActionSuggestion }) => {
  if (suggestion.type === 'all') {
    return (
      <>
        <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary/10">
          <MagnifyingGlassIcon className="size-3.5 text-primary" aria-hidden="true" />
        </span>
        <span className="text-sm">
          Found <span className="font-semibold text-primary">{suggestion.count}</span> item
          {suggestion.count !== 1 ? 's' : ''}
        </span>
      </>
    );
  }

  return (
    <>
      <Avatar size="sm">
        <AvatarImage src={suggestion.item.thumbnail} alt={suggestion.item.name} />
        <AvatarFallback>{suggestion.item.name.slice(0, 2).toUpperCase()}</AvatarFallback>
      </Avatar>
      <span className="truncate text-sm font-medium">{suggestion.item.name}</span>
    </>
  );
};

const AppSearchSheet: React.FC<AppSearchSheetProps> = ({ open, onClose }) => {
  const navigate = useNavigate();
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [query, setQuery] = React.useState('');
  const allItems = useLiveQuery(() => getAllItems()) ?? [];
  const { searchQuery: activeSearchQuery, setSearchQuery } = useHomeFiltersStore();
  const suggestions = React.useMemo(
    () => buildSearchSuggestions(query, allItems),
    [query, allItems],
  );

  React.useEffect(() => {
    if (open) setQuery(activeSearchQuery);
  }, [open, activeSearchQuery]);

  React.useEffect(() => {
    if (!open) return;

    const timer = window.setTimeout(() => {
      const input = inputRef.current;
      if (!input) return;
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    }, 80);

    return () => window.clearTimeout(timer);
  }, [open]);

  const handleClose = React.useCallback(() => {
    setQuery('');
    onClose();
  }, [onClose]);

  const handleActivate = React.useCallback(
    (suggestion: SearchActionSuggestion) => {
      if (suggestion.type === 'all') {
        setSearchQuery(query.trim().toLowerCase() === 'all' ? '' : query.trim());
        navigate(routes.inventory);
      } else {
        navigate(routes.inventoryItem(suggestion.item.id));
      }
      handleClose();
    },
    [handleClose, navigate, query, setSearchQuery],
  );

  const handleChipClick = (chip: SearchChip) => {
    const nextQuery = replaceLastSearchTerm(query, chip);
    setQuery(nextQuery);
    requestAnimationFrame(() => {
      inputRef.current?.focus();
      inputRef.current?.setSelectionRange(nextQuery.length, nextQuery.length);
    });
  };

  const handleInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      handleClose();
      return;
    }

    if (event.key !== 'Enter') return;

    const primarySuggestion = getPrimarySearchSuggestion(suggestions);
    if (!primarySuggestion) return;
    event.preventDefault();
    handleActivate(primarySuggestion);
  };

  const renderSuggestion = (suggestion: SearchSuggestion) => {
    if (suggestion.type === 'chips') {
      return (
        <div key={suggestion.key} className="flex flex-wrap gap-1.5 px-4 py-2.5">
          {suggestion.chips.map((chip) => (
            <button
              key={`${chip.kind}:${chip.value}`}
              type="button"
              className="rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              onClick={() => handleChipClick(chip)}
            >
              <SearchChipContent chip={chip} />
            </button>
          ))}
        </div>
      );
    }

    return (
      <button
        key={suggestion.type === 'all' ? 'all' : `item:${suggestion.item.id}`}
        type="button"
        className="flex w-full items-center gap-3 px-4 py-2.5 text-left outline-none transition-colors hover:bg-accent focus-visible:bg-accent"
        onClick={() => handleActivate(suggestion)}
      >
        <SearchResultContent suggestion={suggestion} />
      </button>
    );
  };

  return (
    <Drawer
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen) handleClose();
      }}
      direction="top"
    >
      <DrawerContent aria-describedby={undefined}>
        <DrawerHeader className="sr-only">
          <DrawerTitle>Search</DrawerTitle>
        </DrawerHeader>

        <div className="flex items-center gap-2 px-4 py-3">
          <MagnifyingGlassIcon
            className="size-5 shrink-0 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={handleInputKeyDown}
            placeholder="Search… # category, @ color/size/material, comma OR, -exclude"
            className="flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            aria-label="Search"
            autoComplete="off"
            spellCheck={false}
          />
          {query && (
            <Button
              type="button"
              variant="ghost"
              size="icon-xs"
              onClick={() => {
                setQuery('');
                inputRef.current?.focus();
              }}
              aria-label="Clear search"
            >
              <XMarkIcon aria-hidden="true" />
            </Button>
          )}
        </div>

        {suggestions.length > 0 && (
          <div className="max-h-[55vh] overflow-y-auto border-t border-border pb-2">
            {suggestions.map(renderSuggestion)}
          </div>
        )}
      </DrawerContent>
    </Drawer>
  );
};

export default AppSearchSheet;
