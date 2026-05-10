import React from 'react';
import {
  ChartBarIcon,
  CubeIcon,
  InformationCircleIcon,
  InboxArrowDownIcon,
  PhotoIcon,
} from '@heroicons/react/24/outline';
import { BoxIcon } from 'lucide-react';
import { normalizeAnnualUsageFrequency } from '../../annualUsageFrequency';
import { deriveUsageFrequencyInput } from '../../usageFrequencyInput';
import AnnualUsageFrequencyField from './AnnualUsageFrequencyField';
import type { ItemFormData } from './itemFormSchema';
import ItemSizeRadioGroup from './ItemSizeRadioGroup';
import ItemMaterialSelectField from './ItemMaterialSelectField';
import ColorDotSelector from './ColorDotSelector';
import ItemPhotoField from './ItemPhotoField';
import PurchaseDateField from './PurchaseDateField';
import PriceModeControl from './PriceModeControl';
import { isItemOwnerMe, normalizeItemOwner } from '../../itemOwner';
import { NO_STORED_IN_CONTAINER, type ItemContainerOption } from '../../itemStorageLocation';
import {
  VOLUME_COMPRESSIBILITY_OPTIONS,
  type VolumeCompressibility,
} from '../../itemVolumeEstimate';
import { ITEM_ORIENTATION_OPTIONS } from '../../itemOrientation';

import { CheckboxField } from '../fields/CheckboxField';
import { SelectField } from '../fields/SelectField';
import { TextField } from '../fields/TextField';
import { TwoValueToggle } from '../fields/TwoValueToggle';
import { Button } from '../ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../ui/tabs';

const COMPRESSIBILITY_WITH_PLACEHOLDER = [
  { value: '' as VolumeCompressibility | '', label: 'Select…' },
  ...VOLUME_COMPRESSIBILITY_OPTIONS,
] as const;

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
  containerOptions?: ItemContainerOption[];
  showPhotoTab?: boolean;
  showColorInDetails?: boolean;
  navigationMode?: 'auto' | 'select';
}

