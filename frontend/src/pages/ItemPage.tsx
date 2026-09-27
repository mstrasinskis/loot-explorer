import { useLocation, useNavigate } from 'react-router-dom';
import AppHeader from '../components/app/AppHeader';
import BackLinkButton from '../components/app/BackLinkButton';
import { isItemOpenedFromList } from '../features/home';
import ItemDetail from '../features/inventory';
import { routes } from '../routes';

export default function ItemPage() {
  const navigate = useNavigate();
  const location = useLocation();
  // Opened from the list, back returns to the list's history entry, which keeps its search.
  const goBackToList = isItemOpenedFromList(location.state) ? () => navigate(-1) : undefined;

  return (
    <div className="theme-page min-h-screen">
      <AppHeader />
      <div className="mx-auto max-w-6xl px-4 pt-4 md:px-8 md:pt-6">
        <BackLinkButton
          to={routes.inventory}
          onClick={goBackToList}
          testId="item-detail-back-home-link"
        />
      </div>
      <ItemDetail />
    </div>
  );
}
