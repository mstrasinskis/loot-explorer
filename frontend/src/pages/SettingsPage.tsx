import AppHeader from '../components/app/AppHeader';
import Settings from '../features/settings/Settings';
import { routes } from '../routes';

export default function SettingsPage() {
  return (
    <div className="min-h-screen">
      <AppHeader title="Settings" back={{ to: routes.home, testId: 'settings-back-home-link' }} />
      <Settings />
    </div>
  );
}
