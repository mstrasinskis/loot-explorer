import type React from 'react';
import { useState } from 'react';
import { Button } from '../../components/ui/button';
import { ITEM_MARK_WORDS, ITEM_MARKS, type ItemMark } from '../../item/itemMark';
import { useSetItemMark } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { cn } from '../../lib/utils';

type ItemMarkButtonsProps = {
  item: Item;
  /** The prefix of the buttons' test IDs, which a list of things makes its own for each. */
  testId: string;
  /** On a card or a panel, where a button that is not pressed is a fill and has no border */
  onMuted?: boolean;
  className?: string;
};

/**
 * The two marks of a thing as buttons, the thing's own pressed: pressing a mark sets it, and
 * pressing the pressed one clears it. A save that fails says so under the buttons.
 */
const ItemMarkButtons: React.FC<ItemMarkButtonsProps> = ({
  item,
  testId,
  onMuted = false,
  className,
}) => {
  const idle = onMuted ? 'on-muted' : 'outline';
  const { mutateAsync: setMark } = useSetItemMark();
  const [failed, setFailed] = useState(false);

  const press = async (mark: ItemMark) => {
    setFailed(false);
    try {
      await setMark({ item, mark: item.mark === mark ? null : mark });
    } catch (error) {
      console.error('Mark error:', error);
      setFailed(true);
    }
  };

  return (
    <div className={cn('flex flex-col items-start gap-1', className)}>
      <div className="flex gap-2">
        {ITEM_MARKS.map((mark) => {
          const { label, icon: Icon } = ITEM_MARK_WORDS[mark];
          const pressed = item.mark === mark;
          return (
            <Button
              key={mark}
              type="button"
              size="sm"
              variant={pressed ? 'default' : idle}
              aria-pressed={pressed}
              onClick={() => void press(mark)}
              data-test-id={`${testId}-${mark === 'loved' ? 'loved' : 'rethink'}`}
            >
              <Icon
                aria-hidden="true"
                className={cn(pressed && mark === 'loved' && 'fill-current')}
              />
              {label}
            </Button>
          );
        })}
      </div>
      {failed && (
        <p role="alert" className="text-sm text-destructive">
          Couldn't save the mark. Try again.
        </p>
      )}
    </div>
  );
};

export default ItemMarkButtons;
