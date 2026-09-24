import type React from 'react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { v4 as uuidv4 } from 'uuid';
import { DEFAULT_ANNUAL_USAGE_FREQUENCY } from '../../annualUsageFrequency';
import { useAppDialog } from '../../hooks/useAppDialog';
import { DEFAULT_ITEM_COLOR, DEFAULT_ITEM_SIZE } from './itemFormSchema';
import { DEFAULT_ITEM_CATEGORY } from '../../itemCategory';
import { DEFAULT_PURCHASE_DATE_INPUT, UNKNOWN_PURCHASE_DATE_VALUE } from '../../itemPurchaseDate';
import { DEFAULT_USAGE_FREQUENCY_INPUT } from '../../usageFrequencyInput';
import { NO_STORED_IN_CONTAINER } from '../../itemStorageLocation';
import { DEFAULT_ORIENTATION } from '../../itemOrientation';
import { DEFAULT_VOLUME_ESTIMATE } from '../../itemVolumeEstimate';
import { useSaveItemWithPhoto } from '../../itemQueries';
import { normalizeAnnualUpkeep } from '../../utils/itemCostUtils';
import { normalizeAnnualUsageFrequency } from '../../annualUsageFrequency';
import { normalizeItemSize } from '../capture/preview/capturePreviewUtils';
import { normalizeStoredIn, normalizeIsContainer } from '../../itemStorageLocation';
import NewItemCard from '../capture/preview/NewItemCard';
import type { PendingItem } from '../capture/preview/types';
import { Button } from '../../components/ui/button';

const createBlankItem = (): PendingItem => ({
  id: uuidv4(),
  box_2d: [0, 0, 0, 0],
  name: '',
  description: '',
  longDescription: '',
  size: DEFAULT_ITEM_SIZE,
  tags: [],
  color: DEFAULT_ITEM_COLOR,
  material: 'mixed',
  purchasePrice: 0,
  weight: 0,
  volumeEstimate: DEFAULT_VOLUME_ESTIMATE,
  orientation: DEFAULT_ORIENTATION,
  croppedPhoto: '',
  purchaseDate: UNKNOWN_PURCHASE_DATE_VALUE,
  purchaseDateInput: DEFAULT_PURCHASE_DATE_INPUT,
  annualUpkeep: 0,
  annualUsageFrequency: DEFAULT_ANNUAL_USAGE_FREQUENCY,
  usageFrequencyInput: DEFAULT_USAGE_FREQUENCY_INPUT,
  storedIn: NO_STORED_IN_CONTAINER,
  isContainer: false,
  isPresent: false,
  category: DEFAULT_ITEM_CATEGORY,
  ignored: false,
  detected: {
    name: '',
    description: '',
    size: DEFAULT_ITEM_SIZE,
    tags: [],
    color: DEFAULT_ITEM_COLOR,
    material: 'mixed',
    weight: 0,
    category: DEFAULT_ITEM_CATEGORY,
    orientation: DEFAULT_ORIENTATION,
  },
});

const AddItemForm: React.FC = () => {
  const navigate = useNavigate();
  const { dialogNode, showAlert } = useAppDialog();
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();
  const [item, setItem] = useState<PendingItem>(createBlankItem);

  const handleUpdateItem = (_id: string, updates: Partial<PendingItem>) => {
    setItem((prev) => ({ ...prev, ...updates }));
  };

  const handleSave = async () => {
    if (!item.name.trim()) {
      void showAlert({
        title: 'Name is required',
        message: 'Add a name before saving this item.',
        variant: 'warning',
      });
      return;
    }

    try {
      const now = Date.now();
      await saveItem({
        item: {
          id: item.id,
          creationTime: now,
          lastEditedTime: now,
          name: item.name.trim(),
          description: item.description.trim(),
          size: normalizeItemSize(item.size),
          tags: item.tags,
          color: item.color,
          material: item.material,
          purchaseDate: item.purchaseDate,
          purchaseDateInput: item.purchaseDateInput,
          purchasePrice: item.isPresent ? 0 : item.purchasePrice || 0,
          annualUpkeep: normalizeAnnualUpkeep(item.annualUpkeep),
          annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
          usageFrequencyInput: item.usageFrequencyInput,
          storedIn: normalizeStoredIn(item.storedIn),
          isContainer: normalizeIsContainer(item.isContainer),
          isPresent: item.isPresent === true,
          category: item.category,
          weight: item.weight,
          volumeEstimate: item.volumeEstimate,
          orientation: item.orientation,
          detected: item.detected,
        },
        photo: item.croppedPhoto,
      });
      navigate('/');
    } catch (error) {
      console.error('Save error:', error);
      void showAlert({
        title: 'Save failed',
        message: 'The item could not be saved. Please try again.',
        variant: 'danger',
      });
    }
  };

  return (
    <div data-test-id="add-item-form-container" className="theme-page min-h-screen pb-12">
      <div className="max-w-6xl mx-auto space-y-8 p-4 md:p-8">
        <div className="relative flex items-center justify-center">
          <h2 className="theme-heading text-xl md:text-4xl font-bold tracking-tight truncate">
            Add New Item
          </h2>
          <Button
            type="button"
            variant="secondary"
            onClick={() => navigate('/')}
            data-test-id="cancel-add-item-button"
            className="absolute right-0"
          >
            Cancel
          </Button>
        </div>

        <NewItemCard
          item={item}
          index={0}
          similarItems={[]}
          inlineSections={['basic', 'cost', 'physical']}
          showIgnoreButton={false}
          onUpdateItem={handleUpdateItem}
        />

        <div className="flex justify-center pt-2">
          <Button
            type="button"
            onClick={() => {
              void handleSave();
            }}
            variant="default"
            size="lg"
            data-test-id="save-item-button"
          >
            Add Item
          </Button>
        </div>
      </div>
      {dialogNode}
    </div>
  );
};

export default AddItemForm;
