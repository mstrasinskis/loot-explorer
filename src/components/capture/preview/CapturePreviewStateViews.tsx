import type React from 'react'
import { Button } from '../../ui/button'

type CapturePreviewAnalyzingViewProps = {
  photoPreview: string
}

export const CapturePreviewAnalyzingView: React.FC<CapturePreviewAnalyzingViewProps> = ({ photoPreview }) => {
  return (
    <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
      <div className="max-w-4xl w-full relative rounded-3xl overflow-hidden shadow-2xl border-4 border-white/10 bg-black/20">
        <img src={photoPreview} alt="Analyzing" className="w-full h-auto blur-sm brightness-50" />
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
  )
}

type CapturePreviewEmptyCaptureViewProps = {
  onOpenCamera: () => void
  onCancel: () => void
}

export const CapturePreviewEmptyCaptureView: React.FC<CapturePreviewEmptyCaptureViewProps> = ({
  onOpenCamera,
  onCancel,
}) => {
  return (
    <div className="theme-page min-h-screen flex flex-col items-center justify-center space-y-6 p-8 text-center">
      <div className="space-y-2">
        <h2 className="theme-heading text-2xl font-bold tracking-tight">Capture Belongings</h2>
        <p className="theme-muted-text mx-auto max-w-xs">Take a photo to let Saccus AI identify and organize your items.</p>
      </div>
      <Button
        onClick={onOpenCamera}
        className="bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 px-10 rounded-2xl shadow-xl shadow-blue-100 transition-all active:scale-95 flex items-center gap-3"
      >
        <span className="text-2xl">📸</span>
        Open Camera
      </Button>
      <Button variant="link" onClick={onCancel} className="theme-subtle-text h-auto p-0 font-bold text-sm tracking-wide uppercase hover:text-slate-600 dark:hover:text-slate-300">
        Cancel
      </Button>
    </div>
  )
}
