import React from 'react'
import { Wordcloud } from '@visx/wordcloud'
import { Text } from '@visx/text'
import { scaleLog } from '@visx/scale'
import type { Item } from '../../../db'
import { normalizeItemColor, ITEM_COLOR_HEX } from '../../../itemColor'
import { DashboardLabel } from './DashboardText'

const FALLBACK_WIDTH = 268
const FALLBACK_HEIGHT = 210
const FONT_SIZE_RANGE: [number, number] = [12, 52]
const TAG_THRESHOLD = 0.01
const FALLBACK_COLOR = ITEM_COLOR_HEX.gray

type Word = { text: string; value: number; color: string }

const randomRotation = () => Math.random() * (Math.random() > 0.5 ? 60 : -60)
const fixedRandom = () => 0.5

type ItemTagsWordCloudCardProps = {
  items: Item[]
}

const ItemTagsWordCloudCard: React.FC<ItemTagsWordCloudCardProps> = ({ items }) => {
  const sizerRef = React.useRef<HTMLDivElement>(null)
  const [size, setSize] = React.useState({ width: FALLBACK_WIDTH, height: FALLBACK_HEIGHT })

  React.useLayoutEffect(() => {
    const el = sizerRef.current
    if (!el) return
    const measure = () => setSize({ width: el.clientWidth, height: el.clientHeight })
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const words = React.useMemo((): Word[] => {
    const counts = new Map<string, number>()
    const colorCounts = new Map<string, Map<string, number>>()

    for (const item of items) {
      for (const tag of item.tags ?? []) {
        if (!tag) continue
        counts.set(tag, (counts.get(tag) ?? 0) + 1)
        const cc = colorCounts.get(tag) ?? new Map<string, number>()
        const color = normalizeItemColor(item.color)
        cc.set(color, (cc.get(color) ?? 0) + 1)
        colorCounts.set(tag, cc)
      }
    }

    const entries = Array.from(counts.entries())
    const total = entries.reduce((s, [, c]) => s + c, 0)
    const threshold = total * TAG_THRESHOLD

    return entries
      .filter(([, value]) => value >= threshold)
      .map(([text, value]) => {
        const cc = colorCounts.get(text)
        const dominantColor = cc
          ? Array.from(cc.entries()).reduce((a, b) => (b[1] > a[1] ? b : a))[0]
          : 'multicolor'
        return { text, value, color: ITEM_COLOR_HEX[normalizeItemColor(dominantColor)] }
      })
  }, [items])

  const fontScale = React.useMemo(() => {
    const min = words.reduce((m, w) => Math.min(m, w.value), Infinity)
    const max = words.reduce((m, w) => Math.max(m, w.value), 1)
    return scaleLog({ domain: [min === max ? Math.max(1, min - 1) : min, max], range: FONT_SIZE_RANGE })
  }, [words])

  const colorByTag = React.useMemo(() => new Map(words.map((w) => [w.text, w.color])), [words])

  if (words.length === 0) return null

  return (
    <div className="flex h-full w-full flex-col rounded-2xl border border-border bg-card p-4 shadow-sm select-none">
      <DashboardLabel className="mt-0 mb-1 block text-center">Tags</DashboardLabel>
      <div ref={sizerRef} className="relative flex-1 min-h-0 overflow-hidden">
        <svg width={size.width} height={size.height}>
          <Wordcloud
            words={words}
            width={size.width}
            height={size.height}
            fontSize={(w) => fontScale(w.value)}
            font="Impact"
            padding={2}
            spiral="archimedean"
            rotate={randomRotation}
            random={fixedRandom}
          >
            {(cloudWords) =>
              cloudWords.map((w) => (
                <Text
                  key={w.text}
                  fill={colorByTag.get(w.text ?? '') ?? FALLBACK_COLOR}
                  textAnchor="middle"
                  transform={`translate(${w.x}, ${w.y}) rotate(${w.rotate})`}
                  fontSize={w.size}
                  fontFamily={w.font}
                >
                  {w.text}
                </Text>
              ))
            }
          </Wordcloud>
        </svg>
      </div>
    </div>
  )
}

export default ItemTagsWordCloudCard
