import React from 'react'
import {
  CheckCircleIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  XCircleIcon,
} from '@heroicons/react/24/outline'
import { Button } from '../ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from '../ui/dialog'

export type AppDialogVariant = 'info' | 'success' | 'warning' | 'danger'

export type AppDialogOptions = {
  title: string
  message: string
  variant?: AppDialogVariant
  confirmLabel?: string
  cancelLabel?: string
}

export type AppDialogState = AppDialogOptions & {
  mode: 'alert' | 'confirm'
  resolve: (confirmed: boolean) => void
}

const variantStyles: Record<AppDialogVariant, {
  icon: React.ComponentType<React.SVGProps<SVGSVGElement>>
  iconClassName: string
  confirmClassName: string
}> = {
  info: {
    icon: InformationCircleIcon,
    iconClassName: 'bg-blue-50 text-blue-600 ring-blue-100 dark:bg-blue-950/70 dark:text-blue-300 dark:ring-blue-900/60',
    confirmClassName: 'bg-blue-600 text-white hover:bg-blue-700 focus-visible:ring-blue-500',
  },
  success: {
    icon: CheckCircleIcon,
    iconClassName: 'bg-emerald-50 text-emerald-600 ring-emerald-100 dark:bg-emerald-950/70 dark:text-emerald-300 dark:ring-emerald-900/60',
    confirmClassName: 'bg-emerald-600 text-white hover:bg-emerald-700 focus-visible:ring-emerald-500',
  },
  warning: {
    icon: ExclamationTriangleIcon,
    iconClassName: 'bg-amber-50 text-amber-600 ring-amber-100 dark:bg-amber-950/70 dark:text-amber-300 dark:ring-amber-900/60',
    confirmClassName: 'bg-amber-600 text-white hover:bg-amber-700 focus-visible:ring-amber-500',
  },
  danger: {
    icon: XCircleIcon,
    iconClassName: 'bg-red-50 text-red-600 ring-red-100 dark:bg-red-950/70 dark:text-red-300 dark:ring-red-900/60',
    confirmClassName: 'bg-red-600 text-white hover:bg-red-700 focus-visible:ring-red-500',
  },
}

type AppDialogProps = {
  dialogState: AppDialogState
  onCancel: () => void
  onConfirm: () => void
}

const AppDialog: React.FC<AppDialogProps> = ({ dialogState, onCancel, onConfirm }) => {
  const variant = dialogState.variant ?? 'info'
  const styles = variantStyles[variant]
  const Icon = styles.icon
  const isConfirm = dialogState.mode === 'confirm'

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) {
          onCancel()
        }
      }}
    >
      <DialogContent
        data-test-id="app-dialog"
        showCloseButton={false}
        overlayProps={{
          className: 'z-[100] bg-slate-950/55 backdrop-blur-sm',
        }}
        className="z-[101] w-full max-w-md rounded-3xl border-white/70 bg-white p-6 shadow-2xl shadow-slate-950/20 dark:border-slate-800 dark:bg-slate-950"
      >
        <div className="flex gap-4">
          <div className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ring-1 ${styles.iconClassName}`}>
            <Icon className="h-7 w-7" aria-hidden="true" />
          </div>
          <div className="min-w-0 space-y-2">
            <DialogTitle data-test-id="app-dialog-title" className="theme-heading text-lg font-black leading-tight">
              {dialogState.title}
            </DialogTitle>
            <DialogDescription data-test-id="app-dialog-message" className="theme-muted-text text-sm font-medium leading-relaxed">
              {dialogState.message}
            </DialogDescription>
          </div>
        </div>

        <DialogFooter className="mt-6 flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          {isConfirm && (
            <Button
              type="button"
              variant="secondary"
              data-test-id="app-dialog-cancel-button"
              onClick={onCancel}
              className="theme-button-secondary rounded-xl px-5 py-2.5 text-sm font-bold transition-all active:scale-95"
            >
              {dialogState.cancelLabel}
            </Button>
          )}
          <Button
            type="button"
            data-test-id="app-dialog-confirm-button"
            onClick={onConfirm}
            className={`rounded-xl px-5 py-2.5 text-sm font-bold shadow-sm transition-all active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-950 ${styles.confirmClassName}`}
          >
            {dialogState.confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default AppDialog
