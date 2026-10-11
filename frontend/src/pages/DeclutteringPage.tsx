import AppHeader from '../components/app/AppHeader';
import BackLinkButton from '../components/app/BackLinkButton';
import DeclutteringAnalysis from '../features/decluttering/DeclutteringAnalysis';
import { routes } from '../routes';

export default function DeclutteringPage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <div className="mx-auto max-w-6xl px-4 pt-4 md:px-8 md:pt-6">
        <BackLinkButton to={routes.home} testId="decluttering-back-home-link" />
      </div>
      <DeclutteringAnalysis />
    </div>
  );
}
