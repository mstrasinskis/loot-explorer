import { Outlet } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import AssistantChat from '../features/assistant/AssistantChat';
import TrialCards from '../features/decluttering/TrialCards';

/**
 * The home page: the active trials of decluttering, the assistant chat with its composer at the
 * foot of the screen, and an open item, a sheet over them on the phone and a panel beside them on
 * the desktop.
 */
export default function HomePage() {
  return (
    <div className="flex min-h-dvh">
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader />
        <TrialCards />
        <AssistantChat />
      </div>
      <Outlet />
    </div>
  );
}
