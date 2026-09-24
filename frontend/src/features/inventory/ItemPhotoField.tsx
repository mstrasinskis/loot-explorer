import type React from 'react';
import { ArrowUturnLeftIcon, ArrowUturnRightIcon } from '@heroicons/react/24/outline';
import { Button } from '../../components/ui/button';

type ItemPhotoFieldLayout = 'basic' | 'stacked' | 'split';

type ItemPhotoFieldProps = {
  photo: string;
  isProcessingPhoto: boolean;
  onCapturePhoto: () => Promise<void> | void;
  onRotateLeft: () => Promise<void> | void;
  onRotateRight: () => Promise<void> | void;
  captureButtonLabel?: string;
  captureButtonTestId: string;
  previewTestId: string;
  rotateLeftButtonTestId: string;
  rotateRightButtonTestId: string;
  layout?: ItemPhotoFieldLayout;
  footer?: React.ReactNode;
};

type RotationButtonProps = {
  directionLabel: string;
  testId: string;
  disabled: boolean;
  onClick: () => Promise<void> | void;
  variant?: 'basic' | 'soft';
  direction: 'left' | 'right';
};

const RotationButton: React.FC<RotationButtonProps> = ({
  directionLabel,
  testId,
  disabled,
  onClick,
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
  >
    {direction === 'left' ? (
      <ArrowUturnLeftIcon className="h-4 w-4" aria-hidden="true" />
    ) : (
      <ArrowUturnRightIcon className="h-4 w-4" aria-hidden="true" />
    )}
  </Button>
);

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
  const hasPhoto = photo.trim() !== '';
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
  );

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
        <span
          className={
            layout === 'split' ? 'text-6xl' : layout === 'stacked' ? 'text-4xl' : 'text-2xl'
          }
        >
          📷
        </span>
      )}
      {layout === 'split' && !isProcessingPhoto && (
        <div className="absolute inset-0 flex items-center justify-center">
          <Button
            type="button"
            onClick={onCapturePhoto}
            data-test-id={captureButtonTestId}
            variant="secondary"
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
  );

  if (layout === 'split') {
    return (
      <div className="flex h-full min-h-[320px] flex-col items-center justify-start gap-6 bg-slate-50/40 p-6 dark:bg-slate-900/40 md:p-8">
        <div className="space-y-4 text-center">
          <span className="theme-subtle-text block text-xs font-black uppercase tracking-widest">
            Photo
          </span>
          {photoPreview}
          {rotationButtons}
        </div>
        {footer && <div className="w-full max-w-[420px] p-4">{footer}</div>}
      </div>
    );
  }

  if (layout === 'basic') {
    return (
      <div className="space-y-2">
        <span className="block text-sm font-semibold text-slate-700 dark:text-slate-300">
          Photo
        </span>
        <div className="flex items-start gap-4">
          {photoPreview}
          <div className="space-y-2">
            <Button
              type="button"
              onClick={onCapturePhoto}
              disabled={isProcessingPhoto}
              data-test-id={captureButtonTestId}
              variant="default"
            >
              {captureButtonLabel ?? (hasPhoto ? 'Retake Photo' : 'Capture Photo')}
            </Button>
            {rotationButtons}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <span className="theme-subtle-text block text-xs font-black uppercase tracking-widest">
        Photo
      </span>
      <div className="flex flex-wrap items-end gap-6">
        {photoPreview}
        <div className="flex flex-col gap-2">
          <Button
            type="button"
            onClick={onCapturePhoto}
            disabled={isProcessingPhoto}
            data-test-id={captureButtonTestId}
            variant="default"
          >
            {captureButtonLabel ?? (hasPhoto ? 'Replace' : 'Add Photo')}
          </Button>
          {rotationButtons}
        </div>
      </div>
    </div>
  );
};

export default ItemPhotoField;
