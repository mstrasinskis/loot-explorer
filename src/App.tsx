import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { useThemeController } from './hooks/useThemeController';
import { routes } from './routes';
import HomePage from './pages/HomePage';
import InventoryPage from './pages/InventoryPage';
import ItemPage from './pages/ItemPage';
import SettingsPage from './pages/SettingsPage';
import CapturePreview from './features/capture';

const queryClient = new QueryClient();

function App() {
  useThemeController();

  return (
    <QueryClientProvider client={queryClient}>
      <Router unstable_useTransitions={false}>
        <Routes>
          <Route path={routes.home} element={<HomePage />} />
          <Route path={routes.inventory} element={<InventoryPage />} />
          <Route path={routes.inventoryCapture} element={<CapturePreview />} />
          <Route path={routes.inventoryItem(':id')} element={<ItemPage />} />
          <Route path={routes.settings} element={<SettingsPage />} />
        </Routes>
      </Router>
    </QueryClientProvider>
  );
}

export default App;
