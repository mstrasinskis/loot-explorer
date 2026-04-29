import React from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { PauseCircleIcon, XMarkIcon } from '@heroicons/react/24/solid';
import { getAnnualUsageFrequencyLabel } from '../annualUsageFrequency';
import { calculateCostPerUse, calculateRealMonthlyCost } from '../utils/itemCostUtils';
import ColorSwatch from './ColorSwatch';
import { getItemSizeDisplayName } from '../itemSize';
import ItemTagChip from './ItemTagChip';
import BackLinkButton from './BackLinkButton';
import PresentBadge from './PresentBadge';
import ContainerBadge from './ContainerBadge';
import { deleteItemWithPhoto, getItemById, getItemPhoto, updateItemUsageHistory } from '../itemStore';
import { formatItemPurchasePrice } from '../itemPresent';
import { isItemOwnerMe } from '../itemOwner';
import { normalizeAnnualUpkeep } from '../utils/itemCostUtils';
import { appendUsageHistoryEntry, isUsagePaused, type UsageHistoryEventType } from '../usageHistory';
import { useAppDialog } from '../hooks/useAppDialog';

const ItemDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const item = useLiveQuery(async () => getItemById(id || ''), [id]);
  const itemPhoto = useLiveQuery(async () => (await getItemPhoto(id || ''))?.photo ?? null, [id]);
  const { dialogNode, showConfirm } = useAppDialog();
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false);

  React.useEffect(() => {
    if (!isPhotoModalOpen) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (
        event.key !== 'Escape' ||
        event.defaultPrevented ||
        event.repeat ||
        event.isComposing ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey ||
        event.shiftKey
      ) {
        return;
      }

      event.preventDefault();
      event.stopPropagation();
      setIsPhotoModalOpen(false);
    };

    window.addEventListener('keydown', handleKeyDown, true);

    return () => {
      window.removeEventListener('keydown', handleKeyDown, true);
    };
  }, [isPhotoModalOpen]);

  const handleDelete = async () => {
    const shouldDelete = await showConfirm({
      title: 'Delete item?',
      message: 'This removes the item and its photo from your collection.',
      variant: 'danger',
      confirmLabel: 'Delete',
    });

    if (!shouldDelete) {
      return;
    }

    await deleteItemWithPhoto(id || '');
    navigate('/');
  };

  const appendUsageEvent = async (eventType: UsageHistoryEventType) => {
    if (!item) return;

    await updateItemUsageHistory(item.id, appendUsageHistoryEntry(item.usageHistory, eventType));
  };

  if (item === undefined || itemPhoto === undefined) return <div className="theme-muted-text p-8 text-center font-bold animate-pulse">Loading...</div>;
  if (item === null) return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>;

  const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep);
  const isPaused = isUsagePaused(item.usageHistory);
  const realMonthlyCost = calculateRealMonthlyCost(item.purchasePrice || 0, item.purchaseDate, annualUpkeep);
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    annualUpkeep,
    item.annualUsageFrequency,
    undefined,
    item.usageHistory,
  );

  return (
    <div data-test-id="item-detail-page" className="max-w-4xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-center">
        <BackLinkButton to="/" testId="back-to-collection-link" />
        <div className="flex flex-wrap justify-end gap-3">
          <Link 
            to={`/edit/${item.id}`}
            data-test-id="edit-item-link"
            className="theme-button-secondary rounded-xl px-6 py-2 font-bold transition-all"
          >
            Edit
          </Link>
          {isPaused && (
            <button
              type="button"
              data-test-id="item-detail-just-used-button"
              onClick={() => {
                void appendUsageEvent('single-use')
              }}
              className="rounded-xl bg-emerald-50 px-6 py-2 font-bold text-emerald-700 transition-all hover:bg-emerald-100 dark:bg-emerald-950/50 dark:text-emerald-200 dark:hover:bg-emerald-900/60"
            >
              Just Used
            </button>
          )}
          <button
            type="button"
            data-test-id="item-detail-toggle-usage-button"
            onClick={() => {
              void appendUsageEvent(isPaused ? 'resume' : 'pause')
            }}
            className="rounded-xl bg-slate-100 px-6 py-2 font-bold text-slate-700 transition-all hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
          >
            {isPaused ? 'Resume Usage' : 'Pause Usage'}
          </button>
          <button 
            onClick={handleDelete}
            data-test-id="delete-item-button"
            className="bg-red-50 hover:bg-red-100 text-red-600 font-bold py-2 px-6 rounded-xl transition-all"
          >
            Delete
          </button>
        </div>
      </div>

      <div className="theme-surface relative overflow-hidden rounded-3xl shadow-xl">
        {item.isPresent && (
          <PresentBadge testId="item-detail-present-badge" className="left-4 top-4 md:left-6 md:top-6" />
        )}
        {item.isContainer && (
          <ContainerBadge
            testId="item-detail-container-badge"
            className={item.isPresent ? 'left-16 top-4 md:left-[4.75rem] md:top-6' : 'left-4 top-4 md:left-6 md:top-6'}
          />
        )}
        <div className="grid md:grid-cols-2 gap-0">
          {/* Photo */}
          <div className="flex items-center justify-center p-6 min-h-[300px]">
            <div className="relative w-full max-w-[520px] aspect-square rounded-full overflow-hidden shadow-2xl">
              {itemPhoto ? (
                <button
                  type="button"
                  data-test-id="item-detail-photo-button"
                  aria-label={`Open photo for ${item.name}`}
                  onClick={() => setIsPhotoModalOpen(true)}
                  className="group block h-full w-full cursor-zoom-in focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-400/70 focus-visible:ring-offset-4 focus-visible:ring-offset-white dark:focus-visible:ring-offset-slate-950"
                >
                  <img data-test-id="item-detail-photo" src={itemPhoto} alt={item.name} className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]" />
                  <span className="pointer-events-none absolute inset-x-0 bottom-0 flex items-center justify-center bg-gradient-to-t from-slate-950/70 via-slate-950/10 to-transparent px-6 py-5 text-[11px] font-black uppercase tracking-[0.24em] text-white opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-visible:opacity-100">
                    Tap to enlarge
                  </span>
                </button>
              ) : (
                <div className="flex h-full w-full items-center justify-center bg-slate-100 text-slate-300 dark:bg-slate-800 dark:text-slate-500">
                  <span className="text-7xl">📦</span>
                </div>
              )}
              {isPaused && (
                <div data-test-id="item-detail-paused-overlay" className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-full bg-slate-950/55 text-white">
                  <PauseCircleIcon className="h-28 w-28 drop-shadow-xl" aria-hidden="true" />
                </div>
              )}
            </div>
          </div>

          {/* Details */}
          <div className="p-8 flex h-full flex-col gap-6">
            <div>
              <div className="flex items-center gap-3">
                <ColorSwatch color={item.color} testId="item-detail-color" className="h-5 w-5 shrink-0" />
                <h1 data-test-id="item-detail-name" className="theme-heading min-w-0 text-3xl font-black leading-tight tracking-tight">
                  {item.name}
                </h1>
              </div>
              {item.description && (
                <p data-test-id="item-detail-description" className="mt-2 font-medium leading-relaxed text-slate-600 dark:text-slate-300">
                  {item.description}
                </p>
              )}
              <div data-test-id="item-detail-tags" className="flex flex-wrap gap-2 mt-3">
                {item.tags.map(tag => (
                  <ItemTagChip key={tag} tag={tag} />
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              <span
                data-test-id="item-detail-size"
                className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
              >
                {getItemSizeDisplayName(item.size)}
              </span>
              <span
                data-test-id="item-detail-material"
                className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
              >
                {item.material}
              </span>
              <span
                data-test-id="item-detail-weight"
                className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
              >
                {item.weight ? `${item.weight} kg` : 'N/A'}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-6 border-t border-slate-50 pt-4 dark:border-slate-800 sm:grid-cols-2">
              {!isItemOwnerMe(item.owner) && (
                <DetailField label="Owner" value={item.owner} testId="item-detail-owner" />
              )}
              <DetailField label="Estimated Price (USD)" value={formatItemPurchasePrice(item.purchasePrice || 0, item.isPresent === true)} testId="item-detail-price" />
              <DetailField label="Annual Upkeep" value={`$${annualUpkeep.toFixed(2)}/yr`} testId="item-detail-annual-upkeep" />
              <DetailField label="Usage Frequency" value={getAnnualUsageFrequencyLabel(item.annualUsageFrequency)} testId="item-detail-annual-usage-frequency" />
              <DetailField label="Purchase Date" value={new Date(item.purchaseDate).toLocaleDateString()} testId="item-detail-purchase-date" />
              <DetailField label="Cost Per Use" value={`$${costPerUse.toFixed(2)}/use`} testId="item-detail-cost-per-use" />
            </div>

            {(!item.isPresent || annualUpkeep > 0) && (
              <div className="mt-auto space-y-4 border-t border-slate-50 pt-6 dark:border-slate-800">
                <DetailField label="Real Monthly Cost" value={`$${realMonthlyCost.toFixed(2)}/mo`} testId="item-detail-monthly-cost" />
              </div>
            )}
          </div>
        </div>

        <div className="pointer-events-none absolute right-4 top-4 z-10 text-right text-[9px] font-black uppercase tracking-[0.18em] text-slate-300/80 dark:text-slate-600 md:bottom-4 md:left-4 md:right-auto md:top-auto md:text-left">
          <span className="block leading-none">Created</span>
          <span data-test-id="item-detail-created" className="block normal-case tracking-normal text-slate-400/80 dark:text-slate-500">
            {new Date(item.creationTime).toLocaleDateString()}
          </span>
        </div>
      </div>
      {isPhotoModalOpen && itemPhoto && (
        <div
          data-test-id="item-detail-photo-modal"
          className="fixed inset-0 z-[110] flex items-center justify-center bg-slate-950/85 p-4 backdrop-blur-md md:p-8"
          role="dialog"
          aria-modal="true"
          aria-label={`${item.name} photo`}
          onClick={() => setIsPhotoModalOpen(false)}
        >
          <div className="relative max-h-full w-full max-w-5xl" onClick={(event) => event.stopPropagation()}>
            <button
              type="button"
              data-test-id="item-detail-photo-modal-close"
              aria-label="Close photo modal"
              onClick={() => setIsPhotoModalOpen(false)}
              className="absolute right-3 top-3 z-10 flex h-11 w-11 items-center justify-center rounded-full bg-slate-950/70 text-white shadow-lg transition hover:bg-slate-950/85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/80"
            >
              <XMarkIcon className="h-6 w-6" aria-hidden="true" />
            </button>
            <img
              data-test-id="item-detail-photo-modal-image"
              src={itemPhoto}
              alt={item.name}
              className="max-h-[85vh] w-full rounded-3xl object-contain shadow-2xl"
            />
          </div>
        </div>
      )}
      {dialogNode}
    </div>
  );
};

const DetailField = ({ label, value, testId }: { label: string, value: string, testId: string }) => (
  <div className="space-y-1">
    <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">{label}</span>
    <p data-test-id={testId} className="theme-heading truncate font-bold capitalize">{value || 'N/A'}</p>
  </div>
);

export default ItemDetail;
