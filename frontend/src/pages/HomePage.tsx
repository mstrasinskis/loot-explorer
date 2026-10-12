import { Outlet } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import AssistantChat from '../features/assistant/AssistantChat';
import TrialCards from '../features/decluttering/TrialCards';

/**
 * The home page: the active trials of decluttering, the assistant chat with its composer at the
 * foot of the screen, and the item dialog over them while an item is open.
 */
export default function HomePage() {
  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader />
      <TrialCards />
      <AssistantChat />
      <Outlet />
    </div>
  );
}
