import React from 'react'
import { useNavigate } from 'react-router-dom'
import { DollarSign, Weight, Maximize2, ChevronLeft, ChevronRight } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { Item } from '../../../db'
import { isItemSize } from '../../../itemSize'
import type { ItemSize } from '../../../itemSize'
import ItemAvatar from '../../item/ItemAvatar'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '../../ui/tooltip'

// === Card layout ===
const CARD_W = 420
const AREA_W = 420
const AREA_H = 420
const CX = 210                  // orbit center x
const CY = 215                  // orbit center y (slightly below geometric center to leave room above)

// === Orbit configuration ===
const MAX_ORBITS = 3
const MIN_PER_ORBIT = 2         // applied when there are enough items overall
const MAX_PER_ORBIT = 5
const MAX_TOTAL_ITEMS = 12      // cap so the card doesn't get crowded

// Orbit radii from innermost (best) → outermost (worst). Length must be MAX_ORBITS.
const ORBIT_RADII = [70, 130, 190]

// Kepler-like periods (T ∝ r^1.5) so inner orbits move faster than outer ones.
const ORBIT_PERIODS = ORBIT_RADII.map(r => +(8 * (r / ORBIT_RADII[0]) ** 1.5).toFixed(1))

// === Visuals ===
const CENTER_DIAMETER = 44      // outer disc that holds the mode icon
const CENTER_ICON_SIZE = 20     // lucide icon size inside the disc
// const AVATAR_HALF = 12          // sm avatar = 24px → half = 12
const AVATAR_HALF = 20          // lg avatar = 40px
const RING_STROKE = 'var(--border)'
const RING_STROKE_WIDTH = 1
const RING_DASH = '4 6'         // dasharray for orbit path
const RING_OPACITY = 1//0.7

// === Animation ===
const APPEAR_DURATION_S = 0.35
const APPEAR_STAGGER_MS = 60

// === Modes ===
const SIZE_RANK: Record<ItemSize, number> = { XS: 1, S: 2, M: 3, L: 4, XL: 5 }

type Mode = 'price' | 'weight' | 'size'

type ModeConfig = {
  label: string
  icon: LucideIcon
  // Returns null when the item can't be ranked in this mode (e.g. no weight set).
  getScore: (item: Item) => number | null
  formatValue: (item: Item) => string
}

const MODES: Record<Mode, ModeConfig> = {
  price: {
    label: 'By Price',
    icon: DollarSign,
    getScore: (item) => item.purchasePrice > 0 ? item.purchasePrice : null,
    formatValue: (item) => {
      const v = item.purchasePrice
      return v >= 1000 ? `$${(v / 1000).toFixed(0)}k` : `$${v}`
    },
  },
  weight: {
    label: 'By Weight',
    icon: Weight,
    getScore: (item) => (item.weight != null && item.weight > 0) ? item.weight : null,
    formatValue: (item) => `${item.weight!.toFixed(1)} kg`,
  },
  size: {
    label: 'By Size',
    icon: Maximize2,
    getScore: (item) => isItemSize(item.size) ? SIZE_RANK[item.size] : null,
    formatValue: (item) => item.size,
  },
}

const MODE_KEYS: Mode[] = ['price', 'weight', 'size']

// === Reusable element classNames (kept out of the template for readability) ===
const NAV_BUTTON_CLASS =
  'rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground'

// === Types ===
type Scored = { item: Item; score: number }
type OrbitGroup = {
  orbitIndex: number
  radius: number
  period: number
  items: { item: Item; value: string }[]
}

/**
 * Decide how many orbits to use given the number of qualifying items.
 *
 * floor(n / MIN_PER_ORBIT) is the largest orbit count that still lets each
 * orbit hold at least MIN_PER_ORBIT items; we cap at MAX_ORBITS and ensure
 * we always show at least 1 orbit when there's any data.
 *
 *   1–3 items → 1 orbit (degenerate, but we still render it)
 *   4–5 items → 2 orbits
 *   6+ items  → 3 orbits
 */
function pickOrbitCount(n: number): number {
  if (n <= 0) return 0
  return Math.max(1, Math.min(MAX_ORBITS, Math.floor(n / MIN_PER_ORBIT)))
}

/**
 * Partition `scored` (already sorted DESC by score) into `k` contiguous groups.
 *
 * The "grouping by selected parameter" requirement means items with similar
 * scores should land on the same orbit. Since scores are 1D and sorted, any
 * contiguous partition preserves order — we just need to choose where to cut.
 *
 * We pick split positions that maximize the SUM of score gaps at the splits.
 * A large gap means consecutive items differ a lot in value, so it's a natural
 * cluster boundary. Each group is constrained to size [MIN_PER_ORBIT, MAX_PER_ORBIT]
 * (relaxed automatically when n is too small to satisfy strict bounds).
 *
 * For k ∈ {1, 2, 3} we brute-force all valid split combinations. n ≤ 12 makes
 * this trivially cheap (a few dozen candidates at most).
 */
