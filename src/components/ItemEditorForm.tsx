import React from 'react';
import { ITEM_MATERIALS, ITEM_SIZE_OPTIONS, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';
import ColorDotSelector from './ColorDotSelector';

interface ItemEditorFormProps {
  formData: ItemFormData;
  isProcessingPhoto: boolean;
  onChange: (updates: Partial<ItemFormData>) => void;
  onCapturePhoto: () => Promise<void> | void;
  onSubmit: (e: React.FormEvent) => void;
  submitLabel: string;
  testIdPrefix?: string;
  layout?: 'stacked' | 'split';
  showSubmitButton?: boolean;
}

const ItemEditorForm: React.FC<ItemEditorFormProps> = ({
  formData,
  isProcessingPhoto,
  onChange,
  onCapturePhoto,
  onSubmit,
  submitLabel,
  testIdPrefix = 'edit-item',
  layout = 'stacked',
  showSubmitButton = true,
}) => {
  const isSplitLayout = layout === 'split';

  const colorField = (
    <ColorDotSelector
      label="Color"
      name={`${testIdPrefix}-color`}
      value={formData.color}
      onChange={color => onChange({ color })}
      testIdPrefix={testIdPrefix}
    />
  );

  const photoPreview = (
    <div
      className={
        isSplitLayout
          ? 'w-full max-w-[420px] aspect-square bg-slate-100 rounded-full overflow-hidden border border-slate-100 shadow-2xl flex items-center justify-center relative group'
          : 'w-32 h-32 bg-slate-50 rounded-full overflow-hidden border-2 border-slate-100 shadow-inner flex items-center justify-center relative group'
      }
    >
      {formData.photo ? (
        <img src={formData.photo} alt="Preview" className="w-full h-full object-cover transition-transform group-hover:scale-110" />
      ) : (
        <span className={isSplitLayout ? 'text-6xl' : 'text-4xl'}>📷</span>
      )}
      {isSplitLayout && !isProcessingPhoto && (
        <div className="absolute inset-0 flex items-center justify-center">
          <button
            type="button"
            onClick={onCapturePhoto}
            data-test-id={`${testIdPrefix}-photo-button`}
            className="bg-white/90 hover:bg-white text-slate-900 px-6 py-3 rounded-2xl font-bold text-xs uppercase tracking-widest shadow-xl backdrop-blur-sm transition-all active:scale-95"
          >
            {formData.photo ? 'Replace' : 'Add Photo'}
          </button>
        </div>
      )}
      {isProcessingPhoto && (
        <div className="absolute inset-0 bg-white/60 backdrop-blur-sm flex items-center justify-center">
          <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
        </div>
      )}
    </div>
  );

  const photoSection = isSplitLayout ? (
    <div className="flex h-full min-h-[320px] flex-col items-center justify-start gap-6 bg-slate-50/40 p-6 md:p-8">
      <div className="space-y-4 text-center">
        <label className="block text-xs font-black text-slate-400 uppercase tracking-widest">Photo</label>
        {photoPreview}
      </div>
      <div className="w-full max-w-[420px] p-4">
        {colorField}
      </div>
    </div>
  ) : (
    <div className="space-y-3">
      <label className="block text-xs font-black text-slate-400 uppercase tracking-widest">Photo</label>
      <div className="flex items-end gap-6">
        {photoPreview}
        <button
          type="button"
          onClick={onCapturePhoto}
          disabled={isProcessingPhoto}
          data-test-id={`${testIdPrefix}-photo-button`}
          className="bg-slate-900 hover:bg-slate-800 text-white px-6 py-3 rounded-2xl font-bold text-xs uppercase tracking-widest transition-all active:scale-95 disabled:opacity-50"
        >
          {formData.photo ? 'Replace' : 'Add Photo'}
        </button>
      </div>
    </div>
  );

  const formFields = (
    <>
      {!isSplitLayout && <div>{colorField}</div>}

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
        <textarea
          value={formData.description}
          onChange={e => onChange({ description: e.target.value })}
          data-test-id={`${testIdPrefix}-description-input`}
          rows={4}
          className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all resize-y min-h-[7.5rem]"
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

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="col-span-1">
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
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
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

      {showSubmitButton && (
        <button
          type="submit"
          data-test-id={`${testIdPrefix}-save-button`}
          className="w-full bg-blue-600 hover:bg-blue-700 text-white font-black py-5 rounded-3xl shadow-xl shadow-blue-100 transition-all active:scale-[0.98] uppercase tracking-widest"
        >
          {submitLabel}
        </button>
      )}
    </>
  );

  return (
    <form
      id={`${testIdPrefix}-form`}
      data-test-id={`${testIdPrefix}-form`}
      onSubmit={onSubmit}
      className={
        isSplitLayout
          ? 'bg-white rounded-3xl shadow-xl border border-slate-100 overflow-hidden'
          : 'bg-white p-8 rounded-3xl shadow-xl border border-slate-100 space-y-6'
      }
    >
      {isSplitLayout ? (
        <div className="grid md:grid-cols-2 gap-0">
          <div className="border-b md:border-b-0 md:border-r border-slate-100">
            {photoSection}
          </div>
          <div className="p-8 space-y-6">
            {formFields}
          </div>
        </div>
      ) : (
        <>
          {photoSection}
          {formFields}
        </>
      )}
    </form>
  );
};

export default ItemEditorForm;
