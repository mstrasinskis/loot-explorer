import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { v4 as uuidv4 } from 'uuid';
import { DEFAULT_ANNUAL_USAGE_FREQUENCY } from '../../annualUsageFrequency';
import { useCamera } from '../../hooks/useCamera';
import { resizeImage, rotateImage } from '../../utils/imageUtils';
import { MAX_IMAGE_SIZE } from '../../constants';
import { DEFAULT_ITEM_COLOR, DEFAULT_ITEM_SIZE, type ItemFormData } from './itemFormSchema';
import ItemEditorForm from './ItemEditorForm';
import BackLinkButton from '../app/BackLinkButton';
import { getAllItems, saveItemWithPhoto } from '../../itemStore';
import { normalizeItemOwner } from '../../itemOwner';
import { DEFAULT_PURCHASE_DATE_INPUT } from '../../itemPurchaseDate';
import { normalizeAnnualUpkeep } from '../../utils/itemCostUtils';
import { getTodayDateInputValue, parseDateInputValue } from '../../utils/dateInputUtils';
import { useAppDialog } from '../../hooks/useAppDialog';
import { createContainerOptions, NO_STORED_IN_CONTAINER } from '../../itemStorageLocation';
import { Button } from '../ui/button';

const AddItemForm: React.FC = () => {
  const navigate = useNavigate();
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert } = useAppDialog();
  const existingItems = useLiveQuery(() => getAllItems(), []);
  const [isProcessing, setIsProcessing] = useState(false);
  const todayDateInputValue = getTodayDateInputValue();
  const containerOptions = React.useMemo(
    () => createContainerOptions(existingItems ?? []),
    [existingItems],
  );

  const [formData, setFormData] = useState<ItemFormData>({
    name: '',
    owner: '',
    description: '',
    size: DEFAULT_ITEM_SIZE,
    tags: '',
    color: DEFAULT_ITEM_COLOR,
    material: 'mixed',
    purchaseDate: todayDateInputValue,
    purchaseDateInput: DEFAULT_PURCHASE_DATE_INPUT,
    purchasePrice: '0',
    annualUpkeep: '0',
    annualUsageFrequency: DEFAULT_ANNUAL_USAGE_FREQUENCY,
    usageHistory: [],
    storedIn: NO_STORED_IN_CONTAINER,
    isContainer: false,
    isPresent: false,
    weight: '',
    photo: ''
  });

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
    if (!formData.name) {
      void showAlert({
        title: 'Name is required',
        message: 'Add a name before saving this item.',
        variant: 'warning',
      });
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
        annualUsageFrequency: formData.annualUsageFrequency,
        usageHistory: formData.usageHistory,
        storedIn: formData.storedIn,
        isContainer: formData.isContainer,
        isPresent: formData.isPresent,
        weight: parseFloat(formData.weight) || undefined
      }, formData.photo);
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
    <div data-test-id="add-item-form-container" className="space-y-8">
      <div className="flex items-center justify-between gap-4">
        <BackLinkButton to="/" testId="add-item-back-link" />
        <div className="flex items-center gap-3">
          <Button
            type="button"
            variant="secondary"
            onClick={() => navigate('/')}
            data-test-id="cancel-add-item-button"
            className="theme-button-secondary rounded-xl px-5 py-2 font-bold transition-all active:scale-95"
          >
            Cancel
          </Button>
          <Button
            type="submit"
            form="add-item-form"
            data-test-id="save-item-button"
            disabled={isProcessing}
            className="bg-blue-600 hover:bg-blue-700 disabled:bg-blue-200 disabled:text-white/80 disabled:shadow-none text-white font-bold py-2 px-6 rounded-xl transition-all disabled:cursor-not-allowed"
          >
            Save Item
          </Button>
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
        submitLabel="Save Item"
        containerOptions={containerOptions}
        testIdPrefix="item"
        layout="split"
        showSubmitButton={false}
        formId="add-item-form"
        formTestId="add-item-form"
        captureButtonTestId="capture-photo-button"
        previewTestId="item-photo-preview"
        rotateLeftButtonTestId="item-rotate-left-button"
        rotateRightButtonTestId="item-rotate-right-button"
      />
      {dialogNode}
    </div>
  );
};

export default AddItemForm;
