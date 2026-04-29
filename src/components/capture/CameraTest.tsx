import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useCamera } from '../../hooks/useCamera';
import { fileToDataUrl, resizeImage } from '../../utils/imageUtils';
import { useAppDialog } from '../../hooks/useAppDialog';
import { Button } from '../ui/button';

const CameraTest: React.FC = () => {
  const navigate = useNavigate();
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert } = useAppDialog();
  const [isStarting, setIsStarting] = useState(false);

  const handleStartCapture = async () => {
    try {
      setIsStarting(true);
      // We trigger the camera directly here because mobile browsers (iOS/Chrome)
      // only allow camera access during a "trusted user interaction" (the click event).
      // If we navigate first and then try to trigger auto-capture, it will be blocked.
      const file = await capturePhoto();
      if (file) {
        const sourcePhoto = await fileToDataUrl(file);
        const photoPreview = await resizeImage(sourcePhoto);
        navigate('/capture', { state: { photoPreview, sourcePhoto } });
      }
    } catch (err) {
      console.error('Capture start error:', err);
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsStarting(false);
    }
  };

  return (
    <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-100 space-y-4 h-full flex flex-col justify-center">
      <Button
        onClick={handleStartCapture}
        disabled={isStarting}
        className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 px-4 rounded-xl transition-all active:scale-95 flex items-center justify-center gap-3 shadow-lg shadow-blue-100 disabled:opacity-50"
      >
        <span className="text-2xl">📸</span>
        <div className="text-left">
          <p className="leading-tight">{isStarting ? 'Opening...' : 'Add by new photo'}</p>
          <p className="text-[10px] uppercase tracking-widest opacity-70">AI Recognition</p>
        </div>
      </Button>
      {dialogNode}
    </div>
  );
};

export default CameraTest;
