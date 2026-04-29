import type React from 'react'
import { InboxArrowDownIcon } from '@heroicons/react/24/outline'

interface ContainerBadgeProps {
  testId?: string
  className?: string
}

const ContainerBadge: React.FC<ContainerBadgeProps> = ({ testId, className = '' }) => {
  return (
    <div
      role="img"
      aria-label="Container item"
      title="Container item"
      data-test-id={testId}
      className={`pointer-events-none absolute z-10 flex h-9 w-9 items-center justify-center rounded-full border border-sky-200 bg-sky-100/95 text-sky-700 shadow-sm shadow-sky-200/70 backdrop-blur-sm dark:border-sky-800 dark:bg-sky-950/90 dark:text-sky-200 dark:shadow-none ${className}`.trim()}
    >
      <InboxArrowDownIcon className="h-5 w-5" aria-hidden="true" />
    </div>
  )
}

export default ContainerBadge

