import React from 'react'
import PresentIcon from './PresentIcon'

interface PresentBadgeProps {
  testId?: string
  className?: string
}

const PresentBadge: React.FC<PresentBadgeProps> = ({ testId, className = '' }) => {
  return (
    <div
      role="img"
      aria-label="Present item"
      title="Present item"
      data-test-id={testId}
      className={`pointer-events-none absolute z-10 flex h-9 w-9 items-center justify-center rounded-full border border-amber-200 bg-amber-100/95 text-amber-700 shadow-sm shadow-amber-200/70 backdrop-blur-sm dark:border-amber-800 dark:bg-amber-950/90 dark:text-amber-200 dark:shadow-none ${className}`.trim()}
    >
      <PresentIcon className="h-5 w-5" />
    </div>
  )
}

export default PresentBadge
