import type React from 'react';
import { Button } from '../../components/ui/button';
import type { Item } from '../../item/itemTypes';
import ItemAvatar from '../inventory/ItemAvatar';
import { formatDay } from './dates';
import type { Candidate, DeclutteringTurn } from './sessionsApi';

/** The trials the candidate cards offer, in days. */
const TRIAL_DAYS = [14, 30, 90] as const;

const UNKNOWN_ITEM = 'An item no longer in the catalog';

type DeclutteringTurnCardProps = {
  turn: DeclutteringTurn;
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
  number: number;
  itemsById: Map<string, Item>;
  onSend?: (text: string) => void;
  disabled: boolean;
};

const CandidateCard: React.FC<CandidateCardProps> = ({
  candidate,
  number,
  itemsById,
  onSend,
  disabled,
}) => {
  const item = itemsById.get(candidate.itemId);
  const substitutes = candidate.substituteIds.map((id) => itemsById.get(id)?.name ?? UNKNOWN_ITEM);
  return (
    <li
      data-test-id="decluttering-candidate"
      className="flex flex-col gap-2 rounded-xl border border-border px-3 py-2"
    >
      <div className="flex items-center gap-2">
        {item !== undefined && <ItemAvatar item={item} photo={item.thumbnail} size="default" />}
        <span className="font-medium">
          {number}. {item?.name ?? UNKNOWN_ITEM}
        </span>
      </div>
      <p className="text-sm">{candidate.why}</p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        <dt className="theme-subtle-text">Instead</dt>
        <dd data-test-id="decluttering-candidate-substitutes">
          {substitutes.length > 0 ? substitutes.join(', ') : 'Nothing stands in for it'}
          {candidate.purchase !== null && `; would need ${candidate.purchase}`}
        </dd>
        <dt className="theme-subtle-text">Without it</dt>
        <dd>{candidate.losses}</dd>
        <dt className="theme-subtle-text">Gain</dt>
        <dd>{candidate.benefit}</dd>
        {candidate.missingInformation !== null && (
          <>
            <dt className="theme-subtle-text">Unknown</dt>
            <dd>{candidate.missingInformation}</dd>
          </>
        )}
      </dl>
      {onSend !== undefined && item !== undefined && (
        <div className="flex flex-wrap gap-2">
          {TRIAL_DAYS.map((days) => (
            <Button
              key={days}
              type="button"
              variant="outline"
              size="sm"
              disabled={disabled}
              onClick={() => onSend(`Try living without ${item.name} for ${days} days.`)}
              data-test-id="decluttering-candidate-try-button"
            >
              Try {days} days
            </Button>
          ))}
        </div>
      )}
    </li>
  );
};

/**
 * One turn of the agent: its reply, the candidates in its order as cards, its question, and what
 * its tools wrote, the notes it saved and the trials it started.
 */
const DeclutteringTurnCard: React.FC<DeclutteringTurnCardProps> = ({
  turn,
  itemsById,
  onSend,
  disabled = false,
}) => {
  const nameOf = (itemId: string) => itemsById.get(itemId)?.name ?? UNKNOWN_ITEM;
  return (
    <div
      data-test-id="decluttering-session-turn"
      className="mr-auto flex w-full max-w-[85%] flex-col gap-3 rounded-2xl border border-border bg-card px-4 py-3"
    >
      <p className="whitespace-pre-wrap">{turn.reply}</p>
      {turn.candidates.length > 0 && (
        <ol className="flex flex-col gap-2">
          {turn.candidates.map((candidate, index) => (
            <CandidateCard
              key={candidate.itemId}
              candidate={candidate}
              number={index + 1}
              itemsById={itemsById}
              onSend={onSend}
              disabled={disabled}
            />
          ))}
        </ol>
      )}
      {turn.question !== null && (
        <p data-test-id="decluttering-session-question" className="theme-subtle-text italic">
          {turn.question}
        </p>
      )}
      {(turn.savedNotes.length > 0 || turn.trials.length > 0) && (
        <ul className="flex flex-col gap-1 text-sm">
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
    </div>
  );
};

export default DeclutteringTurnCard;
