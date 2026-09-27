import AppHeader from '../components/app/AppHeader';
import BackLinkButton from '../components/app/BackLinkButton';
import AssistantChat from '../features/assistant';
import { routes } from '../routes';

export default function AssistantPage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <div className="mx-auto max-w-6xl px-4 pt-4 md:px-8 md:pt-6">
        <BackLinkButton to={routes.home} testId="assistant-back-home-link" />
      </div>
      <AssistantChat />
    </div>
  );
}
