import React from 'react'
import { useNavigate } from 'react-router-dom'
import { MagnifyingGlassIcon, TagIcon, XMarkIcon } from '@heroicons/react/24/outline'
import { useLiveQuery } from 'dexie-react-hooks'
import { cn } from '@/lib/utils'
import { getAllItems } from '../../itemStore'
import { useHomeFiltersStore } from '../../store'
import {
  filterHomeItemsBySearch,
  normalizeFilterValue,
  parseSearchQuery,
} from '../home/itemList/homeItemListUtils'
import { ITEM_COLORS, type ItemColor } from '../../itemColor'
import { ITEM_SIZES, type ItemSize } from '../../itemSize'
import { ITEM_SIZE_DISPLAY_NAMES } from '../../labelConstants'
import { Drawer, DrawerContent } from '../ui/drawer'
import { Avatar, AvatarFallback, AvatarImage } from '../ui/avatar'
import ColorSwatch from '../item/ColorSwatch'
import type { Item } from '../../db'

type SuggestionAll = { type: 'all'; count: number }
type SuggestionTag = { type: 'tag'; value: string }
type SuggestionColor = { type: 'color'; value: ItemColor }
type SuggestionSize = { type: 'size'; value: ItemSize }
type SuggestionItem = { type: 'item'; item: Item }
type Suggestion = SuggestionAll | SuggestionTag | SuggestionColor | SuggestionSize | SuggestionItem

function getSuggestionKey(s: Suggestion): string {
  switch (s.type) {
    case 'all': return 'all'
    case 'tag': return `tag:${s.value}`
    case 'color': return `color:${s.value}`
    case 'size': return `size:${s.value}`
    case 'item': return `item:${s.item.id}`
  }
}

type AppSearchSheetProps = {
  open: boolean
  onClose: () => void
}

