import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { v4 as uuidv4 } from 'uuid';
import { useCamera } from '../hooks/useCamera';
import { resizeImage, rotateImage } from '../utils/imageUtils';
import { THUMBNAIL_IMAGE_SIZE } from '../constants';
import { DEFAULT_ITEM_COLOR, DEFAULT_ITEM_SIZE, ITEM_MATERIALS, ITEM_SIZE_OPTIONS, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';
import ColorDotSelector from './ColorDotSelector';
import ItemPhotoField from './ItemPhotoField';
import PresentIcon from './PresentIcon';
import PresentToggle from './PresentToggle';
import PurchaseDateField from './PurchaseDateField';
import { saveItemWithPhoto } from '../itemStore';
import { PRESENT_LABEL } from '../itemPresent';
import { DEFAULT_PURCHASE_DATE_INPUT } from '../itemPurchaseDate';
import { getTodayDateInputValue, parseDateInputValue } from '../utils/dateInputUtils';

const AddItemForm: React.FC = () => {
  const navigate = useNavigate();
  const { capturePhoto } = useCamera();
  const [isProcessing, setIsProcessing] = useState(false);
  const todayDateInputValue = getTodayDateInputValue();

  const [formData, setFormData] = useState<ItemFormData>({
    name: '',
    owner: 'me',
    description: '',
    size: DEFAULT_ITEM_SIZE,
    tags: '',
    color: DEFAULT_ITEM_COLOR,
    material: 'mixed' as ItemMaterial,
    purchaseDate: todayDateInputValue,
    purchaseDateInput: DEFAULT_PURCHASE_DATE_INPUT,
    purchasePrice: '0',
    isPresent: false,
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

  const handlePresentToggle = (isPresent: boolean) => {
    setFormData(prev => ({
      ...prev,
      isPresent,
      purchasePrice: isPresent ? '0' : prev.purchasePrice,
    }));
  };

  const handleRotatePhoto = async (quarterTurns: number) => {
    if (formData.photo.trim() === '') {
      return;
    }

    try {
      setIsProcessing(true);
      const rotatedPhoto = await rotateImage(formData.photo, quarterTurns);
      setFormData(prev => ({ ...prev, photo: rotatedPhoto }));
    } catch (error) {
      console.error('Photo rotation error:', error);
      alert('Failed to rotate photo');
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
      const itemId = uuidv4()
      const now = Date.now()
      await saveItemWithPhoto({
        id: itemId,
        creationTime: now,
        lastEditedTime: now,
        name: formData.name,
        owner: formData.owner.trim() || 'me',
        description: formData.description.trim(),
        size: formData.size,
        tags: formData.tags.split(',').map(t => t.trim()).filter(t => t !== ''),
        color: formData.color,
        material: formData.material,
        purchaseDate: parseDateInputValue(formData.purchaseDate),
        purchaseDateInput: formData.purchaseDateInput,
        purchasePrice: formData.isPresent ? 0 : parseFloat(formData.purchasePrice) || 0,
        isPresent: formData.isPresent,
        weight: parseFloat(formData.weight) || undefined
      }, formData.photo);
      navigate('/');
    } catch (error) {
      console.error('Save error:', error);
      alert('Failed to save item');
    }
  };

  return (
    <div data-test-id="add-item-form-container" className="theme-surface mx-auto max-w-2xl space-y-6 rounded-2xl p-6 shadow-md">
      <h2 className="theme-heading text-2xl font-bold">Add New Item</h2>
      
      <form data-test-id="add-item-form" onSubmit={handleSubmit} className="space-y-4">
        {/* Photo Section */}
        <ItemPhotoField
          photo={formData.photo}
          isProcessingPhoto={isProcessing}
          onCapturePhoto={handleCapture}
          onRotateLeft={() => handleRotatePhoto(-1)}
          onRotateRight={() => handleRotatePhoto(1)}
          captureButtonLabel={isProcessing ? 'Processing...' : undefined}
          captureButtonTestId="capture-photo-button"
          previewTestId="item-photo-preview"
          rotateLeftButtonTestId="item-rotate-left-button"
          rotateRightButtonTestId="item-rotate-right-button"
          layout="basic"
        />

        {/* Name */}
        <div>
          <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Name</label>
          <input
            type="text"
            required
            value={formData.name}
            onChange={e => setFormData(prev => ({ ...prev, name: e.target.value }))}
            data-test-id="item-name-input"
            className="theme-input mt-1 block w-full rounded-xl p-2.5"
            placeholder="e.g., Blue Cotton T-shirt"
          />
        </div>

        <div>
          <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Owner</label>
          <input
            type="text"
            required
            value={formData.owner}
            onChange={e => setFormData(prev => ({ ...prev, owner: e.target.value }))}
            data-test-id="item-owner-input"
            className="theme-input mt-1 block w-full rounded-xl p-2.5"
            placeholder="e.g., me"
          />
        </div>

        <div>
          <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Description</label>
          <input
            type="text"
            value={formData.description}
            onChange={e => setFormData(prev => ({ ...prev, description: e.target.value }))}
            data-test-id="item-description-input"
            className="theme-input mt-1 block w-full rounded-xl p-2.5"
            placeholder="e.g., Lightweight jacket for daily commute"
          />
        </div>

        {/* Tags */}
        <div>
          <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Tags (comma separated)</label>
          <input
            type="text"
            value={formData.tags}
            onChange={e => setFormData(prev => ({ ...prev, tags: e.target.value }))}
            data-test-id="item-tags-input"
            className="theme-input mt-1 block w-full rounded-xl p-2.5"
            placeholder="e.g., apparel, summer, casual"
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          {/* Color */}
          <div>
            <ColorDotSelector
              label="Color"
              name="item-color"
              value={formData.color}
              onChange={color => setFormData(prev => ({ ...prev, color }))}
              testIdPrefix="item"
            />
          </div>

          {/* Material */}
          <div>
            <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Material</label>
            <select
              value={formData.material}
              onChange={e => setFormData(prev => ({ ...prev, material: e.target.value as ItemMaterial }))}
              data-test-id="item-material-select"
              className="theme-input mt-1 block w-full rounded-xl p-2.5"
            >
              {ITEM_MATERIALS.map(m => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Size</label>
          <select
            value={formData.size}
            onChange={e => setFormData(prev => ({ ...prev, size: e.target.value as ItemSize }))}
            data-test-id="item-size-select"
            className="theme-input mt-1 block w-full rounded-xl p-2.5"
          >
            <option value="" disabled>Select an approximate size...</option>
            {ITEM_SIZE_OPTIONS.map(size => (
              <option key={size.value} value={size.value}>{size.label}</option>
            ))}
          </select>
        </div>

        <PurchaseDateField
          purchaseDateInput={formData.purchaseDateInput}
          purchaseDate={formData.purchaseDate}
          onChange={(updates) => setFormData(prev => ({ ...prev, ...updates }))}
          testIdPrefix="item-purchase-date"
        />

        <div>
          <div className="flex items-center justify-between gap-3">
            <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Price</label>
            <PresentToggle
              checked={formData.isPresent}
              onChange={handlePresentToggle}
              testId="item-present-toggle"
            />
          </div>
          {formData.isPresent ? (
            <div
              data-test-id="item-present-label"
              className="theme-input mt-1 flex w-full items-center gap-2 rounded-xl p-2.5 font-semibold text-amber-800 dark:text-amber-200"
            >
              <PresentIcon className="h-5 w-5 text-amber-500 dark:text-amber-300" />
              <span>{PRESENT_LABEL}</span>
            </div>
          ) : (
            <input
              type="number"
              step="0.01"
              value={formData.purchasePrice}
              onChange={e => setFormData(prev => ({ ...prev, purchasePrice: e.target.value }))}
              data-test-id="item-price-input"
              className="theme-input mt-1 block w-full rounded-xl p-2.5"
            />
          )}
        </div>

        {/* Weight */}
        <div>
          <label className="block text-sm font-semibold text-slate-700 dark:text-slate-300">Weight (kg)</label>
          <input
            type="number"
            step="0.01"
            value={formData.weight}
            onChange={e => setFormData(prev => ({ ...prev, weight: e.target.value }))}
            data-test-id="item-weight-input"
            className="theme-input mt-1 block w-full rounded-xl p-2.5"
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
            className="theme-button-secondary flex-1 rounded-xl py-3 font-bold transition-all active:scale-95"
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
};

export default AddItemForm;
