import { useParams } from 'react-router-dom';
import DeclutteringSession from '../features/decluttering/DeclutteringSession';

export default function DeclutteringSessionPage() {
  const { id = '' } = useParams<{ id: string }>();
  return <DeclutteringSession key={id} sessionId={id} />;
}
