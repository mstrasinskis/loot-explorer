import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { v4 as uuidv4 } from 'uuid';
import { db } from '../db';
import { useCamera } from '../hooks/useCamera';
import { resizeImage } from '../utils/imageUtils';
import { THUMBNAIL_IMAGE_SIZE } from '../constants';
import { DEFAULT_ITEM_SIZE, ITEM_MATERIALS, ITEM_SIZE_OPTIONS, type ItemMaterial, type ItemSize } from './itemFormSchema';

const AddItemForm: React.FC = () => {
  const navigate = useNavigate();
  const { capturePhoto } = useCamera();
  const [isProcessing, setIsProcessing] = useState(false);

  const [formData, setFormData] = useState({
    name: '',
    owner: 'me',
    description: '',
    size: DEFAULT_ITEM_SIZE,
    tags: '',
    color: '',
    material: 'mixed' as ItemMaterial,
    purchaseDate: new Date().toISOString().split('T')[0],
    purchasePrice: '0',
    weight: '',
    photo: ''
  });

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
    if (!formData.name) {
      alert('Name is required');
      return;
    }

    try {
      await db.items.add({
        id: uuidv4(),
        creationTime: Date.now(),
        name: formData.name,
        owner: formData.owner.trim() || 'me',
        description: formData.description.trim(),
        size: formData.size,
        photo: formData.photo,
        tags: formData.tags.split(',').map(t => t.trim()).filter(t => t !== ''),
        color: formData.color,
        material: formData.material,
        purchaseDate: new Date(formData.purchaseDate).getTime(),
        purchasePrice: parseFloat(formData.purchasePrice) || 0,
        weight: parseFloat(formData.weight) || undefined
      });
      navigate('/');
    } catch (error) {
      console.error('Save error:', error);
      alert('Failed to save item');
    }
  };

  return (
    <div data-test-id="add-item-form-container" className="max-w-2xl mx-auto bg-white p-6 rounded-2xl shadow-md space-y-6">
      <h2 className="text-2xl font-bold text-slate-800">Add New Item</h2>
      
      <form data-test-id="add-item-form" onSubmit={handleSubmit} className="space-y-4">
        {/* Photo Section */}
        <div className="space-y-2">
          <label className="block text-sm font-semibold text-slate-700">Photo</label>
          <div className="flex items-center gap-4">
            <div className="w-24 h-24 bg-slate-100 rounded-xl overflow-hidden flex items-center justify-center border-2 border-dashed border-slate-200">
              {formData.photo ? (
                <img data-test-id="item-photo-preview" src={formData.photo} alt="Preview" className="w-full h-full object-cover" />
              ) : (
                <span className="text-2xl">📷</span>
              )}
            </div>
            <button
              type="button"
              onClick={handleCapture}
              disabled={isProcessing}
              data-test-id="capture-photo-button"
              className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-medium transition-colors disabled:opacity-50"
            >
              {isProcessing ? 'Processing...' : formData.photo ? 'Retake Photo' : 'Capture Photo'}
            </button>
          </div>
        </div>

        {/* Name */}
        <div>
          <label className="block text-sm font-semibold text-slate-700">Name</label>
          <input
            type="text"
            required
            value={formData.name}
            onChange={e => setFormData(prev => ({ ...prev, name: e.target.value }))}
            data-test-id="item-name-input"
            className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            placeholder="e.g., Blue Cotton T-shirt"
          />
        </div>

        <div>
          <label className="block text-sm font-semibold text-slate-700">Owner</label>
          <input
            type="text"
            required
            value={formData.owner}
            onChange={e => setFormData(prev => ({ ...prev, owner: e.target.value }))}
            data-test-id="item-owner-input"
            className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            placeholder="e.g., me"
          />
        </div>

        <div>
          <label className="block text-sm font-semibold text-slate-700">Description</label>
          <input
            type="text"
            value={formData.description}
            onChange={e => setFormData(prev => ({ ...prev, description: e.target.value }))}
            data-test-id="item-description-input"
            className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            placeholder="e.g., Lightweight jacket for daily commute"
          />
        </div>

        {/* Tags */}
        <div>
          <label className="block text-sm font-semibold text-slate-700">Tags (comma separated)</label>
          <input
            type="text"
            value={formData.tags}
            onChange={e => setFormData(prev => ({ ...prev, tags: e.target.value }))}
            data-test-id="item-tags-input"
            className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            placeholder="e.g., apparel, summer, casual"
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          {/* Color */}
          <div>
            <label className="block text-sm font-semibold text-slate-700">Color</label>
            <input
              type="text"
              value={formData.color}
              onChange={e => setFormData(prev => ({ ...prev, color: e.target.value }))}
              data-test-id="item-color-input"
              className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
              placeholder="e.g., blue"
            />
          </div>

          {/* Material */}
          <div>
            <label className="block text-sm font-semibold text-slate-700">Material</label>
            <select
              value={formData.material}
              onChange={e => setFormData(prev => ({ ...prev, material: e.target.value as ItemMaterial }))}
              data-test-id="item-material-select"
              className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            >
              {ITEM_MATERIALS.map(m => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="block text-sm font-semibold text-slate-700">Size</label>
          <select
            value={formData.size}
            onChange={e => setFormData(prev => ({ ...prev, size: e.target.value as ItemSize }))}
            data-test-id="item-size-select"
            className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
          >
            <option value="" disabled>Select an approximate size...</option>
            {ITEM_SIZE_OPTIONS.map(size => (
              <option key={size.value} value={size.value}>{size.label}</option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-4">
          {/* Purchase Date */}
          <div>
            <label className="block text-sm font-semibold text-slate-700">Purchase Date</label>
            <input
              type="date"
              value={formData.purchaseDate}
              onChange={e => setFormData(prev => ({ ...prev, purchaseDate: e.target.value }))}
              data-test-id="item-purchase-date-input"
              className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            />
          </div>

          {/* Price */}
          <div>
            <label className="block text-sm font-semibold text-slate-700">Price</label>
            <input
              type="number"
              step="0.01"
              value={formData.purchasePrice}
              onChange={e => setFormData(prev => ({ ...prev, purchasePrice: e.target.value }))}
              data-test-id="item-price-input"
              className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            />
          </div>
        </div>

        {/* Weight */}
        <div>
          <label className="block text-sm font-semibold text-slate-700">Weight (kg)</label>
          <input
            type="number"
            step="0.01"
            value={formData.weight}
            onChange={e => setFormData(prev => ({ ...prev, weight: e.target.value }))}
            data-test-id="item-weight-input"
            className="mt-1 block w-full rounded-xl border-slate-200 shadow-sm focus:border-blue-500 focus:ring-blue-500 border p-2.5"
            placeholder="e.g., 0.25"
          />
        </div>

        <div className="pt-4 flex gap-3">
          <button
            type="submit"
            data-test-id="save-item-button"
            className="flex-1 bg-blue-600 hover:bg-blue-700 text-white font-bold py-3 rounded-xl transition-all active:scale-95"
          >
            Save Item
          </button>
          <button
            type="button"
            onClick={() => navigate('/')}
            data-test-id="cancel-add-item-button"
            className="flex-1 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold py-3 rounded-xl transition-all active:scale-95"
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
};

export default AddItemForm;
