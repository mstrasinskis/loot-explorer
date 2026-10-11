import { useParams } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import BackLinkButton from '../components/app/BackLinkButton';
import DeclutteringSession from '../features/decluttering/DeclutteringSession';
import { routes } from '../routes';

export default function DeclutteringSessionPage() {
  const { id = '' } = useParams<{ id: string }>();
  // The bottom padding keeps the composer clear of the bottom of a phone's screen.
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <div className="mx-auto max-w-6xl px-4 pt-4 md:px-8 md:pt-6">
        <BackLinkButton to={routes.decluttering} testId="decluttering-session-back-link" />
      </div>
      <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6 md:px-8">
        <DeclutteringSession key={id} sessionId={id} />
      </main>
    </div>
  );
}
