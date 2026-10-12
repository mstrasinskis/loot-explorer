import type React from 'react';
import { cn } from '../../lib/utils';

type ContentSectionProps = {
  title: string;
  /** The heading's level in the page's outline. */
  as?: 'h2' | 'h3' | 'h4';
  /** The tighter gap of a card's sections. */
  compact?: boolean;
  testId?: string;
  className?: string;
  children: React.ReactNode;
};

/** A titled section of a page, a card or a dialog: its label in Small, then its content. */
const ContentSection: React.FC<ContentSectionProps> = ({
  title,
  as: Heading = 'h2',
  compact = false,
  testId,
  className,
  children,
}) => (
  <div
    data-test-id={testId}
    className={cn('flex flex-col', compact ? 'gap-2' : 'gap-3', className)}
  >
    <Heading className="text-sm font-normal text-muted-foreground">{title}</Heading>
    {children}
  </div>
);

export default ContentSection;
