import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { DEFAULT_ANNUAL_USAGE_FREQUENCY, normalizeAnnualUsageFrequency } from '../annualUsageFrequency';
import { useCamera } from '../hooks/useCamera';
import { resizeImage, rotateImage } from '../utils/imageUtils';
import { MAX_IMAGE_SIZE } from '../constants';
import ItemEditorForm from './ItemEditorForm';
import { DEFAULT_ITEM_COLOR, DEFAULT_ITEM_SIZE, ITEM_MATERIALS, ITEM_SIZES, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';
import { isItemColor } from '../itemColor';
import BackLinkButton from './BackLinkButton';
import { getAllItems, getItemById, getItemPhoto, saveItemWithPhoto } from '../itemStore';
import { normalizeItemOwner } from '../itemOwner';
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from '../itemPurchaseDate';
import { normalizeAnnualUpkeep } from '../utils/itemCostUtils';
import { parseDateInputValue, toDateInputValue } from '../utils/dateInputUtils';
import { normalizeUsageHistory, validateUsageHistory } from '../usageHistory';
import { useAppDialog } from '../hooks/useAppDialog';
import { createContainerOptions, NO_STORED_IN_CONTAINER, normalizeIsContainer, normalizeStoredIn } from '../itemStorageLocation';

const isItemMaterial = (value: string): value is ItemMaterial => {
  return (ITEM_MATERIALS as readonly string[]).includes(value);
};

const isItemSize = (value: string): value is ItemSize => {
  return (ITEM_SIZES as readonly string[]).includes(value);
};

const getNormalizedFormValues = (formData: ItemFormData) => ({
  name: formData.name,
  owner: normalizeItemOwner(formData.owner),
  description: formData.description.trim(),
  size: formData.size,
  tags: formData.tags.split(',').map(t => t.trim()).filter(t => t !== ''),
  color: formData.color,
  material: formData.material,
  purchaseDate: parseDateInputValue(formData.purchaseDate),
  purchaseDateInput: formData.purchaseDateInput,
  purchasePrice: formData.isPresent ? 0 : parseFloat(formData.purchasePrice) || 0,
  annualUpkeep: normalizeAnnualUpkeep(Number(formData.annualUpkeep)),
  annualUsageFrequency: normalizeAnnualUsageFrequency(formData.annualUsageFrequency),
  usageHistory: normalizeUsageHistory(formData.usageHistory),
  storedIn: normalizeStoredIn(formData.storedIn),
  isContainer: normalizeIsContainer(formData.isContainer),
  isPresent: formData.isPresent,
  weight: parseFloat(formData.weight) || undefined,
});

const getComparableFormValues = (formData: ItemFormData) => ({
  ...getNormalizedFormValues(formData),
  photo: formData.photo.trim(),
});

const EditItem: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const item = useLiveQuery(async () => getItemById(id || ''), [id]);
  const itemPhoto = useLiveQuery(async () => (await getItemPhoto(id || ''))?.photo ?? null, [id]);
  const allItems = useLiveQuery(() => getAllItems(), []);
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert } = useAppDialog();
  const [isProcessing, setIsProcessing] = useState(false);

  const emptyFormData: ItemFormData = {
    name: '',
    owner: '',
    description: '',
    size: DEFAULT_ITEM_SIZE,
    tags: '',
    color: DEFAULT_ITEM_COLOR,
    material: 'mixed',
    purchaseDate: '',
    purchaseDateInput: LEGACY_PURCHASE_DATE_INPUT,
    purchasePrice: '0',
    annualUpkeep: '0',
    annualUsageFrequency: DEFAULT_ANNUAL_USAGE_FREQUENCY,
    usageHistory: [],
    storedIn: NO_STORED_IN_CONTAINER,
    isContainer: false,
    isPresent: false,
    weight: '',
    photo: ''
  };

  const [formData, setFormData] = useState<ItemFormData>(emptyFormData);
  const [initialFormData, setInitialFormData] = useState<ItemFormData | null>(null);
  const [usageHistoryError, setUsageHistoryError] = useState<string | null>(null);
  const containerOptions = React.useMemo(
    () => createContainerOptions(allItems ?? [], id),
    [allItems, id],
  );

  useEffect(() => {
    if (item && itemPhoto !== undefined) {
      const nextFormData: ItemFormData = {
        name: item.name,
        owner: normalizeItemOwner(item.owner),
        description: item.description || '',
        size: isItemSize(item.size) ? item.size : DEFAULT_ITEM_SIZE,
        tags: item.tags.join(', '),
        color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
        material: isItemMaterial(item.material) ? item.material : 'mixed',
        purchaseDate: toDateInputValue(item.purchaseDate),
        purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
        purchasePrice: item.purchasePrice.toString(),
        annualUpkeep: item.annualUpkeep.toString(),
        annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
        usageHistory: normalizeUsageHistory(item.usageHistory),
        storedIn: normalizeStoredIn(item.storedIn),
        isContainer: normalizeIsContainer(item.isContainer),
        isPresent: item.isPresent === true,
        weight: item.weight?.toString() || '',
        photo: itemPhoto ?? ''
      };
      setFormData(nextFormData);
      setInitialFormData(nextFormData);
    }
  }, [item, itemPhoto]);

  const handleCapture = async () => {
    try {
      setIsProcessing(true);
      const file = await capturePhoto();
      if (file) {
        const base64 = await resizeImage(file, MAX_IMAGE_SIZE);
        setFormData(prev => ({ ...prev, photo: base64 }));
      }
    } catch (error) {
      console.error('Photo error:', error);
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsProcessing(false);
    }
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
      void showAlert({
        title: 'Photo rotation failed',
        message: 'The photo could not be rotated. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !item) return;

    try {
      const usageHistoryValidation = validateUsageHistory(formData.usageHistory);
      if (!usageHistoryValidation.isValid) {
        setUsageHistoryError(usageHistoryValidation.message);
        return;
      }

      setUsageHistoryError(null);
      await saveItemWithPhoto({
        ...item,
        ...getNormalizedFormValues(formData),
      }, formData.photo);
      navigate(`/item/${id}`);
    } catch (error) {
      console.error('Update error:', error);
      void showAlert({
        title: 'Update failed',
        message: 'The item could not be updated. Please try again.',
        variant: 'danger',
      });
    }
  };

  if (item === undefined || itemPhoto === undefined || allItems === undefined) return <div className="theme-muted-text p-8 text-center font-bold animate-pulse">Loading...</div>;
  if (item === null) return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>;

  const isHydrated = initialFormData !== null;
  const hasChanges = isHydrated && JSON.stringify(getComparableFormValues(formData)) !== JSON.stringify(getComparableFormValues(initialFormData));

  return (
    <div data-test-id="edit-item-page" className="max-w-4xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-center gap-4">
        <BackLinkButton to={`/item/${id}`} testId="edit-item-back-link" />
        <div>
          <button
            type="submit"
            form="edit-item-form"
            data-test-id="edit-item-save-button"
            disabled={!isHydrated || !hasChanges || isProcessing}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-blue-200 disabled:text-white/80 disabled:shadow-none text-white font-bold py-2 px-6 rounded-xl transition-all disabled:cursor-not-allowed"
          >
            Save Changes
          </button>
        </div>
      </div>

      <ItemEditorForm
        formData={formData}
        isProcessingPhoto={isProcessing}
        onChange={updates => setFormData(prev => ({ ...prev, ...updates }))}
        onCapturePhoto={handleCapture}
        onRotatePhotoLeft={() => handleRotatePhoto(-1)}
        onRotatePhotoRight={() => handleRotatePhoto(1)}
        onSubmit={handleSubmit}
        submitLabel="Save Changes"
        containerOptions={containerOptions}
        testIdPrefix="edit-item"
        layout="split"
        showSubmitButton={false}
        showUsageHistoryEditor
        usageHistoryError={usageHistoryError}
      />
      {dialogNode}
    </div>
  );
};

export default EditItem;
