import type React from 'react';
import { useEffect, useRef } from 'react';
import { ChevronLeft, ChevronRight, X } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Sheet, SheetContent, SheetTitle } from '../../components/ui/sheet';
import { useIsDesktop } from '../../hooks/useIsDesktop';
import ItemDetail from './ItemDetail';

type ItemDialogProps = {
  itemId: string;
  /** The items to page through with the arrows, in order. Empty when the link carried none. */
  itemIds: string[];
  onClose: () => void;
  onOpen: (itemId: string) => void;
};

/**
 * An item, with arrows through the items of the answer that cited it: a bottom sheet over the chat
 * on the phone, and on the desktop a panel beside it, which leaves the chat at hand.
 */
const ItemDialog: React.FC<ItemDialogProps> = ({ itemId, itemIds, onClose, onOpen }) => {
  const isDesktop = useIsDesktop();
  const panelRef = useRef<HTMLElement>(null);
  const index = itemIds.indexOf(itemId);
  const hasPages = index !== -1 && itemIds.length > 1;
  const previousId = index > 0 ? itemIds[index - 1] : undefined;
  const nextId = index !== -1 && index < itemIds.length - 1 ? itemIds[index + 1] : undefined;

  // The panel takes the focus when it opens, as the sheet does, so that the keyboard goes on in it.
  useEffect(() => {
    if (isDesktop) panelRef.current?.focus({ preventScroll: true });
  }, [isDesktop]);

  const content = (
    <>
      <div className="flex h-16 shrink-0 items-center justify-between gap-4 px-6">
        {hasPages ? (
          <div className="-ml-3 flex items-center">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              data-test-id="item-dialog-previous"
              aria-label="Previous item"
              disabled={previousId === undefined}
              onClick={() => {
                if (previousId !== undefined) onOpen(previousId);
              }}
            >
              <ChevronLeft aria-hidden="true" className="size-6" />
            </Button>
            <span data-test-id="item-dialog-position" className="tabular-nums">
              {index + 1} of {itemIds.length}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              data-test-id="item-dialog-next"
              aria-label="Next item"
              disabled={nextId === undefined}
              onClick={() => {
                if (nextId !== undefined) onOpen(nextId);
              }}
            >
              <ChevronRight aria-hidden="true" className="size-6" />
            </Button>
          </div>
        ) : (
          <span />
        )}
        <Button
          type="button"
          variant="ghost"
          size="icon"
          data-test-id="item-dialog-close"
          aria-label="Close"
          onClick={onClose}
          className="-mr-3"
        >
          <X aria-hidden="true" className="size-6" />
        </Button>
      </div>
      {/* Keyed by the item, so that the next item starts at the top. */}
      <ItemDetail key={itemId} itemId={itemId} onDeleted={onClose} />
    </>
  );

  if (isDesktop) {
    return (
      <aside
        ref={panelRef}
        data-test-id="item-dialog"
        aria-label="Item"
        tabIndex={-1}
        onKeyDown={(event) => {
          // Not the Escape of a dialog that the item opened, which React passes up from its portal.
          if (event.key === 'Escape' && event.currentTarget.contains(event.target as Node)) {
            onClose();
          }
        }}
        className="sticky top-0 flex h-dvh w-lg shrink-0 flex-col border-l border-border outline-none"
      >
        {content}
      </aside>
    );
  }

  return (
    <Sheet
      open
      onOpenChange={(isOpen) => {
        if (!isOpen) onClose();
      }}
    >
      <SheetContent
        side="bottom"
        data-test-id="item-dialog"
        aria-describedby={undefined}
        showCloseButton={false}
        className="top-12"
      >
        <SheetTitle className="sr-only">Item</SheetTitle>
        {content}
      </SheetContent>
    </Sheet>
  );
};

export default ItemDialog;