function partitionByGaps(scored: Scored[], k: number): Scored[][] {
  const n = scored.length
  if (k <= 1 || n <= k) return [scored]

  // Relax bounds if n can't satisfy the strict configured range.
  const minSize = Math.min(MIN_PER_ORBIT, Math.floor(n / k))
  const maxSize = Math.max(MAX_PER_ORBIT, Math.ceil(n / k))

  type Best = { splits: number[]; gapSum: number }
  let best: Best | null = null

  // Helper: gap at split position s (= boundary between items s-1 and s).
  // Always non-negative because `scored` is sorted DESC.
  const gapAt = (s: number) => scored[s - 1].score - scored[s].score

  if (k === 2) {
    for (let s = minSize; s <= n - minSize; s++) {
      if (s > maxSize || n - s > maxSize) continue
      const gapSum = gapAt(s)
      if (!best || gapSum > best.gapSum) best = { splits: [s], gapSum }
    }
  } else if (k === 3) {
    for (let s1 = minSize; s1 <= maxSize && s1 <= n - 2 * minSize; s1++) {
      for (let s2 = s1 + minSize; s2 - s1 <= maxSize && s2 <= n - minSize; s2++) {
        const lastSize = n - s2
        if (lastSize < minSize || lastSize > maxSize) continue
        const gapSum = gapAt(s1) + gapAt(s2)
        if (!best || gapSum > best.gapSum) best = { splits: [s1, s2], gapSum }
      }
    }
  }

  // Fallback: equal-ish split if no valid partition was found.
  if (!best) {
    const splits: number[] = []
    for (let i = 1; i < k; i++) splits.push(Math.round(i * n / k))
    best = { splits, gapSum: 0 }
  }

  // Slice the sorted list at the chosen split positions.
  const groups: Scored[][] = []
  let start = 0
  for (const s of best.splits) {
    groups.push(scored.slice(start, s))
    start = s
  }
  groups.push(scored.slice(start))
  return groups
}

type ItemTopOrbitsCardProps = {
  items: Item[]
  photoByItemId?: ReadonlyMap<string, string>
}

/**
 * Card that visualizes a "top N" leaderboard as a mini solar system.
 *
 * Pipeline:
 *   1. For the active mode, score each item and drop those without a value.
 *   2. Sort DESC, cap at MAX_TOTAL_ITEMS.
 *   3. Decide how many orbits to use (pickOrbitCount).
 *   4. Partition items into orbits so value-similar items share an orbit
 *      (partitionByGaps); best items go on the innermost orbit.
 *   5. Render each orbit as a dashed ring with its items spaced evenly around
 *      it, all rotating at the orbit's Kepler-like period.
 */
