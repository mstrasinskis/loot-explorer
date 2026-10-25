import type React from 'react';
import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { MoneyAmount } from '../../components/MoneyAmount';
import { Badge } from '../../components/ui/badge';
import { getDaysBetweenUsesLabel } from '../../item/daysBetweenUses';
import type { Item } from '../../item/itemTypes';
import { itemLocationState, routes } from '../../routes';
import { calculateCostPerUse } from '../../utils/itemCostUtils';
import StoredItemThumbnail from '../inventory/StoredItemThumbnail';
import { UNKNOWN_ITEM, useCatalog } from './catalog';
import type { Assessment, Target } from './sessionsApi';

/** The assessment's verdict as the page says it. */
export const VERDICT_LABELS: Record<Assessment['verdict'], string> = {
  confident: 'Could go',
  tentative: 'Could go, with a doubt',
  none: 'Still needed',
};

const countReplacements = (count: number): string =>
  `${count} ${count === 1 ? 'replacement' : 'replacements'}`;

type ItemRowProps = {
  item: Item;
  /** The items the dialog pages through: the target and its replacements. */
  itemIds: string[];
  testId: string;
  /** Under the row: a replacement's matches. */
  children?: React.ReactNode;
};

/** An item as a row, with its use and its cost per use, which opens the item dialog. */
const ItemRow: React.FC<ItemRowProps> = ({ item, itemIds, testId, children }) => {
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    item.annualUpkeep,
    item.daysBetweenUses,
  );
  return (
    <li className="flex flex-col">
      <Link
        data-test-id={testId}
        to={routes.item(item.id)}
        state={itemLocationState(itemIds)}
        className="flex items-center gap-3 rounded-2xl px-3 py-2 transition-colors duration-150 hover:bg-accent"
      >
        <StoredItemThumbnail
          itemId={item.id}
          name={item.name}
          photoVersion={item.photoVersion}
          alt=""
          className="size-12 rounded-lg"
        />
        <span className="min-w-0 flex-1">
          <span className="block truncate">{item.name}</span>
          <span className="block truncate text-sm text-muted-foreground">
            {getDaysBetweenUsesLabel(item.daysBetweenUses)}
          </span>
        </span>
        <span className="shrink-0 text-right">
          <span className="block font-medium tabular-nums">
            {costPerUse === null ? '—' : <MoneyAmount usd={costPerUse} />}
          </span>
          <span className="block text-sm text-muted-foreground">per use</span>
        </span>
        <ChevronRight aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
      </Link>
      {children}
    </li>
  );
};

type DeclutteringTargetProps = {
  target: Target;
  /** The session's pane. */
  children: React.ReactNode;
};

/**
 * The item a session is on: its row, the assessment, what the replacements cover and what they
 * do not, the doubt, and the replacements as rows, each with the pairs of functions that lie near,
 * the target's and its own, and how near; then the session, beside it on the desktop and below
 * it on the phone, where the header holds the name. A thing deleted since the start is left out.
 */
