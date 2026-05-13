import AppHeader from '../components/app/AppHeader';
import BackLinkButton from '../components/app/BackLinkButton';

export default function QuestsPage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <main className="mx-auto max-w-6xl px-4 py-6 md:px-8">
        <BackLinkButton to="/" />
      </main>
    </div>
  );
}
