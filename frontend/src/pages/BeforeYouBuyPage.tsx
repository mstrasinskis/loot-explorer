import { useLocation } from 'react-router-dom';
import Wannabuy from '../features/beforeYouBuy/BeforeYouBuy';

export default function WannabuyPage() {
  // Each photo, a history entry of its own, gets a page of its own.
  const { key } = useLocation();
  return <Wannabuy key={key} />;
}
