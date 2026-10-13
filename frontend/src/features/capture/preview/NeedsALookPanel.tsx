import React from 'react';
import ItemThumbnail from '../../inventory/ItemThumbnail';
import type { PendingItem, SimilarExistingItem } from './types';
import { Button } from '../../../components/ui/button';

export type FlaggedItem = {
  item: PendingItem;
  /** The item's place in the review, which numbers its test IDs as its row's. */
  index: number;
  similarItems: SimilarExistingItem[];
};

type NeedsALookPanelProps = {
  items: FlaggedItem[];
  onSetKept: (id: string, kept: boolean) => void;
};

/**
 * The recognized items that the catalog may hold already, each beside the stored items it looks
 * like, with the two answers: the same one, which skips it, or both, which keeps it. The item keeps
 * its row in the list, whose switch shows the same answer.
 */
const NeedsALookPanel: React.FC<NeedsALookPanelProps> = ({ items, onSetKept }) => (
  <section
    aria-labelledby="capture-needs-a-look-heading"
    data-test-id="capture-needs-a-look"
    className="rounded-2xl bg-card p-4"
  >
    <h2 id="capture-needs-a-look-heading" className="font-heading font-medium">
      Needs a look · {items.length}
    </h2>
    <ul className="divide-y divide-border">
      {items.map(({ item, index, similarItems }) => (
        <li
          key={item.id}
          data-test-id={`capture-item-similar-list-${index + 1}`}
          className="flex flex-col gap-4 py-4 last:pb-0"
        >
          <div className="flex items-center gap-3">
            <div className="flex shrink-0 -space-x-4">
              <ItemThumbnail
                name={item.name}
                photo={item.croppedPhoto}
                alt=""
                className="size-16 rounded-2xl ring-2 ring-card"
              />
              {similarItems.map((similarItem, similarIndex) => (
                <span
                  key={similarItem.item.id}
                  data-test-id={`capture-item-similar-row-${index + 1}-${similarIndex + 1}`}
                  className="flex"
                >
                  <ItemThumbnail
                    name={similarItem.item.name}
                    photo={similarItem.photo}
                    alt=""
                    className="size-16 rounded-2xl ring-2 ring-card"
                  />
                </span>
              ))}
            </div>
            <div className="min-w-0">
              <p className="wrap-anywhere">{item.name}</p>
              <p className="text-sm text-muted-foreground wrap-anywhere">
                Looks like your{' '}
                {similarItems.map((similarItem, similarIndex) => (
                  <React.Fragment key={similarItem.item.id}>
                    {similarIndex > 0 && (similarIndex === similarItems.length - 1 ? ' or ' : ', ')}
                    <span
                      data-test-id={`capture-item-similar-name-${index + 1}-${similarIndex + 1}`}
                      className="text-foreground"
                    >
                      {similarItem.item.name}
                    </span>
                  </React.Fragment>
                ))}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2 *:flex-1 lg:*:flex-none">
            <Button
              type="button"
              variant={item.ignored ? 'default' : 'on-muted'}
              aria-pressed={item.ignored}
              data-test-id={`capture-item-skip-${index + 1}`}
              onClick={() => onSetKept(item.id, false)}
            >
              Same one, skip it
            </Button>
            <Button
              type="button"
              variant={item.ignored ? 'on-muted' : 'default'}
              aria-pressed={!item.ignored}
              data-test-id={`capture-item-keep-both-${index + 1}`}
              onClick={() => onSetKept(item.id, true)}
            >
              Keep both
            </Button>
          </div>
        </li>
      ))}
    </ul>
  </section>
);

export default NeedsALookPanel;
