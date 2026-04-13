import React, { useState, useEffect } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useCamera } from "../hooks/useCamera";
import { resizeImage, cropImage } from "../utils/imageUtils";
import { analyzeImage } from "../services/gemini";
import type { GeminiDetectedItem } from "../services/gemini";
import { db } from "../db";
import { v4 as uuidv4 } from "uuid";

interface PendingItem extends GeminiDetectedItem {
  id: string;
  croppedPhoto: string;
  ignored: boolean;
}

const CapturePreview: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { capturePhoto } = useCamera();
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [pendingItems, setPendingItems] = useState<PendingItem[]>([]);
  const [totalTokens, setTotalTokens] = useState(0);
  const hasAutoCaptured = React.useRef(false);

  const autoCapture = location.state?.autoCapture;

  // Auto-trigger camera on mount if coming from a user click
  useEffect(() => {
    // Important part to avoid double auto capturing
    if (hasAutoCaptured.current) return;
    hasAutoCaptured.current = true;

    if (autoCapture) {
      handleCapture();
    }
  }, [autoCapture]);

  const handleCapture = async () => {
    try {
      const file = await capturePhoto();

      if (!file) {
        // If it wasn't an auto-capture attempt (meaning user clicked manually),
        // we stay here. If it was auto and failed/cancelled, we still stay
        // to show the fallback button.
        return;
      }

      setIsAnalyzing(true);
      const resizedBase64 = await resizeImage(file);
      setPhotoPreview(resizedBase64);

      const result = await analyzeImage(resizedBase64);
      setTotalTokens(result.totalTokenCount);

      const items: PendingItem[] = [];
      for (const item of result.items) {
        const cropped = await cropImage(resizedBase64, item.box_2d);
        items.push({
          ...item,
          id: uuidv4(),
          croppedPhoto: cropped,
          ignored: false,
        });
      }
      setPendingItems(items);
    } catch (error) {
      console.error("Analysis error:", error);
      alert("Failed to analyze photo.");
    } finally {
      setIsAnalyzing(false);
    }
  };

  const toggleIgnore = (id: string) => {
    setPendingItems((prev) =>
      prev.map((item) =>
        item.id === id ? { ...item, ignored: !item.ignored } : item,
      ),
    );
  };

  const saveAll = async () => {
    try {
      const itemsToSave = pendingItems.filter((item) => !item.ignored);
      for (const item of itemsToSave) {
        await db.items.add({
          id: item.id,
          creationTime: Date.now(),
          name: item.name,
          photo: item.croppedPhoto,
          tags: item.tags,
          color: item.color,
          material: item.material,
          weight: item.weight,
          purchaseDate: Date.now(),
          purchasePrice: item.purchasePrice || 0,
        });
      }
      navigate("/");
    } catch (error) {
      console.error("Save error:", error);
      alert("Failed to save items.");
    }
  };

  if (isAnalyzing && photoPreview) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
        <div className="max-w-4xl w-full relative aspect-video rounded-3xl overflow-hidden shadow-2xl border-4 border-white/10 bg-black/20">
          <img
            src={photoPreview}
            alt="Analyzing"
            className="w-full h-full object-contain blur-sm brightness-50"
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
  }

  if (isAnalyzing) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-8 space-y-4 bg-slate-50">
        <div className="w-16 h-16 border-4 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
        <p className="text-slate-600 font-bold animate-pulse text-lg tracking-tight">AI is identifying your items...</p>
      </div>
    );
  }


  // Fallback UI if camera hasn't been triggered or was blocked
  if (!photoPreview) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-8 space-y-6 bg-slate-50">
        <div className="text-center space-y-2">
          <h2 className="text-2xl font-bold text-slate-800 tracking-tight">
            Capture Item
          </h2>
          <p className="text-slate-500 font-medium">
            Click below to start the camera.
          </p>
        </div>
        <button
          onClick={handleCapture}
          className="bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 px-10 rounded-2xl shadow-xl shadow-blue-100 transition-all active:scale-95 flex items-center gap-3"
        >
          <span className="text-2xl">📸</span>
          Open Camera
        </button>
        <button
          onClick={() => navigate("/")}
          className="text-slate-400 hover:text-slate-600 font-bold text-sm tracking-wide uppercase"
        >
          Cancel
        </button>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto p-4 md:p-8 space-y-8 pb-32 min-h-screen">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-bold text-slate-800 tracking-tight">
          Review Items
        </h2>
        <button
          onClick={() => navigate("/")}
          className="text-slate-400 hover:text-slate-600 font-bold text-sm tracking-wide uppercase"
        >
          Cancel
        </button>
      </div>

      {photoPreview && (
        <div className="relative aspect-video rounded-3xl overflow-hidden border-4 border-white shadow-xl bg-slate-900">
          <img
            src={photoPreview}
            alt="Original"
            className="w-full h-full object-contain"
          />
          <div className="absolute bottom-4 left-4 bg-black/60 backdrop-blur-md px-4 py-2 rounded-full text-white text-[10px] font-bold uppercase tracking-widest">
            Tokens used: {totalTokens}
          </div>
        </div>
      )}

      <div className="space-y-4">
        {pendingItems.map((item) => (
          <div
            key={item.id}
            className={`bg-white p-4 rounded-3xl shadow-sm border flex gap-4 transition-all duration-300 ${
              item.ignored
                ? "opacity-40 grayscale border-slate-100"
                : "opacity-100 border-slate-100"
            }`}
          >
            <div className="w-24 h-24 rounded-2xl overflow-hidden flex-shrink-0 bg-slate-50 border border-slate-100">
              <img
                src={item.croppedPhoto}
                alt={item.name}
                className="w-full h-full object-cover"
              />
            </div>
            <div className="flex-1 min-w-0 py-1">
              <h3
                className={`font-bold text-slate-900 truncate ${item.ignored ? "line-through" : ""}`}
              >
                {item.name}
              </h3>
              <p className="text-slate-500 text-xs italic truncate mb-2">
                {item.tags.join(", ")}
              </p>
              {!item.ignored && (
                <div className="flex flex-wrap gap-2 text-[10px] uppercase font-bold text-slate-400">
                  <span className="bg-slate-50 px-2 py-1 rounded-md">
                    {item.color}
                  </span>
                  <span className="bg-slate-50 px-2 py-1 rounded-md">
                    {item.material}
                  </span>
                  <span className="bg-slate-50 px-2 py-1 rounded-md">
                    {item.weight} kg
                  </span>
                  <span className="bg-blue-50 text-blue-600 px-2 py-1 rounded-md">
                    €{item.purchasePrice}
                  </span>
                </div>
              )}
            </div>
            <button
              onClick={() => toggleIgnore(item.id)}
              className={`self-center px-4 py-2 rounded-2xl transition-all active:scale-90 font-bold text-xs ${
                item.ignored
                  ? "bg-blue-600 text-white shadow-lg shadow-blue-100"
                  : "bg-slate-50 text-slate-400 hover:bg-red-50 hover:text-red-500"
              }`}
            >
              {item.ignored ? "KEEP" : "IGNORE"}
            </button>
          </div>
        ))}

        {pendingItems.length === 0 && !isAnalyzing && (
          <div className="text-center py-16 bg-white rounded-3xl border-2 border-dashed border-slate-200">
            <p className="text-slate-400 font-medium">
              No items detected or all ignored.
            </p>
            <button
              onClick={handleCapture}
              className="mt-4 text-blue-600 font-extrabold hover:underline uppercase text-sm tracking-wider"
            >
              Try again
            </button>
          </div>
        )}
      </div>

      <div className="fixed bottom-0 left-0 right-0 p-6 bg-white/80 backdrop-blur-xl border-t border-slate-100 z-50">
        <div className="max-w-2xl mx-auto">
          <button
            onClick={saveAll}
            disabled={pendingItems.filter((i) => !i.ignored).length === 0}
            className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 rounded-2xl shadow-lg shadow-blue-200 transition-all active:scale-95 disabled:opacity-50 disabled:grayscale flex justify-between px-8 items-center"
          >
            <span className="uppercase tracking-widest text-xs opacity-80">
              Final Step
            </span>
            <span>
              Save {pendingItems.filter((i) => !i.ignored).length} Items
            </span>
            <span className="text-xl">✨</span>
          </button>
        </div>
      </div>
    </div>
  );
};

export default CapturePreview;
