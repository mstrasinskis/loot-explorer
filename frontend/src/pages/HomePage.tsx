import { Outlet } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import AssistantChat from '../features/assistant/AssistantChat';
import CaptureButton from '../features/capture/CaptureButton';

/**
 * The home page: the assistant chat, the floating capture button, and the item dialog over them
 * while an item is open.
 */
export default function HomePage() {
  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <AssistantChat />
      <CaptureButton />
      <Outlet />
    </div>
  );
}
