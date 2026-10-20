import { skipToken, useQuery } from '@tanstack/react-query';
import type React from 'react';
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import AppHeader from '../../components/app/AppHeader';
import { MoneyAmount } from '../../components/MoneyAmount';
import { Button } from '../../components/ui/button';
import { cn } from '../../lib/utils';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { things as countThings } from '../../utils/formatUtils';
import { cropImage, resizeImage } from '../../utils/imageUtils';
import { isAboutPhoto } from '../../utils/photoPrivacy';
import CaptureFootBar from '../capture/preview/CaptureFootBar';
import { getDetectionCenterStyle } from '../capture/preview/capturePreviewUtils';
import { type DetectedThing, recognizeThings, useStartSession } from './beforeYouBuyApi';
import { readBeforeYouBuyPhoto, useBeforeYouBuyCamera } from './useBeforeYouBuyCamera';

/** A thing on the photo, with its crop of the photo. */
type Thing = DetectedThing & { photo: string };

/**
 * The things on the photo, what their recognition cost and what the privacy check of the photo
 * cost, as the capture's review counts them.
 */
type Found = { things: Thing[]; costCents: number; privacyCents: number };

// The crops come from the photo that the privacy check saw, never at a finer scale.
const findThings = async (photoPreview: string): Promise<Found> => {
  const { things, usage, privacyUsage } = await recognizeThings(photoPreview);
  return {
    things: await Promise.all(
      things.map(async (thing) => ({
        ...thing,
        photo: await resizeImage(await cropImage(photoPreview, thing.box_2d)),
      })),
    ),
    costCents: usage?.costCents ?? 0,
    privacyCents: privacyUsage?.costCents ?? 0,
  };
};

/** A thing as a row: its crop, its name, its notes and its price. */
const ThingRowContent: React.FC<{ thing: Thing }> = ({ thing }) => (
  <>
    <img src={thing.photo} alt="" className="size-16 shrink-0 rounded-2xl object-cover" />
    <span className="min-w-0 flex-1">
      <span className="block font-medium wrap-anywhere">{thing.name}</span>
      <span className="line-clamp-2 text-sm text-muted-foreground">{thing.notes.join(' ')}</span>
    </span>
    <MoneyAmount usd={thing.purchasePrice} className="font-medium tabular-nums" />
  </>
);

/**
 * The photo of Before you buy: the things on it that one could buy, from the recognition, and
 * the one that the person thinks over. With two or more, the person chooses one on the photo or in
 * the rows, and *Think it over* starts its session; one thing starts it at once. The session's
 * page then takes this one's place in the history, so that going back skips the recognition.
 * Under the photo stands what the recognition cost, unless the person hides the costs. Opened
 * without a photo, the page says what it is for, with the camera.
 */
