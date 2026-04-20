import React, { useState, useEffect } from 'react';
import { useLiveQuery } from 'dexie-react-hooks';
import { useNavigate, useLocation } from 'react-router-dom';
import { useCamera } from '../hooks/useCamera';
import { resizeImage, rotateImage, cropImage, fileToDataUrl } from '../utils/imageUtils';
import { analyzeImage } from '../services/gemini';
import type { GeminiDetectedItem } from '../services/gemini';
import { db, type Item } from '../db';
import { v4 as uuidv4 } from 'uuid';
import { THUMBNAIL_IMAGE_SIZE } from '../constants';
import ItemEditorForm from './ItemEditorForm';
import { DEFAULT_ITEM_COLOR, DEFAULT_ITEM_SIZE, ITEM_MATERIALS, ITEM_SIZES, type ItemFormData, type ItemMaterial, type ItemSize } from './itemFormSchema';
import { formatCurrencty } from '../utils/aiUtils';
import ColorSwatch from './ColorSwatch';
import ItemTagChip from './ItemTagChip';
import BackLinkButton from './BackLinkButton';
import PresentBadge from './PresentBadge';
import PresentIcon from './PresentIcon';
import PresentToggle from './PresentToggle';
import PurchaseDateField from './PurchaseDateField';
import { getItemColorSwatchStyle, isItemColor, normalizeItemColor } from '../itemColor';
import { getItemSizeDisplayName } from '../itemSize';
import { saveItemWithPhoto } from '../itemStore';
import { PRESENT_LABEL } from '../itemPresent';
import {
  DEFAULT_PURCHASE_DATE_INPUT,
  LEGACY_PURCHASE_DATE_INPUT,
  normalizePurchaseDateInput,
} from '../itemPurchaseDate';
import { parseDateInputValue, toDateInputValue } from '../utils/dateInputUtils';
import { calculateItemSameness } from '../utils/itemSameness';

interface PendingItem extends Omit<GeminiDetectedItem, 'weight'> {
  id: string;
  owner: string;
  description: string;
  size: ItemSize;
  croppedPhoto: string;
  purchaseDate: number;
  purchaseDateInput: 'date' | 'owned-for';
  isPresent: boolean;
  ignored: boolean;
  weight?: number;
}

interface CaptureLocationState {
  photoPreview?: string;
  sourcePhoto?: string;
}

interface SimilarExistingItem {
  item: Item;
  photo: string | null;
  score: number;
}

const isItemMaterial = (value: string): value is ItemMaterial => {
  return (ITEM_MATERIALS as readonly string[]).includes(value);
};

const isItemSize = (value: string): value is ItemSize => {
  return (ITEM_SIZES as readonly string[]).includes(value);
};

const normalizeItemSize = (value: unknown): ItemSize => {
  if (typeof value !== 'string') return DEFAULT_ITEM_SIZE
  
  const upperCaseValue = value.toUpperCase()
  if (!isItemSize(upperCaseValue)) return DEFAULT_ITEM_SIZE

  return upperCaseValue
};

const normalizeBaseName = (name: string): string => {
  const normalized = name.trim().replace(/\s+/g, ' ');
  return normalized || 'item';
};

const getNormalizedFormValues = (formData: ItemFormData) => ({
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
  weight: parseFloat(formData.weight) || undefined,
});

const getComparableFormValues = (formData: ItemFormData) => ({
  ...getNormalizedFormValues(formData),
  photo: formData.photo.trim(),
});

const LIGHT_ITEM_COLORS = new Set([
  'white',
  'yellow',
  'beige',
  'silver',
  'gold',
  'transparent',
  'black and white',
  'multicolor',
]);

const ITEM_BADGE_CORNER_TRANSLATE = 'translate(-23%, -23%)';
const CAPTURE_SIMILAR_ITEM_THRESHOLD = 0.65;
const CAPTURE_SIMILAR_ITEM_LIMIT = 3;

const clampPercent = (value: number): number => Math.max(0, Math.min(100, value));

