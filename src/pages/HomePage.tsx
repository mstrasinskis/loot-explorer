import { Link } from 'react-router-dom';
import { Package, ScrollText, Sparkles } from 'lucide-react';
import AppHeader from '../components/app/AppHeader';
import { routes } from '../routes';

const SECTIONS = [
  {
    to: routes.inventory,
    icon: Package,
    label: 'Inventory',
    description: 'Track and manage your physical belongings',
    testId: 'home-nav-inventory',
  },
  {
    to: routes.quests,
    icon: ScrollText,
    label: 'Quests',
    description: 'Coming soon',
    testId: 'home-nav-quests',
  },
  {
    to: routes.skills,
    icon: Sparkles,
    label: 'Skills',
    description: 'Coming soon',
    testId: 'home-nav-skills',
  },
] as const;

export default function HomePage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <main className="mx-auto max-w-6xl px-4 py-12 md:px-8">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {SECTIONS.map(({ to, icon: Icon, label, description, testId }) => (
            <Link
              key={to}
              to={to}
              data-test-id={testId}
              className="group flex flex-col gap-3 rounded-2xl border border-border bg-card p-6 transition-colors hover:bg-accent hover:border-accent-foreground/20"
            >
              <Icon className="h-8 w-8 text-primary" aria-hidden="true" />
              <div>
                <p className="theme-heading text-lg font-bold">{label}</p>
                <p className="theme-subtle-text mt-0.5 text-sm">{description}</p>
              </div>
            </Link>
          ))}
        </div>
      </main>
    </div>
  );
}
