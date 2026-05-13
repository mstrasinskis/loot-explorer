import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { useThemeController } from './hooks/useThemeController';
import HomePage from './pages/HomePage';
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
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/capture" element={<CapturePreview />} />
          <Route path="/item/:id" element={<ItemPage />} />
        </Routes>
      </Router>
    </QueryClientProvider>
  );
}

export default App;