const getDetectionBoxStyle = (box_2d: [number, number, number, number]): React.CSSProperties => {
  const [ymin, xmin, ymax, xmax] = box_2d;

  return {
    top: `${clampPercent(ymin / 10)}%`,
    left: `${clampPercent(xmin / 10)}%`,
    width: `${clampPercent((xmax - xmin) / 10)}%`,
    height: `${clampPercent((ymax - ymin) / 10)}%`,
  };
};

const getItemIndexBadgeStyle = (color: unknown): React.CSSProperties => {
  const normalizedColor = normalizeItemColor(color);
  const isLightColor = LIGHT_ITEM_COLORS.has(normalizedColor);

  return {
    ...getItemColorSwatchStyle(normalizedColor),
    color: isLightColor ? '#0f172a' : '#ffffff',
    textShadow: isLightColor ? '0 1px 1px rgba(255,255,255,0.9)' : '0 1px 1px rgba(0,0,0,0.35)',
  };
};

const toComparableItem = (item: PendingItem): Item => ({
  id: item.id,
  creationTime: 0,
  lastEditedTime: 0,
  name: item.name,
  owner: item.owner,
  description: item.description,
  size: item.size,
  tags: item.tags,
  color: item.color,
  material: item.material,
  purchaseDate: item.purchaseDate,
  purchaseDateInput: item.purchaseDateInput,
  purchasePrice: item.purchasePrice || 0,
  isPresent: item.isPresent === true,
  weight: item.weight,
});

