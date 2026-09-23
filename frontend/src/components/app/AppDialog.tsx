import type React from 'react';
import {
  CheckCircleIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  XCircleIcon,
} from '@heroicons/react/24/outline';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from '../ui/dialog';

export type AppDialogVariant = 'info' | 'success' | 'warning' | 'danger';

export type AppDialogOptions = {
  title: string;
  message: string;
  variant?: AppDialogVariant;
  confirmLabel?: string;
  cancelLabel?: string;
};

export type AppDialogState = AppDialogOptions & {
  mode: 'alert' | 'confirm';
  resolve: (confirmed: boolean) => void;
};

const variantStyles: Record<
  AppDialogVariant,
  {
    icon: React.ComponentType<React.SVGProps<SVGSVGElement>>;
    iconClassName: string;
  }
> = {
  info: {
    icon: InformationCircleIcon,
    iconClassName:
      'bg-blue-50 text-blue-600 ring-blue-100 dark:bg-blue-950/70 dark:text-blue-300 dark:ring-blue-900/60',
  },
  success: {
    icon: CheckCircleIcon,
    iconClassName:
      'bg-emerald-50 text-emerald-600 ring-emerald-100 dark:bg-emerald-950/70 dark:text-emerald-300 dark:ring-emerald-900/60',
  },
  warning: {
    icon: ExclamationTriangleIcon,
    iconClassName:
      'bg-amber-50 text-amber-600 ring-amber-100 dark:bg-amber-950/70 dark:text-amber-300 dark:ring-amber-900/60',
  },
  danger: {
    icon: XCircleIcon,
    iconClassName:
      'bg-red-50 text-red-600 ring-red-100 dark:bg-red-950/70 dark:text-red-300 dark:ring-red-900/60',
  },
};

type AppDialogProps = {
  dialogState: AppDialogState;
  onCancel: () => void;
  onConfirm: () => void;
};

const AppDialog: React.FC<AppDialogProps> = ({ dialogState, onCancel, onConfirm }) => {
  const variant = dialogState.variant ?? 'info';
  const styles = variantStyles[variant];
  const Icon = styles.icon;
  const isConfirm = dialogState.mode === 'confirm';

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
        <div className="flex gap-4">
          <div
            className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ring-1 ${styles.iconClassName}`}
          >
            <Icon className="h-7 w-7" aria-hidden="true" />
          </div>
          <div className="min-w-0 space-y-2">
            <DialogTitle data-test-id="app-dialog-title">{dialogState.title}</DialogTitle>
            <div className="theme-muted-text text-sm font-medium leading-relaxed">
              <DialogDescription data-test-id="app-dialog-message">
                {dialogState.message}
              </DialogDescription>
            </div>
          </div>
        </div>

        <div className="mt-6">
          <DialogFooter>
            {isConfirm && (
              <Button
                type="button"
                data-test-id="app-dialog-cancel-button"
                onClick={onCancel}
                variant="secondary"
              >
                {dialogState.cancelLabel}
              </Button>
            )}
            <Button type="button" data-test-id="app-dialog-confirm-button" onClick={onConfirm}>
              {dialogState.confirmLabel}
            </Button>
          </DialogFooter>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default AppDialog;
