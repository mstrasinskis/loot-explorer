import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';
import { useCamera } from '../hooks/useCamera';
import { resizeImage } from '../utils/imageUtils';
import { THUMBNAIL_IMAGE_SIZE } from '../constants';
import ItemEditorForm from './ItemEditorForm';
import { DEFAULT_ITEM_COLOR, DEFAULT_ITEM_SIZE, ITEM_MATERIALS, ITEM_SIZES, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';
import { isItemColor } from '../itemColor';

const isItemMaterial = (value: string): value is ItemMaterial => {
  return (ITEM_MATERIALS as readonly string[]).includes(value);
};

const isItemSize = (value: string): value is ItemSize => {
  return (ITEM_SIZES as readonly string[]).includes(value);
};

const EditItem: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const item = useLiveQuery(() => db.items.get(id || ''));
  const { capturePhoto } = useCamera();
  const [isProcessing, setIsProcessing] = useState(false);

  const [formData, setFormData] = useState<ItemFormData>({
    name: '',
    owner: 'me',
    description: '',
    size: DEFAULT_ITEM_SIZE,
    tags: '',
    color: DEFAULT_ITEM_COLOR,
    material: 'mixed',
    purchaseDate: '',
    purchasePrice: '0',
    weight: '',
    photo: ''
  });

  useEffect(() => {
    if (item) {
      setFormData({
        name: item.name,
        owner: item.owner || 'me',
        description: item.description || '',
        size: isItemSize(item.size) ? item.size : DEFAULT_ITEM_SIZE,
        tags: item.tags.join(', '),
        color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
        material: isItemMaterial(item.material) ? item.material : 'mixed',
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
        owner: formData.owner.trim() || 'me',
        description: formData.description.trim(),
        size: formData.size,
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
  if (item === null) return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>;

  return (
    <div data-test-id="edit-item-page" className="max-w-4xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-start gap-4">
        <div className="space-y-2">
          <Link
            to={`/item/${id}`}
            className="text-blue-600 font-bold flex items-center gap-2 hover:underline"
          >
            <span>←</span> Back to Item
          </Link>
          <h2 className="text-2xl font-black text-slate-900 tracking-tight">Edit Item</h2>
        </div>
        <Link
          data-test-id="edit-item-cancel-link"
          to={`/item/${id}`}
          className="bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold py-2 px-6 rounded-xl transition-all"
        >
          Cancel
        </Link>
      </div>

      <ItemEditorForm
        formData={formData}
        isProcessingPhoto={isProcessing}
        onChange={updates => setFormData(prev => ({ ...prev, ...updates }))}
        onCapturePhoto={handleCapture}
        onSubmit={handleSubmit}
        submitLabel="Save Changes"
        testIdPrefix="edit-item"
        layout="split"
      />
    </div>
  );
};

export default EditItem;
