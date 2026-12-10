import React from 'react';
import AppDialog, { type AppDialogOptions, type AppDialogState } from '../components/app/AppDialog';

export const useAppDialog = () => {
  const [dialogState, setDialogState] = React.useState<AppDialogState | null>(null);

  const closeDialog = React.useCallback(
    (confirmed: boolean) => {
      const currentDialogState = dialogState;
      if (!currentDialogState) {
        return;
      }

      setDialogState(null);
      currentDialogState.resolve(confirmed);
    },
    [dialogState],
  );

  const showAlert = React.useCallback((options: AppDialogOptions) => {
    return new Promise<void>((resolve) => {
      setDialogState({
        ...options,
        mode: 'alert',
        confirmLabel: options.confirmLabel ?? 'OK',
        resolve: () => resolve(),
      });
    });
  }, []);

  const showConfirm = React.useCallback((options: AppDialogOptions) => {
    return new Promise<boolean>((resolve) => {
      setDialogState({
        ...options,
        mode: 'confirm',
        confirmLabel: options.confirmLabel ?? 'Confirm',
        cancelLabel: options.cancelLabel ?? 'Cancel',
        resolve,
      });
    });
  }, []);

  const dialogNode = dialogState ? (
    <AppDialog
      dialogState={dialogState}
      onCancel={() => closeDialog(false)}
      onConfirm={() => closeDialog(true)}
    />
  ) : null;

  const cancelDialog = React.useCallback(() => closeDialog(false), [closeDialog]);

  return { dialogNode, isDialogOpen: dialogState !== null, cancelDialog, showAlert, showConfirm };
};
