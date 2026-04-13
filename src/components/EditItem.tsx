import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';
import { useCamera } from '../hooks/useCamera';
import { resizeImage } from '../utils/imageUtils';
import { THUMBNAIL_IMAGE_SIZE } from '../constants';

const MATERIALS = ["plastic", "metal", "glass", "wood", "leather", "denim", "cotton", "canvas", "synthetic", "mixed"] as const;

const EditItem: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const item = useLiveQuery(() => db.items.get(id || ''));
  const { capturePhoto } = useCamera();
  const [isProcessing, setIsProcessing] = useState(false);

  const [formData, setFormData] = useState({
    name: '',
    tags: '',
    color: '',
    material: 'mixed' as typeof MATERIALS[number],
    purchaseDate: '',
    purchasePrice: '0',
    weight: '',
    photo: ''
  });

  useEffect(() => {
    if (item) {
      setFormData({
        name: item.name,
        tags: item.tags.join(', '),
        color: item.color,
        material: item.material as any,
        purchaseDate: new Date(item.purchaseDate).toISOString().split('T')[0],
        purchasePrice: item.purchasePrice.toString(),
        weight: item.weight?.toString() || '',
        photo: item.photo
      });
    }
  }, [item]);

  const handleCapture = async () => {
    try {
      setIsProcessing(true);
      const file = await capturePhoto();
      if (file) {
        const base64 = await resizeImage(file, THUMBNAIL_IMAGE_SIZE);
        setFormData(prev => ({ ...prev, photo: base64 }));
      }
    } catch (error) {
      console.error('Photo error:', error);
      alert('Failed to capture photo');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !item) return;

    try {
      await db.items.update(id, {
        name: formData.name,
        tags: formData.tags.split(',').map(t => t.trim()).filter(t => t !== ''),
        color: formData.color,
        material: formData.material,
        purchaseDate: new Date(formData.purchaseDate).getTime(),
        purchasePrice: parseFloat(formData.purchasePrice) || 0,
        weight: parseFloat(formData.weight) || undefined,
        photo: formData.photo
      });
      navigate(`/item/${id}`);
    } catch (error) {
      console.error('Update error:', error);
      alert('Failed to update item');
    }
  };

  if (item === undefined) return <div className="p-8 text-center text-slate-500 font-bold animate-pulse">Loading...</div>;

  return (
    <div data-test-id="edit-item-page" className="max-w-2xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-black text-slate-900 tracking-tight">Edit Item</h2>
        <Link data-test-id="edit-item-cancel-link" to={`/item/${id}`} className="text-slate-400 hover:text-slate-600 font-bold text-sm uppercase tracking-widest">
          Cancel
        </Link>
      </div>

      <form data-test-id="edit-item-form" onSubmit={handleSubmit} className="bg-white p-8 rounded-3xl shadow-xl border border-slate-100 space-y-6">
        {/* Photo Section */}
        <div className="space-y-3">
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest">Item Photo</label>
          <div className="flex items-end gap-6">
            <div className="w-32 h-32 bg-slate-50 rounded-3xl overflow-hidden border-2 border-slate-100 shadow-inner flex items-center justify-center relative group">
              {formData.photo ? (
                <img src={formData.photo} alt="Preview" className="w-full h-full object-cover transition-transform group-hover:scale-110" />
              ) : (
                <span className="text-4xl">📷</span>
              )}
              {isProcessing && (
                <div className="absolute inset-0 bg-white/60 backdrop-blur-sm flex items-center justify-center">
                  <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={handleCapture}
              disabled={isProcessing}
              data-test-id="edit-item-photo-button"
              className="bg-slate-900 hover:bg-slate-800 text-white px-6 py-3 rounded-2xl font-bold text-xs uppercase tracking-widest transition-all active:scale-95 disabled:opacity-50"
            >
              {formData.photo ? 'Change Photo' : 'Add Photo'}
            </button>
          </div>
        </div>

        <div>
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Item Name</label>
          <input
            type="text"
            required
            value={formData.name}
            onChange={e => setFormData(prev => ({ ...prev, name: e.target.value }))}
            data-test-id="edit-item-name-input"
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          />
        </div>

        <div>
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Tags (comma separated)</label>
          <input
            type="text"
            value={formData.tags}
            onChange={e => setFormData(prev => ({ ...prev, tags: e.target.value }))}
            data-test-id="edit-item-tags-input"
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          />
        </div>

        <div className="grid grid-cols-2 gap-6">
          <div>
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Color</label>
            <input
              type="text"
              value={formData.color}
              onChange={e => setFormData(prev => ({ ...prev, color: e.target.value }))}
              data-test-id="edit-item-color-input"
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            />
          </div>
          <div>
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Material</label>
            <select
              value={formData.material}
              onChange={e => setFormData(prev => ({ ...prev, material: e.target.value as any }))}
              data-test-id="edit-item-material-select"
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            >
              {MATERIALS.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-6">
          <div className="col-span-1">
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Weight (kg)</label>
            <input
              type="number"
              step="0.01"
              value={formData.weight}
              onChange={e => setFormData(prev => ({ ...prev, weight: e.target.value }))}
              data-test-id="edit-item-weight-input"
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            />
          </div>
          <div className="col-span-1">
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Price (USD)</label>
            <input
              type="number"
              step="0.01"
              value={formData.purchasePrice}
              onChange={e => setFormData(prev => ({ ...prev, purchasePrice: e.target.value }))}
              data-test-id="edit-item-price-input"
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            />
          </div>
          <div className="col-span-1">
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Date</label>
            <input
              type="date"
              value={formData.purchaseDate}
              onChange={e => setFormData(prev => ({ ...prev, purchaseDate: e.target.value }))}
              data-test-id="edit-item-purchase-date-input"
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all text-xs"
            />
          </div>
        </div>

        <button
          type="submit"
          data-test-id="edit-item-save-button"
          className="w-full bg-blue-600 hover:bg-blue-700 text-white font-black py-5 rounded-3xl shadow-xl shadow-blue-100 transition-all active:scale-[0.98] uppercase tracking-widest"
        >
          Save Changes
        </button>
      </form>
    </div>
  );
};

export default EditItem;
