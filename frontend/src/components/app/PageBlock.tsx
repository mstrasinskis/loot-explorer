import type React from 'react';
import { cn } from '../../lib/utils';

type PageBlockProps = {
  testId?: string;
  /** The band's vertical padding, which each page sets. */
  className?: string;
  children: React.ReactNode;
};

/** A band of a page, with the twelve-column grid of its content between the page's gutters. */
const PageBlock: React.FC<PageBlockProps> = ({ testId, className, children }) => (
  <section data-test-id={testId}>
    <div className={cn('mx-auto grid max-w-6xl grid-cols-12 gap-8 px-6 lg:px-8', className)}>
      {children}
    </div>
  </section>
);

export default PageBlock;
