import React, { useEffect, useRef, useState } from 'react';
import { Focus } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import type { Item } from '../../item/itemTypes';
import { useAllItems, useDuplicateCheck, useSaveItemWithPhoto } from '../../item/itemQueries';
import { userMessage } from '../../api/errors';
import { analyzeImage } from './recognitionApi';
import {
  capturePhoto,
  keepTakenPhoto,
  photoAsTaken,
  photoFailureAlert,
  readTakenPhoto,
  resizeTakenPhoto,
} from '../../utils/capturePhoto';
import { isAboutPhoto } from '../../utils/photoErrors';
import AppHeader from '../../components/app/AppHeader';
import PendingItemRow from './preview/PendingItemRow';
import CapturePhotoOverlay from './preview/CapturePhotoOverlay';
import CaptureFootBar from './preview/CaptureFootBar';
import NeedsALookPanel, { type FlaggedItem } from './preview/NeedsALookPanel';
import { useAppDialog } from '../../hooks/useAppDialog';
import { buildPendingItems, toUnsavedItem } from './preview/capturePreviewUtils';
import type { CaptureLocationState, CaptureRecognition, PendingItem } from './preview/types';
import { useReviewBlur } from './preview/useReviewBlur';
import { useBackgroundBlurOffered } from '../settings/versionApi';
import { Button } from '../../components/ui/button';
import { type AddedItem, homeLocationState, routes } from '../../routes';
import { useUserStore } from '../../store';
import { things } from '../../utils/formatUtils';
import { findPhotoBatch, MAX_PHOTOS } from './photoBatch';
import { useCaptureCamera } from './useCaptureCamera';

const DUPLICATE_CHECK_FAILED_MESSAGE =
  "Couldn't check whether you already have these items. You can still add them.";

const scrollBehavior = (): ScrollBehavior =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';

/**
 * The review of a photo: the photo with a marker on each recognized item, the items that the
 * catalog may hold already, a row per item with its keep switch, and the action that saves the
 * kept ones. On the desktop the photo and the rows stand side by side. A capture of several photos
 * reviews them in turn: the save of one opens the next, which was read and recognized meanwhile.
 */
