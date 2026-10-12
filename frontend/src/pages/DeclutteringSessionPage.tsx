import { useParams } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import DeclutteringSession from '../features/decluttering/DeclutteringSession';
import { routes } from '../routes';

export default function DeclutteringSessionPage() {
  const { id = '' } = useParams<{ id: string }>();
  // The bottom padding keeps the composer clear of the bottom of a phone's screen.
  return (
    <div className="min-h-screen">
      <AppHeader
        title="Decluttering"
        back={{ to: routes.decluttering, testId: 'decluttering-session-back-link' }}
      />
      <main className="mx-auto flex max-w-3xl flex-col gap-6 px-6 py-6 lg:px-8">
        <DeclutteringSession key={id} sessionId={id} />
      </main>
    </div>
  );
}
