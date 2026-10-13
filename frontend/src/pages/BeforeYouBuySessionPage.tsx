import { useParams } from 'react-router-dom';
import WannabuySession from '../features/beforeYouBuy/BeforeYouBuySession';

export default function WannabuySessionPage() {
  const { id = '' } = useParams<{ id: string }>();
  return <WannabuySession key={id} sessionId={id} />;
}
