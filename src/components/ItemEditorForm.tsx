import React from 'react';
import { ChartBarIcon, CubeIcon, InformationCircleIcon, InboxArrowDownIcon, PhotoIcon } from '@heroicons/react/24/outline';
import { normalizeAnnualUsageFrequency } from '../annualUsageFrequency';
import AnnualUsageFrequencyField from './AnnualUsageFrequencyField';
import { ITEM_MATERIALS, ITEM_SIZE_OPTIONS, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';
import ColorDotSelector from './ColorDotSelector';
import ItemPhotoField from './ItemPhotoField';
import PresentIcon from './PresentIcon';
import PresentToggle from './PresentToggle';
import PurchaseDateField from './PurchaseDateField';
import UsageHistoryEditor from './UsageHistoryEditor';
import { PRESENT_LABEL } from '../itemPresent';
import { isItemOwnerMe, normalizeItemOwner } from '../itemOwner';
import { NO_STORED_IN_CONTAINER, type ItemContainerOption } from '../itemStorageLocation';

interface ItemEditorFormProps {
  formData: ItemFormData;
  isProcessingPhoto?: boolean;
  onChange: (updates: Partial<ItemFormData>) => void;
  onCapturePhoto?: () => Promise<void> | void;
  onRotatePhotoLeft?: () => Promise<void> | void;
  onRotatePhotoRight?: () => Promise<void> | void;
  onSubmit: (e: React.FormEvent) => void;
  submitLabel: string;
  testIdPrefix?: string;
  layout?: 'stacked' | 'split';
  showSubmitButton?: boolean;
  formId?: string;
  formTestId?: string;
  submitButtonTestId?: string;
  captureButtonLabel?: string;
  captureButtonTestId?: string;
  previewTestId?: string;
  rotateLeftButtonTestId?: string;
  rotateRightButtonTestId?: string;
  secondaryAction?: React.ReactNode;
  showUsageHistoryEditor?: boolean;
  usageHistoryError?: string | null;
  containerOptions?: ItemContainerOption[];
  showPhotoTab?: boolean;
  showColorInDetails?: boolean;
}

type OwnerMode = 'me' | 'not-me';
type ItemEditorFormTab = 'details' | 'photo' | 'usage' | 'storage';

const OWNER_MODE_BUTTON_CLASSNAME = 'rounded-xl px-4 py-2 text-xs font-black uppercase tracking-wide transition-all';
const OWNER_MODE_ACTIVE_CLASSNAME = 'bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-slate-50';
const OWNER_MODE_INACTIVE_CLASSNAME = 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100';
const TAB_BUTTON_CLASSNAME = 'flex min-w-0 flex-1 items-center justify-center gap-2 rounded-2xl px-3 py-2.5 text-xs font-black uppercase tracking-widest transition-all sm:px-4';
const TAB_ACTIVE_CLASSNAME = 'bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-slate-50';
const TAB_INACTIVE_CLASSNAME = 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100';

const getOwnerMode = (owner: string): OwnerMode => (isItemOwnerMe(owner) ? 'me' : 'not-me');

const ItemEditorForm: React.FC<ItemEditorFormProps> = ({
  formData,
  isProcessingPhoto = false,
  onChange,
  onCapturePhoto = () => {},
  onRotatePhotoLeft = () => {},
  onRotatePhotoRight = () => {},
  onSubmit,
  submitLabel,
  testIdPrefix = 'edit-item',
  layout = 'stacked',
  showSubmitButton = true,
  formId,
  formTestId,
  submitButtonTestId,
  captureButtonLabel,
  captureButtonTestId,
  previewTestId,
  rotateLeftButtonTestId,
  rotateRightButtonTestId,
  secondaryAction,
  showUsageHistoryEditor = false,
  usageHistoryError = null,
  containerOptions = [],
  showPhotoTab = true,
  showColorInDetails,
}) => {
  const isSplitLayout = layout === 'split';
  const [activeTab, setActiveTab] = React.useState<ItemEditorFormTab>('details');
  const [ownerMode, setOwnerMode] = React.useState<OwnerMode>(() => getOwnerMode(formData.owner));
  const [isStorageInfoExpanded, setIsStorageInfoExpanded] = React.useState(false);
  const resolvedFormId = formId ?? `${testIdPrefix}-form`;
  const resolvedFormTestId = formTestId ?? `${testIdPrefix}-form`;
  const resolvedSubmitButtonTestId = submitButtonTestId ?? `${testIdPrefix}-save-button`;
  const resolvedCaptureButtonTestId = captureButtonTestId ?? `${testIdPrefix}-photo-button`;
  const resolvedPreviewTestId = previewTestId ?? `${testIdPrefix}-photo-preview`;
  const resolvedRotateLeftButtonTestId = rotateLeftButtonTestId ?? `${testIdPrefix}-rotate-left-button`;
  const resolvedRotateRightButtonTestId = rotateRightButtonTestId ?? `${testIdPrefix}-rotate-right-button`;
  const hasSelectedContainerOption = containerOptions.some((containerOption) => containerOption.id === formData.storedIn);
  const shouldShowColorInDetails = showColorInDetails ?? !showPhotoTab;

  React.useEffect(() => {
    setOwnerMode(getOwnerMode(formData.owner));
  }, [formData.owner]);

  React.useEffect(() => {
    if (!showPhotoTab && activeTab === 'photo') {
      setActiveTab('details');
    }
  }, [showPhotoTab, activeTab]);

  const handlePresentToggle = (isPresent: boolean) => {
    onChange({
      isPresent,
      purchasePrice: isPresent ? '0' : formData.purchasePrice,
    });
  };

  const handleOwnerModeChange = (nextOwnerMode: OwnerMode) => {
    setOwnerMode(nextOwnerMode);
    if (nextOwnerMode === 'me') {
      onChange({ owner: '' });
    } else if (!isItemOwnerMe(formData.owner)) {
      onChange({ owner: normalizeItemOwner(formData.owner) });
    }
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
  const photoSection = (
    <ItemPhotoField
      photo={formData.photo}
      isProcessingPhoto={isProcessingPhoto}
      onCapturePhoto={onCapturePhoto}
      onRotateLeft={onRotatePhotoLeft}
      onRotateRight={onRotatePhotoRight}
      captureButtonLabel={captureButtonLabel}
      captureButtonTestId={resolvedCaptureButtonTestId}
      previewTestId={resolvedPreviewTestId}
      rotateLeftButtonTestId={resolvedRotateLeftButtonTestId}
      rotateRightButtonTestId={resolvedRotateRightButtonTestId}
      layout={isSplitLayout ? 'split' : 'stacked'}
      footer={isSplitLayout ? colorField : undefined}
    />
  );

  const tabOptions: Array<{ value: ItemEditorFormTab; label: string; icon: React.ReactNode }> = [
    { value: 'details', label: 'Details', icon: <CubeIcon className="h-4 w-4 shrink-0" aria-hidden="true" /> },
    ...(showPhotoTab
      ? [{ value: 'photo' as const, label: 'Photo', icon: <PhotoIcon className="h-4 w-4 shrink-0" aria-hidden="true" /> }]
      : []),
    { value: 'usage', label: 'Usage', icon: <ChartBarIcon className="h-4 w-4 shrink-0" aria-hidden="true" /> },
    { value: 'storage', label: 'Storage', icon: <InboxArrowDownIcon className="h-4 w-4 shrink-0" aria-hidden="true" /> },
  ];

  const tabButton = (
    tab: ItemEditorFormTab,
    label: string,
    icon: React.ReactNode,
  ) => (
    <button
      type="button"
      role="tab"
      aria-selected={activeTab === tab}
      data-test-id={`${testIdPrefix}-${tab}-tab`}
      onClick={() => setActiveTab(tab)}
      className={`${TAB_BUTTON_CLASSNAME} ${activeTab === tab ? TAB_ACTIVE_CLASSNAME : TAB_INACTIVE_CLASSNAME}`}
    >
      {icon}
      <span>{label}</span>
    </button>
  );

  const tabList = (
    <>
      <div className="sm:hidden">
        <label htmlFor={`${testIdPrefix}-tab-select`} className="sr-only">Select item editor section</label>
        <select
          id={`${testIdPrefix}-tab-select`}
          value={activeTab}
          onChange={(event) => setActiveTab(event.target.value as ItemEditorFormTab)}
          data-test-id={`${testIdPrefix}-tab-select`}
          className="theme-input-soft block w-full rounded-2xl px-3 py-2.5 text-sm font-bold shadow-sm transition-all focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:ring-blue-950"
        >
          {tabOptions.map((tabOption) => (
            <option key={tabOption.value} value={tabOption.value}>
              {tabOption.label}
            </option>
          ))}
        </select>
      </div>
      <div
        role="tablist"
        aria-label="Item editor sections"
        className="hidden rounded-3xl border border-slate-200 bg-slate-50 p-1 dark:border-slate-800 dark:bg-slate-900 sm:flex"
      >
        {tabOptions.map((tabOption) => (
          <React.Fragment key={tabOption.value}>
            {tabButton(tabOption.value, tabOption.label, tabOption.icon)}
          </React.Fragment>
        ))}
      </div>
    </>
  );

  const detailsFields = (
    <>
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
        <div className="mb-2 flex flex-wrap items-center justify-between gap-3">
          <label className="theme-subtle-text block text-xs font-black uppercase tracking-widest">Owner</label>
          <div
            className="inline-flex rounded-2xl border border-slate-200 bg-slate-50 p-1 dark:border-slate-700 dark:bg-slate-900"
            role="group"
            aria-label="Owner"
          >
            <button
              type="button"
              data-test-id={`${testIdPrefix}-owner-me-toggle`}
              aria-pressed={ownerMode === 'me'}
              onClick={() => handleOwnerModeChange('me')}
              className={`${OWNER_MODE_BUTTON_CLASSNAME} ${ownerMode === 'me' ? OWNER_MODE_ACTIVE_CLASSNAME : OWNER_MODE_INACTIVE_CLASSNAME}`}
            >
              Me
            </button>
            <button
              type="button"
              data-test-id={`${testIdPrefix}-owner-not-me-toggle`}
              aria-pressed={ownerMode === 'not-me'}
              onClick={() => handleOwnerModeChange('not-me')}
              className={`${OWNER_MODE_BUTTON_CLASSNAME} ${ownerMode === 'not-me' ? OWNER_MODE_ACTIVE_CLASSNAME : OWNER_MODE_INACTIVE_CLASSNAME}`}
            >
              Not me
            </button>
          </div>
        </div>
        {ownerMode === 'not-me' && (
          <input
            type="text"
            value={isItemOwnerMe(formData.owner) ? '' : formData.owner}
            onChange={e => onChange({ owner: e.target.value })}
            data-test-id={`${testIdPrefix}-owner-input`}
            className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
          />
        )}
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

      {shouldShowColorInDetails && colorField}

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
          <label className="theme-subtle-text mb-2 block text-xs font-black uppercase tracking-widest">Annual Upkeep</label>
          <input
            type="number"
            step="1"
            min="0"
            inputMode="numeric"
            value={formData.annualUpkeep}
            onChange={e => onChange({ annualUpkeep: e.target.value })}
            data-test-id={`${testIdPrefix}-annual-upkeep-input`}
            className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
          />
        </div>
        <div>
          <PurchaseDateField
            purchaseDateInput={formData.purchaseDateInput}
            purchaseDate={formData.purchaseDate}
            onChange={onChange}
            testIdPrefix={`${testIdPrefix}-purchase-date`}
            variant="soft"
          />
        </div>
      </div>
    </>
  );

  const storageFields = (
    <>
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-2">
          <InboxArrowDownIcon className="h-5 w-5 shrink-0 text-sky-600 dark:text-sky-300" aria-hidden="true" />
          <h2 className="theme-heading text-sm font-black uppercase tracking-widest">Storage</h2>
        </div>
        <button
          type="button"
          data-test-id={`${testIdPrefix}-storage-info-toggle`}
          aria-expanded={isStorageInfoExpanded}
          aria-label="Show storage help"
          onClick={() => setIsStorageInfoExpanded((isExpanded) => !isExpanded)}
          className="rounded-full p-1 text-slate-500 transition hover:bg-slate-200 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
        >
          <InformationCircleIcon className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      {isStorageInfoExpanded && (
        <p
          data-test-id={`${testIdPrefix}-storage-info-description`}
          className="rounded-2xl border border-sky-100 bg-sky-50 px-4 py-3 text-sm font-medium leading-relaxed text-sky-900 dark:border-sky-900/60 dark:bg-sky-950/40 dark:text-sky-100"
        >
          Mark an item as a container when it can hold other things, then set other items as stored in that container. This keeps track of where items are placed so they are easier to find later.
        </p>
      )}

      <label className="block">
        <span className="theme-subtle-text mb-2 flex items-center gap-2 text-xs font-black uppercase tracking-widest">
          Stored in
        </span>
        <select
          value={formData.storedIn}
          onChange={(event) => onChange({ storedIn: event.target.value })}
          data-test-id={`${testIdPrefix}-stored-in-select`}
          className="theme-input-soft w-full rounded-2xl p-4 font-bold transition-all focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 dark:focus:bg-slate-900 dark:focus:ring-blue-950"
        >
          <option value={NO_STORED_IN_CONTAINER}>Not stored in a container</option>
          {formData.storedIn !== NO_STORED_IN_CONTAINER && !hasSelectedContainerOption && (
            <option value={formData.storedIn}>Unknown container</option>
          )}
          {containerOptions.map((containerOption) => (
            <option key={containerOption.id} value={containerOption.id}>
              {containerOption.name}
            </option>
          ))}
        </select>
      </label>

      <label className="theme-input-soft flex cursor-pointer items-center gap-3 rounded-2xl p-4 font-bold transition hover:border-sky-300 dark:hover:border-sky-700">
        <input
          type="checkbox"
          checked={formData.isContainer}
          onChange={(event) => onChange({ isContainer: event.target.checked })}
          data-test-id={`${testIdPrefix}-is-container-checkbox`}
          className="h-5 w-5 rounded border-slate-300 text-sky-600 focus:ring-sky-500 dark:border-slate-700 dark:bg-slate-950"
        />
        <span>This item is a container</span>
      </label>
    </>
  );

  const usageFields = (
      <div className="space-y-6">
        <div>
          <AnnualUsageFrequencyField
            value={normalizeAnnualUsageFrequency(formData.annualUsageFrequency)}
            onChange={(annualUsageFrequency) => onChange({ annualUsageFrequency })}
            testIdPrefix={`${testIdPrefix}-annual-usage-frequency`}
            control="slider"
            variant="soft"
          />
        </div>
        {showUsageHistoryEditor && (
          <UsageHistoryEditor
            usageHistory={formData.usageHistory}
            onChange={(usageHistory) => onChange({ usageHistory })}
            testIdPrefix={testIdPrefix}
            error={usageHistoryError}
          />
        )}
      </div>
  );

  const activePanel = (
    <div data-test-id={`${testIdPrefix}-${activeTab}-tab-panel`} className="space-y-6">
      {activeTab === 'details' && detailsFields}
      {showPhotoTab && activeTab === 'photo' && (
        <>
          {photoSection}
          {isSplitLayout ? null : colorField}
        </>
      )}
      {activeTab === 'usage' && usageFields}
      {activeTab === 'storage' && storageFields}
    </div>
  );

  const actions = (
    (showSubmitButton || secondaryAction) && (
      <div className={`pt-2 ${secondaryAction ? 'flex gap-3' : ''}`}>
        {showSubmitButton && (
          <button
            type="submit"
            data-test-id={resolvedSubmitButtonTestId}
            className={`${secondaryAction ? 'flex-1' : 'w-full'} bg-blue-600 hover:bg-blue-700 text-white font-black py-5 rounded-3xl shadow-xl shadow-blue-100 transition-all active:scale-[0.98] uppercase tracking-widest`}
          >
            {submitLabel}
          </button>
        )}
        {secondaryAction}
      </div>
    )
  );

  return (
    <form
      id={resolvedFormId}
      data-test-id={resolvedFormTestId}
      onSubmit={onSubmit}
      className={
        isSplitLayout
          ? 'theme-surface overflow-hidden rounded-3xl shadow-xl'
          : 'theme-surface space-y-6 rounded-3xl p-8 shadow-xl'
      }
    >
      {isSplitLayout ? (
        <div className="p-8 space-y-6">
          {tabList}
          {activePanel}
          {actions}
        </div>
      ) : (
        <div className="space-y-6">
          {tabList}
          {activePanel}
          {actions}
        </div>
      )}
    </form>
  );
};

export default ItemEditorForm;