const ItemTopOrbitsCard: React.FC<ItemTopOrbitsCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate()
  const [modeIndex, setModeIndex] = React.useState(0)

  const orbits = React.useMemo<OrbitGroup[]>(() => {
    const { getScore, formatValue } = MODES[MODE_KEYS[modeIndex]]
    const scored: Scored[] = items
      .map(item => ({ item, score: getScore(item) }))
      .filter((x): x is Scored => x.score !== null)
      .sort((a, b) => b.score - a.score || a.item.name.localeCompare(b.item.name))
      .slice(0, MAX_TOTAL_ITEMS)

    if (scored.length === 0) return []

    const k = pickOrbitCount(scored.length)
    const groups = partitionByGaps(scored, k)

    return groups.map((group, orbitIndex) => ({
      orbitIndex,
      radius: ORBIT_RADII[orbitIndex],
      period: ORBIT_PERIODS[orbitIndex],
      items: group.map(({ item }) => ({ item, value: formatValue(item) })),
    }))
  }, [items, modeIndex])

  const mode = MODES[MODE_KEYS[modeIndex]]
  const ModeIcon = mode.icon
  const prev = () => setModeIndex(i => (i - 1 + MODE_KEYS.length) % MODE_KEYS.length)
  const next = () => setModeIndex(i => (i + 1) % MODE_KEYS.length)

  // Linear index across all orbits — used to stagger the appear animation
  // so items pop in one after another (innermost first).
  let globalIndex = 0

  return (
    <div
      className="flex flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-sm select-none"
      style={{ width: CARD_W }}
    >
      <style>{`
        /* Pivot rotates the whole orbit (and all children) around (CX, CY). */
        @keyframes orbit-spin {
          from { transform: rotate(0deg); }
          to   { transform: rotate(360deg); }
        }
        /* Each item counter-rotates around its own center to stay upright
           while the parent pivot spins. Same period → exact cancellation. */
        @keyframes orbit-counter {
          from { transform: rotate(0deg); }
          to   { transform: rotate(-360deg); }
        }
        @keyframes orbit-item-appear {
          from { opacity: 0; transform: scale(0.4); }
          to   { opacity: 1; transform: scale(1); }
        }
      `}</style>

      {/* Mode nav */}
      <div className="flex items-center justify-between px-2 pb-1 pt-3">
        <button onClick={prev} className={NAV_BUTTON_CLASS}>
          <ChevronLeft className="size-4" />
        </button>
        <span className="text-xs font-medium text-muted-foreground">{mode.label}</span>
        <button onClick={next} className={NAV_BUTTON_CLASS}>
          <ChevronRight className="size-4" />
        </button>
      </div>

      {/* Orbit area */}
      <div className="relative shrink-0" style={{ width: AREA_W, height: AREA_H }}>

        {/* Dashed orbit rings — one per active orbit. */}
        <svg className="pointer-events-none absolute inset-0" width={AREA_W} height={AREA_H} aria-hidden>
          {orbits.map(o => (
            <circle
              key={o.orbitIndex}
              cx={CX}
              cy={CY}
              r={o.radius}
              fill="none"
              stroke={RING_STROKE}
              strokeWidth={RING_STROKE_WIDTH}
              strokeDasharray={RING_DASH}
              opacity={RING_OPACITY}
            />
          ))}
        </svg>

        {/* Center icon — represents the active mode */}
        <div
          className="absolute flex items-center justify-center rounded-full bg-muted text-muted-foreground"
          style={{
            width: CENTER_DIAMETER,
            height: CENTER_DIAMETER,
            left: CX - CENTER_DIAMETER / 2,
            top: CY - CENTER_DIAMETER / 2,
          }}
        >
          <ModeIcon size={CENTER_ICON_SIZE} />
        </div>

        {/* Orbits with their items.
            Key includes modeIndex so the whole subtree remounts on mode change —
            this resets all spin/counter animations to phase 0 in sync. */}
        <TooltipProvider>
          {orbits.map(o => {
            const r = o.radius
            const period = `${o.period}s`
            const count = o.items.length

            return (
              <div
                key={`${modeIndex}-${o.orbitIndex}`}
                className="absolute"
                style={{
                  left: CX,
                  top: CY,
                  width: 0,
                  height: 0,
                  transformOrigin: '0 0',
                  animation: `orbit-spin ${period} linear infinite`,
                }}
              >
                {o.items.map(({ item, value }, i) => {
                  // Evenly spaced angles around the orbit. Item 0 starts at 12 o'clock.
                  const theta = (2 * Math.PI * i) / count
                  // Local position inside the (unrotated) pivot:
                  //   x = r * sin(θ),  y = -r * cos(θ)
                  // Subtract AVATAR_HALF so the avatar is positioned by its center.
                  const localX = r * Math.sin(theta) - AVATAR_HALF
                  const localY = -r * Math.cos(theta) - AVATAR_HALF
                  const appearDelay = `${globalIndex * APPEAR_STAGGER_MS}ms`
                  globalIndex++

                  return (
                    <div
                      key={item.id}
                      className="absolute"
                      style={{
                        left: localX,
                        top: localY,
                        // Counter-rotate around the avatar's own center to keep it upright.
                        transformOrigin: `${AVATAR_HALF}px ${AVATAR_HALF}px`,
                        animation: `orbit-counter ${period} linear infinite`,
                      }}
                    >
                      {/* Separate wrapper for the appear animation so its `transform: scale(...)`
                          doesn't conflict with the counter-rotate's `transform: rotate(...)`. */}
                      <div
                        style={{
                          opacity: 0,
                          animation: `orbit-item-appear ${APPEAR_DURATION_S}s ease ${appearDelay} forwards`,
                        }}
                      >
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <div className="cursor-pointer" onClick={() => navigate(`/item/${item.id}`)}>
                              <ItemAvatar item={item} photo={photoByItemId?.get(item.id)} size="sm" />
                            </div>
                          </TooltipTrigger>
                          <TooltipContent side="top">
                            <span className="font-medium">{item.name}</span>
                            <span className="text-background/60">·</span>
                            <span>{value}</span>
                          </TooltipContent>
                        </Tooltip>
                      </div>
                    </div>
                  )
                })}
              </div>
            )
          })}
        </TooltipProvider>
      </div>
    </div>
  )
}

export default ItemTopOrbitsCard
