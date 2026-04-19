import React from 'react';
import { ITEM_MATERIALS, ITEM_SIZE_OPTIONS, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';
import ColorDotSelector from './ColorDotSelector';
import PresentIcon from './PresentIcon';
import PresentToggle from './PresentToggle';
import { PRESENT_LABEL } from '../itemPresent';
import { getTodayDateInputValue } from '../utils/dateInputUtils';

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
  const todayDateInputValue = getTodayDateInputValue();
  const handlePresentToggle = (isPresent: boolean) => {
    onChange({
      isPresent,
      purchasePrice: isPresent ? '0' : formData.purchasePrice,
    });
  };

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
          ? 'relative flex aspect-square w-full max-w-[420px] items-center justify-center overflow-hidden rounded-full border border-slate-100 bg-slate-100 shadow-2xl group dark:border-slate-700 dark:bg-slate-800'
          : 'relative flex h-32 w-32 items-center justify-center overflow-hidden rounded-full border-2 border-slate-100 bg-slate-50 shadow-inner group dark:border-slate-700 dark:bg-slate-800'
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
            className="rounded-2xl bg-white/90 px-6 py-3 text-xs font-bold uppercase tracking-widest text-slate-900 shadow-xl backdrop-blur-sm transition-all active:scale-95 hover:bg-white dark:bg-slate-900/90 dark:text-slate-100 dark:hover:bg-slate-900"
          >
            {formData.photo ? 'Replace' : 'Add Photo'}
          </button>
        </div>
      )}
      {isProcessingPhoto && (
        <div className="absolute inset-0 flex items-center justify-center bg-white/60 backdrop-blur-sm dark:bg-slate-950/70">
          <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
        </div>
      )}
    </div>
  );

  const photoSection = isSplitLayout ? (
    <div className="flex h-full min-h-[320px] flex-col items-center justify-start gap-6 bg-slate-50/40 p-6 dark:bg-slate-900/40 md:p-8">
      <div className="space-y-4 text-center">
        <label className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Photo</label>
        {photoPreview}
      </div>
      <div className="w-full max-w-[420px] p-4">
        {colorField}
      </div>
    </div>
  ) : (
    <div className="space-y-3">
      <label className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Photo</label>
      <div className="flex items-end gap-6">
        {photoPreview}
        <button
          type="button"
          onClick={onCapturePhoto}
          disabled={isProcessingPhoto}
          data-test-id={`${testIdPrefix}-photo-button`}
          className="rounded-2xl bg-slate-900 px-6 py-3 text-xs font-bold uppercase tracking-widest text-white transition-all active:scale-95 hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-950 dark:hover:bg-white"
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
        <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Item Name</label>
        <input
          type="text"
          required
          value={formData.name}
          onChange={e => onChange({ name: e.target.value })}
          data-test-id={`${testIdPrefix}-name-input`}
          className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
        />
      </div>

      <div>
        <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Owner</label>
        <input
          type="text"
          required
          value={formData.owner}
          onChange={e => onChange({ owner: e.target.value })}
          data-test-id={`${testIdPrefix}-owner-input`}
          className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
        />
      </div>

      <div>
        <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Description</label>
        <textarea
          value={formData.description}
          onChange={e => onChange({ description: e.target.value })}
          data-test-id={`${testIdPrefix}-description-input`}
          rows={4}
          className="theme-input-soft min-h-[7.5rem] w-full resize-y rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
        />
      </div>

      <div>
        <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Tags (comma separated)</label>
        <input
          type="text"
          value={formData.tags}
          onChange={e => onChange({ tags: e.target.value })}
          data-test-id={`${testIdPrefix}-tags-input`}
          className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
        />
      </div>

      <div>
        <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Material</label>
        <select
          value={formData.material}
          onChange={e => onChange({ material: e.target.value as ItemMaterial })}
          data-test-id={`${testIdPrefix}-material-select`}
          className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
        >
          {ITEM_MATERIALS.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="col-span-1">
          <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Size</label>
          <select
            value={formData.size}
            onChange={e => onChange({ size: e.target.value as ItemSize })}
            data-test-id={`${testIdPrefix}-size-select`}
            className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
          >
            <option value="" disabled>Select an approximate size...</option>
            {ITEM_SIZE_OPTIONS.map(size => <option key={size.value} value={size.value}>{size.label}</option>)}
          </select>
        </div>
        <div className="col-span-1">
          <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Weight (kg)</label>
          <input
            type="number"
            step="0.01"
            value={formData.weight}
            onChange={e => onChange({ weight: e.target.value })}
            data-test-id={`${testIdPrefix}-weight-input`}
            className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
          />
        </div>
      </div>

      <div className="space-y-6">
        <div>
          <div className="mb-2 flex items-center justify-between gap-3">
            <label className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Price (USD)</label>
            <PresentToggle
              checked={formData.isPresent}
              onChange={handlePresentToggle}
              testId={`${testIdPrefix}-present-toggle`}
            />
          </div>
          {formData.isPresent ? (
            <div
              data-test-id={`${testIdPrefix}-present-label`}
              className="theme-input-soft flex w-full items-center gap-3 rounded-2xl p-4 font-bold text-amber-800 dark:text-amber-200"
            >
              <PresentIcon className="h-5 w-5 text-amber-500 dark:text-amber-300" />
              <span>{PRESENT_LABEL}</span>
            </div>
          ) : (
            <input
              type="number"
              step="0.01"
              value={formData.purchasePrice}
              onChange={e => onChange({ purchasePrice: e.target.value })}
              data-test-id={`${testIdPrefix}-price-input`}
              className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
            />
          )}
        </div>
        <div>
          <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Date</label>
          <input
            type="date"
            value={formData.purchaseDate}
            max={todayDateInputValue}
            onChange={e => onChange({ purchaseDate: e.target.value })}
            data-test-id={`${testIdPrefix}-purchase-date-input`}
            className="theme-input-soft w-full rounded-2xl p-4 text-xs font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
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
          ? 'theme-surface overflow-hidden rounded-3xl shadow-xl'
          : 'theme-surface space-y-6 rounded-3xl p-8 shadow-xl'
      }
    >
      {isSplitLayout ? (
        <div className="grid md:grid-cols-2 gap-0">
          <div className="border-b border-slate-100 dark:border-slate-800 md:border-b-0 md:border-r">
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