type OwnerMode = 'me' | 'not-me';
type ItemEditorFormTab = 'details' | 'photo' | 'usage' | 'storage';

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
  containerOptions = [],
  showPhotoTab = true,
  showColorInDetails,
  navigationMode = 'auto',
}) => {
  const isSplitLayout = layout === 'split';
  const useSelectNavigation = navigationMode === 'select';
  const [activeTab, setActiveTab] = React.useState<ItemEditorFormTab>('details');
  const [ownerMode, setOwnerMode] = React.useState<OwnerMode>(() => getOwnerMode(formData.owner));
  const [isStorageInfoExpanded, setIsStorageInfoExpanded] = React.useState(false);
  const resolvedFormId = formId ?? `${testIdPrefix}-form`;
  const resolvedFormTestId = formTestId ?? `${testIdPrefix}-form`;
  const resolvedSubmitButtonTestId = submitButtonTestId ?? `${testIdPrefix}-save-button`;
  const resolvedCaptureButtonTestId = captureButtonTestId ?? `${testIdPrefix}-photo-button`;
  const resolvedPreviewTestId = previewTestId ?? `${testIdPrefix}-photo-preview`;
  const resolvedRotateLeftButtonTestId =
    rotateLeftButtonTestId ?? `${testIdPrefix}-rotate-left-button`;
  const resolvedRotateRightButtonTestId =
    rotateRightButtonTestId ?? `${testIdPrefix}-rotate-right-button`;
  const hasSelectedContainerOption = containerOptions.some(
    (containerOption) => containerOption.id === formData.storedIn,
  );
  const shouldShowColorInDetails = showColorInDetails ?? !showPhotoTab;

  React.useEffect(() => {
    setOwnerMode(getOwnerMode(formData.owner));
  }, [formData.owner]);

  React.useEffect(() => {
    if (!showPhotoTab && activeTab === 'photo') {
      setActiveTab('details');
    }
  }, [showPhotoTab, activeTab]);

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
      value={formData.color}
      onChange={(color) => onChange({ color })}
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
    {
      value: 'details',
      label: 'Details',
      icon: <CubeIcon className="h-4 w-4 shrink-0" aria-hidden="true" />,
    },
    ...(showPhotoTab
      ? [
          {
            value: 'photo' as const,
            label: 'Photo',
            icon: <PhotoIcon className="h-4 w-4 shrink-0" aria-hidden="true" />,
          },
        ]
      : []),
    {
      value: 'usage',
      label: 'Usage',
      icon: <ChartBarIcon className="h-4 w-4 shrink-0" aria-hidden="true" />,
    },
    {
      value: 'storage',
      label: 'Storage',
      icon: <InboxArrowDownIcon className="h-4 w-4 shrink-0" aria-hidden="true" />,
    },
  ];

  const tabButton = (tab: ItemEditorFormTab, label: string, icon: React.ReactNode) => (
    <TabsTrigger value={tab} data-test-id={`${testIdPrefix}-${tab}-tab`}>
      <span className="flex min-w-0 items-center gap-2">
        {icon}
        <span>{label}</span>
      </span>
    </TabsTrigger>
  );

  const tabList = (
    <>
      <div className={useSelectNavigation ? undefined : 'sm:hidden'}>
        <SelectField
          id={`${testIdPrefix}-tab-select`}
          value={activeTab}
          onChange={setActiveTab}
          options={tabOptions.map((tabOption) => ({
            value: tabOption.value,
            label: tabOption.label,
          }))}
          ariaLabel="Select item editor section"
          testId={`${testIdPrefix}-tab-select`}
        />
      </div>
      {!useSelectNavigation && (
        <div className="hidden overflow-x-auto sm:block">
          <TabsList aria-label="Item editor sections">
            {tabOptions.map((tabOption) => (
              <React.Fragment key={tabOption.value}>
                {tabButton(tabOption.value, tabOption.label, tabOption.icon)}
              </React.Fragment>
            ))}
          </TabsList>
        </div>
      )}
    </>
  );

  const detailsFields = (
    <>
      <TextField
        label="Item Name"
        type="text"
        required
        value={formData.name}
        onChange={(name) => onChange({ name })}
        testId={`${testIdPrefix}-name-input`}
      />

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-sm font-medium text-slate-700 dark:text-slate-300">Owner</span>
          <TwoValueToggle
            value={ownerMode}
            onChange={handleOwnerModeChange}
            ariaLabel="Owner"
            options={[
              { value: 'me', label: 'Me', testId: `${testIdPrefix}-owner-me-toggle` },
              { value: 'not-me', label: 'Not me', testId: `${testIdPrefix}-owner-not-me-toggle` },
            ]}
          />
        </div>
        {ownerMode === 'not-me' && (
          <TextField
            type="text"
            value={isItemOwnerMe(formData.owner) ? '' : formData.owner}
            onChange={(owner) => onChange({ owner })}
            testId={`${testIdPrefix}-owner-input`}
          />
        )}
      </div>

      <TextField
        label="Description"
        value={formData.description}
        onChange={(description) => onChange({ description })}
        testId={`${testIdPrefix}-description-input`}
        multiline
        rows={4}
      />

      <TextField
        label="Tags (comma separated)"
        type="text"
        value={formData.tags}
        onChange={(tags) => onChange({ tags })}
        testId={`${testIdPrefix}-tags-input`}
      />

      <ItemMaterialSelectField
        label="Material"
        value={formData.material}
        onChange={(material) => onChange({ material })}
        testId={`${testIdPrefix}-material-select`}
      />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="col-span-1 space-y-2">
          <span className="block text-sm font-medium text-slate-700 dark:text-slate-300">Size</span>
          <ItemSizeRadioGroup
            value={formData.size}
            onChange={(size) => onChange({ size })}
            testIdPrefix={testIdPrefix}
          />
        </div>
        <div className="col-span-1">
          <TextField
            label="Weight (kg)"
            type="number"
            step="0.01"
            value={formData.weight}
            onChange={(weight) => onChange({ weight })}
            testId={`${testIdPrefix}-weight-input`}
          />
        </div>
      </div>

      <div className="space-y-3">
        <span className="flex items-center gap-1.5 text-sm font-medium text-slate-700 dark:text-slate-300">
          <BoxIcon className="size-3.5 shrink-0" aria-hidden="true" />
          Dimensions & Volume
        </span>
        <div className="grid grid-cols-3 gap-2">
          <TextField
            label="Width (cm)"
            type="number"
            step="0.1"
            value={formData.dimensionWidth}
            onChange={(dimensionWidth) => onChange({ dimensionWidth })}
            testId={`${testIdPrefix}-dimension-width`}
          />
          <TextField
            label="Height (cm)"
            type="number"
            step="0.1"
            value={formData.dimensionHeight}
            onChange={(dimensionHeight) => onChange({ dimensionHeight })}
            testId={`${testIdPrefix}-dimension-height`}
          />
          <TextField
            label="Depth (cm)"
            type="number"
            step="0.1"
            value={formData.dimensionDepth}
            onChange={(dimensionDepth) => onChange({ dimensionDepth })}
            testId={`${testIdPrefix}-dimension-depth`}
          />
        </div>
        <SelectField
          label="Orientation"
          value={formData.orientation}
          onChange={(orientation) => onChange({ orientation })}
          options={ITEM_ORIENTATION_OPTIONS}
          testId={`${testIdPrefix}-orientation`}
        />
        <SelectField
          label="Compressibility"
          value={formData.compressibility}
          onChange={(compressibility) => onChange({ compressibility })}
          options={COMPRESSIBILITY_WITH_PLACEHOLDER}
          testId={`${testIdPrefix}-compressibility`}
        />
      </div>

      {shouldShowColorInDetails && colorField}

      <div className="space-y-6">
        <PriceModeControl
          isPresent={formData.isPresent}
          purchasePrice={formData.purchasePrice}
          annualUpkeep={formData.annualUpkeep}
          onIsPresent={(isPresent) => onChange({ isPresent })}
          onPurchasePrice={(purchasePrice) => onChange({ purchasePrice })}
          onAnnualUpkeep={(annualUpkeep) => onChange({ annualUpkeep })}
          priceTestId={`${testIdPrefix}-price-input`}
          upkeepTestId={`${testIdPrefix}-annual-upkeep-input`}
        />
        <div>
          <PurchaseDateField
            purchaseDateInput={formData.purchaseDateInput}
            purchaseDate={formData.purchaseDate}
            onChange={onChange}
            testIdPrefix={`${testIdPrefix}-purchase-date`}
          />
        </div>
      </div>
    </>
  );

  const storageFields = (
    <>
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-2">
          <InboxArrowDownIcon
            className="h-5 w-5 shrink-0 text-sky-600 dark:text-sky-300"
            aria-hidden="true"
          />
          <h2 className="theme-heading text-sm font-black uppercase tracking-widest">Storage</h2>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          data-test-id={`${testIdPrefix}-storage-info-toggle`}
          aria-expanded={isStorageInfoExpanded}
          aria-label="Show storage help"
          onClick={() => setIsStorageInfoExpanded((isExpanded) => !isExpanded)}
        >
          <InformationCircleIcon className="h-5 w-5" aria-hidden="true" />
        </Button>
      </div>

      {isStorageInfoExpanded && (
        <p
          data-test-id={`${testIdPrefix}-storage-info-description`}
          className="rounded-2xl border border-sky-100 bg-sky-50 px-4 py-3 text-sm font-medium leading-relaxed text-sky-900 dark:border-sky-900/60 dark:bg-sky-950/40 dark:text-sky-100"
        >
          Mark an item as a container when it can hold other things, then set other items as stored
          in that container. This keeps track of where items are placed so they are easier to find
          later.
        </p>
      )}

      <SelectField
        label="Stored in"
        value={formData.storedIn}
        onChange={(storedIn) => onChange({ storedIn })}
        options={[
          { value: NO_STORED_IN_CONTAINER, label: 'Not stored in a container' },
          ...(formData.storedIn !== NO_STORED_IN_CONTAINER && !hasSelectedContainerOption
            ? [{ value: formData.storedIn, label: 'Unknown container' }]
            : []),
          ...containerOptions.map((containerOption) => ({
            value: containerOption.id,
            label: containerOption.name,
          })),
        ]}
        testId={`${testIdPrefix}-stored-in-select`}
      />

      <div className="rounded-2xl border p-4">
        <CheckboxField
          value={formData.isContainer}
          onChange={(isContainer) => onChange({ isContainer })}
          label="This item is a container"
          testId={`${testIdPrefix}-is-container-checkbox`}
        />
      </div>
    </>
  );

  const usageFields = (
    <div className="space-y-6">
      <AnnualUsageFrequencyField
        annualUsageFrequency={normalizeAnnualUsageFrequency(formData.annualUsageFrequency)}
        usageFrequencyInput={deriveUsageFrequencyInput(formData)}
        onChange={(updates) => onChange(updates)}
        testIdPrefix={`${testIdPrefix}-annual-usage-frequency`}
      />
    </div>
  );

  const tabPanels = (
    <>
      <TabsContent value="details" data-test-id={`${testIdPrefix}-details-tab-panel`}>
        <div className="space-y-6">{detailsFields}</div>
      </TabsContent>
      {showPhotoTab && (
        <TabsContent value="photo" data-test-id={`${testIdPrefix}-photo-tab-panel`}>
          <div className="space-y-6">
            {photoSection}
            {isSplitLayout ? null : colorField}
          </div>
        </TabsContent>
      )}
      <TabsContent value="usage" data-test-id={`${testIdPrefix}-usage-tab-panel`}>
        <div className="space-y-6">{usageFields}</div>
      </TabsContent>
      <TabsContent value="storage" data-test-id={`${testIdPrefix}-storage-tab-panel`}>
        <div className="space-y-6">{storageFields}</div>
      </TabsContent>
    </>
  );

  const actions = (showSubmitButton || secondaryAction) && (
    <div className={`pt-2 ${secondaryAction ? 'flex gap-3' : ''}`}>
      {showSubmitButton && (
        <Button type="submit" data-test-id={resolvedSubmitButtonTestId}>
          {submitLabel}
        </Button>
      )}
      {secondaryAction}
    </div>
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
        <div className="p-8">
          <Tabs
            value={activeTab}
            onValueChange={(value) => setActiveTab(value as ItemEditorFormTab)}
          >
            <div className="space-y-6">
              {tabList}
              {tabPanels}
              {actions}
            </div>
          </Tabs>
        </div>
      ) : (
        <Tabs value={activeTab} onValueChange={(value) => setActiveTab(value as ItemEditorFormTab)}>
          <div className="space-y-6">
            {tabList}
            {tabPanels}
            {actions}
          </div>
        </Tabs>
      )}
    </form>
  );
};

export default ItemEditorForm;
