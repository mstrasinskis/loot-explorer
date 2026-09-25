import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ArrowUpIcon } from '@heroicons/react/24/outline';
import { MAX_IMAGE_SIZE } from '../../constants';
import { useCamera } from '../../hooks/useCamera';
import type { Item } from '../../itemTypes';
import { useAllItems, useDuplicateCheck, useSaveItemWithPhoto } from '../../itemQueries';
import { SERVER_UNREACHABLE_MESSAGE, ServerUnreachableError } from '../../api/client';
import { analyzeImage } from './services/recognitionApi';
import { fileToDataUrl, resizeImage, rotateImage } from '../../utils/imageUtils';
import type { ItemFormData } from '../inventory/itemFormSchema';
import AppHeader from '../../components/app/AppHeader';
import CaptureEditorModal from './preview/CaptureEditorModal';
import NewItemCard from './preview/NewItemCard';
import CapturePhotoOverlay from './preview/CapturePhotoOverlay';
import { useAppDialog } from '../../hooks/useAppDialog';
import { createContainerOptions } from '../../itemStorageLocation';
import {
  CapturePreviewAnalyzingView,
  CapturePreviewEmptyCaptureView,
} from './preview/CapturePreviewStateViews';
import {
  buildPendingItems,
  getComparableFormValues,
  getNormalizedFormValues,
  normalizeItemSize,
  toUnsavedItem,
} from './preview/capturePreviewUtils';
import { rotateOrientation } from '../../itemOrientation';
import type { CaptureLocationState, PendingItem, SimilarExistingItem } from './preview/types';
import { Button } from '../../components/ui/button';
import { routes } from '../../routes';

