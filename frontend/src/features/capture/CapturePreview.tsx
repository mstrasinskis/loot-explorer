import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import type { Item } from '../../item/itemTypes';
import { useAllItems, useDuplicateCheck, useSaveItemWithPhoto } from '../../item/itemQueries';
import { userMessage } from '../../api/errors';
import { analyzeImage } from './recognitionApi';
import { capturePhoto, PHOTO_CAPTURE_FAILED_ALERT } from '../../utils/capturePhoto';
import { fileToDataUrl, resizeImage } from '../../utils/imageUtils';
import { isAboutPhoto } from '../../utils/photoPrivacy';
import AppHeader from '../../components/app/AppHeader';
import PendingItemRow from './preview/PendingItemRow';
import CapturePhotoOverlay from './preview/CapturePhotoOverlay';
import CaptureFootBar from './preview/CaptureFootBar';
import NeedsALookPanel, { type FlaggedItem } from './preview/NeedsALookPanel';
import { useAppDialog } from '../../hooks/useAppDialog';
import { buildPendingItems, toUnsavedItem } from './preview/capturePreviewUtils';
import type { CaptureLocationState, PendingItem, SimilarExistingItem } from './preview/types';
import { Button } from '../../components/ui/button';
import { homeLocationState, routes } from '../../routes';
import { useUserStore } from '../../store';
import { things } from '../../utils/formatUtils';

const DUPLICATE_CHECK_FAILED_MESSAGE =
  "Couldn't check whether you already have these items. You can still add them.";

const scrollBehavior = (): ScrollBehavior =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';

/**
 * The review of a photo: the photo with a marker on each recognized item, the items that the
 * catalog may hold already, a row per item with its keep switch, and the action that saves the
 * kept ones. On the desktop the photo and the rows stand side by side.
 */
