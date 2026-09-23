import type React from 'react';
import { InboxArrowDownIcon } from '@heroicons/react/24/outline';
import { Badge } from '../../components/ui/badge';
import { cn } from '../../utils/cn';

interface ContainerBadgeProps {
  testId?: string;
  className?: string;
}

const ContainerBadge: React.FC<ContainerBadgeProps> = ({ testId, className = '' }) => {
  return (
    <div className={cn('pointer-events-none absolute z-10', className)}>
      <Badge
        variant="outline"
        role="img"
        aria-label="Container item"
        title="Container item"
        data-test-id={testId}
      >
        <InboxArrowDownIcon className="h-4 w-4" aria-hidden="true" />
      </Badge>
    </div>
  );
};

export default ContainerBadge;
