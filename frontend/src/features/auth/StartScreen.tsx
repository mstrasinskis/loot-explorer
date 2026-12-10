import type React from 'react';
import { useState } from 'react';
import { Alert, AlertDescription, AlertTitle } from '../../components/ui/alert';
import NewCatalogForm from './NewCatalogForm';
import ResetPasswordForm from './ResetPasswordForm';
import SignInForm from './SignInForm';
import StartLayout from './StartLayout';

type StartScreenProps = {
  // The stored sign-in expired, or the server answered 401 to it.
  signInExpired: boolean;
};

/**
 * The start screen: *Sign in* to a catalog, *Create a new catalog*, or set a new password with a
 * passkey after *Forgot your password?*.
 */
const StartScreen: React.FC<StartScreenProps> = ({ signInExpired }) => {
  const [view, setView] = useState<'signIn' | 'newCatalog' | 'resetPassword'>('signIn');

  return (
    <StartLayout>
      {signInExpired && view === 'signIn' && (
        <Alert data-test-id="account-rejected-notice">
          <AlertTitle>Your sign-in expired</AlertTitle>
          <AlertDescription>Sign in again with your password or a passkey.</AlertDescription>
        </Alert>
      )}
      {view === 'signIn' && (
        <SignInForm
          onCreate={() => setView('newCatalog')}
          onForgot={() => setView('resetPassword')}
        />
      )}
      {view === 'newCatalog' && <NewCatalogForm onSignIn={() => setView('signIn')} />}
      {view === 'resetPassword' && <ResetPasswordForm onSignIn={() => setView('signIn')} />}
    </StartLayout>
  );
};

export default StartScreen;
