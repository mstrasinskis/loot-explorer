import type React from 'react';
import { Link, useMatch } from 'react-router-dom';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { cn } from '../../lib/utils';
import { itemLocationState, routes } from '../../routes';
import ItemMarkButtons from '../inventory/ItemMarkButtons';
import StoredItemThumbnail from '../inventory/StoredItemThumbnail';
import type { Replaceable } from './assistantApi';

type ReplaceableGroupsProps = {
  replaceable: Replaceable;
  /** The catalog, for the things' photos and their marks as they are today. */
  itemsById: Map<string, Item>;
};

const pairs = (count: number): string => (count === 1 ? '1 pair' : `${count} pairs`);

/**
 * What a search for the things that could replace each other found: each group with the job its
 * things share, and each thing with what only it does, a hint when another of the group could do
 * its job, and the two buttons that mark it. The marks are the catalog's, so an old answer shows
 * today's. A thing deleted since has its name and says so.
 */
const ReplaceableGroups: React.FC<ReplaceableGroupsProps> = ({ replaceable, itemsById }) => {
  // The open item, which on the desktop stands in a panel beside the chat
  const openItemId = useMatch(routes.item(':id'))?.params.id;
  const { isSuccess: catalogLoaded } = useAllItems();
  const { groups, moreGroups, pairsCompared, pairsWaiting } = replaceable;
  return (
    <div data-test-id="replaceable" className="flex flex-col gap-4">
      {groups.map((group) => {
        // Each thing's link carries the group's things, so that the item dialog pages through them.
        const itemIds = group.items.map((item) => item.id);
        return (
          <section
            key={itemIds.join(' ')}
            data-test-id="replaceable-group"
            className="flex flex-col gap-4 rounded-2xl bg-card p-4"
          >
            <h2 className="font-medium">{group.job}</h2>
            <ul className="flex flex-col gap-4">
              {group.items.map(({ id, name, only, canGo }) => {
                const item = itemsById.get(id);
                // A thing deleted since the search, once the catalog has loaded
                const gone = item === undefined && catalogLoaded;
                // A thing that the person has since marked as loved is no longer offered to go.
                const couldGo = canGo && !gone && item?.mark !== 'loved';
                const link = {
                  to: routes.item(id),
                  state: itemLocationState(itemIds),
                  replace: openItemId !== undefined,
                };
                return (
                  <li
                    key={id}
                    data-test-id="replaceable-item"
                    className="grid grid-cols-[auto_1fr] items-start gap-x-3 gap-y-2"
                  >
                    <Link
                      {...link}
                      tabIndex={-1}
                      aria-hidden="true"
                      className={cn('rounded-2xl sm:row-span-2', gone && 'pointer-events-none')}
                    >
                      <StoredItemThumbnail
                        itemId={id}
                        name={name}
                        photoVersion={item?.photoVersion ?? null}
                        alt=""
                        className="size-16 rounded-2xl transition duration-150 hover:brightness-95"
                      />
                    </Link>
                    {/* On the phone the text stands beside the photo, and the buttons under both. */}
                    <div className="flex min-w-0 flex-col gap-1 self-center sm:self-start">
                      <p className="flex flex-wrap items-baseline gap-x-2">
                        {gone ? (
                          <span className="font-medium text-muted-foreground">{name}</span>
                        ) : (
                          <Link
                            {...link}
                            data-test-id="replaceable-item-link"
                            className="font-medium underline-offset-4 hover:underline"
                          >
                            {name}
                          </Link>
                        )}
                        {couldGo && (
                          <span
                            data-test-id="replaceable-item-could-go"
                            className="text-sm text-muted-foreground"
                          >
                            Could go
                          </span>
                        )}
                      </p>
                      {gone ? (
                        <p
                          data-test-id="replaceable-item-gone"
                          className="text-sm text-muted-foreground"
                        >
                          No longer in your catalog
                        </p>
                      ) : (
                        only !== '' && (
                          <p
                            data-test-id="replaceable-item-only"
                            className="text-sm text-muted-foreground"
                          >
                            Only this one: {only}
                          </p>
                        )
                      )}
                    </div>
                    {item !== undefined && (
                      <ItemMarkButtons
                        item={item}
                        testId="replaceable"
                        onMuted
                        className="col-span-2 sm:col-span-1 sm:col-start-2"
                      />
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
      <p data-test-id="replaceable-summary" className="text-sm text-muted-foreground">
        Compared {pairs(pairsCompared)} of things.
        {moreGroups > 0 &&
          ` ${moreGroups} more ${moreGroups === 1 ? 'group is' : 'groups are'} not shown: mark the things above, then ask again.`}
        {pairsWaiting > 0 &&
          ` ${pairs(pairsWaiting)} still ${pairsWaiting === 1 ? 'waits' : 'wait'}: ask again to go on.`}
      </p>
    </div>
  );
};

export default ReplaceableGroups;
