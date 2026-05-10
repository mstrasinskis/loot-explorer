import { normalizeAnnualUsageFrequency } from '../../../annualUsageFrequency';
import { db, type Item, type ItemDetectedFields, type ItemPhoto } from '../../../db';
import { normalizeItemCategory } from '../../../itemCategory';
import { deriveUsageFrequencyInput } from '../../../usageFrequencyInput';
import { DEFAULT_ITEM_SIZE, ITEM_SIZES } from '../../../itemSize';
import { getStoredItemOwner } from '../../../itemOwner';
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from '../../../itemPurchaseDate';
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils';
import { normalizeIsContainer, normalizeStoredIn } from '../../../itemStorageLocation';
import { normalizeItemVolumeEstimate } from '../../../itemVolumeEstimate';
import { normalizeItemOrientation } from '../../../itemOrientation';

const ITEM_SIZE_SET: ReadonlySet<string> = new Set(ITEM_SIZES);
const utf8Encoder = new TextEncoder();

type ExportPayload = {
  schemaVersion: number;
  exportedAt: string;
  data: Record<string, unknown[]>;
};

type ImportedItemCandidate = Partial<Item> & {
  id?: string;
  creationTime?: number;
  photo?: unknown;
  detected?: unknown;
};

type SaveFilePickerOptions = {
  suggestedName?: string;
  types?: Array<{
    description: string;
    accept: Record<string, string[]>;
  }>;
};

type WritableFileLike = {
  write: (data: Blob) => Promise<void>;
  close: () => Promise<void>;
};

type SaveFileHandleLike = {
  createWritable: () => Promise<WritableFileLike>;
};

type SaveFilePickerCapableWindow = Window & {
  showSaveFilePicker?: (options?: SaveFilePickerOptions) => Promise<SaveFileHandleLike>;
};

type StorageEstimateWithDetails = StorageEstimate & {
  usageDetails?: Record<string, unknown>;
};

export type DbStats = {
  usedBytes: number;
  quotaBytes: number | null;
};

const pad2 = (value: number): string => value.toString().padStart(2, '0');

const buildExportFileName = (): string => {
  const now = new Date();
  const datePart = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
  const timePart = `${pad2(now.getHours())}-${pad2(now.getMinutes())}`;
  return `Saccus app ${datePart} ${timePart}.gz`;
};

