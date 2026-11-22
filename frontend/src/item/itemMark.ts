import { CircleHelp, Heart, type LucideIcon } from 'lucide-react';

/**
 * What the person says of a thing: loved, never to be let go, or in question, a thing to rethink.
 * A thing without a mark has null.
 */
export const ITEM_MARKS = ['loved', 'in_question'] as const;

export type ItemMark = (typeof ITEM_MARKS)[number];

type ItemMarkWords = {
  /** On the button that sets the mark, and on a marked thing */
  label: string;
  /** On the filter of the catalog page */
  filterLabel: string;
  icon: LucideIcon;
};

// The words of the marks, here alone, so that another word for a mark is one change.
export const ITEM_MARK_WORDS: Record<ItemMark, ItemMarkWords> = {
  loved: { label: 'Loved', filterLabel: 'Loved', icon: Heart },
  in_question: { label: 'Rethink', filterLabel: 'To rethink', icon: CircleHelp },
};
