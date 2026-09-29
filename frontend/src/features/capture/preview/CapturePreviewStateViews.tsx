import type React from 'react';
import { Button } from '../../../components/ui/button';

type CapturePreviewAnalyzingViewProps = {
  photoPreview: string;
};

export const CapturePreviewAnalyzingView: React.FC<CapturePreviewAnalyzingViewProps> = ({
  photoPreview,
}) => {
  return (
    <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
      <div className="w-fit max-w-full relative rounded-3xl overflow-hidden shadow-2xl border-4 border-white/10 bg-black/20">
        <img
          src={photoPreview}
          alt="Analyzing"
          className="block max-h-screen max-w-full w-auto h-auto blur-sm brightness-50"
        />
        <div className="absolute inset-0 flex flex-col items-center justify-center space-y-6 bg-black/20 backdrop-blur-[2px]">
          <div className="w-20 h-20 border-4 border-blue-500 border-t-transparent rounded-full animate-spin shadow-lg"></div>
          <div className="text-center space-y-2">
            <p className="text-white font-black text-2xl tracking-tighter animate-pulse drop-shadow-md">
              Analyzing Items...
            </p>
            <p className="text-blue-300 font-bold uppercase tracking-[0.2em] text-[10px]">
              AI is identifying your items
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

type CapturePreviewEmptyCaptureViewProps = {
  onOpenCamera: () => void;
  onCancel: () => void;
};

export const CapturePreviewEmptyCaptureView: React.FC<CapturePreviewEmptyCaptureViewProps> = ({
  onOpenCamera,
  onCancel,
}) => {
  return (
    <div className="theme-page min-h-screen flex flex-col items-center justify-center space-y-6 p-8 text-center">
      <div className="space-y-2">
        <h2 className="theme-heading text-2xl font-bold tracking-tight">Capture Belongings</h2>
        <p className="theme-muted-text mx-auto max-w-xs">
          Take a photo to let Loot Explorer AI identify and organize your items.
        </p>
      </div>
      <Button onClick={onOpenCamera} variant="default" size="lg">
        <span className="text-2xl">📸</span>
        Open Camera
      </Button>
      <Button variant="link" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  );
};