const CapturePreview: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const locationState = (location.state as CaptureLocationState | null) || null;
  const { data: existingItems, isPending: isCatalogPending } = useAllItems();
  // The analysis reads the items when its request returns, and this render's list may be stale by
  // then.
  const existingItemsRef = useRef<Item[]>([]);
  const { mutateAsync: saveItem } = useSaveItemWithPhoto();
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  // The photo is the history entry's, and a new photo takes the entry. The items are cut from the
  // photo as taken, while the page holds it.
  const photoPreview = locationState?.photoPreview || null;
  const sourcePhoto = React.useMemo(
    () => (photoPreview === null ? null : photoAsTaken(photoPreview)),
    [photoPreview],
  );
  const [isAnalyzing, setIsAnalyzing] = useState(photoPreview !== null);
  const [pendingItems, setPendingItems] = useState<PendingItem[]>([]);
  // Whether the person changed a row since the photo's answer
  const [isEdited, setIsEdited] = useState(false);
  const [totalCostCents, setTotalCostCents] = useState<number | null>(null);
  // What the review's billed requests cost, which the chat shows with the saved items: each photo's
  // recognition and each duplicate check. The saved items' embeddings come after the save's answer,
  // so Settings counts them and this sum does not.
  const [spentCents, setSpentCents] = useState(0);
  // The sum as it is when a save ends, which the render that started the save cannot know
  const spentRef = useRef(0);
  useEffect(() => {
    spentRef.current = spentCents;
  });
  // The capture's photos, while the page holds them: a reload keeps the photo under review alone.
  const batch = findPhotoBatch(locationState?.batchId);
  const batchId = batch?.id;
  const [photoIndex, setPhotoIndex] = useState(0);
  const photoCount = batch?.files.length ?? 1;
  const photosLeft = photoCount - photoIndex - 1;
  // The things that the capture's earlier photos saved, which the chat shows with the last one's
  const [savedBefore, setSavedBefore] = useState<AddedItem[]>([]);
  // The photos read ahead, by their place in the capture, and each photo's recognition, once
  const photosAhead = useRef(new Map<number, Promise<string>>());
  const recognitions = useRef(new Map<string, Promise<CaptureRecognition>>());
  // The photo under review, which an answer that arrives late must still be about
  const currentPhoto = useRef(photoPreview);
  useEffect(() => {
    currentPhoto.current = photoPreview;
  }, [photoPreview]);
  const camera = useCaptureCamera();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  // False after an answer about the photo itself, such as personal data on it
  const [canRetryAnalysis, setCanRetryAnalysis] = useState(true);
  const [isScrollTopVisible, setIsScrollTopVisible] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const isBlurOffered = useBackgroundBlurOffered();
  const blur = useReviewBlur(pendingItems, setPendingItems, () => setIsEdited(true));
  const hasStartedAnalysis = React.useRef(false);
  const isOpen = useRef(true);

  useEffect(() => {
    isOpen.current = true;
    return () => {
      isOpen.current = false;
    };
  }, []);
  // A reload of the page lets go of the capture's other photos, which only the page held, while
  // the entry still names the capture: the person is told.
  // biome-ignore lint/correctness/useExhaustiveDependencies: said once, on the page's first render
  useEffect(() => {
    if (locationState?.batchId !== undefined && batch === null) {
      void showAlert({
        title: 'Only this photo is left',
        message:
          'The page reloaded, and that let go of the other photos you chose. Add them again once this one is done.',
      });
    }
  }, []);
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
  const duplicateCheck = useDuplicateCheck(unsavedItems, !isSaving, (costCents) =>
    setSpentCents((spent) => spent + costCents),
  );
  const similarItemsByPendingId = React.useMemo(() => {
    const candidatesByKey = duplicateCheck.data;
    if (!candidatesByKey || !existingItems) {
      return new Map<string, Item[]>();
    }

    const existingItemsById = new Map(existingItems.map((item) => [item.id, item]));
    // A save that failed partway leaves some pending items stored, and they are no duplicates.
    const pendingItemIds = new Set(pendingItems.map((item) => item.id));
    return new Map(
      pendingItems.map((pendingItem) => [
        pendingItem.id,
        (candidatesByKey.get(pendingItem.id) ?? []).flatMap((itemId) => {
          const item = existingItemsById.get(itemId);
          return item && !pendingItemIds.has(itemId) ? [item] : [];
        }),
      ]),
    );
  }, [duplicateCheck.data, existingItems, pendingItems]);
  const flaggedItems: FlaggedItem[] = pendingItems.flatMap((item, index) => {
    const similarItems = similarItemsByPendingId.get(item.id) ?? [];
    return similarItems.length > 0 ? [{ item, index, similarItems }] : [];
  });

  // A photo is recognized once, a billed call: its answer stays in the history entry, and an
  // entry opened again, by going back to it or by loading the page, shows that answer.
  // biome-ignore lint/correctness/useExhaustiveDependencies: the functions are inline, and hasStartedAnalysis lets a photo start once
  useEffect(() => {
    if (!photoPreview || !sourcePhoto || hasStartedAnalysis.current) return;
    if (locationState?.refusal !== undefined) {
      hasStartedAnalysis.current = true;
      setAnalysisError(locationState.refusal);
      setCanRetryAnalysis(false);
      setIsAnalyzing(false);
    } else if (locationState?.recognition !== undefined) {
      // The names of the found things need the catalog's, so the rows wait for it, or its failure.
      if (isCatalogPending) return;
      hasStartedAnalysis.current = true;
      void showKeptRecognition(locationState.recognition, sourcePhoto);
    } else {
      hasStartedAnalysis.current = true;
      void performAnalysis(photoPreview, sourcePhoto);
    }
    // The photo's place too: two files of one capture may be the same photo.
  }, [photoPreview, sourcePhoto, isCatalogPending, photoIndex]);

  const handleManualCapture = async () => {
    try {
      const file = await capturePhoto();
      if (file) {
        const newPhotoPreview = await readTakenPhoto(file);
        blur.stop();
        hasStartedAnalysis.current = false;
        setIsAnalyzing(true);
        setAnalysisError(null);
        setPendingItems([]);
        setIsEdited(false);
        currentPhoto.current = newPhotoPreview;
        const state: CaptureLocationState = { photoPreview: newPhotoPreview, batchId };
        navigate(routes.capture, { replace: true, state });
      }
    } catch (error) {
      console.error('Manual capture error:', error);
      void showAlert(photoFailureAlert(error));
    }
  };

  const showRecognition = async (recognition: CaptureRecognition, originalPhoto: string) => {
    setTotalCostCents(recognition.totalCents);
    // The things that the capture's earlier photos saved count too, before the catalog's list,
    // which their saves refresh, has them.
    setPendingItems(
      await buildPendingItems(recognition.items, originalPhoto, [
        ...existingItemsRef.current,
        ...savedBefore,
      ]),
    );
  };

  const showKeptRecognition = async (recognition: CaptureRecognition, originalPhoto: string) => {
    // The photo's recognition, billed when the entry was made, is part of what the capture cost.
    setSpentCents((spent) => spent + recognition.totalCents);
    try {
      await showRecognition(recognition, originalPhoto);
    } catch (error) {
      console.error('Kept recognition error:', error);
      setAnalysisError('Failed to analyze photo.');
    } finally {
      setIsAnalyzing(false);
    }
  };

  /** Put the photo's answer in its history entry, unless the person has left the review. */
  const keepAnswer = (
    analysisPhoto: string,
    answer: Pick<CaptureLocationState, 'recognition' | 'refusal'>,
  ) => {
    if (!isOpen.current) return;
    const state: CaptureLocationState = { photoPreview: analysisPhoto, batchId, ...answer };
    try {
      navigate(routes.capture, { replace: true, state });
    } catch (error) {
      // A browser may refuse a state this large. The entry then keeps its photo alone.
      console.error('The review could not keep the answer in the history:', error);
    }
  };

  /**
   * A photo's recognition, a billed call, sent once: a photo read ahead has it on its way already.
   * Its cost counts once billed, whether or not its photo comes up. A failure is sent again when
   * asked, but an answer about the photo itself stands.
   */
  const recognize = (photo: string): Promise<CaptureRecognition> => {
    const known = recognitions.current.get(photo);
    if (known) return known;
    const recognition = analyzeImage(photo).then(({ items, totalCents }) => {
      setSpentCents((spent) => spent + totalCents);
      return { items, totalCents };
    });
    recognitions.current.set(photo, recognition);
    recognition.catch((error: unknown) => {
      if (!(error instanceof Error && isAboutPhoto(error.cause))) {
        recognitions.current.delete(photo);
      }
    });
    return recognition;
  };

  /**
   * The capture's photo at `index`, resized, read once, and its recognition sent as soon as it is
   * read, unless the person has left the review. Null past the last photo.
   */
  const readAhead = (index: number): Promise<string> | null => {
    if (!batch || index >= batch.files.length) return null;
    const known = photosAhead.current.get(index);
    if (known) return known;
    const photo = resizeTakenPhoto(batch.files[index]);
    photosAhead.current.set(index, photo);
    photo.then(
      (preview) => {
        if (isOpen.current) recognize(preview).catch(() => {});
      },
      () => {},
    );
    return photo;
  };

  // The next photo is read and recognized while this one is reviewed, one photo at a time, so that
  // it is ready when its turn comes and the requests keep within the minute's limit.
  // biome-ignore lint/correctness/useExhaustiveDependencies: readAhead is inline, and reads each photo once
  useEffect(() => {
    if (!isAnalyzing) readAhead(photoIndex + 1);
  }, [isAnalyzing, photoIndex, batchId]);

  const performAnalysis = async (analysisPhoto: string, originalPhoto: string) => {
    try {
      setIsAnalyzing(true);
      setAnalysisError(null);
      setTotalCostCents(null);

      const recognition = await recognize(analysisPhoto);
      // The person went on to another photo meanwhile.
      if (currentPhoto.current !== analysisPhoto) return;
      await showRecognition(recognition, originalPhoto);
      keepAnswer(analysisPhoto, { recognition });
    } catch (error) {
      if (currentPhoto.current !== analysisPhoto) return;
      console.error('Analysis error:', error);
      const message = error instanceof Error ? error.message : 'Failed to analyze photo.';
      const isRefusal = error instanceof Error && isAboutPhoto(error.cause);
      setPendingItems([]);
      setTotalCostCents(null);
      setAnalysisError(message);
      setCanRetryAnalysis(!isRefusal);
      // A photo turned away is not sent again, on a load of the page either.
      if (isRefusal) keepAnswer(analysisPhoto, { refusal: message });
    } finally {
      if (currentPhoto.current === analysisPhoto) setIsAnalyzing(false);
    }
  };

  const updatePendingItem = (id: string, updates: Partial<PendingItem>) => {
    setIsEdited(true);
    setPendingItems((previousItems) =>
      previousItems.map((item) => (item.id === id ? { ...item, ...updates } : item)),
    );
  };

  const toggleIgnore = (id: string) => {
    setIsEdited(true);
    setPendingItems((previousItems) =>
      previousItems.map((item) => (item.id === id ? { ...item, ignored: !item.ignored } : item)),
    );
  };

  const setKept = (id: string, kept: boolean) => updatePendingItem(id, { ignored: !kept });

  /**
   * The chat, with the things that the capture saved and what it cost. It takes the review's
   * history entry, so that going back never shows the saved things as found ones again.
   */
  const finish = (saved: AddedItem[]) => {
    navigate(routes.home, {
      replace: true,
      state: saved.length > 0 ? homeLocationState(saved, spentRef.current) : null,
    });
  };

  /**
   * The capture's next photo, in this one's place, with the things saved so far. A photo that
   * cannot be opened is passed over with a word, and past the last the capture ends.
   */
  const showNextPhoto = async (saved: AddedItem[]) => {
    setSavedBefore(saved);
    for (let index = photoIndex + 1; batch && index < batch.files.length; index++) {
      try {
        const nextPhoto = await (readAhead(index) ?? Promise.reject(new Error('No such photo.')));
        await keepTakenPhoto(batch.files[index], nextPhoto);
        blur.stop();
        hasStartedAnalysis.current = false;
        currentPhoto.current = nextPhoto;
        setIsAnalyzing(true);
        setAnalysisError(null);
        setCanRetryAnalysis(true);
        setPendingItems([]);
        setTotalCostCents(null);
        setIsEdited(false);
        setIsSaving(false);
        setPhotoIndex(index);
        window.scrollTo({ top: 0 });
        const state: CaptureLocationState = { photoPreview: nextPhoto, batchId };
        navigate(routes.capture, { replace: true, state });
        return;
      } catch (error) {
        console.error('A photo of the capture could not be read:', error);
        await showAlert({
          title: `Photo ${index + 1} of ${photoCount} skipped`,
          message: 'It could not be opened as an image.',
          variant: 'danger',
        });
      }
    }
    finish(saved);
  };

  const saveAll = async () => {
    setIsSaving(true);
    let saved: AddedItem[];
    try {
      const itemsToSave = pendingItems.filter((item) => !item.ignored);
      for (const item of itemsToSave) {
        await saveItem({ item, photo: item.croppedPhoto, originalPhoto: item.photoBeforeBlur });
      }
      saved = [...savedBefore, ...itemsToSave.map(({ id, name }) => ({ id, name }))];
    } catch (error) {
      setIsSaving(false);
      console.error('Save error:', error);
      void showAlert({
        title: 'Save failed',
        message: 'The reviewed items could not be saved. Please try again.',
        variant: 'danger',
      });
      return;
    }
    if (photosLeft > 0) {
      await showNextPhoto(saved);
    } else {
      finish(saved);
    }
  };

  const cancel = async () => {
    if (photosLeft > 0 || (batch && isEdited)) {
      const kept =
        savedBefore.length > 0
          ? `The ${things(savedBefore.length)} you kept stay in your catalog. `
          : '';
      const dropped =
        photosLeft > 0
          ? `Nothing from this photo or the ${photosLeft === 1 ? 'next one' : `next ${photosLeft}`} will be saved.`
          : 'Nothing from this photo will be saved.';
      const shouldStop = await showConfirm({
        title: 'Stop adding from these photos?',
        message: kept + dropped,
        confirmLabel: 'Stop',
        cancelLabel: 'Keep reviewing',
      });
      if (!shouldStop) return;
    } else if (isEdited) {
      const shouldDiscard = await showConfirm({
        title: 'Discard this review?',
        message: 'None of these things will be saved, and your changes to them will be lost.',
        confirmLabel: 'Discard',
        cancelLabel: 'Keep reviewing',
      });
      if (!shouldDiscard) return;
    }
    // The capture's earlier photos saved what the chat then shows.
    finish(savedBefore);
  };

  if (!photoPreview) {
    return (
      <div className="flex min-h-dvh flex-col">
        <AppHeader title="Adding from a photo" />
        <main className="flex flex-1 flex-col">
          <p className="max-w-prose flex-1 px-6 lg:flex-none lg:px-8">
            Take a photo of your things or choose up to {MAX_PHOTOS}, and I'll find each thing on
            them.
          </p>
          <CaptureFootBar
            onCancel={() => void cancel()}
            action={{ label: 'Add photos', onClick: () => void camera.takePhotos() }}
          />
        </main>
        {dialogNode}
        {camera.dialogNode}
      </div>
    );
  }

  const activeItemsCount = pendingItems.filter((item) => !item.ignored).length;
  const flaggedCount = flaggedItems.length;

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader
        title={
          photoCount > 1
            ? `Reviewing photo ${photoIndex + 1} of ${photoCount}`
            : 'Reviewing a photo'
        }
      />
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
                  {/* The blur of every kept row's photo, which blocks nothing: the rows stay at
                      hand, and the save waits for it. */}
                  {isBlurOffered && (blur.progress || blur.canBlurAll || blur.failure) && (
                    <div
                      data-test-id="capture-blur-bar"
                      className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2 pb-3"
                    >
                      {blur.failure && (
                        <p
                          role="alert"
                          data-test-id="capture-blur-error"
                          className="mr-auto text-sm text-destructive"
                        >
                          {blur.failure}
                        </p>
                      )}
                      {blur.progress ? (
                        <>
                          <p
                            role="status"
                            data-test-id="capture-blur-progress"
                            className="text-sm text-muted-foreground tabular-nums"
                          >
                            Blurring {blur.progress.current} of {blur.progress.total}…
                          </p>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            data-test-id="capture-blur-stop-button"
                            onClick={blur.stop}
                          >
                            Stop
                          </Button>
                        </>
                      ) : (
                        blur.canBlurAll && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            data-test-id="capture-blur-all-button"
                            onClick={blur.blurAll}
                          >
                            <Focus aria-hidden="true" />
                            Blur backgrounds
                          </Button>
                        )
                      )}
                    </div>
                  )}
                  {/* The table's header, from `2xl`, with the widths of the rows' cells. */}
                  <div
                    aria-hidden="true"
                    className="hidden gap-3 pb-2 text-sm text-muted-foreground 2xl:flex"
                  >
                    <span className="flex-1 pl-15">Item</span>
                    <span className="w-24">Price</span>
                    <span className="w-32">Use</span>
                    <span className="w-36">Owned</span>
                    <span className="w-22 text-right">Keep</span>
                  </div>
                  <ul className="divide-y divide-border border-t border-border lg:border-t-0 2xl:border-t">
                    {pendingItems.map((item, index) => (
                      <PendingItemRow
                        key={item.id}
                        item={item}
                        index={index}
                        onToggleIgnore={toggleIgnore}
                        onUpdateItem={updatePendingItem}
                        blur={
                          isBlurOffered
                            ? {
                                isQueued: blur.isQueued(item.id),
                                isNothingFound: blur.isNothingFound(item),
                                onBlur: () => blur.blurRow(item.id),
                                onRestore: () => blur.restoreRow(item.id),
                              }
                            : undefined
                        }
                      />
                    ))}
                  </ul>
                </section>
              )
            )}
          </div>

          <CaptureFootBar
            onCancel={() => void cancel()}
            action={
              // A photo of several with nothing to keep goes on to the next, or ends the capture,
              // once its answer is in.
              batch && activeItemsCount === 0 && !isSaving && !isAnalyzing
                ? {
                    label: photosLeft > 0 ? 'Next photo' : 'Done',
                    onClick: () =>
                      photosLeft > 0 ? void showNextPhoto(savedBefore) : finish(savedBefore),
                    testId: 'capture-next-photo-button',
                  }
                : {
                    label: isSaving ? 'Saving…' : `Keep ${things(activeItemsCount)}`,
                    onClick: () => void saveAll(),
                    // It waits for the blur of the photos, until the last is done or it is stopped.
                    disabled: activeItemsCount === 0 || isSaving || blur.isRunning,
                  }
            }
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
