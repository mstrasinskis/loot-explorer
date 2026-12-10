import type React from 'react';
import { useAuthState } from './authState';
import { useUserStore } from '../../store';
import StartScreen from './StartScreen';

/**
 * Shows the start screen instead of `children` while no accepted sign-in is stored. A sign-in
 * past its expiry counts as ended, because the browser no longer sends its cookie.
 */
const AccountGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const signIn = useUserStore((state) => state.signIn);
  const signInRejected = useAuthState((state) => state.signInRejected);
  const signInExpired = signInRejected || (signIn !== null && signIn.expiresAt <= Date.now());

  if (signIn === null || signInExpired) {
    return <StartScreen signInExpired={signInExpired} />;
  }
  return children;
};

export default AccountGate;
