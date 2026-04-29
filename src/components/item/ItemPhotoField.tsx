import React from 'react'
import { ArrowUturnLeftIcon, ArrowUturnRightIcon } from '@heroicons/react/24/outline'
import { Button } from '../ui/button'

type ItemPhotoFieldLayout = 'basic' | 'stacked' | 'split'

type ItemPhotoFieldProps = {
  photo: string
  isProcessingPhoto: boolean
  onCapturePhoto: () => Promise<void> | void
  onRotateLeft: () => Promise<void> | void
  onRotateRight: () => Promise<void> | void
  captureButtonLabel?: string
  captureButtonTestId: string
  previewTestId: string
  rotateLeftButtonTestId: string
  rotateRightButtonTestId: string
  layout?: ItemPhotoFieldLayout
  footer?: React.ReactNode
}

type RotationButtonProps = {
  directionLabel: string
  testId: string
  disabled: boolean
  onClick: () => Promise<void> | void
  variant?: 'basic' | 'soft'
  direction: 'left' | 'right'
}

const RotationButton: React.FC<RotationButtonProps> = ({
  directionLabel,
  testId,
  disabled,
  onClick,
  variant = 'soft',
  direction,
}) => (
  <Button
    type="button"
    variant="outline"
    onClick={onClick}
    disabled={disabled}
    data-test-id={testId}
    aria-label={directionLabel}
    title={directionLabel}
    className={
      variant === 'basic'
        ? 'inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition-all hover:border-slate-300 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800'
        : 'inline-flex h-10 w-10 items-center justify-center rounded-2xl border border-slate-200 bg-white text-slate-700 transition-all hover:border-slate-300 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800'
    }
  >
    {direction === 'left' ? (
      <ArrowUturnLeftIcon className="h-4 w-4" aria-hidden="true" />
    ) : (
      <ArrowUturnRightIcon className="h-4 w-4" aria-hidden="true" />
    )}
  </Button>
)

const ItemPhotoField: React.FC<ItemPhotoFieldProps> = ({
  photo,
  isProcessingPhoto,
  onCapturePhoto,
  onRotateLeft,
  onRotateRight,
  captureButtonLabel,
  captureButtonTestId,
  previewTestId,
  rotateLeftButtonTestId,
  rotateRightButtonTestId,
  layout = 'stacked',
  footer,
}) => {
  const hasPhoto = photo.trim() !== ''
  const rotationButtons = (
    <div className={`flex flex-wrap gap-2 ${layout === 'split' ? 'justify-center' : ''}`}>
      <RotationButton
        directionLabel="Rotate Left"
        testId={rotateLeftButtonTestId}
        disabled={!hasPhoto || isProcessingPhoto}
        onClick={onRotateLeft}
        variant={layout === 'basic' ? 'basic' : 'soft'}
        direction="left"
      />
      <RotationButton
        directionLabel="Rotate Right"
        testId={rotateRightButtonTestId}
        disabled={!hasPhoto || isProcessingPhoto}
        onClick={onRotateRight}
        variant={layout === 'basic' ? 'basic' : 'soft'}
        direction="right"
      />
    </div>
  )

  const photoPreview = (
    <div
      className={
        layout === 'split'
          ? `relative flex aspect-square w-full max-w-[420px] items-center justify-center overflow-hidden rounded-full border border-slate-100 bg-slate-100 shadow-2xl group dark:border-slate-700 dark:bg-slate-800 ${!hasPhoto ? 'min-h-[128px] min-w-[128px]' : ''}`
          : layout === 'stacked'
            ? 'relative flex h-32 w-32 items-center justify-center overflow-hidden rounded-full border-2 border-slate-100 bg-slate-50 shadow-inner group dark:border-slate-700 dark:bg-slate-800'
            : 'relative flex h-24 w-24 items-center justify-center overflow-hidden rounded-xl border-2 border-dashed border-slate-200 bg-slate-100 dark:border-slate-700 dark:bg-slate-800'
      }
    >
      {hasPhoto ? (
        <img
          data-test-id={previewTestId}
          src={photo}
          alt="Preview"
          className="h-full w-full object-cover transition-transform group-hover:scale-110"
        />
      ) : (
        <span className={layout === 'split' ? 'text-6xl' : layout === 'stacked' ? 'text-4xl' : 'text-2xl'}>📷</span>
      )}
      {layout === 'split' && !isProcessingPhoto && (
        <div className="absolute inset-0 flex items-center justify-center">
          <Button
            type="button"
            onClick={onCapturePhoto}
            data-test-id={captureButtonTestId}
            className="rounded-2xl bg-white/90 px-6 py-3 text-xs font-bold uppercase tracking-widest text-slate-900 shadow-xl backdrop-blur-sm transition-all active:scale-95 hover:bg-white dark:bg-slate-900/90 dark:text-slate-100 dark:hover:bg-slate-900"
          >
            {captureButtonLabel ?? (hasPhoto ? 'Replace' : 'Add Photo')}
          </Button>
        </div>
      )}
      {isProcessingPhoto && (
        <div className="absolute inset-0 flex items-center justify-center bg-white/60 backdrop-blur-sm dark:bg-slate-950/70">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-blue-600 border-t-transparent"></div>
        </div>
      )}
    </div>
  )

  if (layout === 'split') {
    return (
      <div className="flex h-full min-h-[320px] flex-col items-center justify-start gap-6 bg-slate-50/40 p-6 dark:bg-slate-900/40 md:p-8">
        <div className="space-y-4 text-center">
          <label className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Photo</label>
          {photoPreview}
          {rotationButtons}
        </div>
        {footer && (
          <div className="w-full max-w-[420px] p-4">
            {footer}
          </div>
        )}
      </div>
    )
  }

  if (layout === 'basic') {
    return (
      <div className="space-y-2">
        <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Photo</label>
        <div className="flex items-start gap-4">
          {photoPreview}
          <div className="space-y-2">
            <Button
              type="button"
              onClick={onCapturePhoto}
              disabled={isProcessingPhoto}
              data-test-id={captureButtonTestId}
              className="rounded-lg bg-blue-600 px-4 py-2 font-medium text-white transition-colors hover:bg-blue-700 disabled:opacity-50"
            >
              {captureButtonLabel ?? (hasPhoto ? 'Retake Photo' : 'Capture Photo')}
            </Button>
            {rotationButtons}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <label className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Photo</label>
      <div className="flex flex-wrap items-end gap-6">
        {photoPreview}
        <div className="flex flex-col gap-2">
          <Button
            type="button"
            onClick={onCapturePhoto}
            disabled={isProcessingPhoto}
            data-test-id={captureButtonTestId}
            className="rounded-2xl bg-slate-900 px-6 py-3 text-xs font-bold uppercase tracking-widest text-white transition-all active:scale-95 hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-white"
          >
            {captureButtonLabel ?? (hasPhoto ? 'Replace' : 'Add Photo')}
          </Button>
          {rotationButtons}
        </div>
      </div>
    </div>
  )
}

export default ItemPhotoField
