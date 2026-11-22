import { Outlet } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import AssistantChat from '../features/assistant/AssistantChat';

/**
 * The home page: the assistant chat with its composer at the foot of the screen, and an open item,
 * a sheet over it on the phone and a panel beside it on the desktop.
 */
export default function HomePage() {
  return (
    <div className="flex min-h-dvh">
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader />
        <AssistantChat />
      </div>
      <Outlet />
    </div>
  );
}