const CapturePreview: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const locationState = (location.state as CaptureLocationState | null) || null;
  const { data: existingItems } = useAllItems();
  // The analysis reads the items when its request returns, and this render's list may be stale by
  // then.
  const existingItemsRef = useRef<Item[]>([]);
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();
  const { dialogNode, showAlert } = useAppDialog();
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [photoPreview, setPhotoPreview] = useState<string | null>(
    locationState?.photoPreview || null,
  );
  const [sourcePhoto, setSourcePhoto] = useState<string | null>(
    locationState?.sourcePhoto || locationState?.photoPreview || null,
  );
  const [pendingItems, setPendingItems] = useState<PendingItem[]>([]);
  const [totalCostCents, setTotalCostCents] = useState<number | null>(null);
  const [privacyCostCents, setPrivacyCostCents] = useState<number | null>(null);
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  // False after an answer about the photo itself, such as personal data on it
  const [canRetryAnalysis, setCanRetryAnalysis] = useState(true);
  const [isScrollTopVisible, setIsScrollTopVisible] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const hasStartedAnalysis = React.useRef(false);

  useEffect(() => {
    const handleScroll = () => setIsScrollTopVisible(window.scrollY > 320);
    handleScroll();
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);
  useEffect(() => {
    existingItemsRef.current = existingItems ?? [];
  }, [existingItems]);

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
  const flaggedItems: FlaggedItem[] = pendingItems.flatMap((item, index) => {
    const similarItems = similarItemsByPendingId.get(item.id) ?? [];
    return similarItems.length > 0 ? [{ item, index, similarItems }] : [];
  });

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
      void showAlert(PHOTO_CAPTURE_FAILED_ALERT);
    }
  };

  const performAnalysis = async (analysisPhoto: string, originalPhoto: string) => {
    try {
      setIsAnalyzing(true);
      setAnalysisError(null);
      setTotalCostCents(null);
      setPrivacyCostCents(null);

      const result = await analyzeImage(analysisPhoto);
      setTotalCostCents(result.totalCents);
      setPrivacyCostCents(result.privacyCents);
      setPendingItems(
        await buildPendingItems(result.items, originalPhoto, existingItemsRef.current),
      );
    } catch (error) {
      console.error('Analysis error:', error);
      setPendingItems([]);
      setTotalCostCents(null);
      setPrivacyCostCents(null);
      setAnalysisError(error instanceof Error ? error.message : 'Failed to analyze photo.');
      setCanRetryAnalysis(!(error instanceof Error && isAboutPhoto(error.cause)));
    } finally {
      setIsAnalyzing(false);
    }
  };

  const updatePendingItem = (id: string, updates: Partial<PendingItem>) => {
    setPendingItems((previousItems) =>
      previousItems.map((item) => (item.id === id ? { ...item, ...updates } : item)),
    );
  };

  const toggleIgnore = (id: string) => {
    setPendingItems((previousItems) =>
      previousItems.map((item) => (item.id === id ? { ...item, ignored: !item.ignored } : item)),
    );
  };

  const setKept = (id: string, kept: boolean) => updatePendingItem(id, { ignored: !kept });

  const saveAll = async () => {
    setIsSaving(true);
    try {
      const itemsToSave = pendingItems.filter((item) => !item.ignored);
      for (const item of itemsToSave) {
        await saveItem({ item, photo: item.croppedPhoto });
      }
      // The chat shows the saved items when it opens.
      navigate(routes.home, {
        state: homeLocationState(itemsToSave.map(({ id, name }) => ({ id, name }))),
      });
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

  const cancel = () => navigate(routes.home);

  if (!photoPreview) {
    return (
      <div className="flex min-h-dvh flex-col">
        <AppHeader title="Adding from a photo" />
        <main className="flex flex-1 flex-col">
          <p className="max-w-prose flex-1 px-6 lg:flex-none lg:px-8">
            Take a photo of your things, and I'll find each of them on it.
          </p>
          <CaptureFootBar
            onCancel={cancel}
            action={{ label: 'Open camera', onClick: () => void handleManualCapture() }}
          />
        </main>
        {dialogNode}
      </div>
    );
  }

  const activeItemsCount = pendingItems.filter((item) => !item.ignored).length;
  const flaggedCount = flaggedItems.length;

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader title="Reviewing a photo" />
      <main className="flex flex-1 flex-col lg:grid lg:grid-cols-2">
        <div className="flex flex-col gap-6 px-6 pb-6 lg:px-8 lg:pb-8">
          {isAnalyzing ? (
            <p
              role="status"
              data-test-id="capture-progress"
              className="animate-pulse text-muted-foreground"
            >
              Looking for the things on your photo…
            </p>
          ) : analysisError !== null ? (
            <div
              role="alert"
              data-test-id="capture-analysis-error"
              className="flex flex-col items-start gap-3"
            >
              <p className="text-destructive">{analysisError}</p>
              <div className="flex flex-wrap gap-2">
                {canRetryAnalysis && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    data-test-id="capture-retry-analysis-button"
                    onClick={() => {
                      if (!sourcePhoto) return;
                      void performAnalysis(photoPreview, sourcePhoto);
                    }}
                  >
                    Try again
                  </Button>
                )}
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void handleManualCapture()}
                >
                  Use another photo
                </Button>
              </div>
            </div>
          ) : pendingItems.length === 0 ? (
            <div className="flex flex-col items-start gap-3">
              <h1 className="font-heading text-xl font-medium">I found nothing on this photo.</h1>
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-test-id="capture-take-another-photo"
                onClick={() => void handleManualCapture()}
              >
                Take another photo
              </Button>
            </div>
          ) : (
            <h1 className="font-heading text-xl font-medium">
              I found {things(pendingItems.length)}.{' '}
              {flaggedCount === 0
                ? 'Keep only what you use.'
                : `${flaggedCount === 1 ? 'One' : flaggedCount} may already be yours.`}
            </h1>
          )}

          <CapturePhotoOverlay
            photoPreview={photoPreview}
            pendingItems={pendingItems}
            similarItemIds={new Set(flaggedItems.map(({ item }) => item.id))}
            totalCostCents={showAiCosts ? totalCostCents : null}
            privacyCostCents={showAiCosts ? privacyCostCents : null}
            onScrollToItem={(id) => {
              document
                .getElementById(`capture-card-${id}`)
                ?.scrollIntoView({ behavior: scrollBehavior(), block: 'center' });
            }}
          />

          {duplicateCheck.isError && !duplicateCheck.isFetching && (
            <div
              role="alert"
              data-test-id="capture-similar-check-error"
              className="flex flex-wrap items-center gap-x-4 gap-y-2"
            >
              <p className="text-destructive">
                {userMessage(duplicateCheck.error, DUPLICATE_CHECK_FAILED_MESSAGE)}
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-test-id="capture-similar-check-retry"
                onClick={() => void duplicateCheck.refetch()}
              >
                Try again
              </Button>
            </div>
          )}

          {flaggedCount > 0 && <NeedsALookPanel items={flaggedItems} onSetKept={setKept} />}
        </div>

        {/* On the desktop, the column of the rows, whose foot bar sticks to the foot of the screen
            while the column goes on below it. On the phone, the bar sticks under the whole page. */}
        <div className="contents lg:flex lg:flex-col lg:border-l lg:border-border">
          <div className="flex-1 px-6 pb-4 lg:px-8">
            {isAnalyzing ? (
              <ul
                aria-hidden="true"
                className="divide-y divide-border border-t border-border lg:border-t-0"
              >
                {[1, 2, 3].map((row) => (
                  <li key={row} className="flex items-center gap-3 py-4">
                    <span className="size-16 shrink-0 animate-pulse rounded-2xl bg-muted" />
                    <span className="h-4 w-1/2 animate-pulse rounded-full bg-muted" />
                  </li>
                ))}
              </ul>
            ) : (
              pendingItems.length > 0 && (
                <section aria-labelledby="capture-rows-heading">
                  <h2 id="capture-rows-heading" className="sr-only">
                    Things on the photo
                  </h2>
                  {/* The table's header, from `xl`, with the widths of the rows' cells. */}
                  <div
                    aria-hidden="true"
                    className="hidden gap-3 pb-2 text-sm text-muted-foreground xl:flex"
                  >
                    <span className="flex-1 pl-15">Item</span>
                    <span className="w-24">Price</span>
                    <span className="w-32">Use</span>
                    <span className="w-22 text-right">Keep</span>
                  </div>
                  <ul className="divide-y divide-border border-t border-border lg:border-t-0 xl:border-t">
                    {pendingItems.map((item, index) => (
                      <PendingItemRow
                        key={item.id}
                        item={item}
                        index={index}
                        onToggleIgnore={toggleIgnore}
                        onUpdateItem={updatePendingItem}
                      />
                    ))}
                  </ul>
                </section>
              )
            )}
          </div>

          <CaptureFootBar
            onCancel={cancel}
            action={{
              label: isSaving ? 'Saving…' : `Keep ${things(activeItemsCount)}`,
              onClick: () => void saveAll(),
              disabled: activeItemsCount === 0 || isSaving,
            }}
            showScrollTop={isScrollTopVisible}
            onScrollTop={() => window.scrollTo({ top: 0, behavior: scrollBehavior() })}
            stickyOnDesktop
            className="lg:justify-end"
          />
        </div>
      </main>
      {dialogNode}
    </div>
  );
};

export default CapturePreview;
