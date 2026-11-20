import type React from 'react';
import { useState } from 'react';
import { Alert, AlertDescription, AlertTitle } from '../../components/ui/alert';
import NewCatalogForm from './NewCatalogForm';
import SignInForm from './SignInForm';
import StartLayout from './StartLayout';

type StartScreenProps = {
  // The server answered 401 to the stored sign-in: it expired, or it was ended.
  signInExpired: boolean;
};

/** The start screen: *Sign in* to a catalog, or *Create a new catalog*. */
const StartScreen: React.FC<StartScreenProps> = ({ signInExpired }) => {
  const [view, setView] = useState<'signIn' | 'newCatalog'>('signIn');

  return (
    <StartLayout>
      {signInExpired && view === 'signIn' && (
        <Alert data-test-id="account-rejected-notice">
          <AlertTitle>Your sign-in expired</AlertTitle>
          <AlertDescription>Sign in again with your password or a passkey.</AlertDescription>
        </Alert>
      )}
      {view === 'signIn' ? (
        <SignInForm onCreate={() => setView('newCatalog')} />
      ) : (
        <NewCatalogForm onSignIn={() => setView('signIn')} />
      )}
    </StartLayout>
  );
};

export default StartScreen;
