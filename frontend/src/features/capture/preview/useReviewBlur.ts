import React from 'react';
import { ApiRequestError, userMessage } from '../../../api/errors';
import { OUT_OF_MEMORY_MESSAGE } from '../../inventory/useItemPhotoBlur';
import { blurPhoto } from '../backgroundBlurApi';
import type { PendingItem } from './types';

export const NOTHING_FOUND_MESSAGE = "Couldn't find the item on the photo.";
const BLUR_FAILED_MESSAGE = "Couldn't blur the background.";

/** Whether a row's photo can be blurred: kept, with a photo, and not blurred yet. */
const canBlur = (item: PendingItem): boolean =>
  !item.ignored && item.croppedPhoto.trim() !== '' && item.photoBeforeBlur === null;

/**
 * The blur of the review's photos, one row at a time, which blocks nothing on the screen
 * (docs/adr/0044-background-blur-by-a-model-in-the-image.md): a row's own, from its badge or its
 * photo's editor, and every kept row's, from *Blur backgrounds*, which counts its rows and stops on
 * *Stop*. A row unkept while it waits is skipped. A photo of nothing that the model finds keeps
 * its row's message, until its photo changes, and *Blur backgrounds* leaves it out. Any other
 * failure stops the rest.
 */
export const useReviewBlur = (
  pendingItems: PendingItem[],
  setPendingItems: React.Dispatch<React.SetStateAction<PendingItem[]>>,
  // Marks the review as changed, by a blur or a restore.
  onEdited: () => void,
) => {
  // The rows that wait, in their order, the first one running
  const [queue, setQueue] = React.useState<string[]>([]);
  // The rows of *Blur backgrounds*, while it runs, which it counts
  const [runIds, setRunIds] = React.useState<string[] | null>(null);
  // The photo of each row on which the model found nothing, by the row's ID
  const [nothingFound, setNothingFound] = React.useState<Record<string, string>>({});
  const [failure, setFailure] = React.useState<string | null>(null);
  const itemsRef = React.useRef(pendingItems);

  React.useEffect(() => {
    itemsRef.current = pendingItems;
  }, [pendingItems]);
  React.useEffect(() => {
    if (queue.length === 0) setRunIds(null);
  }, [queue.length]);

  const current = queue[0];

  // biome-ignore lint/correctness/useExhaustiveDependencies: one run per row at the head of the queue; the setters are stable, and onEdited only marks the review as changed
  React.useEffect(() => {
    if (current === undefined) return;
    const done = () => setQueue((ids) => ids.filter((id) => id !== current));
    const item = itemsRef.current.find(({ id }) => id === current);
    if (!item || !canBlur(item)) {
      done();
      return;
    }

    const controller = new AbortController();
    const photo = item.croppedPhoto;
    blurPhoto(photo, item.photoBox, controller.signal)
      .then((blurred) => {
        if (controller.signal.aborted) return;
        // A photo replaced meanwhile stays as it is.
        setPendingItems((items) =>
          items.map((row) =>
            row.id === current && row.croppedPhoto === photo
              ? { ...row, croppedPhoto: blurred, photoBeforeBlur: photo }
              : row,
          ),
        );
        onEdited();
      })
      .catch((error: unknown) => {
        // A stop, a new photo or the review's end has let go of the run.
        if (controller.signal.aborted) return;
        console.error('Background blur error:', error);
        if (error instanceof ApiRequestError && error.code === 'nothing_found') {
          setNothingFound((found) => ({ ...found, [current]: photo }));
        } else {
          setFailure(
            userMessage(error, BLUR_FAILED_MESSAGE, { out_of_memory: OUT_OF_MEMORY_MESSAGE }),
          );
          setQueue([]);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) done();
      });
    return () => controller.abort();
  }, [current]);

  const isNothingFound = (item: PendingItem): boolean =>
    nothingFound[item.id] === item.croppedPhoto;
  const isQueued = (id: string): boolean => queue.includes(id);
  const waitingRows = pendingItems.filter(
    (item) => canBlur(item) && !isNothingFound(item) && !isQueued(item.id),
  );

  const blurRow = (id: string) => {
    setFailure(null);
    if (isQueued(id)) return;
    setQueue((ids) => [...ids, id]);
    setRunIds((ids) => ids && [...ids, id]);
  };

  const blurAll = () => {
    setFailure(null);
    const ids = [...queue, ...waitingRows.map(({ id }) => id)];
    setQueue(ids);
    setRunIds(ids);
  };

  /** Put a row's photo back as it was before its blur, which the review still holds. */
  const restoreRow = (id: string) => {
    setPendingItems((items) =>
      items.map((row) =>
        row.id === id && row.photoBeforeBlur !== null
          ? { ...row, croppedPhoto: row.photoBeforeBlur, photoBeforeBlur: null }
          : row,
      ),
    );
    onEdited();
  };

  const stop = () => setQueue([]);

  return {
    isRunning: queue.length > 0,
    /** *Blur backgrounds*' count, while it runs: the row it is on, from 1, of its rows. */
    progress:
      runIds !== null && queue.length > 0
        ? {
            current: Math.min(runIds.length, runIds.filter((id) => !queue.includes(id)).length + 1),
            total: runIds.length,
          }
        : null,
    /** Whether *Blur backgrounds* has a kept row to blur. */
    canBlurAll: waitingRows.length > 0,
    failure,
    isQueued,
    isNothingFound,
    blurRow,
    blurAll,
    restoreRow,
    stop,
  };
};
