import type React from 'react'
import { InboxArrowDownIcon } from '@heroicons/react/24/outline'
import { Badge } from '../ui/badge'
import { cn } from '../../utils/cn'

interface ContainerBadgeProps {
  testId?: string
  className?: string
}

const ContainerBadge: React.FC<ContainerBadgeProps> = ({ testId, className = '' }) => {
  return (
    <Badge
      variant="outline"
      role="img"
      aria-label="Container item"
      title="Container item"
      data-test-id={testId}
      className={cn(
        'pointer-events-none absolute z-10 flex h-9 w-9 items-center justify-center rounded-full border-sky-200 bg-sky-100/95 p-0 text-sky-700 shadow-sm shadow-sky-200/70 backdrop-blur-sm dark:border-sky-800 dark:bg-sky-950/90 dark:text-sky-200 dark:shadow-none',
        className,
      )}
    >
      <InboxArrowDownIcon className="h-5 w-5" aria-hidden="true" />
    </Badge>
  )
}

export default ContainerBadge