const DeclutteringTarget: React.FC<DeclutteringTargetProps> = ({ target, children }) => {
  const { itemsById, loaded } = useCatalog();
  const item = itemsById.get(target.itemId);
  const replacements = target.replacements.flatMap((replacement) => {
    const found = itemsById.get(replacement.itemId);
    return found === undefined ? [] : [{ replacement, item: found }];
  });
  // The item dialog pages through the target and its replacements.
  const itemIds = [
    ...(item === undefined ? [] : [item.id]),
    ...replacements.map((replacement) => replacement.item.id),
  ];
  const { assessment } = target;
  const namesOf = (ids: string[]) =>
    ids.map((id) => itemsById.get(id)?.name ?? UNKNOWN_ITEM).join(', ');

  return (
    <div className="flex flex-1 flex-col lg:min-h-0 lg:flex-row">
      <div className="flex min-w-0 flex-1 flex-col gap-6 px-6 pt-2 pb-6 lg:overflow-y-auto lg:px-8">
        <div>
          <h1 className="font-heading text-2xl font-medium text-balance max-lg:sr-only">
            {item?.name ?? UNKNOWN_ITEM}
          </h1>
          <p
            data-test-id="decluttering-target-verdict"
            className="text-sm text-muted-foreground max-lg:hidden"
          >
            {VERDICT_LABELS[assessment.verdict]} · {countReplacements(target.replacements.length)}
          </p>
        </div>
        {!loaded ? (
          <div role="status" className="-mx-3">
            <span className="sr-only">Loading…</span>
            <div className="h-16 animate-pulse rounded-2xl bg-muted" />
          </div>
        ) : item === undefined ? (
          <p className="text-muted-foreground">This thing is no longer in the catalog.</p>
        ) : (
          <ul className="-mx-3">
            <ItemRow item={item} itemIds={itemIds} testId="decluttering-target-card" />
          </ul>
        )}
        <section aria-labelledby="decluttering-assessment-heading" className="flex flex-col gap-3">
          <h2 id="decluttering-assessment-heading" className="text-sm text-muted-foreground">
            Assessment
          </h2>
          <p data-test-id="decluttering-assessment-why" className="max-w-prose">
            {assessment.why}
          </p>
          {assessment.covered.length > 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-sm text-muted-foreground">Covered by the replacements</p>
              <ul aria-label="Covered functions" className="flex flex-wrap gap-2">
                {assessment.covered.map((covered) => (
                  <li key={covered.function}>
                    <Badge
                      data-test-id="decluttering-covered-function"
                      title={namesOf(covered.replacementIds)}
                    >
                      {covered.function}
                    </Badge>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {assessment.uncovered.length > 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-sm text-muted-foreground">Not covered</p>
              <ul aria-label="Uncovered functions" className="flex flex-wrap gap-2">
                {assessment.uncovered.map((uncovered) => (
                  <li key={uncovered}>
                    <Badge variant="highlighted" data-test-id="decluttering-uncovered-function">
                      {uncovered}
                    </Badge>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {assessment.doubt !== null && (
            <p data-test-id="decluttering-assessment-doubt" className="max-w-prose">
              {assessment.doubt}
            </p>
          )}
        </section>
        <section
          aria-labelledby="decluttering-replacements-heading"
          className="flex flex-col gap-2"
        >
          <h2 id="decluttering-replacements-heading" className="text-sm text-muted-foreground">
            Replacements
          </h2>
          {!loaded ? (
            <div role="status" className="-mx-3 flex flex-col gap-2">
              <span className="sr-only">Loading…</span>
              {target.replacements.map((replacement) => (
                <div key={replacement.itemId} className="h-16 animate-pulse rounded-2xl bg-muted" />
              ))}
            </div>
          ) : replacements.length === 0 ? (
            <p className="text-muted-foreground">
              {target.replacements.length === 0
                ? 'Nothing you own could replace it.'
                : 'The replacements are no longer in the catalog.'}
            </p>
          ) : (
            <ul data-test-id="decluttering-replacements" className="-mx-3 divide-y divide-border">
              {replacements.map(({ replacement, item: found }) => (
                <ItemRow
                  key={found.id}
                  item={found}
                  itemIds={itemIds}
                  testId="decluttering-replacement-card"
                >
                  {replacement.matches.length > 0 && (
                    <ul
                      aria-label="Functions that lie near"
                      className="flex flex-col gap-1 px-3 pb-2 text-sm text-muted-foreground"
                    >
                      {replacement.matches.map((match) => (
                        <li key={match.function} data-test-id="decluttering-replacement-match">
                          <span className="text-foreground">{match.function}</span> ≈{' '}
                          {match.replacementFunction} · {match.similarity.toFixed(2)}
                        </li>
                      ))}
                    </ul>
                  )}
                </ItemRow>
              ))}
            </ul>
          )}
        </section>
      </div>
      <section
        aria-labelledby="decluttering-session-heading"
        className="flex flex-col lg:w-96 lg:shrink-0 lg:overflow-y-auto lg:border-l lg:border-border xl:w-120"
      >
        <h2 id="decluttering-session-heading" className="sr-only">
          Session
        </h2>
        {children}
      </section>
    </div>
  );
};

export default DeclutteringTarget;