const CapturePreview: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const locationState = (location.state as CaptureLocationState | null) || null;
  const { data: existingItems } = useAllItems();
  // The analysis reads the items when its request returns, and this render's list may be stale by
  // then.
  const existingItemsRef = useRef<Item[]>([]);
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert } = useAppDialog();
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [photoPreview, setPhotoPreview] = useState<string | null>(
    locationState?.photoPreview || null,
  );
  const [sourcePhoto, setSourcePhoto] = useState<string | null>(
    locationState?.sourcePhoto || locationState?.photoPreview || null,
  );
  const [pendingItems, setPendingItems] = useState<PendingItem[]>([]);
  const [totalTokens, setTotalTokens] = useState(0);
  const [totalCostCents, setTotalCostCents] = useState(0);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [editingFormData, setEditingFormData] = useState<ItemFormData | null>(null);
  const [editingInitialFormData, setEditingInitialFormData] = useState<ItemFormData | null>(null);
  const [isEditingPhoto, setIsEditingPhoto] = useState(false);
  const [isScrollTopVisible, setIsScrollTopVisible] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const hasStartedAnalysis = React.useRef(false);
  const lastScrollYRef = useRef(0);

  useEffect(() => {
    const handleScroll = () => {
      const y = window.scrollY || 0;
      setIsScrollTopVisible(y > 320);
      lastScrollYRef.current = y;
    };
    lastScrollYRef.current = window.scrollY || 0;
    setIsScrollTopVisible(lastScrollYRef.current > 320);
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);
  useEffect(() => {
    existingItemsRef.current = existingItems ?? [];
  }, [existingItems]);
  const containerOptions = React.useMemo(
    () => createContainerOptions(existingItems ?? []),
    [existingItems],
  );

  const unsavedItems = React.useMemo(() => pendingItems.map(toUnsavedItem), [pendingItems]);
  // Off while saving: each save refreshes the item queries, and a check would then repeat its
  // billed request and find the items just saved.
  const duplicateCheck = useDuplicateCheck(unsavedItems, !isSaving);
  const similarItemsByPendingId = React.useMemo(() => {
    const candidatesByKey = duplicateCheck.data;
    if (!candidatesByKey || !existingItems) {
      return new Map<string, SimilarExistingItem[]>();
    }

    const existingItemsById = new Map(existingItems.map((item) => [item.id, item]));
    // A save that failed partway leaves some pending items stored, and they are no duplicates.
    const pendingItemIds = new Set(pendingItems.map((item) => item.id));
    return new Map(
      pendingItems.map((pendingItem) => [
        pendingItem.id,
        (candidatesByKey.get(pendingItem.id) ?? []).flatMap((itemId) => {
          const item = existingItemsById.get(itemId);
          return item && !pendingItemIds.has(itemId)
            ? [{ item, photo: item.thumbnail ?? null }]
            : [];
        }),
      ]),
    );
  }, [duplicateCheck.data, existingItems, pendingItems]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: performAnalysis is an inline function guarded by hasStartedAnalysis ref
  useEffect(() => {
    if (photoPreview && sourcePhoto && !hasStartedAnalysis.current) {
      hasStartedAnalysis.current = true;
      void performAnalysis(photoPreview, sourcePhoto);
    }
  }, [photoPreview, sourcePhoto]);

  const handleManualCapture = async () => {
    try {
      const file = await capturePhoto();
      if (file) {
        const originalPhoto = await fileToDataUrl(file);
        const resizedForRecognition = await resizeImage(originalPhoto);
        hasStartedAnalysis.current = false;
        setAnalysisError(null);
        setPendingItems([]);
        setPhotoPreview(resizedForRecognition);
        setSourcePhoto(originalPhoto);
      }
    } catch (error) {
      console.error('Manual capture error:', error);
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      });
    }
  };

  const performAnalysis = async (analysisPhoto: string, originalPhoto: string) => {
    try {
      setIsAnalyzing(true);
      setAnalysisError(null);
      setTotalTokens(0);
      setTotalCostCents(0);

      const result = await analyzeImage(analysisPhoto);
      setTotalTokens(result.totalTokenCount);
      setTotalCostCents(result.totalCents);
      setPendingItems(
        await buildPendingItems(result.items, originalPhoto, existingItemsRef.current),
      );
    } catch (error) {
      console.error('Analysis error:', error);
      setPendingItems([]);
      setTotalTokens(0);
      setTotalCostCents(0);
      setAnalysisError(error instanceof Error ? error.message : 'Failed to analyze photo.');
    } finally {
      setIsAnalyzing(false);
    }
  };

  const toggleIgnore = (id: string) => {
    setPendingItems((previousItems) =>
      previousItems.map((item) => (item.id === id ? { ...item, ignored: !item.ignored } : item)),
    );
  };

  const updatePendingItem = (id: string, updates: Partial<PendingItem>) => {
    setPendingItems((previousItems) =>
      previousItems.map((item) => (item.id === id ? { ...item, ...updates } : item)),
    );
  };

  const closeEditor = () => {
    setEditingItemId(null);
    setEditingFormData(null);
    setEditingInitialFormData(null);
    setIsEditingPhoto(false);
  };

  const handleEditorCapture = async () => {
    try {
      setIsEditingPhoto(true);
      const file = await capturePhoto();
      if (file) {
        const photo = await resizeImage(file, MAX_IMAGE_SIZE);
        setEditingFormData((previousData) =>
          previousData ? { ...previousData, photo } : previousData,
        );
      }
    } catch (error) {
      console.error('Photo error:', error);
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsEditingPhoto(false);
    }
  };

  const handleEditorRotatePhoto = async (quarterTurns: number) => {
    if (!editingFormData || editingFormData.photo.trim() === '') {
      return;
    }

    try {
      setIsEditingPhoto(true);
      const rotatedPhoto = await rotateImage(editingFormData.photo, quarterTurns);
      setEditingFormData((previousData) =>
        previousData
          ? {
              ...previousData,
              photo: rotatedPhoto,
              orientation: rotateOrientation(previousData.orientation, quarterTurns),
            }
          : previousData,
      );
    } catch (error) {
      console.error('Photo rotation error:', error);
      void showAlert({
        title: 'Photo rotation failed',
        message: 'The photo could not be rotated. Please try again.',
        variant: 'danger',
      });
    } finally {
      setIsEditingPhoto(false);
    }
  };

  const applyEditorChanges = (event: React.FormEvent) => {
    event.preventDefault();
    if (!editingItemId || !editingFormData) {
      return;
    }

    const normalizedFormValues = getNormalizedFormValues(editingFormData);
    setPendingItems((previousItems) =>
      previousItems.map((item) => {
        if (item.id !== editingItemId) {
          return item;
        }

        return {
          ...item,
          ...normalizedFormValues,
          croppedPhoto: editingFormData.photo,
        };
      }),
    );

    closeEditor();
  };

  const saveAll = async () => {
    setIsSaving(true);
    try {
      const itemsToSave = pendingItems.filter((item) => !item.ignored);
      for (const item of itemsToSave) {
        const now = Date.now();
        await saveItem({
          item: {
            id: item.id,
            creationTime: now,
            lastEditedTime: now,
            name: item.name,
            description: item.description || '',
            longDescription: item.longDescription,
            size: normalizeItemSize(item.size),
            tags: item.tags,
            color: item.color,
            material: item.material,
            weight: item.weight,
            orientation: item.orientation,
            purchaseDate: item.purchaseDate,
            purchaseDateInput: item.purchaseDateInput,
            purchasePrice: item.isPresent ? 0 : item.purchasePrice || 0,
            annualUpkeep: item.annualUpkeep,
            annualUsageFrequency: item.annualUsageFrequency,
            usageFrequencyInput: item.usageFrequencyInput,
            category: item.category,
            volumeEstimate: item.volumeEstimate,
            storedIn: item.storedIn,
            isContainer: item.isContainer,
            isPresent: item.isPresent === true,
            detected: item.detected,
          },
          photo: item.croppedPhoto,
        });
      }
      navigate(routes.inventory);
    } catch (error) {
      setIsSaving(false);
      console.error('Save error:', error);
      void showAlert({
        title: 'Save failed',
        message: 'The reviewed items could not be saved. Please try again.',
        variant: 'danger',
      });
    }
  };

  if (isAnalyzing && photoPreview) {
    return <CapturePreviewAnalyzingView photoPreview={photoPreview} />;
  }

  if (!photoPreview && !isAnalyzing) {
    return (
      <>
        <CapturePreviewEmptyCaptureView
          onOpenCamera={() => {
            void handleManualCapture();
          }}
          onCancel={() => navigate(routes.inventory)}
        />
        {dialogNode}
      </>
    );
  }

  const isEditorHydrated = editingInitialFormData !== null;
  const hasEditorChanges =
    isEditorHydrated && editingFormData !== null
      ? JSON.stringify(getComparableFormValues(editingFormData)) !==
        JSON.stringify(getComparableFormValues(editingInitialFormData))
      : false;
  const activeItemsCount = pendingItems.filter((item) => !item.ignored).length;

  return (
    <div className="theme-page min-h-screen pb-12">
      <AppHeader />
      <div className="max-w-6xl mx-auto space-y-8 p-4 md:p-8">
        <div className="relative flex items-center justify-center">
          <h2 className="theme-heading text-xl md:text-4xl font-bold tracking-tight">
            Capture New Items
          </h2>
          <Button
            variant="secondary"
            onClick={() => navigate(routes.inventory)}
            className="absolute right-0"
          >
            Cancel
          </Button>
        </div>

        <CapturePhotoOverlay
          photoPreview={photoPreview || ''}
          pendingItems={pendingItems}
          similarItemIds={
            new Set(
              [...similarItemsByPendingId.entries()]
                .filter(([, v]) => v.length > 0)
                .map(([k]) => k),
            )
          }
          totalTokens={totalTokens}
          totalCostCents={totalCostCents}
          onScrollToItem={(id) => {
            document
              .getElementById(`capture-card-${id}`)
              ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }}
        />

        <p className="text-xl text-muted-foreground text-center my-6 md:my-12">
          Refine detected items before adding them to your collection.
        </p>

        <div className="space-y-4">
          {analysisError && (
            <div
              data-test-id="capture-analysis-error"
              className="rounded-3xl border border-amber-200 bg-amber-50 px-5 py-4 text-amber-900 shadow-sm dark:border-amber-900/60 dark:bg-amber-950/50 dark:text-amber-100"
            >
              <p className="text-sm font-semibold">Photo analysis unavailable</p>
              <p className="mt-1 text-sm text-amber-800 dark:text-amber-200">{analysisError}</p>
              <div className="mt-4 flex flex-wrap gap-3">
                <Button
                  type="button"
                  data-test-id="capture-retry-analysis-button"
                  onClick={() => {
                    if (!photoPreview || !sourcePhoto) return;
                    void performAnalysis(photoPreview, sourcePhoto);
                  }}
                >
                  Retry analysis
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    void handleManualCapture();
                  }}
                >
                  Use another photo
                </Button>
              </div>
            </div>
          )}

          {duplicateCheck.isError && !duplicateCheck.isFetching && (
            <div
              role="alert"
              data-test-id="capture-similar-check-error"
              className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-amber-200 bg-amber-50 px-5 py-3 text-sm text-amber-900 shadow-sm dark:border-amber-900/60 dark:bg-amber-950/50 dark:text-amber-100"
            >
              <span>
                {duplicateCheck.error instanceof ServerUnreachableError
                  ? SERVER_UNREACHABLE_MESSAGE
                  : "Couldn't check whether you already have these items. You can still add them."}
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-test-id="capture-similar-check-retry"
                onClick={() => void duplicateCheck.refetch()}
              >
                Retry
              </Button>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {pendingItems.map((item, index) => (
              <NewItemCard
                key={item.id}
                item={item}
                index={index}
                similarItems={similarItemsByPendingId.get(item.id) ?? []}
                onToggleIgnore={toggleIgnore}
                onUpdateItem={updatePendingItem}
              />
            ))}
          </div>

          {pendingItems.length === 0 && !isAnalyzing && (
            <div className="theme-surface rounded-3xl border-2 border-dashed border-slate-200 py-16 text-center dark:border-slate-700">
              <p className="theme-subtle-text font-medium">
                {analysisError
                  ? 'No items available to review yet.'
                  : 'No items detected or all ignored.'}
              </p>
              <div className="mt-4">
                <Button variant="link" onClick={() => void handleManualCapture()}>
                  Try again
                </Button>
              </div>
            </div>
          )}
        </div>

        <div className="flex justify-center pt-2">
          <Button
            onClick={() => {
              void saveAll();
            }}
            disabled={activeItemsCount === 0}
            variant="default"
            size="lg"
          >
            <span>Add {activeItemsCount} Items</span>
          </Button>
        </div>

        {editingItemId && (
          <CaptureEditorModal
            editingFormData={editingFormData}
            isEditorHydrated={isEditorHydrated}
            hasEditorChanges={hasEditorChanges}
            isEditingPhoto={isEditingPhoto}
            containerOptions={containerOptions}
            onClose={closeEditor}
            onChange={(updates) =>
              setEditingFormData((previousData) =>
                previousData ? { ...previousData, ...updates } : previousData,
              )
            }
            onCapturePhoto={handleEditorCapture}
            onRotatePhotoLeft={() => handleEditorRotatePhoto(-1)}
            onRotatePhotoRight={() => handleEditorRotatePhoto(1)}
            onSubmit={applyEditorChanges}
          />
        )}
        <div
          className={`fixed bottom-4 right-4 z-40 transition-all duration-200 ${
            isScrollTopVisible
              ? 'translate-y-0 opacity-100 pointer-events-auto'
              : 'translate-y-3 opacity-0 pointer-events-none'
          }`}
        >
          <Button
            type="button"
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
            aria-label="Scroll to top"
            title="Scroll to top"
            variant="outline"
            size="icon"
          >
            <ArrowUpIcon className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>
        {dialogNode}
      </div>
    </div>
  );
};

export default CapturePreview;
