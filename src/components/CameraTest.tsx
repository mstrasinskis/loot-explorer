import React from 'react';
import { useNavigate } from 'react-router-dom';

const CameraTest: React.FC = () => {
  const navigate = useNavigate();

  return (
    <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-100 space-y-4 h-full flex flex-col justify-center">
      <button
        onClick={() => navigate('/capture', { state: { autoCapture: true } })}
        className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 px-4 rounded-xl transition-all active:scale-95 flex items-center justify-center gap-3 shadow-lg shadow-blue-100"
      >
        <span className="text-2xl">📸</span>
        <div className="text-left">
          <p className="leading-tight">Add by new photo</p>
          <p className="text-[10px] uppercase tracking-widest opacity-70">AI Recognition</p>
        </div>
      </button>
    </div>
  );
};

export default CameraTest;
