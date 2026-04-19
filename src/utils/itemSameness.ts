import type { Item } from '../db'
import { ITEM_SIZES, type ItemSize } from '../itemSize'

type ItemSamenessRule =
  | { weight: number; kind: 'dice-text' }
  | { weight: number; kind: 'jaccard-set' }
  | { weight: number; kind: 'ordered-size' }
  | { weight: number; kind: 'exact' }
  | { weight: number; kind: 'number-relative' }

type ItemSamenessField = 'name' | 'tags' | 'description' | 'size' | 'material' | 'color' | 'weight'

export const ITEM_SAMENESS_RULES: Record<ItemSamenessField, ItemSamenessRule> = {
  name: { weight: 0.42, kind: 'dice-text' },
  tags: { weight: 0.18, kind: 'jaccard-set' },
  description: { weight: 0.14, kind: 'dice-text' },
  size: { weight: 0.12, kind: 'ordered-size' },
  material: { weight: 0.07, kind: 'exact' },
  color: { weight: 0.05, kind: 'exact' },
  weight: { weight: 0.02, kind: 'number-relative' },
}

const ITEM_SIZE_INDEX_BY_VALUE = new Map<ItemSize, number>(
  ITEM_SIZES.map((size, index) => [size, index])
)

const clampUnitInterval = (value: number): number => Math.max(0, Math.min(1, value))

const normalizeText = (value: unknown): string => {
  if (typeof value !== 'string') {
    return ''
  }

  return value
    .trim()
    .toLowerCase()
    .replace(/\s+/g, ' ')
}

const tokenizeText = (value: unknown): string[] => {
  const normalizedText = normalizeText(value)
  if (normalizedText === '') {
    return []
  }

  return Array.from(new Set(normalizedText.split(/[^\p{L}\p{N}]+/u).filter((token) => token !== '')))
}

const getSetOverlapSize = (left: ReadonlySet<string>, right: ReadonlySet<string>): number => {
  let overlapSize = 0
  for (const value of left) {
    if (right.has(value)) {
      overlapSize += 1
    }
  }

  return overlapSize
}

const getDiceTextSimilarity = (left: unknown, right: unknown): number | null => {
  const leftTokens = new Set(tokenizeText(left))
  const rightTokens = new Set(tokenizeText(right))

  if (leftTokens.size === 0 && rightTokens.size === 0) {
    return null
  }

  if (leftTokens.size === 0 || rightTokens.size === 0) {
    return 0
  }

  const overlapSize = getSetOverlapSize(leftTokens, rightTokens)
  return clampUnitInterval((2 * overlapSize) / (leftTokens.size + rightTokens.size))
}

const normalizeTagSet = (value: unknown): ReadonlySet<string> => {
  if (!Array.isArray(value)) {
    return new Set()
  }

  return new Set(
    value
      .flatMap((tag) => (
        typeof tag === 'string'
          ? tag.split(',')
          : []
      ))
      .map((tag) => normalizeText(tag))
      .filter((tag) => tag !== '')
  )
}

const getJaccardSetSimilarity = (left: unknown, right: unknown): number | null => {
  const leftSet = normalizeTagSet(left)
  const rightSet = normalizeTagSet(right)

  if (leftSet.size === 0 && rightSet.size === 0) {
    return null
  }

  const overlapSize = getSetOverlapSize(leftSet, rightSet)
  const unionSize = leftSet.size + rightSet.size - overlapSize
  if (unionSize === 0) {
    return null
  }

  return clampUnitInterval(overlapSize / unionSize)
}

const getExactSimilarity = (left: unknown, right: unknown): number | null => {
  const normalizedLeft = normalizeText(left)
  const normalizedRight = normalizeText(right)

  if (normalizedLeft === '' && normalizedRight === '') {
    return null
  }

  return normalizedLeft !== '' && normalizedLeft === normalizedRight ? 1 : 0
}

const getOrderedSizeSimilarity = (left: unknown, right: unknown): number | null => {
  if (typeof left !== 'string' && typeof right !== 'string') {
    return null
  }

  const normalizedLeft = typeof left === 'string' ? left.toUpperCase() : ''
  const normalizedRight = typeof right === 'string' ? right.toUpperCase() : ''
  const leftIndex = ITEM_SIZE_INDEX_BY_VALUE.get(normalizedLeft as ItemSize)
  const rightIndex = ITEM_SIZE_INDEX_BY_VALUE.get(normalizedRight as ItemSize)

  if (leftIndex === undefined && rightIndex === undefined) {
    return null
  }

  if (leftIndex === undefined || rightIndex === undefined) {
    return 0
  }

  const distance = Math.abs(leftIndex - rightIndex)
  if (distance === 0) {
    return 1
  }

  if (distance === 1) {
    return 0.5
  }

  return 0
}

const getFiniteNumber = (value: unknown): number | null => {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

const getRelativeNumberSimilarity = (left: unknown, right: unknown): number | null => {
  const leftValue = getFiniteNumber(left)
  const rightValue = getFiniteNumber(right)

  if (leftValue === null && rightValue === null) {
    return null
  }

  if (leftValue === null || rightValue === null) {
    return 0
  }

  const denominator = Math.max(Math.abs(leftValue), Math.abs(rightValue), 1)
  return clampUnitInterval(1 - (Math.abs(leftValue - rightValue) / denominator))
}

const getFieldSimilarity = (field: ItemSamenessField, rule: ItemSamenessRule, left: Item, right: Item): number | null => {
  switch (rule.kind) {
    case 'dice-text':
      return getDiceTextSimilarity(left[field], right[field])
    case 'jaccard-set':
      return getJaccardSetSimilarity(left[field], right[field])
    case 'ordered-size':
      return getOrderedSizeSimilarity(left[field], right[field])
    case 'exact':
      return getExactSimilarity(left[field], right[field])
    case 'number-relative':
      return getRelativeNumberSimilarity(left[field], right[field])
    default:
      return null
  }
}

export const calculateItemSameness = (left: Item, right: Item): number => {
  let weightedScore = 0
  let usedWeight = 0

  for (const [field, rule] of Object.entries(ITEM_SAMENESS_RULES) as [ItemSamenessField, ItemSamenessRule][]) {
    const similarity = getFieldSimilarity(field, rule, left, right)
    if (similarity === null) {
      continue
    }

    weightedScore += similarity * rule.weight
    usedWeight += rule.weight
  }

  if (usedWeight === 0) {
    return 0
  }

  return clampUnitInterval(weightedScore / usedWeight)
}
