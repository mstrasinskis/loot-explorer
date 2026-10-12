import { useLocation, useNavigate, useParams } from 'react-router-dom';
import TrialEnd from '../features/decluttering/TrialEnd';
import { routes } from '../routes';

export default function TrialPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const location = useLocation();

  // Opened from its row, the screen closes by going back to the home page. Opened by its URL, it
  // has nothing to go back to, so the home page replaces it.
  const close = () => {
    if (location.key === 'default') {
      navigate(routes.home, { replace: true });
    } else {
      navigate(-1);
    }
  };

  return <TrialEnd trialId={id} onClose={close} />;
}
