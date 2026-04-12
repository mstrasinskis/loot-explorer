import React, { useState } from 'react';
import { useCamera } from '../hooks/useCamera';
import { resizeImage } from '../utils/imageUtils';
import { db } from '../db';
import { v4 as uuidv4 } from 'uuid';

const CameraTest: React.FC = () => {
  const { capturePhoto } = useCamera();
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);

  const handleAddPhoto = async () => {
    try {
      setIsProcessing(true);
      const photoFile = await capturePhoto();
      
      if (!photoFile) {
        setIsProcessing(false);
        return;
      }

      const resizedPhotoBase64 = await resizeImage(photoFile);
      setPhotoPreview(resizedPhotoBase64);

      // Add to IndexedDB as an example
      await db.items.add({
        id: uuidv4(),
        creationTime: Date.now(),
        name: `Photo Capture ${new Date().toLocaleTimeString()}`,
        photo: resizedPhotoBase64,
        tags: ['camera', 'capture'],
        color: 'N/A',
        material: 'N/A',
        purchaseDate: Date.now(),
        purchasePrice: 0,
      });

      console.log('Successfully captured and saved photo');
    } catch (error) {
      console.error('Error capturing or resizing photo:', error);
      alert('An error occurred during photo capture.');
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <div className="p-4 bg-white rounded-xl shadow-sm space-y-4">
      <h2 className="text-xl font-bold">Camera Test Component</h2>
      <button
        onClick={handleAddPhoto}
        disabled={isProcessing}
        className={`w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-3 px-4 rounded-lg transition-colors flex items-center justify-center gap-2 ${
          isProcessing ? 'opacity-50 cursor-not-allowed' : ''
        }`}
      >
        <span className="text-xl">📸</span>
        {isProcessing ? 'Processing...' : 'Add by new photo'}
      </button>

      {photoPreview && (
        <div className="mt-4 space-y-2">
          <p className="text-sm font-medium text-slate-500 uppercase">Latest Capture Preview:</p>
          <div className="relative aspect-square w-full max-w-sm mx-auto overflow-hidden rounded-lg border">
            <img 
              src={photoPreview} 
              alt="Latest capture preview" 
              className="w-full h-full object-cover" 
            />
          </div>
          <p className="text-xs text-slate-400 text-center">
            Optimized Base64 size: {(photoPreview.length / 1024).toFixed(1)} KB
          </p>
        </div>
      )}
    </div>
  );
};

export default CameraTest;
