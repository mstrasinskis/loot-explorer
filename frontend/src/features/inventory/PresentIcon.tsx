import type React from 'react';

type PresentIconProps = React.SVGProps<SVGSVGElement>;

const PresentIcon: React.FC<PresentIconProps> = (props) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
    {...props}
  >
    <path d="M4 10h16v10H4z" />
    <path d="M12 10v10" />
    <path d="M4 10h16V7a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1z" />
    <path d="M12 6H8.75a1.75 1.75 0 1 1 0-3.5c1.8 0 3.25 1.45 3.25 3.5Z" />
    <path d="M12 6h3.25a1.75 1.75 0 1 0 0-3.5C13.45 2.5 12 3.95 12 6Z" />
  </svg>
);

export default PresentIcon;