const BeforeYouBuy: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const photo = readBeforeYouBuyPhoto(location.state);
  const { takePhoto, dialogNode } = useBeforeYouBuyCamera();
  const recognition = useQuery({
    // A photo is recognized once per history entry, a billed call, and going back reads the cache.
    queryKey: ['before-you-buy', 'recognition', location.key],
    queryFn: photo === null ? skipToken : () => findThings(photo.photoPreview),
    retry: false,
    staleTime: Infinity,
  });
  const start = useStartSession();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const [chosen, setChosen] = useState<number | null>(null);
  const [openedAt] = useState(Date.now);
  const startedAlone = useRef(false);
  const things = recognition.data?.things;
  const alone = things?.length === 1 ? things[0] : undefined;

  const thinkItOver = (thing: Thing) =>
    start.mutate(
      { thing, photo: thing.photo },
      {
        onSuccess: (session) => navigate(routes.beforeYouBuySession(session.id), { replace: true }),
      },
    );

  // A thing alone on its photo is the one to think over, once this visit's recognition finds it.
  // Back on the page later, the cached recognition starts nothing, and *Think it over* does.
  // biome-ignore lint/correctness/useExhaustiveDependencies: runs when the recognition answers
  useEffect(() => {
    if (alone !== undefined && recognition.dataUpdatedAt >= openedAt && !startedAlone.current) {
      startedAlone.current = true;
      thinkItOver(alone);
    }
  }, [alone]);

  const cancel = () => navigate(routes.home);

  if (photo === null) {
    return (
      <div className="flex min-h-dvh flex-col">
        <AppHeader title="Before you buy" />
        <main className="flex flex-1 flex-col">
          <h1 className="sr-only">Before you buy</h1>
          <p className="max-w-prose flex-1 px-6 lg:flex-none lg:px-8">
            Thinking of buying something? Take a photo of it, in a shop or on a screen, and we'll
            look at what you already own like it before you decide.
          </p>
          <CaptureFootBar
            onCancel={cancel}
            action={{
              label: 'Take a photo',
              onClick: () => void takePhoto(),
              testId: 'before-you-buy-take-photo-button',
            }}
          />
        </main>
        {dialogNode}
      </div>
    );
  }

  const choose = (index: number) => {
    setChosen(index);
    document.getElementById(`before-you-buy-thing-${index}`)?.scrollIntoView({ block: 'nearest' });
  };
  // The thing that *Think it over* starts: the one alone on the photo, or the chosen one.
  const picked = alone ?? (chosen === null ? undefined : things?.[chosen]);
  const action =
    recognition.isError || things?.length === 0
      ? {
          label: 'Use another photo',
          onClick: () => void takePhoto(),
          testId: 'before-you-buy-another-photo-button',
        }
      : {
          label: start.isPending ? 'Thinking it over…' : 'Think it over',
          onClick: () => picked && thinkItOver(picked),
          disabled: picked === undefined || start.isPending || recognition.isFetching,
          testId: 'before-you-buy-think-it-over-button',
        };

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader title="Before you buy" />
      <main className="flex flex-1 flex-col lg:grid lg:grid-cols-2">
        <div className="flex flex-col gap-6 px-6 pb-6 lg:px-8 lg:pb-8">
          <h1 className="sr-only">Before you buy</h1>
          {recognition.isFetching ? (
            <p
              role="status"
              data-test-id="before-you-buy-progress"
              className="animate-pulse text-muted-foreground"
            >
              Looking for what you could buy on your photo… Then we'll see what you already own like
              it.
            </p>
          ) : recognition.isError ? (
            <div
              role="alert"
              data-test-id="before-you-buy-recognition-error"
              className="flex flex-col items-start gap-3"
            >
              <p className="text-destructive">{recognition.error.message}</p>
              {/* After an answer about the photo itself, only another photo helps. */}
              {!isAboutPhoto(recognition.error.cause) && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  data-test-id="before-you-buy-recognition-retry-button"
                  onClick={() => void recognition.refetch()}
                >
                  Try again
                </Button>
              )}
            </div>
          ) : things === undefined ? null : things.length === 0 ? (
            <h2 className="font-heading text-xl font-medium">
              I found nothing to buy on this photo.
            </h2>
          ) : (
            <div className="flex flex-col gap-3">
              <h2 className="font-heading text-xl font-medium">
                {alone
                  ? "I found one thing. Let's think it over."
                  : `I found ${countThings(things.length)}. Which one are you thinking of buying?`}
              </h2>
              {start.isPending && (
                <p
                  role="status"
                  data-test-id="before-you-buy-starting"
                  className="animate-pulse text-muted-foreground"
                >
                  Looking through what you own like it… this can take up to two minutes.
                </p>
              )}
              {start.isError && (
                <p
                  role="alert"
                  data-test-id="before-you-buy-start-error"
                  className="text-destructive"
                >
                  {start.error.message}
                </p>
              )}
            </div>
          )}

          <div className="flex w-fit max-w-full flex-col gap-2">
            <div className="relative overflow-hidden rounded-3xl">
              <img
                src={photo.photoPreview}
                alt="What you could buy"
                className="block h-auto max-h-128 w-auto max-w-full"
              />
              {things !== undefined && things.length > 0 && (
                <div className="absolute inset-0" data-test-id="before-you-buy-photo-overlay">
                  {things.map((thing, index) =>
                    alone ? (
                      <span
                        // biome-ignore lint/suspicious/noArrayIndexKey: the recognition's order is fixed
                        key={index}
                        aria-hidden="true"
                        className="absolute size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border border-marker-foreground bg-marker"
                        style={getDetectionCenterStyle(thing.box_2d)}
                      />
                    ) : (
                      <button
                        // biome-ignore lint/suspicious/noArrayIndexKey: the recognition's order is fixed
                        key={index}
                        type="button"
                        data-test-id={`before-you-buy-photo-marker-${index + 1}`}
                        aria-label={`Choose ${thing.name}`}
                        aria-pressed={chosen === index}
                        disabled={start.isPending}
                        onClick={() => choose(index)}
                        className="group absolute flex size-11 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full"
                        style={getDetectionCenterStyle(thing.box_2d)}
                      >
                        <span
                          aria-hidden="true"
                          className={cn(
                            'rounded-full motion-safe:transition-transform motion-safe:duration-150 motion-safe:group-hover:scale-125',
                            chosen === index
                              ? 'size-6 border-4 border-marker bg-marker-foreground'
                              : 'size-3 border border-marker-foreground bg-marker',
                          )}
                        />
                      </button>
                    ),
                  )}
                </div>
              )}
            </div>
            {showAiCosts && recognition.data !== undefined && (
              <p
                data-test-id="before-you-buy-recognition-cost"
                className="text-right text-sm text-muted-foreground"
              >
                Privacy check {formatAiCost(recognition.data.privacyCents)} · Recognized for{' '}
                {formatAiCost(recognition.data.costCents)}
              </p>
            )}
          </div>
        </div>

        {/* On the desktop, the column of the things, whose foot bar sticks to the foot of the screen
            while the column goes on below it. On the phone, the bar sticks under the whole page. */}
        <div className="contents lg:flex lg:flex-col lg:border-l lg:border-border">
          <div className="flex-1 px-6 pb-4 lg:px-8">
            {recognition.isFetching ? (
              <ul aria-hidden="true" className="flex flex-col gap-1">
                {[1, 2].map((row) => (
                  <li key={row} className="flex items-center gap-3 py-3">
                    <span className="size-16 shrink-0 animate-pulse rounded-2xl bg-muted" />
                    <span className="h-4 w-1/2 animate-pulse rounded-full bg-muted" />
                  </li>
                ))}
              </ul>
            ) : alone ? (
              <div data-test-id="before-you-buy-thing" className="flex items-center gap-3 py-3">
                <ThingRowContent thing={alone} />
              </div>
            ) : (
              things !== undefined &&
              things.length > 0 && (
                <fieldset className="min-w-0">
                  <legend className="sr-only">The thing you are thinking of buying</legend>
                  <ul className="-mx-3 flex flex-col gap-1">
                    {things.map((thing, index) => (
                      // biome-ignore lint/suspicious/noArrayIndexKey: the recognition's order is fixed
                      <li key={index} id={`before-you-buy-thing-${index}`}>
                        <label className="relative flex cursor-pointer items-center gap-3 rounded-2xl p-3 transition-colors duration-150 hover:bg-accent has-checked:bg-muted has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring has-disabled:pointer-events-none">
                          <input
                            type="radio"
                            name="before-you-buy-thing"
                            checked={chosen === index}
                            onChange={() => setChosen(index)}
                            disabled={start.isPending}
                            data-test-id={`before-you-buy-thing-option-${index + 1}`}
                            className="peer sr-only"
                          />
                          <span
                            aria-hidden="true"
                            className="absolute inset-y-3 left-0 hidden w-1 rounded-full bg-primary peer-checked:block"
                          />
                          <ThingRowContent thing={thing} />
                        </label>
                      </li>
                    ))}
                  </ul>
                </fieldset>
              )
            )}
          </div>

          <CaptureFootBar
            onCancel={cancel}
            action={action}
            stickyOnDesktop
            className="lg:justify-end"
          />
        </div>
      </main>
      {dialogNode}
    </div>
  );
};

export default BeforeYouBuy;
