import type React from 'react';
import type { Item } from '../../item/itemTypes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { UNKNOWN_ITEM } from './catalog';
import { formatDay } from './dates';
import type { DeclutteringTurn } from './sessionsApi';

type DeclutteringTurnCardProps = {
  turn: DeclutteringTurn;
  /** What the turn cost, in cents, or null when the session stored none for it. */
  costCents: number | null;
  /** The catalog, for the names of the items that the turn's tools wrote on. */
  itemsById: Map<string, Item>;
};

/**
 * One turn of the agent: its reply, its question, what its tools wrote, the notes it saved and
 * the trials it started, and what it cost, unless the person hides the costs.
 */
const DeclutteringTurnCard: React.FC<DeclutteringTurnCardProps> = ({
  turn,
  costCents,
  itemsById,
}) => {
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const nameOf = (itemId: string) => itemsById.get(itemId)?.name ?? UNKNOWN_ITEM;
  return (
    <div data-test-id="decluttering-session-turn" className="flex flex-col gap-4">
      <p className="whitespace-pre-wrap">{turn.reply}</p>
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
