import AppHeader from '../components/app/AppHeader';
import BackLinkButton from '../components/app/BackLinkButton';
import ReviewAnalysis from '../features/decluttering/DeclutteringAnalysis';
import { routes } from '../routes';

export default function ReviewPage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <div className="mx-auto max-w-6xl px-4 pt-4 md:px-8 md:pt-6">
        <BackLinkButton to={routes.home} testId="review-back-home-link" />
      </div>
      <ReviewAnalysis />
    </div>
  );
}
