import React from 'react';
import { ITEM_MATERIALS, ITEM_SIZE_OPTIONS, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';

interface ItemEditorFormProps {
  formData: ItemFormData;
  isProcessingPhoto: boolean;
  onChange: (updates: Partial<ItemFormData>) => void;
  onCapturePhoto: () => Promise<void> | void;
  onSubmit: (e: React.FormEvent) => void;
  submitLabel: string;
  testIdPrefix?: string;
}

const ItemEditorForm: React.FC<ItemEditorFormProps> = ({
  formData,
  isProcessingPhoto,
  onChange,
  onCapturePhoto,
  onSubmit,
  submitLabel,
  testIdPrefix = 'edit-item',
}) => {
  return (
    <form
      data-test-id={`${testIdPrefix}-form`}
      onSubmit={onSubmit}
      className="bg-white p-8 rounded-3xl shadow-xl border border-slate-100 space-y-6"
    >
      <div className="space-y-3">
        <label className="block text-xs font-black text-slate-400 uppercase tracking-widest">Item Photo</label>
        <div className="flex items-end gap-6">
          <div className="w-32 h-32 bg-slate-50 rounded-full overflow-hidden border-2 border-slate-100 shadow-inner flex items-center justify-center relative group">
            {formData.photo ? (
              <img src={formData.photo} alt="Preview" className="w-full h-full object-cover transition-transform group-hover:scale-110" />
            ) : (
              <span className="text-4xl">📷</span>
            )}
            {isProcessingPhoto && (
              <div className="absolute inset-0 bg-white/60 backdrop-blur-sm flex items-center justify-center">
                <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={onCapturePhoto}
            disabled={isProcessingPhoto}
            data-test-id={`${testIdPrefix}-photo-button`}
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
          onChange={e => onChange({ name: e.target.value })}
          data-test-id={`${testIdPrefix}-name-input`}
          className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
        />
      </div>

      <div>
        <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Owner</label>
        <input
          type="text"
          required
          value={formData.owner}
          onChange={e => onChange({ owner: e.target.value })}
          data-test-id={`${testIdPrefix}-owner-input`}
          className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
        />
      </div>

      <div>
        <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Description</label>
        <input
          type="text"
          value={formData.description}
          onChange={e => onChange({ description: e.target.value })}
          data-test-id={`${testIdPrefix}-description-input`}
          className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
        />
      </div>

      <div>
        <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Tags (comma separated)</label>
        <input
          type="text"
          value={formData.tags}
          onChange={e => onChange({ tags: e.target.value })}
          data-test-id={`${testIdPrefix}-tags-input`}
          className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
        />
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div>
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Color</label>
          <input
            type="text"
            value={formData.color}
            onChange={e => onChange({ color: e.target.value })}
            data-test-id={`${testIdPrefix}-color-input`}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          />
        </div>
        <div>
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Material</label>
          <select
            value={formData.material}
            onChange={e => onChange({ material: e.target.value as ItemMaterial })}
            data-test-id={`${testIdPrefix}-material-select`}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          >
            {ITEM_MATERIALS.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>
      </div>

      <div>
        <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Size</label>
        <select
          value={formData.size}
          onChange={e => onChange({ size: e.target.value as ItemSize })}
          data-test-id={`${testIdPrefix}-size-select`}
          className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
        >
          <option value="" disabled>Select an approximate size...</option>
          {ITEM_SIZE_OPTIONS.map(size => <option key={size.value} value={size.value}>{size.label}</option>)}
        </select>
      </div>

      <div className="grid grid-cols-3 gap-6">
        <div className="col-span-1">
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Weight (kg)</label>
          <input
            type="number"
            step="0.01"
            value={formData.weight}
            onChange={e => onChange({ weight: e.target.value })}
            data-test-id={`${testIdPrefix}-weight-input`}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          />
        </div>
        <div className="col-span-1">
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Price (USD)</label>
          <input
            type="number"
            step="0.01"
            value={formData.purchasePrice}
            onChange={e => onChange({ purchasePrice: e.target.value })}
            data-test-id={`${testIdPrefix}-price-input`}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          />
        </div>
        <div className="col-span-1">
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Date</label>
          <input
            type="date"
            value={formData.purchaseDate}
            onChange={e => onChange({ purchaseDate: e.target.value })}
            data-test-id={`${testIdPrefix}-purchase-date-input`}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all text-xs"
          />
        </div>
      </div>

      <button
        type="submit"
        data-test-id={`${testIdPrefix}-save-button`}
        className="w-full bg-blue-600 hover:bg-blue-700 text-white font-black py-5 rounded-3xl shadow-xl shadow-blue-100 transition-all active:scale-[0.98] uppercase tracking-widest"
      >
        {submitLabel}
      </button>
    </form>
  );
};

export default ItemEditorForm;
