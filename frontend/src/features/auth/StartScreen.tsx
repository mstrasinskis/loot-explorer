import type React from 'react';
import { useState } from 'react';
import { Alert, AlertDescription, AlertTitle } from '../../components/ui/alert';
import NewCatalogForm from './NewCatalogForm';
import SignInForm from './SignInForm';
import StartLayout from './StartLayout';
import UseCodeForm from './UseCodeForm';
import { isSecureContext } from './webauthn';

type StartScreenProps = {
  // The stored sign-in expired, or the server answered 401 to it.
  signInExpired: boolean;
};

/**
 * The start screen: *Sign in with a passkey*, *Create a new catalog*, or sign in with a one-time
 * code after *Use a code*. On plain HTTP beyond `localhost`, where no browser makes or uses a
 * passkey, it offers no way in and says where the app opens (ADR-0043).
 */
const StartScreen: React.FC<StartScreenProps> = ({ signInExpired }) => {
  const [view, setView] = useState<'signIn' | 'newCatalog' | 'useCode'>('signIn');

  if (!isSecureContext()) {
    return (
      <StartLayout>
        <div data-test-id="account-insecure-notice" className="flex flex-col gap-2">
          <h2 className="font-heading text-2xl font-medium">Open the secure address</h2>
          <p className="text-muted-foreground">
            Loot Explorer signs you in with a passkey, and browsers give passkeys only to HTTPS
            addresses. Open this server at its HTTPS address, or at localhost on the computer that
            runs it.
          </p>
        </div>
      </StartLayout>
    );
  }

  return (
    <StartLayout>
      {signInExpired && view === 'signIn' && (
        <Alert data-test-id="account-rejected-notice">
          <AlertTitle>Your sign-in expired</AlertTitle>
          <AlertDescription>Sign in again with a passkey.</AlertDescription>
        </Alert>
      )}
      {view === 'signIn' && (
        <SignInForm onCreate={() => setView('newCatalog')} onUseCode={() => setView('useCode')} />
      )}
      {view === 'newCatalog' && <NewCatalogForm onSignIn={() => setView('signIn')} />}
      {view === 'useCode' && <UseCodeForm onSignIn={() => setView('signIn')} />}
    </StartLayout>
  );
};

export default StartScreen;