const CapturePreview: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const locationState = (location.state as CaptureLocationState | null) || null;
  const existingItems = useLiveQuery(() => db.items.toArray(), []);
  const existingItemPhotos = useLiveQuery(() => db.itemPhotos.toArray(), []);
  const { capturePhoto } = useCamera();
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  // photoPreview comes from location.state because it was captured on the home page 
  // to ensure a "trusted user interaction" for mobile browsers.
  const [photoPreview, setPhotoPreview] = useState<string | null>(locationState?.photoPreview || null);
  const [sourcePhoto, setSourcePhoto] = useState<string | null>(locationState?.sourcePhoto || locationState?.photoPreview || null);
  const [pendingItems, setPendingItems] = useState<PendingItem[]>([]);
  const [totalTokens, setTotalTokens] = useState(0);
  const [totalCostCents, setTotalCostCents] = useState(0);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [editingFormData, setEditingFormData] = useState<ItemFormData | null>(null);
  const [editingInitialFormData, setEditingInitialFormData] = useState<ItemFormData | null>(null);
  const [isEditingPhoto, setIsEditingPhoto] = useState(false);
  const hasStartedAnalysis = React.useRef(false);
  const existingPhotoByItemId = React.useMemo(
    () => new Map((existingItemPhotos ?? []).map((photoRecord) => [photoRecord.itemId, photoRecord.photo])),
    [existingItemPhotos]
  );
  const similarItemsByPendingId = React.useMemo(() => {
    if (!existingItems || existingItems.length === 0 || pendingItems.length === 0) {
      return new Map<string, SimilarExistingItem[]>();
    }

    return new Map(
      pendingItems.map((pendingItem) => {
        const comparablePendingItem = toComparableItem(pendingItem);
        const similarItems = existingItems
          .map((existingItem) => ({
            item: existingItem,
            photo: existingPhotoByItemId.get(existingItem.id) ?? null,
            score: calculateItemSameness(comparablePendingItem, existingItem),
          }))
          .filter((similarItem) => similarItem.score >= CAPTURE_SIMILAR_ITEM_THRESHOLD)
          .sort((left, right) => right.score - left.score || left.item.name.localeCompare(right.item.name))
          .slice(0, CAPTURE_SIMILAR_ITEM_LIMIT);

        return [pendingItem.id, similarItems];
      })
    );
  }, [existingItems, existingPhotoByItemId, pendingItems]);

  // If we arrived with a photo, analyze it immediately
  useEffect(() => {
    if (photoPreview && sourcePhoto && !hasStartedAnalysis.current) {
      hasStartedAnalysis.current = true;
      performAnalysis(photoPreview, sourcePhoto);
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
        // performAnalysis will be triggered by useEffect
      }
    } catch (err) {
      console.error('Manual capture error:', err);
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

      const existingItems = await db.items.toArray();
      const existingNames = new Set(existingItems.map(existingItem => normalizeBaseName(existingItem.name).toLowerCase()));
      const takenNames = new Set(existingNames);

      const groupedIndexes = new Map<string, number[]>();
      const canonicalNames = new Map<string, string>();
      for (let index = 0; index < result.items.length; index++) {
        const baseName = normalizeBaseName(result.items[index].name);
        const key = baseName.toLowerCase();
        if (!groupedIndexes.has(key)) groupedIndexes.set(key, []);
        groupedIndexes.get(key)?.push(index);
        if (!canonicalNames.has(key)) canonicalNames.set(key, baseName);
      }

      const resolvedNames = Array.from({ length: result.items.length }, () => 'item');
      for (const [key, indexes] of groupedIndexes.entries()) {
        const baseName = canonicalNames.get(key) || 'item';
        const hasExistingBaseName = existingNames.has(key);
        const needsSuffixes = indexes.length > 1 || hasExistingBaseName;

        if (!needsSuffixes) {
          resolvedNames[indexes[0]] = baseName;
          takenNames.add(baseName.toLowerCase());
          continue;
        }

        let suffix = hasExistingBaseName ? 2 : 1;
        for (const itemIndex of indexes) {
          let candidate = `${baseName} ${suffix}`;
          while (takenNames.has(candidate.toLowerCase())) {
            suffix += 1;
            candidate = `${baseName} ${suffix}`;
          }
          resolvedNames[itemIndex] = candidate;
          takenNames.add(candidate.toLowerCase());
          suffix += 1;
        }
      }

      const items: PendingItem[] = [];
      for (let index = 0; index < result.items.length; index++) {
        const item = result.items[index];
        const cropped = await cropImage(originalPhoto, item.box_2d);
        const thumbnail = await resizeImage(cropped, THUMBNAIL_IMAGE_SIZE);
        items.push({
          ...item,
          name: resolvedNames[index],
          owner: 'me',
          description: item.description || '',
          size: normalizeItemSize(item.size),
          id: uuidv4(),
          croppedPhoto: thumbnail,
          purchaseDate: Date.now(),
          purchaseDateInput: DEFAULT_PURCHASE_DATE_INPUT,
          isPresent: false,
          ignored: false
        });
      }
      setPendingItems(items);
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
    setPendingItems(prev => prev.map(item => 
      item.id === id ? { ...item, ignored: !item.ignored } : item
    ));
  };

  const updatePendingItem = (id: string, updates: Partial<PendingItem>) => {
    setPendingItems(prev => prev.map(item =>
      item.id === id ? { ...item, ...updates } : item
    ));
  };

  const openEditor = (item: PendingItem) => {
    const nextFormData: ItemFormData = {
      name: item.name,
      owner: item.owner || 'me',
      description: item.description || '',
      size: normalizeItemSize(item.size),
      tags: item.tags.join(', '),
      color: isItemColor(item.color) ? item.color : DEFAULT_ITEM_COLOR,
      material: isItemMaterial(item.material) ? item.material : 'mixed',
      purchaseDate: toDateInputValue(item.purchaseDate),
      purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
      purchasePrice: (item.purchasePrice || 0).toString(),
      isPresent: item.isPresent === true,
      weight: item.weight?.toString() || '',
      photo: item.croppedPhoto
    };

    setEditingItemId(item.id);
    setEditingFormData(nextFormData);
    setEditingInitialFormData(nextFormData);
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
        const photo = await resizeImage(file, THUMBNAIL_IMAGE_SIZE);
        setEditingFormData(prev => (prev ? { ...prev, photo } : prev));
      }
    } catch (error) {
      console.error('Photo error:', error);
      alert('Failed to capture photo');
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
      setEditingFormData(prev => (prev ? { ...prev, photo: rotatedPhoto } : prev));
    } catch (error) {
      console.error('Photo rotation error:', error);
      alert('Failed to rotate photo');
    } finally {
      setIsEditingPhoto(false);
    }
  };

  const applyEditorChanges = (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingItemId || !editingFormData) return;

    const normalizedFormValues = getNormalizedFormValues(editingFormData);

    setPendingItems(prev =>
      prev.map(item => {
        if (item.id !== editingItemId) return item;

        return {
          ...item,
          ...normalizedFormValues,
          croppedPhoto: editingFormData.photo
        };
      })
    );

    closeEditor();
  };

  const saveAll = async () => {
    try {
      const itemsToSave = pendingItems.filter(item => !item.ignored);
      for (const item of itemsToSave) {
        const now = Date.now()
        await saveItemWithPhoto({
          id: item.id,
          creationTime: now,
          lastEditedTime: now,
          name: item.name,
          owner: item.owner || 'me',
          description: item.description || '',
          size: normalizeItemSize(item.size),
          tags: item.tags,
          color: item.color,
          material: item.material,
          weight: item.weight,
          purchaseDate: item.purchaseDate,
          purchaseDateInput: item.purchaseDateInput,
          purchasePrice: item.isPresent ? 0 : item.purchasePrice || 0,
          isPresent: item.isPresent === true,
        }, item.croppedPhoto);
      }
      navigate('/');
    } catch (error) {
      console.error('Save error:', error);
      alert('Failed to save items.');
    }
  };

  if (isAnalyzing && photoPreview) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
        <div className="max-w-4xl w-full relative rounded-3xl overflow-hidden shadow-2xl border-4 border-white/10 bg-black/20">
          <img src={photoPreview} alt="Analyzing" className="w-full h-auto blur-sm brightness-50" />
          <div className="absolute inset-0 flex flex-col items-center justify-center space-y-6 bg-black/20 backdrop-blur-[2px]">
            <div className="w-20 h-20 border-4 border-blue-500 border-t-transparent rounded-full animate-spin shadow-lg"></div>
            <div className="text-center space-y-2">
              <p className="text-white font-black text-2xl tracking-tighter animate-pulse drop-shadow-md">
                Analyzing Items...
              </p>
              <p className="text-blue-300 font-bold uppercase tracking-[0.2em] text-[10px]">
                AI is identifying your items
              </p>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Fallback UI if we don't have a photo yet (reload or direct nav)
  if (!photoPreview && !isAnalyzing) {
    return (
      <div className="theme-page min-h-screen flex flex-col items-center justify-center space-y-6 p-8 text-center">
        <div className="space-y-2">
          <h2 className="theme-heading text-2xl font-bold tracking-tight">Capture Belongings</h2>
          <p className="theme-muted-text mx-auto max-w-xs">Take a photo to let Saccus AI identify and organize your items.</p>
        </div>
        <button
          onClick={handleManualCapture}
          className="bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 px-10 rounded-2xl shadow-xl shadow-blue-100 transition-all active:scale-95 flex items-center gap-3"
        >
          <span className="text-2xl">📸</span>
          Open Camera
        </button>
        <button onClick={() => navigate('/')} className="theme-subtle-text font-bold text-sm tracking-wide uppercase hover:text-slate-600 dark:hover:text-slate-300">
          Cancel
        </button>
      </div>
    );
  }

  const isEditorHydrated = editingInitialFormData !== null;
  const hasEditorChanges = isEditorHydrated && editingFormData !== null
    ? JSON.stringify(getComparableFormValues(editingFormData)) !== JSON.stringify(getComparableFormValues(editingInitialFormData))
    : false;

  return (
    <div className="theme-page min-h-screen max-w-4xl mx-auto space-y-8 p-4 pb-12 md:p-8">
      <div className="flex justify-between items-center">
        <h2 className="theme-heading text-2xl font-bold tracking-tight">Review Items</h2>
        <button onClick={() => navigate('/')} className="theme-subtle-text font-bold text-sm tracking-wide uppercase hover:text-slate-600 dark:hover:text-slate-300">
          Cancel
        </button>
      </div>

      <div className="relative rounded-3xl overflow-hidden border-4 border-white shadow-xl bg-slate-900">
        <img src={photoPreview || ''} alt="Original" className="w-full h-auto" />
        <div className="absolute inset-0 pointer-events-none" data-test-id="capture-photo-overlay">
          {pendingItems.map((item, index) => (
            <div
              key={item.id}
              data-test-id={`capture-photo-overlay-item-${index + 1}`}
              className={`absolute rounded-2xl border-2 border-dashed ${item.ignored ? 'border-slate-300/70 opacity-40' : 'border-white/90'} bg-black/10`}
              style={getDetectionBoxStyle(item.box_2d)}
            >
              <button
                type="button"
                data-test-id={`capture-photo-overlay-number-${index + 1}`}
                aria-label={`${item.ignored ? 'Keep' : 'Ignore'} item ${index + 1}`}
                title={`${item.ignored ? 'Keep' : 'Ignore'} item ${index + 1}`}
                onClick={e => {
                  e.stopPropagation();
                  toggleIgnore(item.id);
                }}
                className="pointer-events-auto absolute left-0 top-0 z-10 flex h-8 w-8 items-center justify-center rounded-full border-2 text-[11px] font-black shadow-lg shadow-black/10 transition-transform active:scale-95"
                style={{
                  ...getItemIndexBadgeStyle(item.color),
                  transform: ITEM_BADGE_CORNER_TRANSLATE,
                }}
              >
                {index + 1}
              </button>
            </div>
          ))}
        </div>
        <div className="absolute bottom-4 left-4 bg-black/40 backdrop-blur-md px-4 py-2 rounded-full text-white text-[8px] uppercase tracking-widest">
          <div>Tokens used: {totalTokens}</div>
          <div data-test-id="capture-total-cost">Price: {formatCurrencty(totalCostCents)}</div>
        </div>
      </div>

      <div className="space-y-4">
        {analysisError && (
          <div
            data-test-id="capture-analysis-error"
            className="rounded-3xl border border-amber-200 bg-amber-50 px-5 py-4 text-amber-900 shadow-sm dark:border-amber-900/60 dark:bg-amber-950/50 dark:text-amber-100"
          >
            <p className="text-sm font-semibold">Photo analysis unavailable</p>
            <p className="mt-1 text-sm text-amber-800 dark:text-amber-200">{analysisError}</p>
            <div className="mt-4 flex flex-wrap gap-3">
              <button
                type="button"
                data-test-id="capture-retry-analysis-button"
                onClick={() => {
                  if (!photoPreview || !sourcePhoto) return;
                  void performAnalysis(photoPreview, sourcePhoto);
                }}
                className="rounded-2xl bg-amber-900 px-4 py-2 text-sm font-bold text-white transition hover:bg-amber-950 active:scale-95"
              >
                Retry analysis
              </button>
              <button
                type="button"
                onClick={handleManualCapture}
                className="rounded-2xl border border-amber-300 px-4 py-2 text-sm font-bold text-amber-900 transition hover:bg-amber-100 active:scale-95 dark:border-amber-800 dark:text-amber-100 dark:hover:bg-amber-900/40"
              >
                Use another photo
              </button>
            </div>
          </div>
        )}

        <p className="theme-muted-text text-xs font-semibold uppercase tracking-wider">Tap an item card to edit details before saving.</p>
        {pendingItems.map((item, index) => {
          const similarItems = similarItemsByPendingId.get(item.id) ?? [];

          return (
            <div 
              key={item.id} 
              onClick={() => openEditor(item)}
              className={`theme-surface relative flex gap-4 rounded-3xl p-4 shadow-sm transition-all duration-300 ${
              item.ignored ? 'opacity-40 grayscale dark:border-slate-800' : 'opacity-100 dark:border-slate-800'
            } cursor-pointer`}
          >
            {item.isPresent && (
              <PresentBadge
                testId={`capture-item-present-badge-${index + 1}`}
                className="left-10 top-3 h-8 w-8"
              />
            )}
            <div className="absolute left-0 top-0 z-10">
              <div
                data-test-id={`capture-item-index-${index + 1}`}
                className="flex h-8 w-8 items-center justify-center rounded-full border-2 text-xs font-black shadow-sm"
                style={{
                  ...getItemIndexBadgeStyle(item.color),
                  transform: ITEM_BADGE_CORNER_TRANSLATE,
                }}
              >
                {index + 1}
              </div>
            </div>
            <div className="theme-surface h-24 w-24 flex-shrink-0 overflow-hidden rounded-full bg-slate-50 dark:bg-slate-800">
              <img src={item.croppedPhoto} alt={item.name} className="w-full h-full object-cover" />
            </div>
            <div className="flex-1 min-w-0 py-1 space-y-2">
              <div className="flex items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-2">
                  <ColorSwatch color={item.color} className="h-3.5 w-3.5 shrink-0" />
                  <h3 className={`theme-heading min-w-0 truncate font-bold ${item.ignored ? 'line-through' : ''}`}>{item.name}</h3>
                </div>
                <button 
                  onClick={(e) => {
                    e.stopPropagation();
                    toggleIgnore(item.id);
                  }}
                  className={`shrink-0 rounded-2xl px-4 py-2 transition-all active:scale-90 font-bold text-xs ${
                    item.ignored ? 'bg-blue-600 text-white shadow-lg shadow-blue-100 dark:shadow-none' : 'bg-slate-50 text-slate-400 hover:bg-red-50 hover:text-red-500 dark:bg-slate-800 dark:text-slate-500 dark:hover:bg-red-950/60 dark:hover:text-red-300'
                  }`}
                >
                  {item.ignored ? 'KEEP' : 'IGNORE'}
                </button>
              </div>
              {item.description && (
                <p className={`line-clamp-2 text-[11px] leading-snug text-slate-600 dark:text-slate-300 ${item.ignored ? 'line-through' : ''}`}>
                  {item.description}
                </p>
              )}
              {!item.ignored && (
                <div className="space-y-3" onClick={(e) => e.stopPropagation()}>
                  <label className="block space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="theme-subtle-text block text-[10px] font-bold uppercase tracking-wide">Price</span>
                      <PresentToggle
                        checked={item.isPresent}
                        onChange={(isPresent) => {
                          updatePendingItem(item.id, {
                            isPresent,
                            purchasePrice: isPresent ? 0 : item.purchasePrice,
                          });
                        }}
                        testId={`capture-item-present-toggle-${index + 1}`}
                      />
                    </div>
                    {item.isPresent ? (
                      <div
                        data-test-id={`capture-item-present-label-${index + 1}`}
                        className="flex w-full items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
                      >
                        <PresentIcon className="h-4 w-4 text-amber-500 dark:text-amber-300" />
                        <span>{PRESENT_LABEL}</span>
                      </div>
                    ) : (
                      <input
                        type="number"
                        step="0.01"
                        inputMode="decimal"
                        data-test-id={`capture-item-price-input-${index + 1}`}
                        value={Number.isFinite(item.purchasePrice) ? item.purchasePrice.toString() : ''}
                        onChange={(e) => {
                          updatePendingItem(item.id, {
                            purchasePrice: parseFloat(e.target.value) || 0,
                          });
                        }}
                        className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-700 outline-none transition focus:border-blue-400 focus:bg-white dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:bg-slate-900"
                      />
                    )}
                  </label>
                  <PurchaseDateField
                    purchaseDateInput={item.purchaseDateInput}
                    purchaseDate={toDateInputValue(item.purchaseDate)}
                    onChange={(updates) => {
                      const nextPurchaseDate = parseDateInputValue(updates.purchaseDate)
                      if (Number.isNaN(nextPurchaseDate)) {
                        return
                      }

                      updatePendingItem(item.id, {
                        purchaseDate: nextPurchaseDate,
                        purchaseDateInput: updates.purchaseDateInput,
                      })
                    }}
                    testIdPrefix={`capture-item-${index + 1}-purchase-date`}
                    variant="inline"
                  />
                </div>
              )}
              <div className="mb-2 flex flex-wrap gap-1">
                {item.tags.map((tag) => (
                  <ItemTagChip key={tag} tag={tag} />
                ))}
              </div>
              {!item.ignored && (
                <div className="theme-subtle-text flex flex-wrap gap-2 text-[10px] font-bold uppercase">
                  <span className="rounded-md bg-slate-50 px-2 py-1 dark:bg-slate-800">size {getItemSizeDisplayName(item.size)}</span>
                  <span className="rounded-md bg-slate-50 px-2 py-1 dark:bg-slate-800">{item.material}</span>
                  <span className="rounded-md bg-slate-50 px-2 py-1 dark:bg-slate-800">{item.weight ? `${item.weight} kg` : 'N/A'}</span>
                </div>
              )}
              {!item.ignored && similarItems.length > 0 && (
                <div
                  data-test-id={`capture-item-similar-list-${index + 1}`}
                  className="space-y-2 rounded-2xl border border-amber-200/80 bg-amber-50/70 p-3 dark:border-amber-900/60 dark:bg-amber-950/30"
                  onClick={(e) => e.stopPropagation()}
                >
                  <p className="text-[10px] font-black uppercase tracking-[0.18em] text-amber-900 dark:text-amber-100">
                    Possible duplicates
                  </p>
                  <div className="space-y-2">
                    {similarItems.map((similarItem, similarIndex) => (
                      <div
                        key={similarItem.item.id}
                        data-test-id={`capture-item-similar-row-${index + 1}-${similarIndex + 1}`}
                        className="flex items-center gap-3 rounded-2xl bg-white/80 px-3 py-2 dark:bg-slate-900/60"
                      >
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-slate-100 dark:bg-slate-800">
                          {similarItem.photo ? (
                            <img
                              src={similarItem.photo}
                              alt={similarItem.item.name}
                              className="h-full w-full object-cover"
                            />
                          ) : (
                            <ColorSwatch color={similarItem.item.color} className="h-5 w-5" />
                          )}
                        </div>
                        <div className="min-w-0">
                          <p
                            data-test-id={`capture-item-similar-name-${index + 1}-${similarIndex + 1}`}
                            className="truncate text-sm font-bold text-slate-900 dark:text-slate-100"
                          >
                            {similarItem.item.name}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )})}

        {pendingItems.length === 0 && !isAnalyzing && (
          <div className="theme-surface rounded-3xl border-2 border-dashed border-slate-200 py-16 text-center dark:border-slate-700">
            <p className="theme-subtle-text font-medium">
              {analysisError ? 'No items available to review yet.' : 'No items detected or all ignored.'}
            </p>
            <button onClick={handleManualCapture} className="mt-4 text-blue-600 font-extrabold hover:underline uppercase text-sm tracking-wider">
              Try again
            </button>
          </div>
        )}
      </div>

      <div className="pt-2">
        <button
          onClick={saveAll}
          disabled={pendingItems.filter(i => !i.ignored).length === 0}
          className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-4 rounded-2xl shadow-lg shadow-blue-200 transition-all active:scale-95 disabled:opacity-50 disabled:grayscale flex justify-center px-8 items-center"
        >
          <span>Add {pendingItems.filter(i => !i.ignored).length} Items</span>
        </button>
      </div>

      {editingItemId && editingFormData && (
        <div className="fixed inset-0 z-[60] bg-black/40 backdrop-blur-sm p-4 md:p-8 overflow-y-auto" onClick={closeEditor}>
          <div className="max-w-4xl mx-auto space-y-6" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between gap-4">
              <BackLinkButton onClick={closeEditor} testId="capture-item-edit-back-link" />
              <button
                type="submit"
                form="capture-item-edit-form"
                data-test-id="capture-item-edit-save-button"
                disabled={!isEditorHydrated || !hasEditorChanges || isEditingPhoto}
                className="rounded-xl bg-blue-600 px-6 py-2 font-bold text-white transition-all hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-blue-200 disabled:text-white/80 disabled:shadow-none dark:disabled:bg-slate-700 dark:disabled:text-slate-400"
              >
                Apply Changes
              </button>
            </div>
            <ItemEditorForm
              formData={editingFormData}
              isProcessingPhoto={isEditingPhoto}
              onChange={updates => setEditingFormData(prev => (prev ? { ...prev, ...updates } : prev))}
              onCapturePhoto={handleEditorCapture}
              onRotatePhotoLeft={() => handleEditorRotatePhoto(-1)}
              onRotatePhotoRight={() => handleEditorRotatePhoto(1)}
              onSubmit={applyEditorChanges}
              submitLabel="Apply Changes"
              testIdPrefix="capture-item-edit"
              layout="split"
              showSubmitButton={false}
            />
          </div>
        </div>
      )}

    </div>
  );
};

export default CapturePreview;
