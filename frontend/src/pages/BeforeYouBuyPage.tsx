import { useLocation } from 'react-router-dom';
import BeforeYouBuy from '../features/beforeYouBuy/BeforeYouBuy';

export default function BeforeYouBuyPage() {
  // Each photo, a history entry of its own, gets a page of its own.
  const { key } = useLocation();
  return <BeforeYouBuy key={key} />;
}
