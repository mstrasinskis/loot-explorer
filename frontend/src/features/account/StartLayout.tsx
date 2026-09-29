import type React from 'react';

const StartLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <main
    data-test-id="account-start-screen"
    className="theme-page flex min-h-screen items-center justify-center px-4 py-12"
  >
    <div className="w-full max-w-md space-y-8">
      <header className="space-y-2 text-center">
        <h1 className="theme-heading text-3xl font-black tracking-tight md:text-4xl">
          Loot Explorer
        </h1>
        <p className="theme-muted-text text-sm">A personal inventory of your belongings.</p>
      </header>
      {children}
    </div>
  </main>
);

export default StartLayout;