export const formatBytes = (bytes: number): string => {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${Math.round(bytes / 1024)} KB`;
};

export const clampPercent = (value: number): number => Math.max(0, Math.min(100, value));

export const buildUsageBarText = (usagePercent: number | null): string => {
  if (usagePercent === null) return '';

  const normalizedPercent = clampPercent(usagePercent);
  return `${normalizedPercent.toFixed(1)}%`;
};

const collectTableData = async (): Promise<Record<string, unknown[]>> => {
  const tableData: Record<string, unknown[]> = {};
  for (const table of db.tables) {
    tableData[table.name] = await table.toArray();
  }
  return tableData;
};

const computeFallbackUsedBytes = (tableData: Record<string, unknown[]>): number => {
  return utf8Encoder.encode(JSON.stringify(tableData)).length;
};

const compressJsonToGzipBlob = async (payload: ExportPayload): Promise<Blob> => {
  const json = JSON.stringify(payload);
  const compressedStream = new Blob([json], { type: 'application/json' })
    .stream()
    .pipeThrough(new CompressionStream('gzip'));
  return new Response(compressedStream).blob();
};

const decompressGzipToJsonText = async (file: File): Promise<string> => {
  const decompressedStream = file.stream().pipeThrough(new DecompressionStream('gzip'));
  return new Response(decompressedStream).text();
};

const parseImportedTables = (payload: unknown): Record<string, unknown[]> => {
  if (typeof payload !== 'object' || payload === null) {
    throw new Error('Invalid file content');
  }

  const candidate = payload as { data?: unknown; items?: unknown };
  const source =
    candidate.data && typeof candidate.data === 'object'
      ? (candidate.data as Record<string, unknown>)
      : (candidate as Record<string, unknown>);

  if (!source || typeof source !== 'object') {
    throw new Error('Invalid data format');
  }

  const tables: Record<string, unknown[]> = {};
  for (const [name, rows] of Object.entries(source)) {
    if (Array.isArray(rows)) {
      tables[name] = rows;
    }
  }

  if (Object.keys(tables).length === 0) {
    throw new Error('No importable table data found');
  }

  return tables;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

const isStringArray = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((entry) => typeof entry === 'string');

const normalizeImportedDetected = (value: unknown): ItemDetectedFields | null => {
  if (!isRecord(value)) {
    return null;
  }

  const size =
    typeof value.size === 'string' && ITEM_SIZE_SET.has(value.size)
      ? (value.size as ItemDetectedFields['size'])
      : null;

  if (
    typeof value.name !== 'string' ||
    typeof value.owner !== 'string' ||
    value.owner.trim() === '' ||
    typeof value.description !== 'string' ||
    size === null ||
    !isStringArray(value.tags) ||
    typeof value.color !== 'string' ||
    typeof value.material !== 'string' ||
    (value.weight !== undefined && typeof value.weight !== 'number')
  ) {
    return null;
  }

  return {
    name: value.name,
    owner: value.owner,
    description: value.description,
    size,
    tags: [...value.tags],
    color: value.color,
    material: value.material,
    weight: value.weight,
    category: normalizeItemCategory(value.category),
  };
};

const normalizeImportedItems = (importedTables: Record<string, unknown[]>): Item[] => {
  if (!Array.isArray(importedTables.items)) {
    return [];
  }

  return (importedTables.items as ImportedItemCandidate[]).flatMap((item) => {
    if (
      typeof item.id !== 'string' ||
      item.id.trim() === '' ||
      typeof item.creationTime !== 'number'
    ) {
      return [];
    }
    const detected = normalizeImportedDetected(item.detected);
    if (!detected) {
      return [];
    }

    return [
      {
        id: item.id,
        creationTime: item.creationTime,
        lastEditedTime:
          typeof item.lastEditedTime === 'number' ? item.lastEditedTime : item.creationTime,
        name: typeof item.name === 'string' ? item.name : '',
        owner: getStoredItemOwner(item.owner),
        description: typeof item.description === 'string' ? item.description : '',
        size:
          typeof item.size === 'string' && ITEM_SIZE_SET.has(item.size)
            ? item.size
            : DEFAULT_ITEM_SIZE,
        tags: Array.isArray(item.tags)
          ? item.tags.filter((tag): tag is string => typeof tag === 'string')
          : [],
        color: typeof item.color === 'string' ? item.color : '',
        material: typeof item.material === 'string' ? item.material : '',
        purchaseDate: typeof item.purchaseDate === 'number' ? item.purchaseDate : Date.now(),
        purchaseDateInput: normalizePurchaseDateInput(
          item.purchaseDateInput,
          LEGACY_PURCHASE_DATE_INPUT,
        ),
        isPresent: item.isPresent === true,
        purchasePrice:
          item.isPresent === true
            ? 0
            : typeof item.purchasePrice === 'number'
              ? item.purchasePrice
              : 0,
        annualUpkeep: normalizeAnnualUpkeep(item.annualUpkeep),
        annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
        usageFrequencyInput: deriveUsageFrequencyInput({
          annualUsageFrequency: normalizeAnnualUsageFrequency(item.annualUsageFrequency),
          usageFrequencyInput: item.usageFrequencyInput,
        }),
        category: normalizeItemCategory(item.category),
        storedIn: normalizeStoredIn(item.storedIn),
        isContainer: normalizeIsContainer(item.isContainer),
        weight: typeof item.weight === 'number' ? item.weight : undefined,
        volumeEstimate: normalizeItemVolumeEstimate(item.volumeEstimate),
        orientation: normalizeItemOrientation(item.orientation),
        thumbnail: typeof item.thumbnail === 'string' ? item.thumbnail : undefined,
        detected,
      },
    ];
  });
};

const normalizeImportedItemPhotos = (importedTables: Record<string, unknown[]>): ItemPhoto[] => {
  if (Array.isArray(importedTables.itemPhotos)) {
    return (importedTables.itemPhotos as ItemPhoto[]).flatMap((itemPhoto) => {
      if (typeof itemPhoto?.itemId !== 'string' || typeof itemPhoto.photo !== 'string') {
        return [];
      }

      return [
        {
          itemId: itemPhoto.itemId,
          photo: itemPhoto.photo,
          thumbnail: typeof itemPhoto.thumbnail === 'string' ? itemPhoto.thumbnail : undefined,
          updatedAt: typeof itemPhoto.updatedAt === 'number' ? itemPhoto.updatedAt : Date.now(),
        },
      ];
    });
  }

  return (
    (importedTables.items as ImportedItemCandidate[] | undefined)?.flatMap((item) => {
      if (
        typeof item?.id !== 'string' ||
        typeof item.photo !== 'string' ||
        item.photo.trim() === ''
      ) {
        return [];
      }

      return [
        {
          itemId: item.id,
          photo: item.photo,
          thumbnail: typeof item.thumbnail === 'string' ? item.thumbnail : undefined,
          updatedAt: Date.now(),
        },
      ];
    }) ?? []
  );
};

const saveBlobWithPickerFallback = async (blob: Blob, suggestedName: string): Promise<void> => {
  const pickerWindow = window as SaveFilePickerCapableWindow;

  if (typeof pickerWindow.showSaveFilePicker === 'function') {
    const fileHandle = await pickerWindow.showSaveFilePicker({
      suggestedName,
      types: [
        {
          description: 'GZIP archive',
          accept: {
            'application/gzip': ['.gz'],
          },
        },
      ],
    });
    const writable = await fileHandle.createWritable();
    await writable.write(blob);
    await writable.close();
    return;
  }

  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = suggestedName;
  link.click();
  URL.revokeObjectURL(url);
};

export const readDbStats = async (): Promise<DbStats> => {
  const tableData = await collectTableData();
  const fallbackUsedBytes = computeFallbackUsedBytes(tableData);

  let usedBytes = fallbackUsedBytes;
  let quotaBytes: number | null = null;
  if (typeof navigator.storage?.estimate === 'function') {
    const estimate = (await navigator.storage.estimate()) as StorageEstimateWithDetails;
    const usageDetails = estimate.usageDetails;
    const indexedDbUsageEntry = usageDetails
      ? Object.entries(usageDetails).find(([key]) => key.toLowerCase() === 'indexeddb')
      : undefined;
    const indexedDbUsage =
      typeof indexedDbUsageEntry?.[1] === 'number' ? indexedDbUsageEntry[1] : undefined;

    if (typeof indexedDbUsage === 'number') {
      usedBytes = indexedDbUsage;
    } else if (typeof estimate.usage === 'number') {
      usedBytes = estimate.usage;
    }

    quotaBytes = typeof estimate.quota === 'number' ? estimate.quota : null;
  }

  return { usedBytes, quotaBytes };
};

export const exportDatabaseSnapshot = async (
  onStatusChange: (status: string) => void,
): Promise<void> => {
  onStatusChange('Collecting indexedDB data...');
  const tableData = await collectTableData();

  onStatusChange('Compressing JSON (GZIP)...');
  const exportPayload: ExportPayload = {
    schemaVersion: 2,
    exportedAt: new Date().toISOString(),
    data: tableData,
  };
  const compressedBlob = await compressJsonToGzipBlob(exportPayload);

  onStatusChange('Opening save dialog...');
  await saveBlobWithPickerFallback(compressedBlob, buildExportFileName());
};

export const importDatabaseSnapshot = async (
  file: File,
  onStatusChange: (status: string) => void,
): Promise<{ importedItemCount: number }> => {
  onStatusChange('Reading selected file...');
  const jsonText = await decompressGzipToJsonText(file);

  onStatusChange('Parsing JSON...');
  const parsed = JSON.parse(jsonText);
  const importedTables = parseImportedTables(parsed);
  const importedItems = normalizeImportedItems(importedTables);
  const importedItemPhotos = normalizeImportedItemPhotos(importedTables);

  onStatusChange('Importing data into indexedDB...');
  await db.transaction('rw', db.tables, async () => {
    for (const table of db.tables) {
      const importedRows = importedTables[table.name];

      if (table.name === 'items') {
        await db.items.clear();
        await db.items.bulkPut(importedItems);
        continue;
      }

      if (table.name === 'itemPhotos') {
        await db.itemPhotos.clear();
        if (importedItemPhotos.length > 0) {
          await db.itemPhotos.bulkPut(importedItemPhotos);
        }
        continue;
      }

      await table.clear();
      if (Array.isArray(importedRows) && importedRows.length > 0) {
        await table.bulkPut(importedRows);
      }
    }
  });

  return { importedItemCount: importedItems.length };
};
