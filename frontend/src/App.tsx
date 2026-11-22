import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { routes } from './routes';
import HomePage from './pages/HomePage';
import ItemPage from './pages/ItemPage';
import CatalogPage from './pages/CatalogPage';
import SettingsPage from './pages/SettingsPage';
import BeforeYouBuyPage from './pages/BeforeYouBuyPage';
import BeforeYouBuySessionPage from './pages/BeforeYouBuySessionPage';
import CapturePreview from './features/capture/CapturePreview';
import AccountGate from './features/auth/AccountGate';
import { queryClient } from './api/queryClient';

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Router useTransitions={false}>
        {/* Inside the router, so a link opened before signing in still leads to its page. */}
        <AccountGate>
          <Routes>
            <Route path={routes.home} element={<HomePage />}>
              {/* A child of the home route, so the chat stays mounted under the item. */}
              <Route
                path={routes.item(':id')}
                element={<ItemPage itemRoute={routes.item} closeTo={routes.home} />}
              />
            </Route>
            <Route path={routes.catalog} element={<CatalogPage />}>
              {/* A child of the page, so the grid stays mounted under the item, as it was. */}
              <Route
                path={routes.catalogItem(':id')}
                element={<ItemPage itemRoute={routes.catalogItem} closeTo={routes.catalog} />}
              />
            </Route>
            <Route path={routes.capture} element={<CapturePreview />} />
            <Route path={routes.settings} element={<SettingsPage />} />
            <Route path={routes.beforeYouBuy} element={<BeforeYouBuyPage />} />
            <Route path={routes.beforeYouBuySession(':id')} element={<BeforeYouBuySessionPage />} />
          </Routes>
        </AccountGate>
      </Router>
    </QueryClientProvider>
  );
}

export default App;
