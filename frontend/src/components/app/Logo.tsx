import type React from 'react';

type LogoProps = {
  /** The tagline after the name, where no page name follows the logo. */
  tagline?: boolean;
};

/** The logo in a line: the mark, the wordmark and the tagline. */
const Logo: React.FC<LogoProps> = ({ tagline = false }) => (
  <span className="flex min-w-0 items-center gap-2 whitespace-nowrap">
    {/* A ring open at its top right, with round ends, and a dot inside. It is drawn for its 24 px,
        where the ring keeps 1.5 px; public/favicon.svg is the same mark drawn for 16 px. */}
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-6 shrink-0 text-logo-mark">
      <path
        d="M21.42 5.86A11.25 11.25 0 1 1 17.68 2.29"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <circle cx="15.34" cy="11.26" r="1.57" fill="currentColor" />
    </svg>
    {/* One line, of the wordmark's height: a tagline that does not fit whole wraps below it, where
        the line's height hides it, so it shows whole or not at all, never cut. */}
    <span className="flex h-7 min-w-0 flex-wrap items-baseline gap-x-2 overflow-hidden font-heading">
      <span className="text-xl font-medium text-logo-name">Loot Explorer</span>
      {tagline && <span className="text-sm text-muted-foreground">Rethink your stuff.</span>}
    </span>
  </span>
);

export default Logo;
