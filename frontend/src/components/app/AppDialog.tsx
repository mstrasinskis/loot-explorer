import type React from 'react';
import { Button } from '../ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../ui/dialog';

export type AppDialogOptions = {
  title: string;
  message: string;
  /** A danger confirmation leads to a deletion, so its button is the filled destructive one. */
  variant?: 'default' | 'danger';
  confirmLabel?: string;
  cancelLabel?: string;
};

export type AppDialogState = AppDialogOptions & {
  mode: 'alert' | 'confirm';
  resolve: (confirmed: boolean) => void;
};

type AppDialogProps = {
  dialogState: AppDialogState;
  onCancel: () => void;
  onConfirm: () => void;
};

const AppDialog: React.FC<AppDialogProps> = ({ dialogState, onCancel, onConfirm }) => {
  const isConfirm = dialogState.mode === 'confirm';
  const isDeletion = isConfirm && dialogState.variant === 'danger';

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) {
          onCancel();
        }
      }}
    >
      <DialogContent data-test-id="app-dialog">
        <DialogHeader>
          {/* Clear of the close button in the corner. */}
          <DialogTitle data-test-id="app-dialog-title" className="pr-10">
            {dialogState.title}
          </DialogTitle>
          <DialogDescription data-test-id="app-dialog-message">
            {dialogState.message}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          {isConfirm && (
            <Button
              type="button"
              data-test-id="app-dialog-cancel-button"
              onClick={onCancel}
              variant="ghost"
            >
              {dialogState.cancelLabel}
            </Button>
          )}
          <Button
            type="button"
            data-test-id="app-dialog-confirm-button"
            onClick={onConfirm}
            variant={isDeletion ? 'destructive-filled' : 'default'}
          >
            {dialogState.confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default AppDialog;
