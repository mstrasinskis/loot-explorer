import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { useThemeController } from './hooks/useThemeController';
import HomePage from './pages/HomePage';
import InventoryPage from './pages/InventoryPage';
import QuestsPage from './pages/QuestsPage';
import SkillsPage from './pages/SkillsPage';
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
          <Route path="/" element={<HomePage />} />
          <Route path="/inventory" element={<InventoryPage />} />
          <Route path="/inventory/capture" element={<CapturePreview />} />
          <Route path="/inventory/item/:id" element={<ItemPage />} />
          <Route path="/quests" element={<QuestsPage />} />
          <Route path="/skills" element={<SkillsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </Router>
    </QueryClientProvider>
  );
}

export default App;
