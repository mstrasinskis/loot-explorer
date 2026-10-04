import type React from 'react';
import { cn } from '../../lib/utils';

type PageBlockProps = {
  /** Tinted, for every other band. */
  alt?: boolean;
  testId?: string;
  /** The band's vertical padding, which each page sets. */
  className?: string;
  children: React.ReactNode;
};

/** A full-width band of a page, with the twelve-column grid of its content. */
const PageBlock: React.FC<PageBlockProps> = ({ alt, testId, className, children }) => (
  <section data-test-id={testId} className={alt ? 'bg-muted/40' : ''}>
    <div className={cn('mx-auto grid max-w-6xl grid-cols-12 gap-8 px-4 md:px-8', className)}>
      {children}
    </div>
  </section>
);

export default PageBlock;
