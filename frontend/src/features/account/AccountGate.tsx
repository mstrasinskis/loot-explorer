import type React from 'react';
import { confirmNewAccountSaved, useAuthState } from '../../api/authState';
import { useUserStore } from '../../store';
import NewTokenForm from './NewTokenForm';
import StartScreen from './StartScreen';

/** Shows the start screen instead of `children` while no accepted token is stored. */
const AccountGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const accountToken = useUserStore((state) => state.accountToken);
  const { tokenRejected, newAccount } = useAuthState();

  if (newAccount !== null) {
    return <NewTokenForm account={newAccount} onContinue={confirmNewAccountSaved} />;
  }
  if (accountToken === null || tokenRejected) {
    return <StartScreen rejectedToken={tokenRejected ? accountToken : null} />;
  }
  return children;
};

export default AccountGate;
