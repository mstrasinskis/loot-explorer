import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { routes } from './routes';
import HomePage from './pages/HomePage';
import ItemPage from './pages/ItemPage';
import CatalogPage from './pages/CatalogPage';
import TrialPage from './pages/TrialPage';
import SettingsPage from './pages/SettingsPage';
import DeclutteringPage from './pages/DeclutteringPage';
import DeclutteringSessionPage from './pages/DeclutteringSessionPage';
import BeforeYouBuyPage from './pages/BeforeYouBuyPage';
import BeforeYouBuySessionPage from './pages/BeforeYouBuySessionPage';
import CapturePreview from './features/capture/CapturePreview';
import AccountGate from './features/account/AccountGate';
import { queryClient } from './api/queryClient';

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Router useTransitions={false}>
        {/* Inside the router, so a link opened before signing in still leads to its page. */}
        <AccountGate>
          <Routes>
            <Route path={routes.home} element={<HomePage />}>
              {/* Children of the home route, so the chat stays mounted under the item or the trial. */}
              <Route
                path={routes.item(':id')}
                element={<ItemPage itemRoute={routes.item} closeTo={routes.home} />}
              />
              <Route path={routes.trial(':id')} element={<TrialPage />} />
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
            <Route path={routes.decluttering} element={<DeclutteringPage />}>
              {/* A child of the page, so the column of groups stays mounted beside the session. */}
              <Route
                path={routes.declutteringSession(':id')}
                element={<DeclutteringSessionPage />}
              />
            </Route>
            <Route path={routes.beforeYouBuy} element={<BeforeYouBuyPage />} />
            <Route path={routes.beforeYouBuySession(':id')} element={<BeforeYouBuySessionPage />} />
          </Routes>
        </AccountGate>
      </Router>
    </QueryClientProvider>
  );
}

export default App;
