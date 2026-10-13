import type React from 'react';
import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { MoneyAmount } from '../../components/MoneyAmount';
import { Badge } from '../../components/ui/badge';
import { getDaysBetweenUsesLabel } from '../../item/daysBetweenUses';
import { itemLocationState, routes } from '../../routes';
import { useUserStore } from '../../store';
import { things } from '../../utils/formatUtils';
import { calculateCostPerUse } from '../../utils/itemCostUtils';
import ItemThumbnail from '../inventory/ItemThumbnail';
import type { DeclutteringGroup } from './declutteringApi';
import { useCatalog } from './groups';

type DeclutteringGroupDetailProps = {
  group: DeclutteringGroup;
  /** The session's pane: the session, or its start. */
  children: React.ReactNode;
};

/**
 * An open group: its title, why it may hold excess, the purposes its things share, and its things
 * with their use and cost per use, which open the item dialog; then its session, beside it on the
 * desktop and below it on the phone, where the header holds the title. A thing deleted since the
 * analysis is left out.
 */
const DeclutteringGroupDetail: React.FC<DeclutteringGroupDetailProps> = ({ group, children }) => {
  const { itemsOf } = useCatalog();
  const rate = useUserStore((s) => s.moneyConversionRate);
  const items = itemsOf(group);
  const itemIds = items?.map((item) => item.id) ?? [];

  return (
    <div className="flex flex-1 flex-col lg:min-h-0 lg:flex-row">
      <div className="flex min-w-0 flex-1 flex-col gap-6 px-6 pt-2 pb-6 lg:overflow-y-auto lg:px-8">
        <div>
          <h1 className="font-heading text-2xl font-medium text-balance max-lg:sr-only">
            {group.title}
          </h1>
          <p className="text-sm text-muted-foreground max-lg:hidden">
            {things(items?.length ?? group.itemIds.length)}
          </p>
          <p className="max-w-prose lg:mt-4">{group.why}</p>
        </div>
        {group.purposes.length > 0 && (
          <ul aria-label="Purposes" className="flex flex-wrap gap-2">
            {group.purposes.map((purpose) => (
              <li key={purpose.text}>
                <Badge
                  variant={purpose.inferred ? 'outline' : 'default'}
                  data-test-id="decluttering-purpose"
                  // An inferred purpose is the model's guess, which the person may deny.
                  title={purpose.inferred ? 'Inferred by the analysis' : 'From the notes'}
                >
                  {purpose.text}
                  {purpose.inferred && '?'}
                </Badge>
              </li>
            ))}
          </ul>
        )}
        <section aria-labelledby="decluttering-things-heading" className="flex flex-col gap-2">
          <h2 id="decluttering-things-heading" className="text-sm text-muted-foreground">
            Things
          </h2>
          {items === null ? (
            <div role="status" className="flex flex-col gap-2">
              <span className="sr-only">Loading…</span>
              {group.itemIds.map((id) => (
                <div key={id} className="h-16 animate-pulse rounded-2xl bg-muted" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <p className="text-muted-foreground">These things are no longer in the catalog.</p>
          ) : (
            <ul data-test-id="decluttering-session-items" className="-mx-3 divide-y divide-border">
              {items.map((item) => {
                const costPerUse = calculateCostPerUse(
                  item.purchasePrice || 0,
                  item.purchaseDate,
                  item.annualUpkeep,
                  item.daysBetweenUses,
                );
                return (
                  <li key={item.id}>
                    <Link
                      data-test-id="decluttering-item-card"
                      to={routes.item(item.id)}
                      state={itemLocationState(itemIds)}
                      className="flex items-center gap-3 rounded-2xl px-3 py-2 transition-colors duration-150 hover:bg-accent"
                    >
                      <ItemThumbnail
                        name={item.name}
                        photo={item.thumbnail}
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
                          {costPerUse === null ? '—' : <MoneyAmount usd={costPerUse} rate={rate} />}
                        </span>
                        <span className="block text-sm text-muted-foreground">per use</span>
                      </span>
                      <ChevronRight
                        aria-hidden="true"
                        className="size-5 shrink-0 text-muted-foreground"
                      />
                    </Link>
                  </li>
                );
              })}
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

export default DeclutteringGroupDetail;
