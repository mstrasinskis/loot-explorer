import type React from 'react';
import { useState } from 'react';
import { SegmentedControl } from '../../components/fields/SegmentedControl';
import { Button } from '../../components/ui/button';
import type { Item } from '../../item/itemTypes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import ItemThumbnail from '../inventory/ItemThumbnail';
import { formatDay } from './dates';
import type { Candidate, DeclutteringTurn } from './sessionsApi';

/** The trials the candidate cards offer, in days. */
const TRIAL_DAYS = [
  { value: '14', label: '14 d' },
  { value: '30', label: '30 d' },
  { value: '90', label: '90 d' },
] as const;

type TrialDays = (typeof TRIAL_DAYS)[number]['value'];

const UNKNOWN_ITEM = 'A thing no longer in the catalog';

type DeclutteringTurnCardProps = {
  turn: DeclutteringTurn;
  /** What the turn cost, in cents, or null when the session stored none for it. */
  costCents: number | null;
  /** The catalog, for the names and thumbnails of the candidates and the substitutes. */
  itemsById: Map<string, Item>;
  /**
   * Sends the person's message. Given for the latest turn of an open session, whose candidate
   * cards then offer a trial; a message is the person's agreement, which the agent acts on.
   */
  onSend?: (text: string) => void;
  disabled?: boolean;
};

type CandidateCardProps = {
  candidate: Candidate;
  itemsById: Map<string, Item>;
  onSend?: (text: string) => void;
  disabled: boolean;
};

/**
 * A candidate for parting as a card: why, what the person loses and gains, what stands in for it,
 * and, on the latest turn, the trial's length with the button that asks for the trial.
 */
const CandidateCard: React.FC<CandidateCardProps> = ({
  candidate,
  itemsById,
  onSend,
  disabled,
}) => {
  const [days, setDays] = useState<TrialDays>('14');
  const item = itemsById.get(candidate.itemId);
  const substitutes = candidate.substituteIds.map((id) => itemsById.get(id)?.name ?? UNKNOWN_ITEM);
  return (
    <li
      data-test-id="decluttering-candidate"
      className="flex flex-col gap-4 rounded-2xl bg-card p-4"
    >
      <div className="flex items-center gap-3">
        {item !== undefined && (
          <ItemThumbnail
            name={item.name}
            photo={item.thumbnail}
            alt=""
            className="size-12 rounded-lg"
          />
        )}
        <h3 className="font-heading font-medium">
          {item === undefined ? UNKNOWN_ITEM : `${item.name} could go`}
        </h3>
      </div>
      <p className="text-muted-foreground">{candidate.why}</p>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
        <div>
          <dt className="text-sm text-muted-foreground">You lose</dt>
          <dd>{candidate.losses}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">You gain</dt>
          <dd>{candidate.benefit}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">Instead</dt>
          <dd data-test-id="decluttering-candidate-substitutes">
            {substitutes.length > 0 ? substitutes.join(', ') : 'Nothing stands in for it'}
            {candidate.purchase !== null && `; would need ${candidate.purchase}`}
          </dd>
        </div>
        {candidate.missingInformation !== null && (
          <div>
            <dt className="text-sm text-muted-foreground">Unknown</dt>
            <dd>{candidate.missingInformation}</dd>
          </div>
        )}
      </dl>
      {onSend !== undefined && item !== undefined && (
        <div className="flex flex-wrap items-center gap-3">
          <SegmentedControl
            value={days}
            onChange={setDays}
            options={TRIAL_DAYS}
            testIdPrefix="decluttering-candidate-days"
            className="bg-background"
          />
          <Button
            type="button"
            variant="heather"
            disabled={disabled}
            onClick={() => onSend(`Try living without ${item.name} for ${days} days.`)}
            data-test-id="decluttering-candidate-try-button"
            className="flex-1"
          >
            {/* One text, so the button's gap stays out of it. */}
            <span>
              Live without it<span className="max-lg:sr-only"> for {days} days</span>
            </span>
          </Button>
        </div>
      )}
    </li>
  );
};

/**
 * One turn of the agent: its reply, the candidates in its order as cards, its question, what its
 * tools wrote, the notes it saved and the trials it started, and what it cost, unless the person
 * hides the costs.
 */
const DeclutteringTurnCard: React.FC<DeclutteringTurnCardProps> = ({
  turn,
  costCents,
  itemsById,
  onSend,
  disabled = false,
}) => {
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const nameOf = (itemId: string) => itemsById.get(itemId)?.name ?? UNKNOWN_ITEM;
  return (
    <div data-test-id="decluttering-session-turn" className="flex flex-col gap-4">
      <p className="whitespace-pre-wrap">{turn.reply}</p>
      {turn.candidates.length > 0 && (
        <ol className="flex flex-col gap-3">
          {turn.candidates.map((candidate) => (
            <CandidateCard
              key={candidate.itemId}
              candidate={candidate}
              itemsById={itemsById}
              onSend={onSend}
              disabled={disabled}
            />
          ))}
        </ol>
      )}
      {turn.question !== null && (
        <p data-test-id="decluttering-session-question">{turn.question}</p>
      )}
      {(turn.savedNotes.length > 0 || turn.trials.length > 0) && (
        <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
          {turn.savedNotes.map((note) => (
            <li key={`${note.itemId}:${note.text}`} data-test-id="decluttering-session-saved-note">
              Saved a note {note.itemId === null ? 'about you' : `on ${nameOf(note.itemId)}`}: “
              {note.text}”
            </li>
          ))}
          {turn.trials.map((trial) => (
            <li key={trial.id} data-test-id="decluttering-session-trial">
              Started a trial: {nameOf(trial.itemId)}, until {formatDay(trial.endsOn)}
              {trial.substitutes !== '' && `, with ${trial.substitutes} instead`}
            </li>
          ))}
        </ul>
      )}
      {showAiCosts && costCents !== null && (
        <p
          data-test-id="decluttering-session-turn-cost"
          className="text-right text-sm text-muted-foreground"
        >
          {formatAiCost(costCents)}
        </p>
      )}
    </div>
  );
};

export default DeclutteringTurnCard;
