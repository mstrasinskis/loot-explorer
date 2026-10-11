import type React from 'react';
import { Link } from 'react-router-dom';
import ContentSection from '../../components/app/ContentSection';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import type { Item } from '../../item/itemTypes';
import { itemLocationState, routes } from '../../routes';
import ItemAvatar from '../inventory/ItemAvatar';
import type { ReviewGroup } from './declutteringApi';

type ReviewGroupCardProps = {
  group: ReviewGroup;
  /** The group's number on the page, from 1. */
  number: number;
  /** The catalog, for the names and thumbnails of the group's items. */
  itemsById: Map<string, Item>;
  /** Starts a review session on the group. */
  onReview: () => void;
  /** Whether this group's session is starting. */
  starting: boolean;
  /** Whether a session is starting anywhere on the page: one starts at a time. */
  disabled: boolean;
  /** Why this group's session did not start, for the user, or null. */
  error: string | null;
};

/**
 * One proposed group: its title, the purposes its items share, why it may hold excess, its items
 * as cards that open the item dialog, and the button that starts a review session on it. An item
 * deleted since the analysis is left out.
 */
const ReviewGroupCard: React.FC<ReviewGroupCardProps> = ({
  group,
  number,
  itemsById,
  onReview,
  starting,
  disabled,
  error,
}) => {
  const items = group.itemIds.flatMap((id) => itemsById.get(id) ?? []);
  const itemIds = items.map((item) => item.id);
  return (
    <li
      data-test-id="review-group"
      className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-4 md:p-6"
    >
      <div>
        <h2 className="theme-heading text-lg font-bold">
          {number}. {group.title}
        </h2>
        <p className="mt-1">{group.why}</p>
      </div>
      {group.purposes.length > 0 && (
        <ContentSection title="Purposes" as="h3" compact>
          <ul className="flex flex-wrap gap-1.5">
            {group.purposes.map((purpose) => (
              <li key={purpose.text}>
                <Badge
                  variant={purpose.inferred ? 'outline' : 'secondary'}
                  data-test-id="review-purpose"
                  // An inferred purpose is the model's guess, which the person may deny.
                  title={purpose.inferred ? 'Inferred by the review' : 'From the notes'}
                >
                  {purpose.text}
                  {purpose.inferred && '?'}
                </Badge>
              </li>
            ))}
          </ul>
        </ContentSection>
      )}
      <ContentSection title="Items" as="h3" compact>
        {items.length === 0 ? (
          <p className="theme-subtle-text text-sm">These items are no longer in the catalog.</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {items.map((item) => (
              <li key={item.id}>
                <Link
                  data-test-id="review-item-card"
                  to={routes.item(item.id)}
                  state={itemLocationState(itemIds)}
                  className="flex items-center gap-2 rounded-xl border border-border px-3 py-2 transition-colors hover:bg-accent"
                >
                  <ItemAvatar item={item} photo={item.thumbnail} size="default" />
                  <span className="text-sm font-medium">{item.name}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </ContentSection>
      {items.length > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            size="sm"
            onClick={onReview}
            disabled={disabled}
            data-test-id="review-group-review-button"
          >
            {starting ? 'Starting…' : 'Review'}
          </Button>
          {starting && (
            <p data-test-id="review-group-starting" className="theme-subtle-text text-sm">
              Reading the group and ranking its items. This takes up to two minutes.
            </p>
          )}
          {error !== null && (
            <p role="alert" data-test-id="review-group-error" className="text-sm text-destructive">
              {error}
            </p>
          )}
        </div>
      )}
    </li>
  );
};

export default ReviewGroupCard;
