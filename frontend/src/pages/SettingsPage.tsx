import AppHeader from '../components/app/AppHeader';
import BackLinkButton from '../components/app/BackLinkButton';
import Settings from '../features/settings/Settings';
import { routes } from '../routes';

export default function SettingsPage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <div className="mx-auto max-w-6xl px-4 pt-4 md:px-8 md:pt-6">
        <BackLinkButton to={routes.home} testId="settings-back-home-link" />
      </div>
      <Settings />
    </div>
  );
}
