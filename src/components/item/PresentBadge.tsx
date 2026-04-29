import React from 'react'
import PresentIcon from './PresentIcon'
import { Badge } from '../ui/badge'
import { cn } from '../../utils/cn'

interface PresentBadgeProps {
  testId?: string
  className?: string
}

const PresentBadge: React.FC<PresentBadgeProps> = ({ testId, className = '' }) => {
  return (
    <Badge
      variant="outline"
      role="img"
      aria-label="Present item"
      title="Present item"
      data-test-id={testId}
      className={cn(
        'pointer-events-none absolute z-10 flex h-9 w-9 items-center justify-center rounded-full border-amber-200 bg-amber-100/95 p-0 text-amber-700 shadow-sm shadow-amber-200/70 backdrop-blur-sm dark:border-amber-800 dark:bg-amber-950/90 dark:text-amber-200 dark:shadow-none',
        className,
      )}
    >
      <PresentIcon className="h-5 w-5" />
    </Badge>
  )
}

export default PresentBadge
