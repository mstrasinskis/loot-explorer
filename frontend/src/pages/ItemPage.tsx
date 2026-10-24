import { useLocation, useNavigate, useParams } from 'react-router-dom';
import ItemDialog from '../features/inventory/ItemDialog';
import { itemLocationState, readItemIds } from '../routes';

type ItemPageProps = {
  /** The item's route under its page: the chat's, or the catalog's. */
  itemRoute: (id: string) => string;
  /** The page under the item, which an item opened by its URL closes to. */
  closeTo: string;
};

export default function ItemPage({ itemRoute, closeTo }: ItemPageProps) {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const itemIds = readItemIds(location.state);

  // Opened from its page, the item closes by going back to it. Opened by its URL, it has nothing
  // to go back to, so the page replaces it. The links that open another item while one is open
  // replace its entry, so its number in the router's history is the one it opened with.
  const close = () => {
    const entry = (window.history.state as { idx?: number } | null)?.idx ?? 0;
    if (entry === 0) {
      navigate(closeTo, { replace: true });
    } else {
      navigate(-1);
    }
  };
  // The arrows replace the history entry, so that going back still closes the item.
  const open = (itemId: string) =>
    navigate(itemRoute(itemId), { replace: true, state: itemLocationState(itemIds) });

  return <ItemDialog itemId={id} itemIds={itemIds} onClose={close} onOpen={open} />;
}
