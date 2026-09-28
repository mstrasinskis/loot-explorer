import { Outlet } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import AssistantChat from '../features/assistant';
import { CaptureButton } from '../features/capture';

/** The home page: the assistant chat, with the item dialog over it while an item is open. */
export default function HomePage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <AssistantChat addItemButton={<CaptureButton />} />
      <Outlet />
    </div>
  );
}
