import type React from 'react';
import { useAuthState } from './authState';
import { useUserStore } from '../../store';
import StartScreen from './StartScreen';

/** Shows the start screen instead of `children` while no accepted sign-in is stored. */
const AccountGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const signInSecret = useUserStore((state) => state.signInSecret);
  const signInRejected = useAuthState((state) => state.signInRejected);

  if (signInSecret === null || signInRejected) {
    return <StartScreen signInExpired={signInRejected} />;
  }
  return children;
};

export default AccountGate;
