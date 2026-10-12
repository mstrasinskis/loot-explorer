import type React from 'react';
import Logo from '../../components/app/Logo';

/**
 * The frame of the start screen: the logo where every other page has its header, as the page's
 * heading, and the screen's content in a column in the middle.
 */
const StartLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="flex min-h-dvh flex-col">
    <header className="flex h-16 shrink-0 items-center px-6 lg:px-8">
      <h1 className="min-w-0">
        <Logo tagline />
      </h1>
    </header>
    {/* The padding at the foot matches the header, so that the column sits in the screen's middle. */}
    <main
      data-test-id="account-start-screen"
      className="flex flex-1 flex-col justify-center px-6 pb-16"
    >
      <div className="mx-auto flex w-full max-w-md flex-col gap-8">{children}</div>
    </main>
  </div>
);

export default StartLayout;
