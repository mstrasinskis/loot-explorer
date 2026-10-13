import { useParams } from 'react-router-dom';
import BeforeYouBuySession from '../features/beforeYouBuy/BeforeYouBuySession';

export default function BeforeYouBuySessionPage() {
  const { id = '' } = useParams<{ id: string }>();
  return <BeforeYouBuySession key={id} sessionId={id} />;
}
