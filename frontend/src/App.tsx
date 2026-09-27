import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { routes } from './routes';
import AssistantPage from './pages/AssistantPage';
import HomePage from './pages/HomePage';
import InventoryPage from './pages/InventoryPage';
import ItemPage from './pages/ItemPage';
import SettingsPage from './pages/SettingsPage';
import CapturePreview from './features/capture';
import { AccountGate } from './features/account';
import { queryClient } from './api/queryClient';

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Router useTransitions={false}>
        {/* Inside the router, so a link opened before signing in still leads to its page. */}
        <AccountGate>
          <Routes>
            <Route path={routes.home} element={<HomePage />} />
            <Route path={routes.assistant} element={<AssistantPage />} />
            <Route path={routes.inventory} element={<InventoryPage />} />
            <Route path={routes.inventoryCapture} element={<CapturePreview />} />
            <Route path={routes.inventoryItem(':id')} element={<ItemPage />} />
            <Route path={routes.settings} element={<SettingsPage />} />
          </Routes>
        </AccountGate>
      </Router>
    </QueryClientProvider>
  );
}

export default App;
