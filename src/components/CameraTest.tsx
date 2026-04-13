import React, { useState } from 'react';
import { useCamera } from '../hooks/useCamera';
import { resizeImage, cropImage } from '../utils/imageUtils';
import { db } from '../db';
import { v4 as uuidv4 } from 'uuid';
import { analyzeImage } from '../services/gemini';
import type { GeminiResponse } from '../services/gemini';

const CameraTest: React.FC = () => {
  const { capturePhoto } = useCamera();
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState<GeminiResponse | null>(null);

  const handleAddPhoto = async () => {
    try {
      setIsProcessing(true);
      setAnalysisResult(null);
      const photoFile = await capturePhoto();
      
      if (!photoFile) {
        setIsProcessing(false);
        return;
      }

      const resizedPhotoBase64 = await resizeImage(photoFile);
      setPhotoPreview(resizedPhotoBase64);

      // Call Gemini API
      const result = await analyzeImage(resizedPhotoBase64);
      setAnalysisResult(result);

      // Add each item with its CROPPED photo to IndexedDB
      for (const item of result.items) {
        const croppedPhoto = await cropImage(resizedPhotoBase64, item.box_2d);

        await db.items.add({
          id: uuidv4(),
          creationTime: Date.now(),
          name: item.name,
          photo: croppedPhoto,
          tags: item.tags,
          color: item.color,
          material: item.material,
          weight: item.weight,
          purchaseDate: Date.now(),
          purchasePrice: item.purchasePrice || 0,
        });
      }

      console.log('Successfully analyzed, cropped, and saved items from photo');
    } catch (error) {
      console.error('Error during photo analysis:', error);
      alert(error instanceof Error ? error.message : 'An error occurred during photo capture.');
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
        <div className="mt-4 space-y-4">
          <p className="text-sm font-medium text-slate-500 uppercase">Latest Capture Preview:</p>
          <div className="relative aspect-square w-full max-w-sm mx-auto overflow-hidden rounded-lg border">
            <img 
              src={photoPreview} 
              alt="Latest capture preview" 
              className="w-full h-full object-cover" 
            />
          </div>
          
          {analysisResult && (
            <div className="bg-slate-50 p-4 rounded-lg space-y-2">
              <h3 className="font-bold text-slate-800">Gemini Detected {analysisResult.items.length} items:</h3>
              <div className="divide-y divide-slate-200">
                {analysisResult.items.map((item, idx) => (
                  <div key={idx} className="py-2 text-sm">
                    <p className="font-semibold text-blue-600">{item.name}</p>
                    <p className="text-slate-500 text-xs italic">{item.tags.join(', ')}</p>
                    <p className="text-slate-400 text-[10px] uppercase">
                      {item.color} • {item.material} • {item.weight ? `${item.weight}kg` : 'No weight'} • {item.purchasePrice ? `€${item.purchasePrice}` : 'No price'}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <p className="text-xs text-slate-400 text-center">
            Optimized Base64 size: {(photoPreview.length / 1024).toFixed(1)} KB
            {analysisResult && (
              <span className="block mt-1 font-semibold text-blue-500 uppercase tracking-widest text-[10px]">
                Tokens Used: {analysisResult.totalTokenCount}
              </span>
            )}
          </p>
        </div>
      )}
    </div>
  );
};

export default CameraTest;
