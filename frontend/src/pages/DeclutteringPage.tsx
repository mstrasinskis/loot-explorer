import AppHeader from '../components/app/AppHeader';
import DeclutteringAnalysis from '../features/decluttering/DeclutteringAnalysis';
import { routes } from '../routes';

export default function DeclutteringPage() {
  return (
    <div className="min-h-screen">
      <AppHeader
        title="Decluttering"
        back={{ to: routes.home, testId: 'decluttering-back-home-link' }}
      />
      <DeclutteringAnalysis />
    </div>
  );
}
