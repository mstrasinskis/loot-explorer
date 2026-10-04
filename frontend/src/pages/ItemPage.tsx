import { useLocation, useNavigate, useParams } from 'react-router-dom';
import ItemDialog from '../features/inventory/ItemDialog';
import { itemLocationState, readItemIds, routes } from '../routes';

export default function ItemPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const itemIds = readItemIds(location.state);

  // Opened from the chat, the dialog closes by going back to it. Opened by its URL, it has
  // nothing to go back to, so the chat replaces it.
  const close = () => {
    if (location.key === 'default') {
      navigate(routes.home, { replace: true });
    } else {
      navigate(-1);
    }
  };
  // The arrows replace the history entry, so that going back still closes the dialog.
  const open = (itemId: string) =>
    navigate(routes.item(itemId), { replace: true, state: itemLocationState(itemIds) });

  return <ItemDialog itemId={id} itemIds={itemIds} onClose={close} onOpen={open} />;
}
