import type React from 'react';
import PresentIcon from './PresentIcon';
import { Badge } from '../../components/ui/badge';
import { cn } from '../../utils/cn';

interface PresentBadgeProps {
  testId?: string;
  className?: string;
}

const PresentBadge: React.FC<PresentBadgeProps> = ({ testId, className = '' }) => {
  return (
    <div className={cn('pointer-events-none absolute z-10', className)}>
      <Badge
        variant="outline"
        role="img"
        aria-label="Present item"
        title="Present item"
        data-test-id={testId}
      >
        <PresentIcon className="h-4 w-4" />
      </Badge>
    </div>
  );
};

export default PresentBadge;
