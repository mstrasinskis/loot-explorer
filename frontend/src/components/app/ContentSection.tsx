import type React from 'react';
import { cn } from '../../lib/utils';

type ContentSectionProps = {
  title: string;
  /** The heading's level in the page's outline. */
  as?: 'h2' | 'h3' | 'h4';
  /** The capture card's smaller heading and gap. */
  compact?: boolean;
  testId?: string;
  className?: string;
  children: React.ReactNode;
};

/** A titled section of a page, a card or a dialog: the small-caps heading, then its content. */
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
    className={cn('flex flex-col', compact ? 'gap-1.5' : 'gap-3', className)}
  >
    <Heading
      className={cn(
        'theme-subtle-text font-black uppercase tracking-widest',
        compact ? 'text-[9px]' : 'text-xs',
      )}
    >
      {title}
    </Heading>
    {children}
  </div>
);

export default ContentSection;