const AppSearchSheet: React.FC<AppSearchSheetProps> = ({ open, onClose }) => {
  const navigate = useNavigate()
  const [query, setQuery] = React.useState('')
  const [selectedIndex, setSelectedIndex] = React.useState(-1)
  const inputRef = React.useRef<HTMLInputElement>(null)
  const suggestionRefs = React.useRef<(HTMLButtonElement | null)[]>([])

  const allItems = useLiveQuery(() => getAllItems()) ?? []
  const {
    setSearchQuery,
    setDeselectedTags,
    setDeselectedMaterials,
    setDeselectedColors,
    setDeselectedSizes,
  } = useHomeFiltersStore()

  React.useEffect(() => {
    if (open) {
      setQuery('')
      setSelectedIndex(-1)
    }
  }, [open])

  React.useEffect(() => {
    if (open) {
      const timer = setTimeout(() => inputRef.current?.focus(), 80)
      return () => clearTimeout(timer)
    }
  }, [open])

  const availableColors = React.useMemo(() => {
    const set = new Set<ItemColor>()
    for (const item of allItems) {
      const c = normalizeFilterValue(item.color || '') as ItemColor
      if (ITEM_COLORS.includes(c)) set.add(c)
    }
    return set
  }, [allItems])

  const availableSizes = React.useMemo(() => {
    const set = new Set<ItemSize>()
    for (const item of allItems) {
      const s = (item.size || '').toUpperCase() as ItemSize
      if (ITEM_SIZES.includes(s)) set.add(s)
    }
    return set
  }, [allItems])

  const suggestions = React.useMemo((): Suggestion[] => {
    const trimmed = query.trim()
    if (!trimmed) return []

    const isAllQuery = normalizeFilterValue(trimmed) === 'all'
    const parsedQuery = parseSearchQuery(trimmed)
    const matchedItems = isAllQuery ? allItems : filterHomeItemsBySearch(allItems, parsedQuery)
    const result: Suggestion[] = []

    if (matchedItems.length > 1) {
      result.push({ type: 'all', count: matchedItems.length })
    }

    // Match filter suggestions against the current (last) term being typed,
    // stripping a leading "-" so exclusion terms still yield useful suggestions.
    const parts = trimmed.split(',')
    const lastPart = parts[parts.length - 1].trim()
    const currentTerm = lastPart.startsWith('-') ? lastPart.slice(1).trim() : lastPart
    const normalizedTerm = normalizeFilterValue(currentTerm)

    if (normalizedTerm) {
      const allTagValues = Array.from(
        new Set(allItems.flatMap((item) => item.tags.map(normalizeFilterValue)).filter(Boolean))
      ).sort()
      for (const tag of allTagValues) {
        if (tag.includes(normalizedTerm)) result.push({ type: 'tag', value: tag })
      }

      for (const color of ITEM_COLORS) {
        if (availableColors.has(color) && color.includes(normalizedTerm)) {
          result.push({ type: 'color', value: color })
        }
      }

      for (const size of ITEM_SIZES) {
        if (
          availableSizes.has(size) &&
          (size.toLowerCase().includes(normalizedTerm) ||
            ITEM_SIZE_DISPLAY_NAMES[size].toLowerCase().includes(normalizedTerm))
        ) {
          result.push({ type: 'size', value: size })
        }
      }
    }

    if (matchedItems.length > 0 && matchedItems.length < 20) {
      for (const item of matchedItems) {
        result.push({ type: 'item', item })
      }
    }

    return result
  }, [query, allItems, availableColors, availableSizes])

  const handleClose = React.useCallback(() => {
    setQuery('')
    setSelectedIndex(-1)
    onClose()
  }, [onClose])

  const getAllTagValues = React.useCallback(
    () =>
      Array.from(
        new Set(allItems.flatMap((item) => item.tags.map(normalizeFilterValue)).filter(Boolean))
      ),
    [allItems]
  )

  const handleActivate = React.useCallback(
    (suggestion: Suggestion) => {
      switch (suggestion.type) {
        case 'all': {
          const isAllQuery = normalizeFilterValue(query.trim()) === 'all'
          setSearchQuery(isAllQuery ? '' : query.trim())
          setDeselectedTags([])
          setDeselectedMaterials([])
          setDeselectedColors([])
          setDeselectedSizes([])
          navigate('/')
          break
        }
        case 'tag': {
          const allTags = getAllTagValues()
          setDeselectedTags(allTags.filter((t) => t !== suggestion.value))
          setDeselectedMaterials([])
          setDeselectedColors([])
          setDeselectedSizes([])
          setSearchQuery('')
          navigate('/')
          break
        }
        case 'color':
          setDeselectedTags([])
          setDeselectedMaterials([])
          setDeselectedColors(Array.from(ITEM_COLORS).filter((c) => c !== suggestion.value))
          setDeselectedSizes([])
          setSearchQuery('')
          navigate('/')
          break
        case 'size':
          setDeselectedTags([])
          setDeselectedMaterials([])
          setDeselectedColors([])
          setDeselectedSizes(Array.from(ITEM_SIZES).filter((s) => s !== suggestion.value))
          setSearchQuery('')
          navigate('/')
          break
        case 'item':
          navigate(`/item/${suggestion.item.id}`)
          break
      }
      handleClose()
    },
    [
      query,
      getAllTagValues,
      setSearchQuery,
      setDeselectedTags,
      setDeselectedMaterials,
      setDeselectedColors,
      setDeselectedSizes,
      navigate,
      handleClose,
    ]
  )

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      if (suggestions.length > 0) {
        setSelectedIndex(0)
        suggestionRefs.current[0]?.focus()
      }
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const itemSuggestion = suggestions.find((s) => s.type === 'item')
      const allSuggestion = suggestions.find((s) => s.type === 'all')
      if (itemSuggestion && !allSuggestion) {
        handleActivate(itemSuggestion)
      } else if (allSuggestion) {
        handleActivate(allSuggestion)
      }
    } else if (e.key === 'Escape') {
      e.preventDefault()
      handleClose()
    }
  }

  const handleSuggestionKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      if (index < suggestions.length - 1) {
        setSelectedIndex(index + 1)
        suggestionRefs.current[index + 1]?.focus()
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      if (index === 0) {
        setSelectedIndex(-1)
        inputRef.current?.focus()
      } else {
        setSelectedIndex(index - 1)
        suggestionRefs.current[index - 1]?.focus()
      }
    } else if (e.key === 'Escape') {
      e.preventDefault()
      handleClose()
    }
  }

  const renderSuggestionContent = (suggestion: Suggestion) => {
    switch (suggestion.type) {
      case 'all':
        return (
          <>
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/10">
              <MagnifyingGlassIcon className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            </span>
            <span className="text-sm">
              Found{' '}
              <span className="font-semibold text-primary">{suggestion.count}</span>{' '}
              item{suggestion.count !== 1 ? 's' : ''}
            </span>
          </>
        )
      case 'tag':
        return (
          <>
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-secondary">
              <TagIcon className="h-3 w-3 text-secondary-foreground" aria-hidden="true" />
            </span>
            <span className="text-sm">
              <span className="text-muted-foreground">Tag </span>
              <span className="font-medium">{suggestion.value}</span>
            </span>
          </>
        )
      case 'color':
        return (
          <>
            <ColorSwatch color={suggestion.value} className="h-5 w-5 shrink-0" />
            <span className="text-sm">
              <span className="text-muted-foreground">Color </span>
              <span className="font-medium capitalize">{suggestion.value}</span>
            </span>
          </>
        )
      case 'size':
        return (
          <>
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-secondary text-[11px] font-bold text-secondary-foreground">
              {suggestion.value}
            </span>
            <span className="text-sm">
              <span className="text-muted-foreground">Size </span>
              <span className="font-medium">{ITEM_SIZE_DISPLAY_NAMES[suggestion.value]}</span>
            </span>
          </>
        )
      case 'item':
        return (
          <>
            <Avatar size="sm">
              <AvatarImage src={suggestion.item.thumbnail} alt={suggestion.item.name} />
              <AvatarFallback>
                {suggestion.item.name.slice(0, 2).toUpperCase()}
              </AvatarFallback>
            </Avatar>
            <span className="truncate text-sm font-medium">{suggestion.item.name}</span>
          </>
        )
    }
  }

  return (
    <Drawer
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen) handleClose()
      }}
      direction="top"
    >
      <DrawerContent aria-describedby={undefined}>
        <div className="flex flex-col">
          <div className="flex items-center gap-2 px-4 py-3">
            <MagnifyingGlassIcon
              className="h-5 w-5 shrink-0 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value)
                setSelectedIndex(-1)
              }}
              onKeyDown={handleInputKeyDown}
              placeholder="Search… use comma to combine, -term to exclude"
              className="flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
              aria-label="Search"
              autoComplete="off"
              spellCheck={false}
            />
            {query && (
              <button
                type="button"
                onClick={() => {
                  setQuery('')
                  setSelectedIndex(-1)
                  inputRef.current?.focus()
                }}
                className="rounded-full p-0.5 text-muted-foreground transition-colors hover:text-foreground"
                aria-label="Clear search"
              >
                <XMarkIcon className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>

          {suggestions.length > 0 && (
            <div className="max-h-[55vh] overflow-y-auto border-t border-border pb-2">
              {suggestions.map((suggestion, index) => (
                <button
                  key={getSuggestionKey(suggestion)}
                  ref={(el) => {
                    suggestionRefs.current[index] = el
                  }}
                  type="button"
                  className={cn(
                    'flex w-full items-center gap-3 px-4 py-2.5 text-left outline-none transition-colors hover:bg-accent focus:bg-accent',
                    selectedIndex === index && 'bg-accent'
                  )}
                  onClick={() => handleActivate(suggestion)}
                  onKeyDown={(e) => handleSuggestionKeyDown(e, index)}
                  onFocus={() => setSelectedIndex(index)}
                >
                  {renderSuggestionContent(suggestion)}
                </button>
              ))}
            </div>
          )}
        </div>
      </DrawerContent>
    </Drawer>
  )
}

export default AppSearchSheet
